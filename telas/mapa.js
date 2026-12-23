// De onde as pessoas assistem. O desenho do mapa é nosso (contorno.js): nenhum serviço de mapa é chamado.
import * as C from "./comum.js?v={{V}}";
const { h } = C;
const SVG = "http://www.w3.org/2000/svg";
const s = (tag, atrib, ...f) => { const e = document.createElementNS(SVG, tag); for (const [k, v] of Object.entries(atrib)) e.setAttribute(k, v); e.append(...f); return e; };
const altura = (lat) => -100 * Math.log(Math.tan(Math.PI / 4 + lat * Math.PI / 360)) * 180 / Math.PI; // a mesma conta do contorno: 100 por grau
const calmo = () => matchMedia("(prefers-reduced-motion:reduce)").matches;
const PERTO = 100, LONGE = 36000; // largura do quadro, em centésimos de grau: a cidade é guardada com folga de 10 km, chegar mais perto mentiria

const estado = (c) => c.local.split(", ").slice(1).filter((x) => x !== "BR").join(", ");
const resumo = (c) => `${C.plural(c.gente.length, "pessoa", "pessoas")}, ${c.min ? C.dur(c.min) : "sem assistir"}`;
/** cada pessoa é uma janela: acesa agora, já assistiu, ou só abriu o app */
const luzes = (gente, vivos) => gente.map((g) => vivos.has(g.quem) ? 2 : g.min ? 1 : 0).sort((a, b) => b - a).map((n) => h("i", { class: ["", "viu", "agora"][n] }));
const vivosEm = (gente) => { const m = new Map(); for (const g of gente) m.set(g.local, (m.get(g.local) || new Map()).set(g.quem, g)); return m; };

/** o quadro que cabe nestas cidades, com folga em pixels para os nomes */
function caber(l, L, A, menor, folga) {
  const xs = l.map((c) => c.x), ys = l.map((c) => c.y), x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
  const w = Math.min(LONGE, Math.max(menor, (x1 - x0) / Math.max(.3, 1 - 2 * folga[0] / L), (y1 - y0) / Math.max(.3, 1 - 2 * folga[1] / A) * L / A));
  return { x: (x0 + x1) / 2, y: (y0 + y1) / 2, w };
}

function chao(cidades, mais, escolher, aoSair) {
  const svg = s("svg", { "aria-hidden": "true" }), siglas = s("g", { class: "siglas" }), camada = h("div.marcas"), tudo = h("button.mais.tudo", { type: "button", hidden: true, onclick: () => { vai(cheio(), true); (camada.querySelector(".escolhida:not([hidden])") || camada.querySelector(".marca-cidade:not([hidden])"))?.focus({ preventScroll: true }); } }, "Ver tudo");
  const cx = h("div.terra", null, svg, camada, tudo);
  let L = 0, A = 0, quadro, marcas = [], anda, vivos = new Map(), escolhida, solto = false;
  const RAIO = 30, borda = () => [Math.max(70, L * .17), Math.max(52, A * .17)];
  const cheio = () => caber(cidades, L, A, 700, borda());
  const px = (c, q) => [(c.x - q.x) * L / q.w + L / 2, (c.y - q.y) * L / q.w + A / 2];

  function pinta(q) { // só move: o que muda de grupo é refeito em arruma()
    quadro = q;
    const alt = q.w * A / L;
    svg.setAttribute("viewBox", `${q.x - q.w / 2} ${q.y - alt / 2} ${q.w} ${alt}`);
    siglas.setAttribute("font-size", 12 * q.w / L);
    siglas.style.display = L / q.w > .2 ? "" : "none";
    for (const m of marcas) { const [x, y] = px(m.c, q); m.no.style.transform = `translate(${x}px,${y}px)`; m.no.hidden = x < -40 || x > L + 40 || y < -20 || y > A + 90; }
  }
  function arruma(q) { // junta cidades coladas neste zoom e recoloca os nomes
    const grupos = [];
    for (const c of cidades) {
      const [x, y] = px(c, q), g = grupos.find((g) => Math.hypot(g.p[0] - x, g.p[1] - y) < RAIO);
      g ? g.l.push(c) : grupos.push({ c, l: [c], p: [x, y] });
    }
    const alto = Math.max(1, ...grupos.map((g) => g.l.reduce((t, c) => t + c.min, 0)));
    const foco = camada.contains(document.activeElement) && document.activeElement.dataset.cidade;
    marcas = grupos.map((g) => {
      const min = g.l.reduce((t, c) => t + c.min, 0), agora = new Map(g.l.flatMap((c) => [...(vivos.get(c.local) || [])]));
      const gente = [...new Map(g.l.flatMap((c) => c.gente).sort((a, b) => a.min - b.min).map((p) => [p.quem, p])).values()];
      const nome = g.l.length > 1 ? `${g.c.nome} e mais ${g.l.length - 1}` : g.c.nome;
      const corpo = h("span.luz", { style: { "--t": `${min ? 34 + 76 * Math.sqrt(min / alto) : 0}px`, "--n": Math.min(4, Math.ceil(Math.sqrt(gente.length))) } }, luzes(gente, agora).slice(0, 16));
      const no = h("button.marca-cidade", { type: "button", "data-cidade": g.c.local, class: [agora.size && "viva", g.l.includes(escolhida) && "escolhida"].filter(Boolean).join(" "),
        "aria-label": `${nome}: ${C.plural(gente.length, "pessoa", "pessoas")}, ${min ? C.dur(min) : "sem assistir"}${agora.size ? `, ${agora.size} assistindo agora` : ""}`,
        onclick: () => toca(g) }, corpo, h("span.letreiro", null, h("b", null, g.c.nome + (g.l.length > 1 ? ` +${g.l.length - 1}` : "")), h("small", null, agora.size ? `${agora.size} agora` : min ? C.dur(min) : "")));
      return { ...g, no };
    });
    camada.replaceChildren(...marcas.map((m) => m.no));
    pinta(q);
    // nome: tenta à direita, à esquerda, embaixo e em cima; sem lugar livre, some (continua na lista e para quem ouve a tela)
    const caixas = marcas.map((m) => { const [x, y] = px(m.c, q), r = m.no.firstChild, k = Math.max(13, 5 * Math.ceil(Math.sqrt(Math.min(16, r.childElementCount)))); return [x - k, y - k, x + k, y + k]; });
    const bate = (a, b) => a[0] < b[2] && a[2] > b[0] && a[1] < b[3] && a[3] > b[1];
    marcas.forEach((m, i) => {
      const t = m.no.lastChild, l = t.offsetWidth, a = t.offsetHeight, c = caixas[i], [x, y] = px(m.c, q), meio = (c[1] + c[3]) / 2;
      const lugar = [[c[2] + 6, meio - a / 2], [c[0] - 6 - l, meio - a / 2], [x - l / 2, c[3] + 4], [x - l / 2, c[1] - 4 - a], [c[0], c[3] + 4], [c[2] - l, c[3] + 4], [c[0], c[1] - 4 - a], [c[2] - l, c[1] - 4 - a]]
        .find(([e, o]) => e > 4 && o > 4 && e + l < L - 4 && o + a < A - 4 && !caixas.some((k, j) => j !== i && bate([e, o, e + l, o + a], k)));
      if (!lugar) { t.classList.add("escondido"); return; }
      t.style.transform = `translate(${lugar[0] - x}px,${lugar[1] - y}px)`;
      caixas.push([lugar[0], lugar[1], lugar[0] + l, lugar[1] + a]);
    });
    for (const t of siglas.children) { // a sigla do estado cede o lugar às cidades
      const [x, y] = px({ x: +t.getAttribute("x"), y: +t.getAttribute("y") }, q);
      t.style.visibility = x < 14 || y < 12 || x > L - 14 || y > A - 12 || caixas.some((k) => bate([x - 11, y - 8, x + 11, y + 8], k)) ? "hidden" : "";
    }
    if (foco) marcas.find((m) => m.l.some((c) => c.local === foco))?.no.focus({ preventScroll: true });
    tudo.hidden = !solto;
  }
  function vai(alvo, inteiro) {
    cancelAnimationFrame(anda);
    solto = !inteiro;
    const de = quadro, dentro = alvo.w <= de.w, fim = () => arruma(alvo);
    if (calmo()) return fim();
    if (dentro) { arruma(alvo); pinta(de); } // ao aproximar, as cidades já saem separadas do mesmo ponto
    const t0 = performance.now(), passo = (t) => {
      const k = Math.min(1, (t - t0) / 420), e = 1 - (1 - k) ** 3, w = de.w * (alvo.w / de.w) ** e, m = Math.abs(alvo.w - de.w) < 1 ? e : (w - de.w) / (alvo.w - de.w);
      if (k === 1) return fim();
      pinta({ x: de.x + (alvo.x - de.x) * m, y: de.y + (alvo.y - de.y) * m, w });
      anda = requestAnimationFrame(passo);
    };
    anda = requestAnimationFrame(passo);
  }
  function toca(g) {
    const i = g.l.indexOf(escolhida);
    if (g.l.length > 1) {
      const alvo = caber(g.l, L, A, PERTO, borda());
      if (alvo.w < quadro.w * .9) { vai(alvo); return escolher(g.l[Math.max(0, i)], true); }
    }
    escolher(g.l[(i + 1) % g.l.length], true); // já está o mais perto possível: cada toque mostra a próxima
  }
  const mede = new ResizeObserver(([e]) => {
    const { width, height } = e.contentRect;
    if (!width || !height || (width === L && height === A)) return;
    const novo = !L;
    L = width; A = height;
    if (novo) { // o desenho pesado só entra quando a tela já tem tamanho
      svg.append(s("path", { class: "paises", d: mais.PAISES }), s("g", { class: "estados" }, ...Object.values(mais.ESTADOS).map(([d]) => s("path", { d }))), siglas);
      siglas.append(...Object.entries(mais.ESTADOS).map(([uf, [, x, y]]) => s("text", { x, y }, uf)));
    }
    cancelAnimationFrame(anda);
    arruma(solto ? quadro : cheio());
  });
  mede.observe(cx);
  aoSair(() => { mede.disconnect(); cancelAnimationFrame(anda); });
  return { no: cx, vivo: (v) => { vivos = v; if (L) arruma(quadro); }, marca: (c, veio) => {
    escolhida = c;
    if (!L) return;
    if (veio) return void camada.querySelectorAll(".marca-cidade").forEach((b, i) => b.classList.toggle("escolhida", marcas[i].l.includes(c)));
    const [x, y] = px(c, quadro), so = marcas.some((m) => m.l.length === 1 && m.c === c), fora = x < 20 || y < 20 || x > L - 20 || y > A - 20;
    so && !fora ? arruma(quadro) : vai({ x: c.x, y: c.y, w: Math.max(PERTO, Math.min(quadro.w, 260)) });
  } };
}

export async function mapa(q, aoSair) {
  const [d, mais] = await Promise.all([C.api("mapa", { dias: q.dias || 30 }), import("./contorno.js?v={{V}}")]);
  const cidades = d.cidades.map((c) => ({ ...c, x: c.lon * 100, y: altura(c.lat) })), conhecidas = new Set([...d.cidades, ...d.fora].map((c) => c.local));
  const cab = h("div.cab", null, h("h1", null, "Mapa"), C.periodos(q, "mapa", "Tudo"));
  const conta = d.remontado ? "Retrato remontado do histórico: a cidade de cada um é estimada." : d.desde ? `Contando desde ${C.diaCurto(d.desde)}, às ${C.hora(d.desde)}. Antes disso a cidade não era guardada.` : "";
  const nota = h("p.nota", null, `${conta} A cidade vem do endereço de internet e pode errar com 4G ou VPN. `, d.credito && h("a", { href: d.credito.endereco, target: "_blank", rel: "noreferrer" }, d.credito.texto));
  const fora = d.fora.length > 0 && h("section", null, h("h3", null, "Fora do mapa"), d.fora.map((c) => h("div.item", null, h("div", null, h("p.obra", null, c.nome[0].toUpperCase() + c.nome.slice(1)), h("p", null, C.lista([...c.gente.slice(0, 4).map((g) => g.quem), ...(c.gente.length > 4 ? [`mais ${c.gente.length - 4}`] : [])]))), h("div.val", null, c.min ? C.dur(c.min) : "só abriu"))));
  if (!cidades.length) return [cab, h("p.soma", null, "Nenhuma cidade neste período."), fora, nota];

  const quadro = h("section.placaCidade", { "aria-live": "polite" }), botoes = new Map();
  let vivos = new Map(), atual;
  const placa = () => {
    const c = atual, agora = vivos.get(c.local) || new Map();
    quadro.replaceChildren(h("h2", null, c.nome), h("p", null, [estado(c), resumo(c)].filter(Boolean).join(", ")),
      h("ol.ranque", null, c.gente.map((g) => { const v = agora.get(g.quem); return h("li", null, h("a", { href: C.link("historico", { pessoa: g.quem }) }, h("span.nome", null, g.quem), h("span.val", null, g.min ? C.dur(g.min) : ""),
        h("small", { class: v ? "luzAgora" : "" }, v ? `Agora: ${v.obra}` : g.min ? `Por último, ${C.quando(g.ultimo, d.agora)}` : `Só abriu o app, ${C.quando(g.ultimo, d.agora)}`))); })),
      c.obras.length ? h("p", null, `Mais visto: ${C.lista(c.obras.map((o) => o.obra))}.`) : "");
  };
  const escolher = (c, veio) => {
    atual = c; placa(); vista.marca(c, veio);
    for (const [k, b] of botoes) k === c ? b.setAttribute("aria-current", "true") : b.removeAttribute("aria-current");
  };
  const vista = chao(cidades, mais, escolher, aoSair);
  const alto = Math.max(1, cidades[0].min);
  const lista = h("section", null, h("h3", null, C.plural(cidades.length, "cidade", "cidades")), h("ol.ranque.cidades", null, cidades.map((c) => {
    const b = h("button", { type: "button", onclick: () => { escolher(c); if (vista.no.getBoundingClientRect().top < 0) vista.no.scrollIntoView({ block: "start", behavior: calmo() ? "auto" : "smooth" }); } },
      h("span.nome", null, c.nome), h("span.val", null, c.min ? C.dur(c.min) : "só abriu"), h("span.barra", { "aria-hidden": "true" }, h("i", { style: { width: `${100 * c.min / alto}%` } })));
    botoes.set(c, b);
    return h("li", null, b);
  })));
  const legenda = h("p.legenda.janelinhas", null, [["agora", "Assistindo agora"], ["viu", "Assistiu"], ["", "Só abriu o app"]].map(([k, t]) => h("span", null, h("i", { class: k }), t)));
  const aviso = h("p.soma", null, "");
  await new Promise((ok) => aoSair(C.aoVivo((a) => {
    vivos = vivosEm(a.gente);
    const onde = cidades.filter((c) => vivos.has(c.local)), noMapa = new Set(onde.flatMap((c) => [...vivos.get(c.local).keys()])), q1 = new Set(a.gente.map((g) => g.quem)).size, sem = q1 - noMapa.size;
    aviso.textContent = q1 ? `${C.plural(q1, "pessoa assistindo", "pessoas assistindo")} agora${!onde.length ? ", fora do mapa" : sem ? `, ${sem} fora do mapa` : `, em ${C.plural(onde.length, "cidade", "cidades")}`}.` : "Ninguém assistindo agora.";
    if (!atual) escolher(cidades.find((c) => vivos.has(c.local)) || cidades[0]); else placa();
    vista.vivo(vivos);
    if (!C.EM && a.gente.some((g) => !conhecidas.has(g.local || "cidade não informada"))) { a.gente.forEach((g) => conhecidas.add(g.local || "cidade não informada")); C.refazer(); }
    ok();
  }, () => { if (!atual) escolher(cidades[0]); aviso.textContent = C.leitura(null); ok(); })));
  return [cab, aviso, h("div.atlas", null, h("div", null, vista.no, legenda), h("div", null, quadro)), h("div.duas", null, lista, h("div", null, fora, nota))];
}
