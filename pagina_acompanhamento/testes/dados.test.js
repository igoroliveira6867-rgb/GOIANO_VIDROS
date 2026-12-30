/** A cópia dos dados da empresa, os convites para outro aparelho e a troca da chave (npm test) */
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { beforeEach, test } from "node:test";

import {
  CHAVE,
  consultar,
  dormir,
  fotografar,
  OUTRA_CHAVE,
  pedir,
  preparar,
  voltar,
} from "./servidor.js";

const CODIGO = "k3v9qpzmw7xhb2tncdfr";
let envios = 0;

preparar();
beforeEach(() => pedir("POST", "/api/ligar", { chave: CHAVE }));

const mudanca = (id, dados, tipo = "orcamentos") => ({
  tipo,
  id,
  dados: dados && JSON.stringify(dados),
});

const mandar = (pedido, chave = CHAVE) =>
  pedir("POST", "/api/dados", {
    chave,
    corpo: {
      formato: 1,
      envio: `envio ${(envios += 1)}`,
      origem: "",
      desde: 0,
      mudancas: [],
      ...pedido,
    },
  });

async function trocar(pedido) {
  const resposta = await mandar(pedido);
  assert.equal(resposta.status, 200);
  return resposta.json();
}

test("um aparelho manda os dados, e o outro recebe", async () => {
  const [ana, rui, bia] = ["Ana", "Rui", "Bia"].map((nome) => mudanca(nome, { cliente: nome }));
  const primeiro = await trocar({ mudancas: [ana, rui] });
  const { origem } = primeiro;
  assert.deepEqual(primeiro, { aceito: true, origem, versao: 1, registros: [], mais: false });

  // O segundo nunca recebeu nada: vem tudo, e o que ele mandou ainda não entra.
  const segundo = await trocar({ mudancas: [bia] });
  assert.deepEqual(segundo, {
    aceito: false,
    origem,
    versao: 1,
    registros: [ana, rui],
    mais: false,
  });
  assert.equal((await trocar({ origem, desde: 1, mudancas: [bia] })).aceito, true);
  assert.deepEqual((await trocar({ origem, desde: 1 })).registros, [bia]);
});

test("em dia e sem nada para mandar, nada muda", async () => {
  const { origem } = await trocar({ mudancas: [mudanca("a", { cliente: "Ana" })] });
  const antes = await fotografar();
  const resposta = await trocar({ origem, desde: 1 });
  assert.deepEqual(resposta, { aceito: true, origem, versao: 1, registros: [], mais: false });
  assert.deepEqual(await fotografar(), antes);
});

test("quem está atrasado não muda nada: recebe só o que mudou depois", async () => {
  const [a, b, bNovo, aNovo] = [
    mudanca("a", { cliente: "Ana" }),
    mudanca("b", { cliente: "Bia" }),
    mudanca("b", { cliente: "Beatriz" }),
    mudanca("a", { cliente: "Outra" }),
  ];
  const { origem } = await trocar({ mudancas: [a] });
  await trocar({ origem, desde: 1, mudancas: [b] });
  await trocar({ origem, desde: 2, mudancas: [bNovo] });

  const antes = await fotografar();
  const atrasado = await trocar({ origem, desde: 1, mudancas: [aNovo] });
  assert.deepEqual(atrasado, { aceito: false, origem, versao: 3, registros: [bNovo], mais: false });
  assert.deepEqual(await fotografar(), antes);
});

test("o que foi excluído também chega aos outros", async () => {
  const { origem } = await trocar({ mudancas: [mudanca("a", { cliente: "Ana" })] });
  await trocar({ origem, desde: 1, mudancas: [mudanca("a", null)] });
  const atrasado = await trocar({ origem, desde: 1 });
  assert.deepEqual(atrasado.registros, [{ tipo: "orcamentos", id: "a", dados: null }]);
});

test("o mesmo id em tipos diferentes são dois registros", async () => {
  const registros = [
    mudanca("a", { nome: "projeto" }, "projetos"),
    mudanca("a", { nome: "serviço" }, "agenda"),
  ];
  await trocar({ mudancas: registros });
  assert.deepEqual((await trocar({})).registros, registros);
});

test("o envio repetido, porque a resposta se perdeu, só vale uma vez", async () => {
  const envio = { envio: "o mesmo", mudancas: [mudanca("a", { cliente: "Ana" })] };
  const { origem } = await trocar(envio);
  // Enquanto isso, outro aparelho muda o mesmo registro.
  await trocar({ origem, desde: 1, mudancas: [mudanca("a", { cliente: "Ana Maria" })] });

  // Ele fica sabendo que o dele foi aceito na versão 1, e depois recebe o que veio em seguida.
  const deNovo = await trocar(envio);
  assert.deepEqual(deNovo, { aceito: true, origem, versao: 1, registros: [], mais: false });
  const depois = await trocar({ origem, desde: 1 });
  assert.deepEqual(depois.registros, [mudanca("a", { cliente: "Ana Maria" })]);
  assert.equal(depois.versao, 2);
});

test("dois aparelhos ao mesmo tempo: um é aceito, e o outro recebe o que mudou", async () => {
  const { origem } = await trocar({ mudancas: [mudanca("a", { cliente: "Ana" })] });
  const respostas = await Promise.all(
    ["b", "c", "d"].map((id) => trocar({ origem, desde: 1, mudancas: [mudanca(id, { id })] })),
  );
  assert.equal(respostas.filter((resposta) => resposta.aceito).length, 1);
  for (const { aceito, versao, registros } of respostas) {
    assert.equal(versao, 2);
    assert.equal(registros.length, aceito ? 0 : 1);
  }
});

test("a cópia voltou no tempo: todos comparam tudo de novo", async () => {
  const antigo = mudanca("a", { cliente: "Ana" });
  const { origem } = await trocar({ mudancas: [antigo] });
  const foto = await fotografar();
  await trocar({ origem, desde: 1, mudancas: [mudanca("a", { cliente: "Ana Maria" })] });
  await voltar(foto);

  const naFrente = await trocar({ origem, desde: 2 });
  assert.notEqual(naFrente.origem, origem);
  assert.deepEqual(naFrente, {
    aceito: false,
    origem: naFrente.origem,
    versao: 1,
    registros: [antigo],
    mais: false,
  });
  // O aparelho que tinha parado na versão 1 também.
  const parado = await trocar({ origem, desde: 1 });
  assert.equal(parado.aceito, false);
  assert.equal(parado.origem, naFrente.origem);
  assert.deepEqual(parado.registros, [antigo]);
  // E daí em diante segue normal.
  const mudou = await trocar({ origem: parado.origem, desde: 1, mudancas: [mudanca("a", null)] });
  assert.equal(mudou.aceito, true);
});

test("a cópia recomeçou do zero: o aparelho que já tinha dados manda tudo de novo", async () => {
  const { origem } = await trocar({ mudancas: [mudanca("a", { cliente: "Ana" })] });
  assert.equal((await pedir("DELETE", "/api", { chave: CHAVE })).status, 200);
  assert.equal((await mandar({ origem, desde: 1 })).status, 401); // foi até a chave
  await pedir("POST", "/api/ligar", { chave: OUTRA_CHAVE });

  const vazia = await (await mandar({ origem, desde: 1 }, OUTRA_CHAVE)).json();
  assert.notEqual(vazia.origem, origem);
  assert.deepEqual(vazia, {
    aceito: false,
    origem: vazia.origem,
    versao: 0,
    registros: [],
    mais: false,
  });
  const tudo = { origem: vazia.origem, mudancas: [mudanca("a", { cliente: "Ana" })] };
  assert.equal((await (await mandar(tudo, OUTRA_CHAVE)).json()).versao, 1);
});

test("quando é muita coisa, vem em partes, e cada parte vai até o fim de uma versão", async () => {
  const grande = (id) => mudanca(id, { texto: "x".repeat(600_000) });
  const { origem } = await trocar({ mudancas: ["a", "b", "c"].map(grande) });
  await trocar({ origem, desde: 1, mudancas: [grande("d")] });
  await trocar({ origem, desde: 2, mudancas: [mudanca("e", { cliente: "Eva" })] });

  const ids = ({ registros }) => registros.map((registro) => registro.id);
  const primeira = await trocar({});
  assert.deepEqual([ids(primeira), primeira.versao, primeira.mais], [["a", "b", "c"], 1, true]);
  const segunda = await trocar({ origem, desde: primeira.versao });
  assert.deepEqual([ids(segunda), segunda.versao, segunda.mais], [["d", "e"], 3, false]);
});

test("o registro volta letra por letra: a página não abre nem arruma", async () => {
  const dados = `{"10": 1.0, "8": [], "nome": "Vão “torto” \\"2×\\" 😀 \\u00e7", "8": null}`;
  await trocar({ mudancas: [{ tipo: "projetos", id: "é aqui", dados }] });
  assert.deepEqual((await trocar({})).registros, [{ tipo: "projetos", id: "é aqui", dados }]);
});

test("aplicativo mais antigo do que os dados é recusado até atualizar", async () => {
  const { origem } = await trocar({ mudancas: [mudanca("a", { cliente: "Ana" })] });
  // Só perguntar com o aplicativo novo não tranca os outros; mudar alguma coisa, sim.
  assert.equal((await mandar({ formato: 2, origem, desde: 1 })).status, 200);
  assert.equal((await mandar({ origem, desde: 1 })).status, 200);
  await trocar({ formato: 2, origem, desde: 1, mudancas: [mudanca("a", { novo: 1 })] });
  assert.equal((await mandar({ origem, desde: 1 })).status, 409);
  assert.equal((await mandar({ formato: 2, origem, desde: 1 })).status, 200);
});

test("sem a chave certa ninguém lê nem muda os dados", async () => {
  await trocar({ mudancas: [mudanca("a", { cliente: "Ana" })] });
  const antes = await fotografar();
  for (const chave of [null, "curta", OUTRA_CHAVE]) {
    const resposta = await mandar({ mudancas: [mudanca("a", null)] }, chave);
    assert.equal(resposta.status, 401);
    assert.doesNotMatch(await resposta.text(), /Ana/);
    for (const [metodo, caminho] of [
      ["DELETE", "/api"],
      ["POST", "/api/convite"],
      ["POST", "/api/chave"],
    ]) {
      const corpo = metodo === "POST" ? { nova: "c".repeat(43) } : undefined;
      assert.equal((await pedir(metodo, caminho, { chave, corpo })).status, 401, caminho);
    }
  }
  assert.deepEqual(await fotografar(), antes);
});

test("recusa o que não é um envio", async () => {
  const antes = await fotografar();
  for (const errado of [
    { formato: "1" },
    { envio: "" },
    { envio: 5 },
    { origem: null },
    { desde: 1.5 },
    { mudancas: {} },
    { mudancas: [null] },
    { mudancas: [{ tipo: "agenda", id: "" }] },
    { mudancas: [{ tipo: "agenda", id: "a" }] }, // sem dizer os dados não é excluir
    { mudancas: [{ tipo: "agenda", id: "a", dados: { cliente: "Ana" } }] }, // só em texto
    { mudancas: [mudanca("a", { cliente: "Ana" }), { tipo: "agenda", id: 1, dados: null }] },
  ]) {
    assert.equal((await mandar(errado)).status, 400, JSON.stringify(errado));
  }
  for (const corpo of ["", "isto não é JSON", "[1]", "null"]) {
    assert.equal((await pedir("POST", "/api/dados", { chave: CHAVE, corpo })).status, 400);
  }
  const enorme = "x".repeat(2_600_000);
  assert.equal((await pedir("POST", "/api/dados", { chave: CHAVE, corpo: enorme })).status, 413);
  assert.equal((await pedir("GET", "/api/dados", { chave: CHAVE })).status, 404);
  assert.deepEqual(await fotografar(), antes);
});

test("se a gravação falhar no meio, nada do envio fica guardado", async () => {
  const { origem } = await trocar({ mudancas: [mudanca("a", { cliente: "Ana" })] });
  await consultar(`CREATE TRIGGER sem_espaco BEFORE INSERT ON registros WHEN NEW.id = 'c'
    BEGIN SELECT RAISE(ABORT, 'sem espaço'); END`);
  const antes = await fotografar();
  const envio = {
    envio: "o mesmo",
    origem,
    desde: 1,
    mudancas: [mudanca("a", null), mudanca("b", { cliente: "Bia" }), mudanca("c", { n: 1 })],
  };
  assert.equal((await mandar(envio)).status, 500);
  assert.deepEqual(await fotografar(), antes);
  await consultar("DROP TRIGGER sem_espaco");
  assert.equal((await trocar(envio)).versao, 2); // o aplicativo tenta de novo
});

test("responde igual à página de mentira que os testes do aplicativo usam", async () => {
  // Mudou a regra nos dois lados? Grave de novo com: python -m tests.test_pagina_falsa
  const arquivo = new URL("conversa_exemplo.json", import.meta.url);
  const conversa = JSON.parse(await readFile(arquivo, "utf8"));
  const origens = new Map([["", ""]]); // o nome de lá e o daqui, que é sorteado
  const porId = (um, outro) => (`${um.tipo} ${um.id}` < `${outro.tipo} ${outro.id}` ? -1 : 1);
  let foto;
  for (const [passo, { acao, pedido, recusa, resposta }] of conversa.entries()) {
    if (acao === "fotografar") foto = await fotografar();
    if (acao === "voltar") await voltar(foto);
    if (acao === "apagar") {
      await pedir("DELETE", "/api", { chave: CHAVE });
      await pedir("POST", "/api/ligar", { chave: CHAVE });
    }
    if (acao) continue;

    const mudancas = pedido.mudancas.map(({ tipo, id, dados }) => mudanca(id, dados, tipo));
    const daqui = await mandar({ ...pedido, origem: origens.get(pedido.origem), mudancas });
    assert.equal(daqui.status, recusa ?? 200, `passo ${passo}`);
    if (recusa) continue;
    const recebida = await daqui.json();
    if (!origens.has(resposta.origem)) {
      assert.ok(![...origens.values()].includes(recebida.origem), `passo ${passo}: origem nova`);
      origens.set(resposta.origem, recebida.origem);
    }
    const esperada = {
      ...resposta,
      origem: origens.get(resposta.origem),
      registros: resposta.registros
        .map(({ tipo, id, dados }) => mudanca(id, dados, tipo))
        .sort(porId),
    };
    recebida.registros.sort(porId); // dentro de uma versão, a ordem não importa
    assert.deepEqual(recebida, esperada, `passo ${passo}`);
  }
});

test("a página sai da memória, e nada se perde", async () => {
  const ana = mudanca("a", { cliente: "Ana" });
  const { origem } = await trocar({ mudancas: [ana] });
  await dormir();
  const depois = await trocar({});
  assert.deepEqual([depois.origem, depois.registros], [origem, [ana]]);
});

test("a página que já estava no ar ganha a cópia sem perder os links nem a chave", async () => {
  await pedir("PUT", `/api/a/${CODIGO}`, { chave: CHAVE, corpo: { versao: 1, cliente: "Ana" } });
  await consultar("DROP TABLE registros");
  await consultar("DROP TABLE envios");
  await dormir();
  assert.match(await (await pedir("GET", `/a/${CODIGO}`)).text(), /Olá, Ana!/);
  assert.equal((await trocar({ mudancas: [mudanca("a", { cliente: "Ana" })] })).versao, 1);
});

test("a ficha de um aparelho atrasado não vai para o cliente", async () => {
  const publicar = (cliente, copia) =>
    pedir("PUT", `/api/a/${CODIGO}?copia=${encodeURIComponent(copia)}`, {
      chave: CHAVE,
      corpo: { versao: 1, cliente },
    });
  const { origem } = await trocar({ mudancas: [mudanca("a", { cliente: "Ana" })] });
  assert.equal((await publicar("Ana", `${origem}:1`)).status, 200);
  await trocar({ origem, desde: 1, mudancas: [mudanca("a", { cliente: "Bia" })] });
  assert.equal((await publicar("Antiga", `${origem}:1`)).status, 412);
  assert.equal((await publicar("Antiga", "outra origem:2")).status, 412);
  assert.match(await (await pedir("GET", `/a/${CODIGO}`)).text(), /Olá, Ana!/);
  assert.equal((await publicar("Bia", `${origem}:2`)).status, 200);
  assert.match(await (await pedir("GET", `/a/${CODIGO}`)).text(), /Olá, Bia!/);
});

// ---- ligar outro aparelho -------------------------------------------------------------------
const convidar = async () => (await pedir("POST", "/api/convite", { chave: CHAVE })).json();
const entrar = (codigo) => pedir("POST", "/api/entrar", { corpo: { codigo } });
const outroCodigo = (codigo) => String((Number(codigo) + 1) % 100_000_000).padStart(8, "0");
const guardado = async () => JSON.stringify(await fotografar());

test("o código curto dá a chave a um aparelho, uma vez só", async () => {
  const { codigo, segundos } = await convidar();
  assert.match(codigo, /^[0-9]{8}$/);
  assert.equal(segundos, 600);

  const resposta = await entrar(codigo);
  assert.equal(resposta.status, 200);
  assert.deepEqual(await resposta.json(), { chave: CHAVE });
  assert.equal((await entrar(codigo)).status, 403);
  assert.ok(!(await guardado()).includes(CHAVE)); // de novo, só o resumo
});

test("código errado, vencido, trocado ou nenhum: a resposta é igual", async () => {
  const semConvite = await entrar("12345678");
  assert.equal(semConvite.status, 403);
  const resposta = await semConvite.text();
  const recusado = async (codigo) => {
    const recusa = await entrar(codigo);
    assert.deepEqual([recusa.status, await recusa.text()], [403, resposta]);
  };

  const primeiro = await convidar();
  await recusado(outroCodigo(primeiro.codigo));
  for (const errado of [undefined, null, "", Number(primeiro.codigo), [primeiro.codigo]]) {
    await recusado(errado);
  }
  const segundo = await convidar(); // o primeiro deixa de valer
  await recusado(primeiro.codigo);
  await consultar(
    "UPDATE ajustes SET valor = json_set(valor, '$.vence', ?) WHERE nome = 'convite'",
    Date.now() - 1,
  );
  await recusado(segundo.codigo);
});

test("depois de dez códigos errados, nem o certo entra", async () => {
  for (const [errados, status] of [
    [9, 200],
    [10, 403],
  ]) {
    const { codigo } = await convidar();
    for (let vez = 0; vez < errados; vez += 1) await entrar(outroCodigo(codigo));
    assert.equal((await entrar(codigo)).status, status, `${errados} errados`);
  }
  assert.ok(!(await guardado()).includes(CHAVE));
});

test("trocar a chave deixa o aparelho perdido de fora, e os links continuam", async () => {
  await pedir("PUT", `/api/a/${CODIGO}`, { chave: CHAVE, corpo: { versao: 1, cliente: "Ana" } });
  await trocar({ mudancas: [mudanca("a", { cliente: "Ana" })] });
  const { codigo } = await convidar();

  assert.equal((await pedir("POST", "/api/chave", { chave: CHAVE, corpo: {} })).status, 400);
  const curta = { nova: "curta" };
  assert.equal((await pedir("POST", "/api/chave", { chave: CHAVE, corpo: curta })).status, 400);
  const corpo = { nova: OUTRA_CHAVE };
  assert.equal((await pedir("POST", "/api/chave", { chave: CHAVE, corpo })).status, 200);

  assert.equal((await mandar({})).status, 401);
  assert.equal((await entrar(codigo)).status, 403); // daria a chave antiga
  const dados = await (await mandar({}, OUTRA_CHAVE)).json();
  assert.deepEqual(dados.registros, [mudanca("a", { cliente: "Ana" })]);
  assert.match(await (await pedir("GET", `/a/${CODIGO}`)).text(), /Olá, Ana!/);
});
