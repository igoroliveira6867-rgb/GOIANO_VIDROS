/** A página rodando no motor do Cloudflare (workerd), no próprio computador: npm test */
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { after, before, beforeEach, test } from "node:test";

import { createTestHarness } from "wrangler";

import { paginaDaFicha } from "../src/pagina.js";

const CHAVE = "a".repeat(43);
const OUTRA_CHAVE = "b".repeat(43);
const CODIGO = "k3v9qpzmw7xhb2tncdfr";
const ficha = JSON.parse(await readFile(new URL("ficha_exemplo.json", import.meta.url), "utf8"));

const servidor = createTestHarness({
  root: new URL("..", import.meta.url).pathname,
  workers: [{ configPath: "./wrangler.jsonc" }],
});

function pedir(metodo, caminho, { chave, corpo } = {}) {
  return servidor.fetch(caminho, {
    method: metodo,
    headers: chave ? { Authorization: `Bearer ${chave}` } : {},
    body: corpo === undefined || typeof corpo === "string" ? corpo : JSON.stringify(corpo),
  });
}

const publicar = (corpo = ficha, codigo = CODIGO) =>
  pedir("PUT", `/api/a/${codigo}`, { chave: CHAVE, corpo });

before(() => servidor.listen());
after(() => servidor.close());
beforeEach(async () => {
  for (const chave of [CHAVE, OUTRA_CHAVE]) await pedir("DELETE", "/api", { chave });
});

/** O dia marcado e a previsão da ficha de exemplo são de janeiro de 2027. */
const desenhar = (dados, dia) =>
  paginaDaFicha("x", "https://exemplo", dados, new Date("2026-12-28T17:32:00Z"), new Date(dia));

test("a primeira chave fica sendo a da página", async () => {
  const antes = await (await pedir("GET", "/api")).json();
  assert.deepEqual(antes, { pagina: "goiano-vidros/acompanhamento", versao: 1, ligada: false });
  assert.equal((await publicar()).status, 401); // ninguém ligou ainda

  assert.equal((await pedir("POST", "/api/ligar", { chave: CHAVE })).status, 200);
  assert.equal((await pedir("POST", "/api/ligar", { chave: CHAVE })).status, 200); // de novo, pode
  assert.equal((await pedir("POST", "/api/ligar", { chave: OUTRA_CHAVE })).status, 401);
  assert.equal((await (await pedir("GET", "/api")).json()).ligada, true);
});

test("sem a chave certa ninguém publica, tira do ar nem zera", async () => {
  await pedir("POST", "/api/ligar", { chave: CHAVE });
  await publicar();
  for (const chave of [undefined, "curta", OUTRA_CHAVE]) {
    const corpo = { ...ficha, cliente: "Invasor" };
    assert.equal((await pedir("PUT", `/api/a/${CODIGO}`, { chave, corpo })).status, 401);
    assert.equal((await pedir("DELETE", `/api/a/${CODIGO}`, { chave })).status, 401);
    assert.equal((await pedir("DELETE", "/api", { chave })).status, 401);
  }
  const pagina = await (await pedir("GET", `/a/${CODIGO}`)).text();
  assert.match(pagina, /Olá, Dona Ana!/);
});

test("o cliente vê a ficha, e ela muda quando o aplicativo publica de novo", async () => {
  await pedir("POST", "/api/ligar", { chave: CHAVE });
  assert.equal((await pedir("GET", `/a/${CODIGO}`)).status, 404);
  assert.equal((await publicar()).status, 200);

  const resposta = await pedir("GET", `/a/${CODIGO}`);
  assert.equal(resposta.status, 200);
  const pagina = await resposta.text();
  for (const texto of [
    "Vidro em produção",
    "2× Janela de correr 2 folhas (Quarto)",
    "https://wa.me/5562999990000?text=Ol%C3%A1!",
    "tel:+556233334444",
    "Goiânia - GO",
    "Etapa 2 de 5",
  ]) {
    assert.ok(pagina.includes(texto), texto);
  }

  await publicar({ ...ficha, situacao: { nome: "Vidro pronto", texto: "Oba.", tom: "andamento" } });
  assert.match(await (await pedir("GET", `/a/${CODIGO}`)).text(), /<h2>Vidro pronto<\/h2>/);
  // O teclado do celular pode começar com maiúscula, e o WhatsApp pode pôr uma barra no fim.
  assert.equal((await pedir("GET", `/a/${CODIGO.toUpperCase()}/`)).status, 200);

  assert.equal((await pedir("DELETE", `/api/a/${CODIGO}`, { chave: CHAVE })).status, 200);
  const fora = await pedir("GET", `/a/${CODIGO}`);
  assert.equal(fora.status, 404);
  assert.match(await fora.text(), /Não achamos este acompanhamento/);
});

test("publicar a mesma ficha não muda a hora da atualização", async () => {
  await pedir("POST", "/api/ligar", { chave: CHAVE });
  await publicar();
  const banco = await servidor.getWorker().getDurableObjectStorage("FICHAS", { name: "empresa" });
  const quando = async () => (await banco.exec("SELECT mudou_em FROM fichas"))[0].mudou_em;
  const primeira = await quando();
  await new Promise((pronto) => setTimeout(pronto, 5));
  await publicar();
  assert.equal(await quando(), primeira);
  await publicar({ ...ficha, cliente: "Ana" });
  assert.ok((await quando()) > primeira);
});

test("ficha parada há mais de um ano some na próxima publicação", async () => {
  await pedir("POST", "/api/ligar", { chave: CHAVE });
  await publicar(ficha, "a".repeat(20));
  await publicar(ficha, "b".repeat(20));
  const banco = await servidor.getWorker().getDurableObjectStorage("FICHAS", { name: "empresa" });
  const velha = Date.now() - 366 * 24 * 60 * 60 * 1000;
  await banco.exec("UPDATE fichas SET mudou_em = ? WHERE codigo = ?", velha, "a".repeat(20));
  await publicar(ficha, "c".repeat(20));
  assert.equal((await pedir("GET", `/a/${"a".repeat(20)}`)).status, 404);
  assert.equal((await pedir("GET", `/a/${"b".repeat(20)}`)).status, 200);
});

test("recusa o que não é uma ficha", async () => {
  await pedir("POST", "/api/ligar", { chave: CHAVE });
  assert.equal((await publicar("isto não é JSON")).status, 400);
  assert.equal((await publicar("[1]")).status, 400);
  assert.equal((await publicar({ ...ficha, versao: 99 })).status, 409);
  assert.equal((await publicar({ ...ficha, cliente: "x".repeat(70_000) })).status, 413);
  assert.equal((await publicar(ficha, "curto")).status, 404);
  assert.equal((await pedir("POST", `/api/a/${CODIGO}`, { chave: CHAVE })).status, 405);
});

test("o que a pessoa escreveu vira texto, nunca código", async () => {
  await pedir("POST", "/api/ligar", { chave: CHAVE });
  const malvado = `<script>alert(1)</script><img src=x onerror="alert('2')">`;
  await publicar({
    versao: 1,
    empresa: { nome: malvado, telefone: malvado, ligar: "1", whatsapp: `1"${malvado}` },
    cliente: malvado,
    abertura: malvado,
    duvida: malvado,
    servico: malvado,
    itens: [malvado],
    situacao: { nome: malvado, texto: malvado, tom: malvado },
    dias: [{ rotulo: malvado, texto: malvado, ate: "" }],
    passos: [1, 2].map(() => ({ nome: malvado, estado: malvado, quando: malvado })),
  });
  const resposta = await pedir("GET", `/a/${CODIGO}`);
  const pagina = await resposta.text();
  assert.ok(pagina.includes("&lt;script&gt;alert(1)"));
  assert.ok(!pagina.includes("<script>alert") && !pagina.includes("<img"));
  assert.equal(pagina.match(/<script/g).length, 1); // só o da própria página
  const regras = resposta.headers.get("Content-Security-Policy");
  const [, liberado] = /<script nonce="([^"]+)"/.exec(pagina);
  assert.ok(regras.includes(`script-src 'nonce-${liberado}'`));
});

test("ficha incompleta não derruba a página", async () => {
  await pedir("POST", "/api/ligar", { chave: CHAVE });
  await publicar({ versao: 1 });
  const resposta = await pedir("GET", `/a/${CODIGO}`);
  assert.equal(resposta.status, 200);
  const pagina = await resposta.text();
  assert.match(pagina, /<h1>Olá!<\/h1>/);
  assert.doesNotMatch(pagina, /undefined|null|\[object/);
});

test("fica fora do Google, e o endereço secreto não vaza para outros sites", async () => {
  for (const caminho of ["/", `/a/${CODIGO}`, "/nada", "/api", "/icone.png"]) {
    const resposta = await pedir("GET", caminho);
    assert.match(resposta.headers.get("X-Robots-Tag"), /noindex/, caminho);
    assert.equal(resposta.headers.get("Referrer-Policy"), "no-referrer", caminho);
  }
  const icone = await pedir("GET", "/icone.png");
  assert.equal(icone.headers.get("Content-Type"), "image/png");
  assert.equal(Buffer.from(await icone.arrayBuffer()).subarray(1, 4).toString(), "PNG");
  assert.equal((await pedir("GET", "/")).status, 200);
  assert.equal((await pedir("GET", "/nada")).status, 404);
  assert.equal((await pedir("POST", "/", { corpo: "x" })).status, 405);
  assert.equal((await pedir("HEAD", "/")).status, 200);
});

test("o dia marcado e a previsão somem depois que passam", () => {
  const antes = desenhar(ficha, "2026-12-28T15:00:00Z");
  assert.match(antes, /Dia da instalação/);
  assert.match(antes, /Previsão do vidro/);
  assert.match(antes, /Atualizado em 28\/12\/2026 às 14:32/); // horário de Brasília
  assert.doesNotMatch(antes, /class="perto"/);

  assert.match(desenhar(ficha, "2027-01-04T15:00:00Z"), /5 de janeiro\s+<b class="perto">amanhã<\/b>/);
  const depois = desenhar(ficha, "2027-01-07T15:00:00Z");
  assert.doesNotMatch(depois, /Previsão do vidro/);
  assert.match(depois, /às\u00a014:30\s+<b class="perto">hoje<\/b>/);
  // 02:59 do dia 8 em Londres ainda é dia 7 no Brasil; às 03:00 já é dia 8.
  assert.match(desenhar(ficha, "2027-01-08T02:59:00Z"), /Dia da instalação/);
  assert.doesNotMatch(desenhar(ficha, "2027-01-08T03:00:00Z"), /Dia da instalação/);
});
