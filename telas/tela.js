// Um prédio à noite: cada pessoa tem a sua janela, sempre no mesmo lugar; acende com a obra quando assiste.
import * as C from "./comum.js?v={{V}}";
import { linhas, posicao } from "./ficha.js?v={{V}}";
import { servidor, nunca, lugares, sinal, aparelhos } from "./extras.js?v={{V}}";
import { acoes } from "./acoes.js?v={{V}}";
const { h } = C;
document.getElementById("topo").append(C.menu());
navigator.serviceWorker?.register("/sw.js").catch(() => {}); // só para o aviso de "sem conexão"
const alfa = (a, b) => a.localeCompare(b, "pt-BR", { sensitivity: "base" });
// quem mora no prédio: já assistiu e ainda tem conta. Em ordem alfabética, para a janela não mudar de lugar
const todosDe = async () => (await Promise.all([C.api("moradores"), letra]))[0];
const nomesDe = (r, mais, servidor) => [...new Set([...(r.por?.[servidor] || r.nomes), ...mais])].sort(alfa);
/** onde o nome pode quebrar sem partir a palavra: antes de maiúscula no meio, depois de "_" e ".", antes do hífen */
const quebra = (nome) => nome.replace(/\p{Ll}(?=\p{Lu})|[_.](?=.)/gu, "$&\u200b").replace(/-/g, "\u200b\u2011");
// largura do maior pedaço do nome, em letras (em): a grade e o tamanho da letra saem dela. Mede com a fonte já carregada, com 3 % de folga (em letra pequena o navegador arredonda para mais)
const FONTE = "800 100px Manrope", lapis = document.createElement("canvas").getContext("2d");
const letra = Promise.race([document.fonts.load(FONTE).catch(() => {}), new Promise(r => setTimeout(r, 400))]);
const largura = (nome) => { lapis.font = `${FONTE}, sans-serif`; return Math.min(7.5, Math.max(...quebra(nome).split(/[\s\u200b]+/).map(p => lapis.measureText(p).width / 97))); };
/** o prédio; acesos = Map(nome → sessão) */
const predio = (nomes, acesos, servidor) => nomes.length ? h("ul.predio", { style: { "--maior": Math.max(...nomes.map(largura)) }, "aria-label": "Janelas de cada pessoa" }, nomes.map(nome => {
  const s = acesos.get(nome);
  return h("li", { class: s ? "acesa" : "", style: { "--larg": largura(nome) } }, h("a", { href: C.link("historico", { pessoa: nome, servidor }), "aria-label": s ? `${nome}, vendo ${s.obra}` : `${nome}, apagada` },
    h("span.vidro", null, s && C.arte("capa", s.capa, 160, s.obra)), h("span.nome", null, quebra(nome))));
})) : h("p.nota", null, "Cada pessoa que assistir ganha uma janela aqui. Ela acende quando a pessoa está vendo algo.");
const pessoas = (q, v = "assistindo") => q ? `${C.plural(q, "pessoa", "pessoas")} ${v}` : `Ninguém ${v}`;
/** a mesma conta pode estar em várias telas: "3 pessoas em 7 telas" */
const quantos = (gente, telas) => pessoas(gente, telas > gente ? `em ${telas} telas` : "assistindo");

/** refaz o conteúdo só quando o que ele mostra mudou: a imagem não pisca e a seleção de texto não se perde */
const sinais = new WeakMap();
const muda = (no, dado, faz) => { const s = JSON.stringify(dado); if (sinais.get(no) !== s) { sinais.set(no, s); no.replaceChildren(...[faz()].flat(Infinity).filter(Boolean)); } };

function cartao(some) {
  const vista = h("div.vista"), fio = h("i"), trilho = h("div.peitoril", { role: "img" }, fio), placa = h("div.placa"), tempo = h("p.tempo"), ficha = h("dl.ficha"), botoes = acoes(some);
  let g;
  return {
    li: h("li.janela", null, vista, trilho, placa, tempo, ficha, botoes.no),
    pinta(novo, agora, casa, servidores) {
      g = novo;
      muda(vista, [g.fundo, g.capa, g.obra, g.pausado], () => [C.arte(g.fundo ? "fundo" : "capa", g.fundo || g.capa, 800, g.obra), g.pausado && h("em", null, "Em pausa")]);
      muda(placa, [g.quem, g.obra, g.ep, g.nomeEp, casa], () => [h("h2", null, h("a", { href: C.link("historico", { pessoa: g.quem }) }, g.quem)), casa && h("small.casa", null, casa),
        h("p.obra", null, g.obra), (g.ep || g.nomeEp) && h("p", null, [C.ep(g.ep), g.nomeEp].filter(Boolean).join(", "))]);
      const l = linhas(g, agora, servidores);
      muda(ficha, l, () => l.map(([k, v, c]) => h("div", null, h("dt", null, k), h("dd", { class: v ? c || "" : "falta" }, v || "não informado"))));
      botoes.pinta(g);
      this.anda(agora);
    },
    anda(agora) {
      const p = posicao(g, agora);
      fio.style.width = `${p.pct || 0}%`;
      trilho.setAttribute("aria-label", p.pct == null ? "Progresso não informado" : `Progresso ${Math.round(p.pct)}%`);
      muda(tempo, p.texto + p.fim, () => [h("b", null, p.texto), p.fim && h("span", null, p.fim)]);
    },
  };
}
/** o servidor numa linha: quanto trabalha por causa de quem está vendo. Com vários, o processador é só do primeiro; conversão e banda são de todos */
const faixa = (d) => {
  const c = d.carga, um = d.servidores?.[0]?.nome, conv = d.gente.filter(g => g.conversao?.video).length, banda = d.gente.reduce((t, g) => t + (g.pausado ? 0 : g.banda || 0), 0);
  return [h("b", null, um ? "Servidores" : "Servidor"), !c || (c.ligado === false && !um) ? h("span", null, c ? `${c.programa || "Jellyfin"} fora do ar` : "sem leitura") : [...(c.ligado ? [h("span", null, `${um ? `${um}: ` : ""}${C.uso(c.nucleos, c.total)} ${c.nucleos == null ? "o" : "do"} processador`)] : []),
    h("span", { class: conv ? "conv" : "" }, conv ? C.plural(conv, "vídeo em conversão", "vídeos em conversão") : "nenhum vídeo em conversão"), h("span", null, banda ? `${C.mb(banda)} saindo, estimado` : "nada saindo")]];
};

/** um prédio e os cartões de quem está nele */
function rua(some) {
  const casa = h("div"), lista = h("ul.janelas"), cartoes = new Map();
  return {
    no: h("div.rua", null, casa, lista),
    pinta(gente, nomes, d, servidor, etiqueta) {
      const ac = new Map(gente.map(g => [g.quem, g]));
      muda(casa, [servidor, gente.map(g => [g.quem, g.obra, g.capa])], () => predio(nomes([...ac.keys()]), ac, servidor));
      const chaves = gente.map(g => [g.quem, g.inicio, g.servico, g.aparelho].join("|"));
      for (const [k, c] of cartoes) if (!chaves.includes(k)) { c.li.remove(); cartoes.delete(k); }
      gente.forEach((g, i) => {
        const c = cartoes.get(chaves[i]) || cartao(some);
        cartoes.set(chaves[i], c); c.pinta(g, d.agora, etiqueta?.(g), d.servidores);
        if (lista.children[i] !== c.li) lista.insertBefore(c.li, lista.children[i] || null);
      });
      lista.classList.toggle("vazia", !gente.length);
    },
    anda(t) { for (const c of cartoes.values()) c.anda(t); },
  };
}
const quantas = (gente) => new Set(gente.map(g => g.quem)).size;
/** com mais de um servidor: a rua em miniatura; tocar num prédio entra nele, tocar de novo volta */
const quarteirao = (q, l) => h("div.quarteirao", { role: "group", "aria-label": "Servidor" }, l.map(({ s, gente, nomes, frase, mudo }) => {
  const ac = new Set(gente.map(g => g.quem));
  return h("a", { href: C.link("agora", { ...q, servidor: q.servidor === s.servico ? null : s.servico }), class: mudo ? "mudo" : "", "aria-current": q.servidor === s.servico ? "true" : null },
    h("span.mini", { "aria-hidden": "true" }, nomes.map(n => h("i", { class: ac.has(n) ? "acesa" : "" }))), h("b", null, s.nome), h("small", null, frase));
}));

async function agora(q, aoSair) {
  const aviso = h("p.aviso", { role: "status" }), titulo = h("h1"), relogio = h("span.relogio", { "aria-hidden": "true" }), carga = h("a.faixa", { href: "#servidor" });
  const recado = h("p.aviso", { role: "status", hidden: true }), dois = h("div"), escolha = h("div");
  let d, r;
  const avisa = (t) => { aviso.textContent = t; aviso.hidden = !t; };
  let apaga;
  const some = (t) => { recado.textContent = t; recado.hidden = false; recado.scrollIntoView({ block: "nearest" }); clearTimeout(apaga); apaga = setTimeout(() => { recado.hidden = true; }, 10000); };
  const casas = rua(some);
  const pinta = (novo) => {
    d = novo;
    avisa(C.leitura(d));
    muda(carga, faixa(d).flat().map(x => x.textContent), () => faixa(d));
    muda(dois, (d.lugares || []).map(l => [l.quem, l.cidades, l.min]), () => (d.lugares || []).map(sinal));
    const l = d.servidores || [], gente = l.length ? d.gente.filter(g => C.noServidor(g, q.servidor, l)) : d.gente;
    muda(titulo, [quantas(gente), gente.length], () => quantos(quantas(gente), gente.length));
    if (l.length) {
      const v = l.map(s => {
        const g = d.gente.filter(x => C.dono(x, l) === s), mudo = (d.cegas || []).some(c => c.servico === s.servico);
        return { s, gente: g, mudo, nomes: nomesDe(r, g.map(x => x.quem), s.servico), frase: mudo ? "sem sinal" : g.length ? C.plural(quantas(g), "pessoa", "pessoas") : "ninguém" };
      });
      muda(escolha, v.map(x => [x.nomes, x.frase, x.gente.map(g => g.quem)]), () => quarteirao(q, v));
    }
    casas.pinta(gente, (mais) => nomesDe(r, mais, q.servidor), d, q.servidor, l.length && !q.servidor ? (g) => C.dono(g, l).nome : null);
    segundo();
  };
  const segundo = () => { if (!d) return; const t = Date.now() / 1000 + d.desvio; relogio.textContent = C.hora(t); if (d.vivo || d.remontado) casas.anda(t); };
  const tique = setInterval(segundo, 1000);
  aoSair(() => clearInterval(tique));
  const todos = todosDe(); // junto com a leitura, não antes dela
  await new Promise((pronto, falha) => {
    todos.catch(falha);
    aoSair(C.aoVivo(async (novo) => { r ||= await todos; pinta(novo); pronto(); }, () => { avisa(C.leitura(null)); d ? pronto() : falha(new Error("sem leitura")); }));
  });
  return [aviso, recado, h("div.cab", null, titulo, relogio), carga, dois, escolha, casas.no];
}

async function hoje(q) {
  const [d, r, l] = await Promise.all([C.pegarDia(q.data, q.servidor), todosDe(), C.servidores()]), gente = C.porPessoa(d.sessoes), nomes = nomesDe(r, gente.map(p => p.quem), q.servidor);
  const cab = h("div.cab", null, C.dias(d.data, Date.now() / 1000, q.servidor), h("p.soma", null, gente.length
    ? `${C.plural(gente.length, "pessoa", "pessoas")}, ${C.dur(d.minutos)}. Pico de ${d.pico} ao mesmo tempo, às ${C.hora(d.picoEm)}.` : "Ninguém assistiu neste dia.")), quais = C.filtro("hoje", q, l);
  if (!gente.length) return [cab, quais];
  const fim = Math.min(d.agora, d.ate - 60), ultimo = Math.floor((fim - d.de) / 60);
  const cena = h("div"), frase = h("output.frase");
  const acende = (min) => {
    const t = Math.min(d.de + min * 60 + 59, fim), ac = new Map(d.sessoes.filter(s => s.inicio <= t && s.fim >= t).map(s => [s.quem, s]));
    cena.replaceChildren(predio(nomes, ac, q.servidor)); frase.textContent = `${C.hora(t)}, ${pessoas(ac.size, "assistindo").toLowerCase()}`;
    ctl.style.setProperty("--p", `${100 * min / ultimo}%`); ctl.setAttribute("aria-valuetext", frase.textContent);
  };
  const ctl = h("input", { type: "range", min: 0, max: ultimo, value: Math.min(ultimo, Math.floor((d.picoEm - d.de) / 60)), "aria-label": "Hora do dia", oninput: () => acende(+ctl.value) });
  acende(+ctl.value);
  const andar = (p) => {
    const horas = Array.from({ length: 24 }, (_, x) => { const i = d.de + x * 3600; return Math.min(60, p.sessoes.reduce((t, s) => t + Math.max(0, Math.min(s.fim, i + 3600) - Math.max(s.inicio, i)) / 60, 0)); });
    const obras = C.porObra(p.sessoes);
    return h("li.andar", null, h("div.placa", null, h("h2", null, h("a", { href: C.link("historico", { pessoa: p.quem, servidor: q.servidor }) }, p.quem)), h("small", null, C.dur(p.min)),
      h("p", null, obras.slice(0, 3).map(o => o.obra + (o.eps.size > 1 ? ` (${o.eps.size} episódios)` : "")).join("; "), obras.length > 3 && ` e mais ${obras.length - 3}`)),
      h("div.vidracas", null, horas.map((m, x) => h("i", { class: "p" + Math.ceil(m / 12), "data-dica": `${p.quem}, das ${x}h às ${x + 1}h: ${C.dur(m)}` }))));
  };
  return [cab, quais, h("div.rua", null, h("div.cena", null, cena, h("div.controle", null, frase, ctl, h("div.pontas", null, h("small", null, "0h"), h("small", null, C.hora(fim))))),
    h("div.andares", null, h("div.andar.cabeca", null, h("span"), h("div.regua", null, [0, 6, 12, 18].map(x => h("small", { style: { left: `${100 * x / 24}%` } }, `${x}h`)))),
      h("ul", null, gente.map(andar)), h("p.nota", null, "Cada vidraça é uma hora. Quanto mais clara, mais tempo assistido.")))];
}

const barra = (v, alto) => h("span.barra", { "aria-hidden": "true" }, h("i", { style: { width: `${Math.max(1, 100 * v / alto)}%` } }));
function parede(titulo, l, campo, servidor, quantos = 8) { // cartazes das obras ou lista das pessoas, com "Ver todos"
  if (!l.length) return null;
  const pinta = (tudo) => (tudo ? l : l.slice(0, quantos)).map(x => h("li", null, h("a", { href: C.link("historico", { [campo]: x.nome, servidor }) },
    campo === "obra" && C.arte("capa", x.capa, 240, x.nome), h("span.nome", null, x.nome), h("span.val", null, C.dur(x.min)), campo !== "obra" && barra(x.min, l[0].min))));
  const ul = h(campo === "obra" ? "ol.cartazes" : "ol.ranque", null, pinta(false));
  return h("section", null, h("h3", null, titulo), ul, l.length > quantos && h("button.mais", { type: "button", onclick: (e) => { ul.replaceChildren(...pinta(true)); e.target.remove(); } }, `Ver todas as ${C.n(l.length)}`));
}
async function historico(q) {
  const [d, l] = await Promise.all([C.api("historico", { ...q, limite: 200 }), C.servidores()]), quem = q.pessoa || q.obra;
  const pinta = (l) => C.porDia(l).map(([, gs]) => [h("h4", null, C.diaLongo(gs[0].inicio)), gs.map(g => h("div.item", null,
    !q.obra && C.arte("capa", g.capa, 80, ""), h("div", null, h("p.obra", null, q.obra ? g.quem : g.obra),
      h("p", null, [!q.pessoa && !q.obra && g.quem, C.oque(g), g.vezes === 1 && g.nomeEp].filter(Boolean).join(", "))),
    h("div.val", null, C.dur(g.min), h("time", null, g.vivo ? "agora" : C.hora(g.inicio)))))]);
  return [h("div.cab", null, h("h1", null, quem || "Histórico"),
      h("p.soma", null, d.total ? `${C.dur(d.minutos)} em ${C.plural(d.total, "sessão", "sessões")}, desde ${C.diaCurto(d.desde)}.` : "Nada no histórico.", quem && h("a.limpa", { href: C.link("historico", { servidor: q.servidor }) }, "Ver todos"))), C.filtro("historico", q, l),
    d.total ? [!q.obra && parede(q.pessoa ? "O que viu" : "Mais vistas", d.obras, "obra", q.servidor, innerWidth < 700 ? 6 : 10),
      h("div.duas", null, !q.pessoa && parede(q.obra ? "Quem viu" : "Quem mais assiste", d.pessoas, "pessoa", q.servidor), h("section", null, h("h3", null, "Últimas sessões"), C.comMais(d, q, pinta)))] : null];
}

async function numeros(q) {
  const [d, l] = await Promise.all([C.api("numeros", { dias: q.dias || 30, servidor: q.servidor }), C.servidores()]), conv = d.sessoes - (d.modos.direto || 0), forte = d.horas.indexOf(Math.max(...d.horas));
  const cab = [h("div.cab", null, h("h1", null, "Números"), C.periodos(q)), C.filtro("numeros", q, l)];
  if (!d.sessoes) return [cab, h("p.soma", null, "Ninguém assistiu neste período.")];
  return [cab, h("section.cidade", null, h("h3", null, `${C.dur(d.minutos)} no período, dia a dia`), C.colunas(d.dias, "torres")), C.tabela(d),
    h("div.duas", null, h("dl.fatos", null, [["Mais gente ao mesmo tempo", d.pico, d.picoEm ? `${C.diaLongo(d.picoEm)}, ${C.hora(d.picoEm)}: ${C.lista(d.picoQuem)}` : ""],
      ["Hora mais cheia", `${forte}h`, `entre ${forte}h e ${forte + 1}h`],
      ["Com conversão", `${Math.round(100 * conv / d.sessoes)}%`, `${C.n(conv)} de ${C.plural(d.sessoes, "sessão", "sessões")}`]].map(([k, v, x]) => h("div", null, h("dt", null, k), h("dd", null, h("b", null, v), h("span", null, x))))),
      h("section", null, h("h3", null, "Quando as janelas acendem"), C.calor(d.semana), h("p.nota", null, "Quanto mais clara a hora, mais tempo assistido."))),
    h("div.duas", null, parede("Quem mais assiste", d.pessoas, "pessoa", q.servidor), parede("Mais vistas", d.obras, "obra", q.servidor))];
}
const mapa = (q, aoSair) => import("./mapa.js?v={{V}}").then((m) => m.mapa(q, aoSair)); // o contorno só é baixado por quem abre o mapa
C.iniciar({ agora, hoje, historico, numeros, mapa, servidor, nunca, lugares, aparelhos }, document.getElementById("tela"), {
  agora: () => [["moradores"]], hoje: (q) => [["dia", { data: q.data, servidor: q.servidor }], ["agora"], ["moradores"]], historico: (q) => [["historico", { ...q, limite: 200 }]],
  numeros: (q) => [["numeros", { dias: q.dias || 30, servidor: q.servidor }]], mapa: (q) => [["mapa", { dias: q.dias || 30 }]], servidor: () => [["servidor"]], nunca: () => [["nunca"]], lugares: () => [["lugares"]], aparelhos: () => [["conta"], ["avisos"]],
});
