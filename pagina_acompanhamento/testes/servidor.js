/** A página rodando no motor do Cloudflare (workerd), no próprio computador, para os testes. */
import { after, before, beforeEach } from "node:test";

import { createTestHarness } from "wrangler";

export const CHAVE = "a".repeat(43);
export const OUTRA_CHAVE = "b".repeat(43);

const servidor = createTestHarness({
  root: new URL("..", import.meta.url).pathname,
  workers: [{ configPath: "./wrangler.jsonc" }],
});
const EMPRESA = { name: "empresa" };
const TABELAS = ["fichas", "registros", "envios", "ajustes"];

/** Cada arquivo de testes chama uma vez: a página abre no começo e está vazia em cada teste. */
export function preparar() {
  before(() => servidor.listen());
  after(() => servidor.close());
  beforeEach(async () => {
    for (const tabela of TABELAS) await consultar(`DELETE FROM ${tabela}`);
  });
}

export function pedir(metodo, caminho, { chave, corpo } = {}) {
  return servidor.fetch(caminho, {
    method: metodo,
    headers: chave ? { Authorization: `Bearer ${chave}` } : {},
    body: corpo === undefined || typeof corpo === "string" ? corpo : JSON.stringify(corpo),
  });
}

/** Direto no banco de dados, por fora da página. */
export async function consultar(comando, ...valores) {
  const banco = await servidor.getWorker().getDurableObjectStorage("FICHAS", EMPRESA);
  return banco.exec(comando, ...valores);
}

/** O Cloudflare tira a página da memória quando ninguém usa; o que está guardado fica. */
export const dormir = () => servidor.getWorker().evictDurableObject("FICHAS", EMPRESA);

/** Tudo o que está guardado. ``voltar`` põe de novo, como recuperar um dia antes no Cloudflare. */
export async function fotografar() {
  const foto = {};
  for (const tabela of TABELAS) foto[tabela] = await consultar(`SELECT * FROM ${tabela}`);
  return foto;
}

export async function voltar(foto) {
  for (const [tabela, linhas] of Object.entries(foto)) {
    await consultar(`DELETE FROM ${tabela}`);
    for (const linha of linhas) {
      const campos = Object.keys(linha);
      await consultar(
        `INSERT INTO ${tabela} (${campos.join(", ")}) VALUES (${campos.map(() => "?").join(", ")})`,
        ...Object.values(linha),
      );
    }
  }
}
