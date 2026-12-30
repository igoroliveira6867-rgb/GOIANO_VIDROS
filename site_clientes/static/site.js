/** O site funciona sem este arquivo, menos o formulário: aqui ele vira a mensagem de WhatsApp. */

const CAMPOS = [
  ["nome", "Nome"],
  ["local", "Bairro/cidade"],
  ["produto", "Produto"],
  ["medidas", "Medidas aproximadas"],
  ["cor", "Cores"],
  ["recado", "Recado"],
];

/** A mensagem que a empresa recebe. Campo em branco fica de fora. */
export function mensagemDoPedido(pedido) {
  const linhas = CAMPOS.map(([campo, nome]) => [nome, (pedido[campo] ?? "").trim()])
    .filter(([, valor]) => valor)
    .map(([nome, valor]) => `*${nome}:* ${valor}`);
  return ["Olá! Vim pelo site e gostaria de um orçamento.", "", ...linhas].join("\n").trim();
}

/** Sem número, o WhatsApp pergunta para qual contato mandar. */
export function linkDoWhatsapp(numero, texto) {
  return `https://wa.me/${numero}?text=${encodeURIComponent(texto)}`;
}

function ligarFormulario(formulario, balao) {
  const campos = formulario.elements;
  const mensagem = () => mensagemDoPedido(Object.fromEntries(new FormData(formulario)));

  /** O balão mostra a mensagem como ela vai chegar: *assim* vira negrito. */
  function mostrar() {
    const pedacos = mensagem().split(/\*([^*\n]+)\*/);
    balao.replaceChildren(
      ...pedacos.map((texto, i) => {
        if (i % 2 === 0) return texto;
        const negrito = document.createElement("b");
        negrito.textContent = texto;
        return negrito;
      }),
    );
  }

  /** Preenche pelo resto da página, sem apagar o que a pessoa escreveu à mão. */
  function preencher(campo, texto) {
    const { dataset } = campos[campo];
    if (campos[campo].value && campos[campo].value !== dataset.sugerido) return;
    campos[campo].value = dataset.sugerido = texto;
  }

  formulario.addEventListener("input", mostrar);
  formulario.addEventListener("submit", (evento) => {
    evento.preventDefault();
    const link = document.createElement("a");
    link.href = linkDoWhatsapp(formulario.dataset.numero, mensagem());
    link.rel = "noopener";
    // No celular o próprio link abre o aplicativo; no computador, o site continua aberto.
    if (!matchMedia("(pointer: coarse)").matches) link.target = "_blank";
    document.body.append(link);
    link.click();
    link.remove();
  });
  for (const atalho of document.querySelectorAll("[data-produto]")) {
    atalho.addEventListener("click", () => {
      campos.produto.value = atalho.dataset.produto;
      preencher("recado", atalho.dataset.recado ?? "");
      mostrar();
    });
  }
  mostrar();
  // Quem volta para a página: é só aqui que o navegador devolve o que estava escrito e marcado.
  addEventListener("pageshow", mostrar);
  return (campo, texto) => {
    preencher(campo, texto);
    mostrar();
  };
}

/** A porta do desenho muda na hora, e o botão leva a escolha para o pedido. */
function ligarCores(escolhas, cena, botao, preencher) {
  /** A cor marcada ou, se ela acabou depois que a pessoa escolheu, a que já vem marcada no site. */
  const marcada = (campo) =>
    escolhas.querySelector(`[name="${campo}"]:checked:enabled`) ??
    escolhas.querySelector(`[name="${campo}"][checked]`);
  function pintar() {
    for (const campo of ["vidro", "aluminio"]) {
      const cor = marcada(campo);
      cor.checked = true;
      cena.style.setProperty(`--${campo}`, cor.dataset.tom);
    }
  }
  escolhas.addEventListener("change", pintar);
  botao.addEventListener("click", () => {
    const [vidro, aluminio] = ["vidro", "aluminio"].map((c) => marcada(c).value.toLowerCase());
    preencher("cor", `vidro ${vidro}, alumínio ${aluminio}`);
  });
  pintar();
  addEventListener("pageshow", pintar);
}

/** Botões que andam uma fila de fotos, apagados quando ela chega na ponta. */
function ligarSetas(fila, setas, passo) {
  const conferir = () => {
    const fim = fila.scrollWidth - fila.clientWidth;
    for (const seta of setas) {
      seta.disabled = seta.dataset.anda < 0 ? fila.scrollLeft < 2 : fila.scrollLeft > fim - 2;
    }
  };
  for (const seta of setas) {
    seta.addEventListener("click", () => {
      const calma = matchMedia("(prefers-reduced-motion: reduce)").matches;
      fila.scrollBy({ left: seta.dataset.anda * passo(), behavior: calma ? "auto" : "smooth" });
    });
  }
  fila.addEventListener("scroll", conferir, { passive: true });
  new ResizeObserver(conferir).observe(fila);
}

/** No computador, o trilho também anda puxando com o mouse. */
function puxarComMouse(trilho) {
  let puxada = null;
  let soltou = -Infinity;
  trilho.addEventListener("pointerdown", (evento) => {
    if (evento.pointerType !== "mouse" || evento.button !== 0) return;
    puxada = { x: evento.clientX, de: trilho.scrollLeft, andou: false };
  });
  addEventListener("pointermove", (evento) => {
    if (!puxada) return;
    const andado = evento.clientX - puxada.x;
    if (!puxada.andou && Math.abs(andado) < 6) return;
    puxada.andou = true;
    trilho.classList.add("arrastando");
    trilho.scrollLeft = puxada.de - andado;
  });
  const soltar = (evento) => {
    if (puxada?.andou) soltou = evento.timeStamp;
    puxada = null;
    trilho.classList.remove("arrastando");
  };
  addEventListener("pointerup", soltar);
  addEventListener("pointercancel", soltar);
  // Soltar o botão em cima de uma foto conta como clique: esse não é para abrir nada.
  trilho.addEventListener(
    "click",
    (evento) => {
      if (evento.timeStamp - soltou > 60) return;
      evento.preventDefault();
      evento.stopPropagation();
    },
    { capture: true },
  );
}

/** A foto grande. Sem o ``dialog`` (navegador antigo), o link abre a imagem. */
function ligarAlbum(trilho, album) {
  const fotos = album.querySelector("ul");
  const setas = album.querySelectorAll("[data-anda]");
  if (!album.showModal) return;
  trilho.querySelectorAll("[data-foto]").forEach((foto, i) => {
    foto.addEventListener("click", (evento) => {
      evento.preventDefault();
      album.showModal();
      fotos.scrollTo({ left: i * fotos.clientWidth, behavior: "instant" });
    });
  });
  ligarSetas(fotos, setas, () => fotos.clientWidth);
  album.addEventListener("click", (evento) => {
    if (evento.target.closest(".album__fechar, a") || evento.target.matches("li")) album.close();
  });
  // Na página toda: a seta que se apaga na última foto leva o foco embora do álbum.
  addEventListener("keydown", ({ key }) => {
    const seta = { ArrowLeft: 0, ArrowRight: 1 }[key];
    if (album.open && seta !== undefined) setas[seta].click();
  });
}

/** Avisa o estilo quando cada peça aparece na tela pela primeira vez. */
function animarAoAparecer(pecas) {
  const vigia = new IntersectionObserver(
    (mudancas) => {
      for (const { target, isIntersecting } of mudancas) {
        if (!isIntersecting) continue;
        target.classList.add("visivel");
        vigia.unobserve(target);
      }
    },
    { threshold: 0.6 },
  );
  for (const peca of pecas) {
    peca.classList.add("anima");
    vigia.observe(peca);
  }
}

/** O botão do canto some onde o WhatsApp já está na tela, para não cobrir o formulário. */
function esconderPerto(botao, lugares) {
  const naTela = new Set();
  const vigia = new IntersectionObserver((mudancas) => {
    for (const { target, isIntersecting } of mudancas) {
      if (isIntersecting) naTela.add(target);
      else naTela.delete(target);
    }
    botao.classList.toggle("escondido", naTela.size > 0);
  });
  for (const lugar of lugares) vigia.observe(lugar);
}

if (typeof document !== "undefined") {
  const achar = (id) => document.getElementById(id);
  const preencher = ligarFormulario(achar("pedido"), achar("balao"));
  if (achar("escolhas")) {
    ligarCores(achar("escolhas"), document.querySelector(".cena"), achar("pedir-cores"), preencher);
  }
  if (achar("trilho")) {
    const trilho = achar("trilho");
    const setas = document.querySelectorAll(".servicos__setas [data-anda]");
    ligarSetas(trilho, setas, () => trilho.clientWidth * 0.8);
    puxarComMouse(trilho);
    ligarAlbum(trilho, achar("album"));
  }
  animarAoAparecer(document.querySelectorAll(".quebra, .fachada li"));
  esconderPerto(achar("flutuante"), document.querySelectorAll(".capa__texto, #pedido, #contato"));
}
