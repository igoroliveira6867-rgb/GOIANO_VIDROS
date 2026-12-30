/**
 * O que a página guarda, num banco de dados pequeno (SQLite), e tudo o que é do aplicativo (/api).
 *
 * Um só ``Fichas`` atende a empresa toda. Nele ficam:
 *
 * - as fichas que os clientes veem, uma para cada link;
 * - o resumo da chave. A primeira que chega em /api/ligar fica sendo a da página, e sem ela
 *   ninguém lê, publica nem muda nada;
 * - a cópia dos dados da empresa.
 *
 * Na cópia, cada registro (um orçamento, um serviço, a tabela de preços...) é um texto que a página
 * guarda sem abrir: quem entende e quem junta é o aplicativo (src/aplicativo/sincronia.py). Cada
 * envio aceito faz uma versão nova da cópia, e o aparelho diz até qual versão já recebeu
 * (``desde``). Se ele está em dia, o que mandou é aceito. Se não está, nada muda aqui: ele recebe
 * o que os outros mudaram, junta com o dele e manda de novo.
 */
import { DurableObject } from "cloudflare:workers";

import { erro, responderJson } from "./respostas.js";

const QUEM_SOU = "goiano-vidros/acompanhamento"; // o aplicativo confere antes de ligar
const VERSAO_DA_FICHA = 1; // a mesma de src/motor/acompanhamento.py
const VERSAO_DA_COPIA = 1; // diz ao aplicativo que esta página sabe guardar os dados
const CODIGO = /^[a-z0-9]{20}$/; // o fim do link de um cliente
const MENOR_CHAVE = 32; // letras
const MAIOR_FICHA = 64 * 1024; // letras; a de um serviço comum tem umas 1.500
const MAIOR_PEDIDO = 2_500_000; // letras; o aplicativo manda umas 400 mil de cada vez
const LETRAS_POR_RESPOSTA = 1_000_000; // o que passar disso vai em mais de uma vez
const UM_ANO = 365 * 24 * 60 * 60 * 1000;
const CONVITE_VALE = 10 * 60 * 1000; // dez minutos
const ERROS_DO_CONVITE = 10; // códigos errados até ele deixar de valer

export class Fichas extends DurableObject {
  constructor(ctx, env) {
    super(ctx, env);
    this.criarTabelas();
  }

  criarTabelas() {
    this.ctx.storage.sql.exec(`
      CREATE TABLE IF NOT EXISTS fichas (
        codigo TEXT PRIMARY KEY, dados TEXT NOT NULL, mudou_em INTEGER NOT NULL
      );
      CREATE TABLE IF NOT EXISTS ajustes (nome TEXT PRIMARY KEY, valor TEXT NOT NULL);

      -- A cópia dos dados. "versao" é a da cópia quando o registro mudou pela última vez. Sem
      -- "dados", ele foi excluído: a linha fica, para os outros aparelhos saberem.
      CREATE TABLE IF NOT EXISTS registros (
        tipo TEXT NOT NULL, id TEXT NOT NULL, versao INTEGER NOT NULL, dados TEXT,
        PRIMARY KEY (tipo, id)
      );
      CREATE INDEX IF NOT EXISTS registros_por_versao ON registros (versao);
      -- Os envios já aceitos e a versão que cada um fez.
      CREATE TABLE IF NOT EXISTS envios (envio TEXT PRIMARY KEY, versao INTEGER NOT NULL);
    `);
  }

  consultar(comando, ...valores) {
    return this.ctx.storage.sql.exec(comando, ...valores).toArray();
  }

  ajuste(nome) {
    return this.consultar("SELECT valor FROM ajustes WHERE nome = ?", nome)[0]?.valor ?? null;
  }

  ajustar(nome, valor) {
    const comando = "INSERT OR REPLACE INTO ajustes (nome, valor) VALUES (?, ?)";
    this.consultar(comando, nome, String(valor));
  }

  tirarAjuste(nome) {
    this.consultar("DELETE FROM ajustes WHERE nome = ?", nome);
  }

  /** A ficha de um link, para mostrar ao cliente. */
  ler(codigo) {
    return this.consultar("SELECT dados, mudou_em FROM fichas WHERE codigo = ?", codigo)[0] ?? null;
  }

  // ---- os pedidos do aplicativo ----------------------------------------------------------
  async fetch(pedido) {
    const { pathname, searchParams } = new URL(pedido.url);
    const caminho = pathname.replace(/\/+$/, "");
    const rota = `${pedido.method} ${caminho}`;
    const texto = await lerTexto(pedido);
    if (texto === null) return erro(413, "O pedido é grande demais.");
    const chave = lerChave(pedido);
    const resumo = chave && (await resumir(chave));

    // Daqui para baixo, conferir e mudar acontecem sem nenhuma espera no meio: dois pedidos ao
    // mesmo tempo nunca se misturam.
    if (rota === "GET /api") return this.apresentar();
    if (rota === "POST /api/entrar") return this.entrar(texto);
    if (!resumo) return erro(401, "Falta a chave.");
    if (rota === "POST /api/ligar" && this.ajuste("chave") === null) this.ajustar("chave", resumo);
    if (this.ajuste("chave") !== resumo) return erro(401, "Chave errada.");

    if (rota === "POST /api/ligar") return responderJson({ ok: true });
    if (rota === "DELETE /api") return this.zerar();
    if (rota === "POST /api/dados") return this.trocarDados(texto);
    if (rota === "POST /api/convite") return this.convidar(chave);
    if (rota === "POST /api/chave") return this.trocarChave(resumo, texto);

    const [, codigo = ""] = /^\/api\/a\/([^/]+)$/.exec(caminho) ?? [];
    if (!CODIGO.test(codigo)) return erro(404, "Endereço desconhecido.");
    if (pedido.method === "DELETE") return this.tirar(codigo);
    if (pedido.method === "PUT") return this.publicar(codigo, texto, searchParams.get("copia"));
    return erro(405, "Pedido desconhecido.");
  }

  apresentar() {
    return responderJson({
      pagina: QUEM_SOU,
      versao: VERSAO_DA_FICHA,
      dados: VERSAO_DA_COPIA,
      ligada: this.ajuste("chave") !== null,
    });
  }

  /** Volta a página ao começo: sem fichas, sem a cópia dos dados e sem chave. */
  zerar() {
    for (const tabela of ["fichas", "registros", "envios", "ajustes"]) {
      this.consultar(`DELETE FROM ${tabela}`);
    }
    return responderJson({ ok: true });
  }

  // ---- as fichas dos clientes --------------------------------------------------------------
  publicar(codigo, texto, copia) {
    if (texto.length > MAIOR_FICHA) return erro(413, "A ficha é grande demais.");
    const ficha = lerObjeto(texto);
    if (ficha === null) return erro(400, "A ficha não é um JSON.");
    if (ficha.versao !== VERSAO_DA_FICHA) {
      return erro(409, `Esta página entende a ficha versão ${VERSAO_DA_FICHA}.`);
    }
    // O aparelho diz com que versão da cópia montou a ficha. Se outro já mudou alguma coisa, a
    // dele pode ser antiga: ele recebe o que mudou e publica de novo.
    if (copia !== null && copia !== `${this.ajuste("origem")}:${this.ajuste("versao") ?? 0}`) {
      return erro(412, "Este aparelho não está em dia.");
    }
    const agora = Date.now();
    // Um ano sem mudança: o serviço acabou faz tempo e a ficha não precisa mais existir.
    this.consultar("DELETE FROM fichas WHERE mudou_em < ?", agora - UM_ANO);
    this.consultar(
      `INSERT INTO fichas (codigo, dados, mudou_em) VALUES (?, ?, ?)
       ON CONFLICT (codigo) DO UPDATE SET dados = excluded.dados, mudou_em = excluded.mudou_em
       WHERE dados <> excluded.dados`,
      codigo,
      JSON.stringify(ficha),
      agora,
    );
    return responderJson({ ok: true });
  }

  tirar(codigo) {
    this.consultar("DELETE FROM fichas WHERE codigo = ?", codigo);
    return responderJson({ ok: true });
  }

  // ---- a cópia dos dados da empresa ----------------------------------------------------------
  /** Um aparelho manda o que mudou nele e, se não está em dia, recebe o que mudou nos outros. */
  trocarDados(texto) {
    const envio = lerEnvio(texto);
    if (envio === null) return erro(400, "O envio veio errado.");
    return this.ctx.storage.transactionSync(() => this.receber(envio));
  }

  receber({ formato, envio, origem, desde, mudancas }) {
    if (formato < Number(this.ajuste("formato") ?? 0)) {
      // Um aplicativo antigo apagaria os campos que não conhece.
      return erro(409, "O aplicativo deste aparelho precisa ser atualizado.");
    }
    let daCopia = this.ajuste("origem") ?? this.novaOrigem();
    let versao = Number(this.ajuste("versao") ?? 0);
    const responder = (aceito, ate, registros = [], mais = false) =>
      responderJson({ aceito, origem: daCopia, versao: ate, registros, mais });

    // Já foi aceito, e a resposta se perdeu no caminho.
    const [repetido] = this.consultar("SELECT versao FROM envios WHERE envio = ?", envio);
    if (repetido) return responder(true, repetido.versao);

    let mesma = origem === daCopia;
    if (mesma && desde > versao) {
      // O aparelho está na frente: a cópia voltou no tempo (foi recuperada de um dia antes). Com
      // outra origem, todos os aparelhos comparam tudo de novo, e nada se perde.
      daCopia = this.novaOrigem();
      mesma = false;
    }
    const emDia = mesma ? desde === versao : origem === "" && versao === 0;
    if (emDia) {
      if (mudancas.length > 0) {
        versao += 1;
        this.ajustar("versao", versao);
        this.ajustar("formato", formato);
        this.consultar("INSERT INTO envios (envio, versao) VALUES (?, ?)", envio, versao);
        for (const { tipo, id, dados } of mudancas) {
          this.consultar(
            `INSERT INTO registros (tipo, id, versao, dados) VALUES (?, ?, ?, ?)
             ON CONFLICT (tipo, id) DO UPDATE SET versao = excluded.versao, dados = excluded.dados`,
            tipo,
            id,
            versao,
            dados,
          );
        }
      }
      return responder(true, versao);
    }

    const registros = [];
    let ate = mesma ? desde : 0;
    let letras = 0;
    const mudaram = this.ctx.storage.sql.exec(
      "SELECT tipo, id, versao, dados FROM registros WHERE versao > ? ORDER BY versao",
      ate,
    );
    for (const { tipo, id, versao: mudou, dados } of mudaram) {
      // Só para no fim de uma versão: é até ela que o aparelho diz que recebeu.
      if (mudou !== ate && letras > LETRAS_POR_RESPOSTA) return responder(false, ate, registros, true);
      registros.push({ tipo, id, dados });
      letras += tipo.length + id.length + (dados?.length ?? 0);
      ate = mudou;
    }
    return responder(false, versao, registros);
  }

  novaOrigem() {
    const origem = crypto.randomUUID();
    this.ajustar("origem", origem);
    return origem;
  }

  // ---- ligar outro aparelho, ou deixar um de fora -----------------------------------------------
  /**
   * Um código curto, para digitar no outro aparelho. Até ele ser usado ou vencer, a chave fica
   * guardada junto; depois, só o resumo dela.
   */
  async convidar(chave) {
    const [sorteado] = crypto.getRandomValues(new BigUint64Array(1));
    const codigo = String(sorteado % 100_000_000n).padStart(8, "0");
    const vence = Date.now() + CONVITE_VALE;
    this.ajustar("convite", JSON.stringify({ codigo, chave, vence, erros: 0 }));
    await this.ctx.storage.setAlarm(vence);
    return responderJson({ codigo, segundos: CONVITE_VALE / 1000 });
  }

  convite() {
    const convite = JSON.parse(this.ajuste("convite") ?? "null");
    return convite !== null && convite.vence > Date.now() ? convite : null;
  }

  /** O outro aparelho mostra o código e recebe a chave. Serve uma vez só. */
  entrar(texto) {
    const convite = this.convite();
    if (convite === null || convite.codigo !== lerObjeto(texto)?.codigo) {
      if (convite !== null) {
        convite.erros += 1;
        if (convite.erros < ERROS_DO_CONVITE) this.ajustar("convite", JSON.stringify(convite));
        else this.tirarAjuste("convite");
      }
      // A resposta é sempre a mesma: não conta se o código está errado, venceu ou nem existe.
      return erro(403, "Este código não vale.");
    }
    this.tirarAjuste("convite");
    return responderJson({ chave: convite.chave });
  }

  /** O convite venceu: a chave que estava com ele sai. */
  alarm() {
    if (this.convite() === null) this.tirarAjuste("convite");
  }

  /** Um aparelho foi perdido: com outra chave, ele fica de fora. Os outros entram de novo. */
  async trocarChave(resumo, texto) {
    const nova = lerObjeto(texto)?.nova;
    if (typeof nova !== "string" || nova.length < MENOR_CHAVE) {
      return erro(400, "Falta a chave nova.");
    }
    const novoResumo = await resumir(nova);
    if (this.ajuste("chave") !== resumo) return erro(401, "Chave errada."); // mudou na espera
    this.ajustar("chave", novoResumo);
    this.tirarAjuste("convite"); // ele daria a chave antiga
    return responderJson({ ok: true });
  }
}

// ---- ler o que chega ------------------------------------------------------------------------
/** O corpo do pedido, ou ``null`` se passar do tamanho. */
async function lerTexto(pedido) {
  const decodificador = new TextDecoder();
  let texto = "";
  for await (const pedaco of pedido.body ?? []) {
    texto += decodificador.decode(pedaco, { stream: true });
    if (texto.length > MAIOR_PEDIDO) return null;
  }
  return texto + decodificador.decode();
}

function lerChave(pedido) {
  const [, chave = ""] = /^Bearer (\S+)$/.exec(pedido.headers.get("Authorization") ?? "") ?? [];
  return chave.length >= MENOR_CHAVE ? chave : null;
}

/** O resumo (SHA-256) da chave: dá para conferir, mas não para descobrir a chave. */
async function resumir(chave) {
  const resumo = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(chave));
  return Array.from(new Uint8Array(resumo), (byte) => byte.toString(16).padStart(2, "0")).join("");
}

function lerObjeto(texto) {
  try {
    const objeto = JSON.parse(texto);
    return objeto !== null && typeof objeto === "object" && !Array.isArray(objeto) ? objeto : null;
  } catch {
    return null;
  }
}

function lerEnvio(texto) {
  const envio = lerObjeto(texto);
  const escrito = (valor) => typeof valor === "string" && valor !== "";
  const certo =
    envio !== null &&
    Number.isInteger(envio.formato) &&
    escrito(envio.envio) &&
    typeof envio.origem === "string" &&
    Number.isInteger(envio.desde) &&
    Array.isArray(envio.mudancas) &&
    envio.mudancas.every(
      (mudanca) =>
        escrito(mudanca?.tipo) &&
        escrito(mudanca.id) &&
        (mudanca.dados === null || escrito(mudanca.dados)),
    );
  return certo ? envio : null;
}
