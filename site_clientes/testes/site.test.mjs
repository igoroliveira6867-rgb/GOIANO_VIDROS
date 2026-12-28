// O formulário do site. Rodar na pasta do projeto: node --test site_clientes/testes/
import assert from "node:assert/strict";
import test from "node:test";

import { linkDoWhatsapp, mensagemDoPedido } from "../static/site.js";

test("a mensagem leva o que a pessoa escreveu", () => {
  const mensagem = mensagemDoPedido({
    nome: " Maria ",
    local: "Boa Esperança",
    produto: "Box frontal de correr",
    medidas: "1,20 x 1,90",
    cor: "vidro fumê, alumínio preto",
    recado: "É o banheiro de cima,\nsem elevador",
  });
  assert.equal(
    mensagem,
    [
      "Olá! Vim pelo site e gostaria de um orçamento.",
      "",
      "*Nome:* Maria",
      "*Bairro/cidade:* Boa Esperança",
      "*Produto:* Box frontal de correr",
      "*Medidas aproximadas:* 1,20 x 1,90",
      "*Cores:* vidro fumê, alumínio preto",
      "*Recado:* É o banheiro de cima,\nsem elevador",
    ].join("\n"),
  );
});

test("campo em branco fica de fora", () => {
  const mensagem = mensagemDoPedido({ nome: "Ana", produto: "Vidro fixo", medidas: "  ", recado: "" });
  assert.match(mensagem, /\*Nome:\* Ana\n\*Produto:\* Vidro fixo$/);
  assert.equal(mensagemDoPedido({}), "Olá! Vim pelo site e gostaria de um orçamento.");
});

test("o link vai para a empresa e aguenta acento, & e quebra de linha", () => {
  const link = new URL(linkDoWhatsapp("5565999990000", "Portão & vidro\n50% + 1"));
  assert.equal(link.origin + link.pathname, "https://wa.me/5565999990000");
  assert.equal(link.searchParams.get("text"), "Portão & vidro\n50% + 1");
  assert.ok(!link.search.includes("+")); // o WhatsApp do iPhone mostraria o sinal no lugar do espaço
});
