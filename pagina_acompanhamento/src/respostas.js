/** As respostas da página, sempre com os mesmos cuidados. */

export const SEGURANCA = {
  "X-Content-Type-Options": "nosniff",
  "Referrer-Policy": "no-referrer", // o endereço tem o código: não pode ir para outros sites
  "X-Robots-Tag": "noindex, nofollow, noarchive", // fora do Google
};

export function responderJson(dados, status = 200) {
  return Response.json(dados, { status, headers: { ...SEGURANCA, "Cache-Control": "no-store" } });
}

export const erro = (status, mensagem) => responderJson({ erro: mensagem }, status);

/** ``montar`` recebe o número que libera o estilo e o script desta resposta (e nenhum outro). */
export function responderPagina(montar, status = 200) {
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
