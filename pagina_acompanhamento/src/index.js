/**
 * A página que o cliente abre para acompanhar o serviço dele (Cloudflare Worker).
 *
 * O aplicativo manda uma ficha para cada serviço que tem link (PUT /api/a/<código>) e o cliente
 * vê a dele em /a/<código>. Os textos vêm prontos do aplicativo (src/motor/acompanhamento.py):
 * aqui a ficha só é guardada e mostrada.
 *
 * Só publica quem tem a chave. A primeira que chega em /api/ligar fica sendo a da página; os
 * outros aparelhos da empresa usam a mesma (no aplicativo, Ajustes > Ligar outro aparelho).
 */
import { DurableObject } from "cloudflare:workers";

import icone from "./icone.png";
import { paginaDaFicha, paginaDeAviso } from "./pagina.js";

const QUEM_SOU = "goiano-vidros/acompanhamento"; // o aplicativo confere antes de ligar
const VERSAO_DA_FICHA = 1; // a mesma de src/motor/acompanhamento.py
const CODIGO = /^[a-z0-9]{20}$/;
const MENOR_CHAVE = 32; // letras
const MAIOR_FICHA = 64 * 1024; // letras; a de um serviço comum tem umas 1.500
const UM_ANO = 365 * 24 * 60 * 60 * 1000;

/** As fichas guardadas, num banco de dados pequeno: um só para a empresa toda. */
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
    `);
  }

  consultar(comando, ...valores) {
    return this.ctx.storage.sql.exec(comando, ...valores).toArray();
  }

  ler(codigo) {
    return this.consultar("SELECT dados, mudou_em FROM fichas WHERE codigo = ?", codigo)[0] ?? null;
  }

  ligada() {
    return this.consultar("SELECT 1 FROM ajustes WHERE nome = 'chave'").length > 0;
  }

  /** A primeira chave que chega fica sendo a da página. Devolve se esta é a certa. */
  ligar(resumo) {
    this.consultar("INSERT OR IGNORE INTO ajustes (nome, valor) VALUES ('chave', ?)", resumo);
    return this.confere(resumo);
  }

  confere(resumo) {
    return (
      this.consultar("SELECT 1 FROM ajustes WHERE nome = 'chave' AND valor = ?", resumo).length > 0
    );
  }

  // Daqui para baixo, só com a chave certa: devolvem se ela serviu.
  guardar(resumo, codigo, dados) {
    if (!this.confere(resumo)) return false;
    const agora = Date.now();
    // Um ano sem mudança: o serviço acabou faz tempo e a ficha não precisa mais existir.
    this.consultar("DELETE FROM fichas WHERE mudou_em < ?", agora - UM_ANO);
    this.consultar(
      `INSERT INTO fichas (codigo, dados, mudou_em) VALUES (?, ?, ?)
       ON CONFLICT (codigo) DO UPDATE SET dados = excluded.dados, mudou_em = excluded.mudou_em
       WHERE dados <> excluded.dados`,
      codigo,
      dados,
      agora,
    );
    return true;
  }

  tirar(resumo, codigo) {
    if (!this.confere(resumo)) return false;
    this.consultar("DELETE FROM fichas WHERE codigo = ?", codigo);
    return true;
  }

  /** Volta a página ao começo: sem nenhuma ficha e sem chave. */
  zerar(resumo) {
    if (!this.confere(resumo)) return false;
    this.consultar("DELETE FROM fichas");
    this.consultar("DELETE FROM ajustes");
    return true;
  }
}

const SEGURANCA = {
  "X-Content-Type-Options": "nosniff",
  "Referrer-Policy": "no-referrer", // o endereço tem o código: não pode ir para outros sites
  "X-Robots-Tag": "noindex, nofollow, noarchive", // fora do Google
};

function responderJson(dados, status = 200) {
  return Response.json(dados, { status, headers: { ...SEGURANCA, "Cache-Control": "no-store" } });
}

const erro = (status, mensagem) => responderJson({ erro: mensagem }, status);

/** ``montar`` recebe o número que libera o estilo e o script desta resposta (e nenhum outro). */
function responderPagina(montar, status = 200) {
  const liberado = crypto.randomUUID();
  return new Response(montar(liberado), {
    status,
    headers: {
      ...SEGURANCA,
      "Content-Type": "text/html; charset=utf-8",
      "Cache-Control": "no-store",
      "Content-Security-Policy":
        `default-src 'none'; style-src 'nonce-${liberado}'; script-src 'nonce-${liberado}'; ` +
        "img-src 'self' data:; connect-src 'self'; base-uri 'none'; form-action 'none'; " +
        "frame-ancestors 'none'",
    },
  });
}

/** O resumo (SHA-256) da chave que veio no pedido; a chave em si não fica guardada. */
async function resumoDaChave(pedido) {
  const [, chave = ""] = /^Bearer (\S+)$/.exec(pedido.headers.get("Authorization") ?? "") ?? [];
  if (chave.length < MENOR_CHAVE) return null;
  const resumo = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(chave));
  return Array.from(new Uint8Array(resumo), (byte) => byte.toString(16).padStart(2, "0")).join("");
}

function lerFicha(texto) {
  try {
    const ficha = JSON.parse(texto);
    return ficha !== null && typeof ficha === "object" && !Array.isArray(ficha) ? ficha : null;
  } catch {
    return null;
  }
}

/** A parte do aplicativo: ligar a página, publicar e tirar do ar. */
async function responderAoAplicativo(pedido, caminho, fichas) {
  if (caminho === "/api" && pedido.method === "GET") {
    return responderJson({
      pagina: QUEM_SOU,
      versao: VERSAO_DA_FICHA,
      ligada: await fichas.ligada(),
    });
  }

  const resumo = await resumoDaChave(pedido);
  if (resumo === null) return erro(401, "Falta a chave.");
  const comAChave = (serviu) => (serviu ? responderJson({ ok: true }) : erro(401, "Chave errada."));

  if (caminho === "/api/ligar" && pedido.method === "POST") {
    return comAChave(await fichas.ligar(resumo));
  }
  if (caminho === "/api" && pedido.method === "DELETE") {
    return comAChave(await fichas.zerar(resumo));
  }

  const [, codigo = ""] = /^\/api\/a\/([^/]+)$/.exec(caminho) ?? [];
  if (!CODIGO.test(codigo)) return erro(404, "Endereço desconhecido.");
  if (pedido.method === "DELETE") return comAChave(await fichas.tirar(resumo, codigo));
  if (pedido.method !== "PUT") return erro(405, "Pedido desconhecido.");

  if (!(await fichas.confere(resumo))) return erro(401, "Chave errada.");
  const texto = await pedido.text();
  if (texto.length > MAIOR_FICHA) return erro(413, "A ficha é grande demais.");
  const ficha = lerFicha(texto);
  if (ficha === null) return erro(400, "A ficha não é um JSON.");
  if (ficha.versao !== VERSAO_DA_FICHA) {
    return erro(409, `Esta página entende a ficha versão ${VERSAO_DA_FICHA}.`);
  }
  return comAChave(await fichas.guardar(resumo, codigo, JSON.stringify(ficha)));
}

async function paginaDoCliente(codigo, origem, fichas, empresa) {
  const guardada = CODIGO.test(codigo) ? await fichas.ler(codigo) : null;
  if (guardada === null) {
    return responderPagina(
      (liberado) =>
        paginaDeAviso(liberado, origem, {
          empresa,
          titulo: "Não achamos este acompanhamento",
          texto:
            "O link pode ter vindo cortado, ou o acompanhamento já saiu do ar. " +
            "Peça o link de novo no nosso WhatsApp.",
        }),
      404,
    );
  }
  const ficha = JSON.parse(guardada.dados);
  return responderPagina((liberado) =>
    paginaDaFicha(liberado, origem, ficha, new Date(guardada.mudou_em)),
  );
}

async function responder(pedido, env) {
  const { pathname, origin } = new URL(pedido.url);
  const caminho = pathname.replace(/\/+$/, "") || "/";
  // Um lugar só guarda tudo; "sam" pede para ele ficar perto do Brasil.
  const fichas = env.FICHAS.get(env.FICHAS.idFromName("empresa"), { locationHint: "sam" });

  if (caminho === "/api" || caminho.startsWith("/api/")) {
    return responderAoAplicativo(pedido, caminho, fichas);
  }
  if (pedido.method !== "GET" && pedido.method !== "HEAD") {
    return erro(405, "Esta página é só para ver.");
  }
  if (caminho === "/icone.png") {
    return new Response(icone, {
      headers: {
        ...SEGURANCA,
        "Content-Type": "image/png",
        "Cache-Control": "public, max-age=604800",
      },
    });
  }
  const empresa = env.EMPRESA;
  const [, codigo] = /^\/a\/([^/]+)$/.exec(caminho) ?? [];
  if (codigo) return paginaDoCliente(codigo.toLowerCase(), origin, fichas, empresa);
  const inicio = caminho === "/";
  return responderPagina(
    (liberado) =>
      paginaDeAviso(liberado, origin, {
        empresa,
        titulo: inicio ? "Acompanhe o seu serviço" : "Esta página não existe",
        texto: "Para ver o andamento, abra o link que a gente mandou no seu WhatsApp.",
      }),
    inicio ? 200 : 404,
  );
}

export default {
  async fetch(pedido, env) {
    try {
      return await responder(pedido, env);
    } catch (falha) {
      console.error(falha);
      const { pathname, origin } = new URL(pedido.url);
      if (pathname.startsWith("/api")) return erro(500, "A página falhou.");
      return responderPagina(
        (liberado) =>
          paginaDeAviso(liberado, origin, {
            empresa: env.EMPRESA,
            titulo: "A página não abriu agora",
            texto: "Tente de novo daqui a pouco.",
          }),
        500,
      );
    }
  },
};
