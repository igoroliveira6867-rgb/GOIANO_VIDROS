/** O desenho da página: transforma a ficha do serviço no que o cliente vê. */

const FUSO = "America/Cuiaba"; // o da loja: uma hora a menos que Brasília
const SEGUNDOS_PARA_ATUALIZAR = 30;

// ---- textos seguros ---------------------------------------------------------
const TROCAS = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };

class Html {
  constructor(texto) {
    this.texto = texto;
  }
}

function seguro(valor) {
  if (valor instanceof Html) return valor.texto;
  if (Array.isArray(valor)) return valor.map(seguro).join("");
  return String(valor ?? "").replace(/[&<>"']/g, (letra) => TROCAS[letra]);
}

/** html`<p>${texto}</p>`: tudo o que entra em ${} vira texto comum, nunca código. */
function html(partes, ...valores) {
  return new Html(partes.map((parte, i) => (i ? seguro(valores[i - 1]) : "") + parte).join(""));
}

const NADA = html``;
const lista = (valor) => (Array.isArray(valor) ? valor : []);
const digitos = (valor) => String(valor ?? "").replace(/\D/g, "");

// ---- datas ------------------------------------------------------------------
// Prontos desde a partida: criar o primeiro leva mais que os 10 ms que o plano grátis dá a cada
// pedido.
const DIA_ISO = new Intl.DateTimeFormat("sv-SE", { timeZone: FUSO });
const DIA = new Intl.DateTimeFormat("pt-BR", { timeZone: FUSO, dateStyle: "short" });
const HORA = new Intl.DateTimeFormat("pt-BR", { timeZone: FUSO, timeStyle: "short" });

/** "2026-12-28", no horário da loja. */
const diaNoBrasil = (momento) => DIA_ISO.format(momento);

const quandoMudou = (momento) => `${DIA.format(momento)} às ${HORA.format(momento)}`;

/** "às 14:30" nunca se separa: a hora sozinha na linha de baixo fica ruim de ler. */
const horaJunta = (texto) => String(texto ?? "").replace(/às (?=\d)/, "às\u00a0");

// ---- pedaços ----------------------------------------------------------------
const LOGO = html`<svg class="logo" viewBox="0 0 32 32" aria-hidden="true">
  <defs><linearGradient id="vidro" x1="0" y1="0" x2="1" y2="1">
    <stop offset="0" stop-color="#d9f1fb"/><stop offset=".55" stop-color="#5db4d6"/>
    <stop offset="1" stop-color="#1c83ae"/>
  </linearGradient></defs>
  <rect x="2" y="2" width="28" height="28" rx="7" fill="url(#vidro)"/>
  <path d="M9 23 23 9" stroke="#fff" stroke-opacity=".9" stroke-width="2.5" stroke-linecap="round"/>
  <path d="M14 25 25 14" stroke="#fff" stroke-opacity=".6" stroke-width="2" stroke-linecap="round"/>
</svg>`;

const CERTO = html`<svg viewBox="0 0 16 16" aria-hidden="true">
  <path d="m3.5 8.5 3 3 6-7" fill="none" stroke="currentColor" stroke-width="2.2"
    stroke-linecap="round" stroke-linejoin="round"/>
</svg>`;

function situacao(ficha, passos) {
  const agora = ficha.situacao ?? {};
  const prontos = passos.filter((passo) => passo.estado !== "depois").length;
  const barra = passos.length > 1 && html`<div class="barra" role="img"
      aria-label="Etapa ${prontos} de ${passos.length}">
      ${passos.map((passo) => html`<i class="${passo.estado === "depois" ? "" : "cheia"}"></i>`)}
    </div>`;
  const tom = ["concluido", "cancelado"].includes(agora.tom) ? agora.tom : "andamento";
  return html`<section class="cartao situacao ${tom}">
    <p class="rotulo">Situação agora</p>
    <h2>${agora.nome}</h2>
    <p>${agora.texto}</p>
    ${barra || NADA}
  </section>`;
}

function dias(ficha, agora) {
  const hoje = diaNoBrasil(agora);
  const amanha = diaNoBrasil(new Date(agora.getTime() + 24 * 60 * 60 * 1000));
  const perto = { [hoje]: "hoje", [amanha]: "amanhã" };
  // Dia que já passou sai da página: ou o serviço foi feito, ou vão combinar outro.
  const valem = lista(ficha.dias).filter((dia) => !dia.ate || dia.ate >= hoje);
  if (!valem.length) return NADA;
  return html`<section class="cartao"><dl>
    ${valem.map(
      (dia) => html`<div>
        <dt>${dia.rotulo}</dt>
        <dd>${horaJunta(dia.texto)}
          ${perto[dia.ate] ? html`<b class="perto">${perto[dia.ate]}</b>` : NADA}</dd>
      </div>`,
    )}
  </dl></section>`;
}

function etapas(passos) {
  if (passos.length < 2) return NADA;
  const nomes = { feito: "feito", agora: "é a etapa de agora", depois: "ainda vai acontecer" };
  return html`<section class="cartao"><h3>Etapas</h3><ol class="passos">
    ${passos.map((passo) => {
      const estado = nomes[passo.estado] ? passo.estado : "depois";
      return html`<li class="${estado}">
        <span class="bola">${estado === "feito" ? CERTO : NADA}</span>
        <span class="nome">${passo.nome}<span class="so-leitor"> (${nomes[estado]})</span></span>
        <span class="quando">${passo.quando}</span>
      </li>`;
    })}
  </ol></section>`;
}

function servico(ficha) {
  const itens = lista(ficha.itens);
  if (!itens.length) return NADA;
  return html`<section class="cartao"><h3>${ficha.servico}</h3>
    <ul class="itens">${itens.map((item) => html`<li>${item}</li>`)}</ul>
  </section>`;
}

function contato(ficha) {
  const empresa = ficha.empresa ?? {};
  const whatsapp = digitos(empresa.whatsapp);
  const ligar = digitos(empresa.ligar);
  const conversa = `https://wa.me/${whatsapp}?text=${encodeURIComponent(ficha.duvida ?? "")}`;
  return html`<nav class="contato" aria-label="Falar com a empresa">
    ${whatsapp ? html`<a class="botao whats" href="${conversa}">Tirar dúvida no WhatsApp</a>` : NADA}
    ${ligar ? html`<a class="botao" href="tel:+${ligar}">Ligar: ${empresa.telefone}</a>` : NADA}
  </nav>`;
}

// ---- páginas ----------------------------------------------------------------
/** A página do serviço de um cliente. */
export function paginaDaFicha(liberado, origem, ficha, mudouEm, agora = new Date()) {
  const empresa = ficha.empresa?.nome || "Goiano Vidros";
  const passos = lista(ficha.passos);
  const cidade = ficha.empresa?.cidade;
  const corpo = html`<header><div class="largura">
      <p class="marca">${LOGO} ${empresa}</p>
      <h1>${ficha.cliente ? `Olá, ${ficha.cliente}!` : "Olá!"}</h1>
      <p>${ficha.abertura}</p>
    </div></header>
    <main class="largura">
      ${situacao(ficha, passos)} ${dias(ficha, agora)} ${etapas(passos)} ${servico(ficha)}
      ${contato(ficha)}
      <p class="rodape">Atualizado em ${quandoMudou(mudouEm)}.<br>
        Esta página se atualiza sozinha: guarde o link para ver quando quiser.</p>
      <p class="rodape">${empresa}${cidade ? ` · ${cidade}` : ""}</p>
    </main>`;
  return documento(liberado, origem, {
    empresa,
    titulo: `${ficha.situacao?.nome ?? "Acompanhamento"} · ${empresa}`,
    resumo: ficha.abertura,
    corpo,
    seAtualiza: true,
  });
}

/** Uma página só com um recado: o início, link errado ou falha. */
export function paginaDeAviso(liberado, origem, { empresa, titulo, texto }) {
  return documento(liberado, origem, {
    empresa,
    titulo: `${titulo} · ${empresa}`,
    resumo: texto,
    corpo: html`<header><div class="largura"><p class="marca">${LOGO} ${empresa}</p></div></header>
      <main class="largura"><section class="cartao situacao">
        <h2>${titulo}</h2><p>${texto}</p>
      </section></main>`,
    seAtualiza: false,
  });
}

function documento(liberado, origem, { empresa, titulo, resumo, corpo, seAtualiza }) {
  return html`<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>${titulo}</title>
  <meta name="robots" content="noindex, nofollow">
  <meta name="theme-color" content="#0a3d57">
  <meta name="format-detection" content="telephone=no, date=no, address=no">
  <meta property="og:type" content="website">
  <meta property="og:locale" content="pt_BR">
  <meta property="og:title" content="${empresa}">
  <meta property="og:description" content="${resumo}">
  <meta property="og:image" content="${origem}/icone.png">
  <meta property="og:image:width" content="300">
  <meta property="og:image:height" content="300">
  <link rel="icon" href="/icone.png" type="image/png">
  <link rel="apple-touch-icon" href="/icone.png">
  <style nonce="${liberado}">${new Html(ESTILO)}</style>
  ${seAtualiza ? html`<noscript><meta http-equiv="refresh" content="60"></noscript>` : NADA}
</head>
<body>
  <div id="pagina">${corpo}</div>
  <p id="novidade" class="so-leitor" role="status"></p>
  ${seAtualiza ? html`<script nonce="${liberado}">${new Html(ROTEIRO)}</script>` : NADA}
</body>
</html>`.texto;
}

/** Busca a página de novo de tempos em tempos (só com ela na tela) e troca o que mudou. */
const ROTEIRO = `
(() => {
  const pagina = document.getElementById("pagina");
  let atual = pagina.innerHTML; // guardado: o tradutor do navegador mexe no que está na tela
  let ocupado = false;
  async function atualizar() {
    if (document.hidden || ocupado) return;
    ocupado = true;
    try {
      const resposta = await fetch(location.href, { cache: "no-store" });
      if (!resposta.ok && resposta.status !== 404) return;
      const nova = new DOMParser().parseFromString(await resposta.text(), "text/html");
      const outra = nova.getElementById("pagina");
      if (!outra || outra.innerHTML === atual) return;
      pagina.innerHTML = atual = outra.innerHTML;
      pagina.classList.remove("mudou");
      void pagina.offsetWidth;
      pagina.classList.add("mudou");
      document.title = nova.title;
      document.getElementById("novidade").textContent =
        "A página mudou: " + pagina.querySelector("h2").textContent;
    } catch {
      // Sem internet: tenta na próxima vez.
    } finally {
      ocupado = false;
    }
  }
  setInterval(atualizar, ${SEGUNDOS_PARA_ATUALIZAR * 1000});
  document.addEventListener("visibilitychange", atualizar);
  addEventListener("pageshow", (evento) => evento.persisted && atualizar());
  addEventListener("online", atualizar);
})();
`;

const ESTILO = `
:root {
  --azul: #0b6e99; --azul-escuro: #0a3d57; --fundo: #eef6fa; --texto: #1d2a31; --cinza: #55666f;
  --borda: #d4e3ea; --verde: #137a3f; --cor: var(--azul);
  color-scheme: light;
}
* { box-sizing: border-box; margin: 0; }
html { -webkit-text-size-adjust: 100%; }
body {
  font: 1rem/1.5 system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
  color: var(--texto); background: var(--fundo); overflow-wrap: anywhere;
}
.largura { width: min(34rem, 100% - 2rem); margin-inline: auto; }
header {
  background: linear-gradient(150deg, var(--azul-escuro), var(--azul)); color: #fff;
  padding: 1.25rem 0 4.25rem;
}
.marca { display: flex; align-items: center; gap: .6rem; font-weight: 700; font-size: 1.05rem; }
.logo { width: 1.9rem; height: 1.9rem; flex: none; }
h1 { font-size: 1.6rem; line-height: 1.2; margin: 1.4rem 0 .3rem; }
main { display: grid; gap: .9rem; margin-top: -2.9rem; padding-bottom: 2rem; }
.cartao {
  background: #fff; border-radius: 1rem; padding: 1.15rem 1.25rem;
  box-shadow: 0 1px 2px rgba(10, 61, 87, .06), 0 8px 24px rgba(10, 61, 87, .08);
}
.rotulo, dt { font-size: .85rem; color: var(--cinza); }
h2 { font-size: 1.55rem; line-height: 1.2; color: var(--cor); margin: .15rem 0 .4rem; }
h3 { font-size: 1.05rem; color: var(--azul-escuro); margin-bottom: .75rem; }
.concluido { --cor: var(--verde); }
.cancelado { --cor: #8a2c2c; }
.barra { display: flex; gap: .3rem; margin-top: 1rem; }
.barra i { flex: 1; height: .45rem; border-radius: 1rem; background: var(--borda); }
.barra i.cheia { background: var(--cor); }
dl { display: grid; gap: .9rem; }
dd { font-weight: 700; font-size: 1.1rem; line-height: 1.35; }
dd::first-letter { text-transform: uppercase; }
.perto {
  display: inline-block; background: var(--azul); color: #fff; border-radius: 1rem;
  font-size: .8rem; padding: .05rem .6rem; vertical-align: .1rem;
}
.passos { list-style: none; padding: 0; }
.passos li {
  position: relative; display: flex; align-items: center; gap: .8rem; min-height: 2.75rem;
}
.passos li:not(:last-child)::after {
  content: ""; position: absolute; left: .7rem; top: 50%; width: .15rem; height: 100%;
  background: var(--borda);
}
.passos li.feito:not(:last-child)::after { background: var(--verde); }
.bola {
  position: relative; z-index: 1; flex: none; width: 1.55rem; height: 1.55rem; border-radius: 50%;
  background: #fff; border: .15rem solid var(--borda); display: grid; place-items: center;
}
.feito .bola { background: var(--verde); border-color: var(--verde); color: #fff; }
.bola svg { width: 1rem; height: 1rem; }
.agora .bola { border: .45rem solid var(--azul); box-shadow: 0 0 0 .3rem rgba(11, 110, 153, .16); }
.nome { flex: 1; }
.agora .nome { font-weight: 700; color: var(--azul); }
.depois .nome { color: var(--cinza); }
.quando { font-size: .85rem; color: var(--cinza); white-space: nowrap; }
.itens { padding-left: 1.15rem; display: grid; gap: .35rem; }
.itens li::marker { color: var(--azul); }
.contato { display: grid; gap: .6rem; margin-top: .3rem; }
.contato:empty { display: none; }
.botao {
  display: block; text-align: center; text-decoration: none; font-weight: 700; border-radius: 3rem;
  padding: .85rem 1.2rem; color: var(--azul-escuro); background: #fff; border: 1px solid var(--borda);
}
.whats { background: var(--verde); border-color: var(--verde); color: #fff; }
.botao:focus-visible { outline: .2rem solid var(--azul); outline-offset: .2rem; }
.rodape { text-align: center; font-size: .85rem; color: var(--cinza); }
.so-leitor {
  position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%);
  white-space: nowrap;
}
@media (prefers-reduced-motion: no-preference) {
  .mudou .situacao { animation: mudou 2.5s ease-out; }
  @keyframes mudou { from { box-shadow: 0 0 0 .4rem rgba(11, 110, 153, .45); } }
}
`;
