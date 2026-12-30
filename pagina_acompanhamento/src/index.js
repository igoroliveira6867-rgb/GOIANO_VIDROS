/**
 * A página da empresa na internet (Cloudflare Worker). Ela faz duas coisas:
 *
 * 1. mostra a cada cliente o andamento do serviço dele. O aplicativo manda uma ficha para cada
 *    serviço que tem link, e o cliente vê a dele em /a/<código>. Os textos vêm prontos do
 *    aplicativo (src/motor/acompanhamento.py): aqui a ficha só é guardada e mostrada;
 * 2. guarda a cópia dos dados da empresa, para os aparelhos ficarem iguais e nada se perder se um
 *    deles quebrar.
 *
 * Aqui está o que qualquer um pode abrir. O que é do aplicativo (/api) está em fichas.js.
 */
import icone from "./icone.png";
import { paginaDaFicha, paginaDeAviso } from "./pagina.js";
import { erro, responderPagina, SEGURANCA } from "./respostas.js";

export { Fichas } from "./fichas.js";

async function paginaDoCliente(codigo, origem, fichas, empresa) {
  const guardada = await fichas.ler(codigo);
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

  if (caminho === "/api" || caminho.startsWith("/api/")) return fichas.fetch(pedido);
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
