// Camada comum: busca, leitura ao vivo, datas, textos e rotas. O desenho das telas fica em tela.js e extras.js.
// Texto vindo de fora só entra por textContent (função h), nunca como HTML.
export const TZ = "{{FUSO}}";
const url = new URLSearchParams(location.search);
export const EM = url.get("em");

export function h(tag, atrib, ...filhos) {
  const [nome, ...classes] = tag.split(".");
  const e = document.createElement(nome || "div");
  if (classes.length) e.className = classes.join(" ");
  for (const [k, v] of Object.entries(atrib || {})) {
    if (v == null || v === false) continue;
    if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (k === "style") for (const [p, x] of Object.entries(v)) e.style.setProperty(p, x);
    else if (k === "class") e.className += " " + v;
    else e.setAttribute(k, v === true ? "" : v);
  }
  e.append(...filhos.flat(Infinity).filter(f => f != null && f !== false && f !== ""));
  return e;
}

// ---- busca. Resposta já lida fica só na memória da página (nunca no aparelho): a tela abre com ela e se atualiza por trás.
const FRESCO = 10000, guarda = new Map(), lidas = new Set(); // lidas = o que a tela aberta usou
const vale = (k) => k.startsWith("agora?") ? 15000 : 300000;
let aoMudar = () => {};
const chave = (rota, q = {}) => `${rota}?${new URLSearchParams(Object.entries(q).filter(([, v]) => v != null && v !== "").map(([c, v]) => [c, String(v)]).sort())}`;
const idade = (k) => guarda.get(k)?.texto == null ? Infinity : Date.now() - guarda.get(k).quando;

async function resposta(r) {
  if (r.status === 401) { location.reload(); await new Promise(() => {}); } // login encerrado: a raiz mostra a entrada
  const t = await r.text();
  if (r.ok) return t;
  let j = {};
  try { j = JSON.parse(t); } catch { /* resposta sem JSON: vale o número do erro */ }
  throw new Error(j.erro || `HTTP ${r.status}`);
}
function busca(k) { // pedidos iguais ao mesmo tempo viram um só
  const g = guarda.get(k) || {};
  guarda.delete(k); guarda.set(k, g);
  if (guarda.size > 40) guarda.delete(guarda.keys().next().value);
  return g.pedido ||= fetch(`/api/${k}`).then(resposta).then((t) => {
    const antes = g.texto;
    g.texto = t; g.quando = Date.now();
    if (antes != null && antes !== t && guarda.get(k) === g) aoMudar(k);
    return t;
  }).finally(() => { g.pedido = null; });
}
export async function api(rota, q) {
  if (EM) return JSON.parse(await fetch(`/api/${chave(rota, ["agora", "dia", "numeros", "mapa"].includes(rota) ? { ...q, em: EM } : q)}`).then(resposta));
  const k = chave(rota, q), velha = idade(k);
  lidas.add(k);
  if (velha > vale(k)) return JSON.parse(await busca(k));
  const t = guarda.get(k).texto;
  if (velha > FRESCO) busca(k).catch(() => {});
  return JSON.parse(t);
}
/** pedido que muda algo (convite, remover, sair): o que estava guardado deixa de valer */
export async function enviar(rota, corpo = {}) {
  const r = await fetch(`/api/${rota}`, { method: "POST", headers: { "X-Painel": "1", "Content-Type": "application/json" }, body: JSON.stringify(corpo) }).catch(() => { throw new Error("o painel não respondeu"); });
  guarda.clear();
  return JSON.parse(await resposta(r) || "{}");
}

/**
 * Leitura ao vivo: o painel empurra cada leitura (3 em 3 s). Se a ligação cair, pergunta a cada 5 s e tenta religar a cada minuto.
 * Uma ligação só para todas as telas: trocar de tela não religa, e a última leitura (até 60 s) chega na hora.
 * `chega(dado)` a cada leitura; `caiu()` quando passa de 20 s sem nenhuma. Devolve a função que desliga.
 */
const ouvintes = new Set();
let es, dado, lida = 0, prazo = 0, religar = 0, vigia, escondida, largar;
const recebe = (d) => {
  lida = prazo = Date.now(); dado = { ...dado, ...d }; dado.desvio = dado.agora - lida / 1000;
  for (const o of [...ouvintes]) o.chega(dado);
};
const solta = () => { es?.close(); es = null; };
const pergunta = () => fetch("/api/agora").then(resposta).then(t => recebe(JSON.parse(t))).catch(() => {});
function liga() {
  solta(); religar = Date.now() + 60000;
  es = new EventSource("/api/vivo");
  es.onmessage = (e) => recebe(JSON.parse(e.data));
  es.addEventListener("saiu", () => location.reload());
  es.onerror = () => { if (es?.readyState === EventSource.CLOSED) { solta(); pergunta(); } };
}
function vigiar() {
  if (document.hidden || !ouvintes.size) return;
  if (Date.now() - prazo > 20000) for (const o of [...ouvintes]) o.caiu();
  if (!es) Date.now() > religar ? liga() : pergunta();
  else if (Date.now() - prazo > 30000) liga(); // ligação muda: o celular trocou de rede e ninguém avisou
}
function olha() { // tela escondida não gasta rede nem bateria
  clearTimeout(escondida);
  if (document.hidden) escondida = setTimeout(solta, 15000);
  else if (!es && ouvintes.size) { prazo = Date.now(); liga(); }
}
function parar() { solta(); clearInterval(vigia); clearTimeout(escondida); vigia = null; removeEventListener("visibilitychange", olha); }
export function aoVivo(chega, caiu) {
  const o = { chega, caiu };
  if (EM) { // retrato de um instante passado: uma leitura só
    api("agora").then((d) => o.chega({ ...d, desvio: d.agora - Date.now() / 1000 })).catch(() => o.caiu());
    return () => { o.chega = o.caiu = () => {}; };
  }
  clearTimeout(largar);
  ouvintes.add(o);
  if (!vigia) { vigia = setInterval(vigiar, 5000); addEventListener("visibilitychange", olha); }
  if (!es) { prazo = Date.now(); liga(); }
  if (Date.now() - lida < 60000) queueMicrotask(() => { if (ouvintes.has(o)) chega(dado); });
  return () => { ouvintes.delete(o); clearTimeout(largar); if (!ouvintes.size) largar = setTimeout(parar, 30000); };
}

/** o dia, com quem ainda está assistindo (a conta do servidor só tem as sessões que já acabaram) */
export async function pegarDia(data, servidor) {
  const [d, lido] = await Promise.all([api("dia", { data, servidor }), !EM && Date.now() - lida < 15000 ? dado : api("agora")]);
  const a = { ...lido, gente: lido.gente.filter(g => noServidor(g, servidor, lido.servidores)) };
  if (a.agora >= d.de && a.agora < d.ate) {
    const tem = new Set(d.sessoes.map(s => s.quem + s.obra + s.ep + s.inicio));
    for (const g of a.gente) if (!tem.has(g.quem + g.obra + g.ep + g.inicio)) d.sessoes.push({ ...g, fim: a.agora, min: (a.agora - g.inicio) / 60 });
    if (EM) d.sessoes = d.sessoes.filter(s => s.inicio <= a.agora).map(s => ({ ...s, fim: Math.min(s.fim, a.agora), min: Math.min(s.min, (a.agora - s.inicio) / 60) }));
  }
  d.sessoes = d.sessoes.map(s => ({ ...s, inicio: Math.max(s.inicio, d.de), fim: Math.min(s.fim, d.ate) })).sort((x, y) => x.inicio - y.inicio);
  d.vivos = a.agora >= d.de && a.agora < d.ate ? a.gente.map(g => g.quem) : [];
  if (d.vivos.length || EM) { // a conta do servidor só tem as sessões que já acabaram
    d.minutos = d.sessoes.reduce((t, s) => t + (s.fim - s.inicio) / 60, 0);
    [d.pico, d.picoEm] = pico(d.sessoes);
  }
  d.agora = a.agora;
  return d;
}
/** [mais pessoas ao mesmo tempo, quando], com a mesma regra do servidor: quem sai no segundo em que outro entra não soma */
export function pico(sessoes) {
  const eventos = sessoes.flatMap(s => [[s.inicio, 1, s.quem], [s.fim, 0, s.quem]]).sort((x, y) => x[0] - y[0] || x[1] - y[1]);
  const vivos = new Map();
  let maior = 0, quando = null;
  for (const [t, entra, quem] of eventos) {
    const n = (vivos.get(quem) || 0) + (entra ? 1 : -1);
    n ? vivos.set(quem, n) : vivos.delete(quem);
    if (vivos.size > maior) { maior = vivos.size; quando = t; }
  }
  return [maior, quando];
}
/** sessões por pessoa, de quem viu mais para quem viu menos */
export function porPessoa(sessoes) {
  const m = new Map();
  for (const s of sessoes) m.set(s.quem, [...(m.get(s.quem) || []), s]);
  return [...m].map(([quem, l]) => ({ quem, sessoes: l, min: l.reduce((t, s) => t + s.min, 0) })).sort((a, b) => b.min - a.min);
}
/** obras de uma lista de sessões, da mais vista à menos vista */
export function porObra(sessoes) {
  const m = new Map();
  for (const s of sessoes) { const o = m.get(s.obra) || { ...s, min: 0, vezes: 0, eps: new Set() }; o.min += s.min; o.vezes++; if (s.ep) o.eps.add(s.ep); m.set(s.obra, o); }
  return [...m.values()].sort((a, b) => b.min - a.min);
}

// ---- datas e textos
const fmt = (o) => { const f = new Intl.DateTimeFormat("pt-BR", { timeZone: TZ, ...o }); return (ts) => f.format(ts * 1000); };
export const hora = fmt({ hour: "2-digit", minute: "2-digit" });
const emIso = new Intl.DateTimeFormat("en-CA", { timeZone: TZ });
export const iso = (ts) => emIso.format(ts * 1000);
/** um instante no meio do dia, em qualquer fuso (do meio-dia UTC, 12 h a menos onde lá já é amanhã) */
export const doIso = (d) => { const t = Date.parse(`${d}T12:00:00Z`) / 1000; return iso(t) === d ? t : t - 43200; };
export const diaCurto = fmt({ day: "2-digit", month: "2-digit" });
export const diaLongo = fmt({ weekday: "long", day: "numeric", month: "long" });
export const semana = fmt({ weekday: "long" });
export const DIAS = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"];
export const DIAS3 = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"];
export const n = (x) => x.toLocaleString("pt-BR");
export const plural = (q, um, varios) => `${n(q)} ${q === 1 ? um : varios}`;
export const dur = (min) => {
  min = Math.round(min);
  if (min < 60) return `${min} min`;
  if (min >= 6000) return `${n(Math.round(min / 60))} h`;
  const m = min % 60;
  return m ? `${Math.floor(min / 60)} h ${String(m).padStart(2, "0")}` : `${min / 60} h`;
};
export const lista = (l) => l.length < 2 ? l.join("") : `${l.slice(0, -1).join(", ")} e ${l.at(-1)}`;
export function quando(ts, agora) {
  const d = Math.round((doIso(iso(agora)) - doIso(iso(ts))) / 86400);
  return d <= 0 ? `hoje, ${hora(ts)}` : d === 1 ? `ontem, ${hora(ts)}` : d < 7 ? semana(ts) : diaCurto(ts);
}
export const desloca = (d, q) => iso(doIso(d) + q * 86400);
const EP = /^S(\d+)E(\d+)$/;
export const ep = (e) => { const m = EP.exec(e || ""); return m ? `T${+m[1]} E${+m[2]}` : (e || ""); };
export const onde = (s) => !s.aparelho ? (s.app || "Aparelho não informado")
  : s.aparelho === "Navegador" ? `${s.app} no navegador` : s.app ? `${s.aparelho}, com ${s.app}` : s.aparelho;
export const modo = (m) => ({ "direto": "Direto", "áudio convertido": "Convertendo o áudio", "convertendo vídeo": "Convertendo o vídeo", "só o formato": "Trocando só o formato" })[m] || m || "Não informado";
/** posição em h:mm:ss */
export const relogio = (s) => { s = Math.max(0, Math.floor(s)); const p = (x) => String(x).padStart(2, "0"), hh = Math.floor(s / 3600);
  return hh ? `${hh}:${p(Math.floor(s / 60) % 60)}:${p(s % 60)}` : `${Math.floor(s / 60)}:${p(s % 60)}`; };
const casas = (x, q) => x.toLocaleString("pt-BR", { maximumFractionDigits: q });
export const mb = (b) => b == null ? null : b >= 1e6 ? `${casas(b / 1e6, b < 1e7 ? 1 : 0)} Mb/s` : `${Math.round(b / 1000)} kb/s`;
export const gb = (b) => b == null ? null : b >= 1e9 ? `${casas(b / 1e9, 1)} GB` : `${Math.round(b / 1e6)} MB`;
/** parte do processador da máquina, em %. fino = com uma casa, para o gráfico, onde a diferença pequena importa.
    Servidor ligado nunca é zero: "menos de" evita o número pulando entre 0% e 1% */
export const uso = (nucleos, total, fino) => {
  if (nucleos == null || !total) return "medindo";
  const p = 100 * nucleos / total, minimo = fino ? 0.1 : 1;
  return p < minimo ? `menos de ${casas(minimo, 1)}%` : `${casas(p, fino && p < 10 ? 1 : 0)}%`;
};
export const pct = (s) => s.pct == null ? "" : `${s.aprox ? "≈ " : ""}${s.pct}%`;

// Episódios seguidos da mesma obra viram uma linha só (5 episódios de uma vez viram "T1 E3 a E7"), na ordem recebida.
export function agrupar(sessoes) {
  const r = [], ultimo = {};
  for (const s of sessoes) {
    const g = ultimo[s.quem], dia = iso(s.inicio);
    if (g && g.obra === s.obra && g.dia === dia) {
      g.vezes++; g.min += s.min; g.inicio = Math.min(g.inicio, s.inicio); g.fim = Math.max(g.fim, s.fim);
      if (s.ep) g.eps.add(s.ep);
      g.sessoes.push(s);
    } else r.push(ultimo[s.quem] = { ...s, dia, vezes: 1, eps: new Set(s.ep ? [s.ep] : []), sessoes: [s] });
  }
  return r;
}
/** blocos da linha do tempo: junta só o que foi seguido (até 15 min de intervalo), para o vazio aparecer como vazio */
export function blocos(sessoes) {
  const r = [];
  for (const s of sessoes.slice().sort((a, b) => a.inicio - b.inicio)) {
    const g = r.at(-1);
    if (g && g.quem === s.quem && g.obra === s.obra && s.inicio - g.fim <= 900) { g.vezes++; g.min += s.min; g.fim = Math.max(g.fim, s.fim); if (s.ep) g.eps.add(s.ep); }
    else r.push({ ...s, vezes: 1, eps: new Set(s.ep ? [s.ep] : []) });
  }
  return r;
}
export const oque = (g) => g.eps.size > 1 ? plural(g.eps.size, "episódio", "episódios") : ep(g.ep);

// ---- imagem: sem capa ou com falha, fica o nome da obra (as obras removidas da biblioteca não têm capa)
export function arte(tipo, id, larg, nome, classe = "") {
  const cx = h("span.arte", { class: `${tipo} ${classe}` });
  const sem = () => { cx.classList.add("sem"); cx.replaceChildren(h("span", { "aria-hidden": "true" }, nome)); };
  if (!id) { sem(); return cx; }
  const i = h("img", { src: `/${tipo}/${id}?l=${larg}`, alt: "", decoding: "async", loading: "lazy" });
  i.addEventListener("error", sem);
  cx.append(i);
  return cx;
}

// ---- dica ao apontar, tocar ou focar
const dica = h("div.dica", { role: "status" });
function mostrar(ev) {
  const a = ev.target.closest?.("[data-dica]");
  if (!a) { dica.remove(); return; }
  dica.textContent = a.dataset.dica;
  document.body.append(dica);
  const r = a.getBoundingClientRect(), l = dica.offsetWidth;
  dica.style.left = Math.max(8, Math.min(innerWidth - l - 8, r.left + r.width / 2 - l / 2)) + "px";
  const cima = r.top - dica.offsetHeight - 8;
  dica.style.top = (cima > 4 ? cima : r.bottom + 8) + "px";
}
addEventListener("pointerover", mostrar); addEventListener("click", mostrar); addEventListener("focusin", mostrar);
addEventListener("scroll", () => dica.remove(), { passive: true, capture: true });

// ---- rotas
const TELAS = [["agora", "Agora"], ["hoje", "Hoje"], ["historico", "Histórico"], ["numeros", "Números"]];
const MAIS = [["mapa", "Mapa"], ["servidor", "Servidor"], ["nunca", "Nunca vistos"], ["lugares", "Dois lugares"], ["aparelhos", "Ajustes"]];
const parte = (hash = location.hash) => { const [t, q] = hash.slice(1).split("?"); return [t, Object.fromEntries(new URLSearchParams(q))]; };
export const link = (t, q) => `#${t}` + (q ? "?" + new URLSearchParams(Object.entries(q).filter(([, v]) => v != null && v !== "")) : "");

/** no celular as três últimas ficam atrás de "Mais"; no computador aparecem todas */
export function menu() {
  const ir = ([t, nome]) => h("a", { href: "#" + t, "data-tela": t }, nome);
  const novo = "popover" in HTMLElement.prototype;      // Chrome 114, Safari 17 e Firefox 125 em diante; antes deles, o menu abre e fecha por aqui
  const mais = h("div.maisTelas", { id: "mais", popover: novo && "auto", class: novo ? "" : "fechado" }, MAIS.map(ir));
  const abre = h("button", { type: "button", popovertarget: novo && "mais", id: "abreMais" }, "Mais");
  if (novo) mais.addEventListener("click", (e) => { if (e.target.closest("a") && mais.matches(":popover-open")) mais.hidePopover(); });
  else document.addEventListener("click", (e) => abre.setAttribute("aria-expanded", !mais.classList.toggle("fechado", !abre.contains(e.target) || !mais.classList.contains("fechado"))));
  return h("nav.menu", { "aria-label": "Telas" }, TELAS.map(ir), abre, mais);
}

/** aviso de leitura: velha, sem resposta ou retrato de um instante passado */
export function leitura(d) {
  if (!d) return "Sem resposta do servidor. Tentando de novo.";
  if (d.remontado) return `Retrato real de ${diaCurto(d.agora)}, às ${hora(d.agora)}. Progresso e cidade são estimados.`;
  if (d.atraso == null) return "Esperando a primeira leitura do servidor. Se passar de um minuto, rode servidor.py --conferir para ver o motivo.";
  if (!d.vivo) return `Última leitura há ${dur(d.atraso / 60)}. A lista pode estar velha.`;
  const ruins = (d.cegas || []).filter((s) => s.chave), mudos = (d.cegas || []).filter((s) => !s.chave);
  return [ruins.length && `A chave de ${ruins.map((s) => s.nome).join(" e ")} não funcionou. Rode servidor.py --conferir para ver o motivo.`,
    mudos.length && `Sem resposta de ${mudos.map((s) => `${s.nome} há ${dur(Math.max(1, (d.agora - s.desde) / 60))}`).join(" e ")}. Quem estava lá pode ter saído.`].filter(Boolean).join(" ");
}

const ORDEM = [...TELAS, ...MAIS].map(([t]) => t);
/** abre de novo a tela atual com dado novo, sem animação e sem rolar */
export const refazer = () => dispatchEvent(new Event("refaz"));

/**
 * telas = {agora(q, aoSair), ...}: cada uma é async e devolve os nós. `aoSair(f)` guarda o que desligar ao trocar de tela.
 * antes = {agora: (q) => [[rota, parâmetros]], ...}: o que cada tela pede, para buscar antes do toque.
 * A tela antiga continua viva até a nova estar pronta. `abrir` calado (sem animação): "mudou" = chegou dado novo por trás,
 * "volta" = o painel voltou a aparecer, "forca" = refazer().
 */
export function iniciar(telas, alvo, antes = {}) {
  let vez = 0, sair = [], tenta, junta, noAr, ultimo, tocou, abrindo, pendente, aqui, volta = 0;
  const lugares = new Map(); // onde cada página visitada estava rolada: voltar devolve o lugar
  const marca = () => { aqui = history.state?.n; if (!aqui) history.replaceState({ n: aqui = `${Date.now()}.${Math.random()}` }, ""); };
  history.scrollRestoration = "manual";
  marca();
  const aquece = (t, q = {}) => { if (!EM) for (const [r, p] of antes[t]?.(q) || []) if (idade(chave(r, p)) > FRESCO) busca(chave(r, p)).catch(() => {}); };

  async function abrir(calado) {
    if (calado && abrindo) { if (calado !== "mudou" || !pendente) pendente = calado; return; }
    let [t, q] = parte();
    if (!telas[t]) t = "agora";
    if (calado === "mudou" && (t === "agora" || tocou || scrollY > 40)) return; // quem está mexendo não perde o lugar
    const minha = ++vez, minhas = [], larga = () => { for (const f of minhas.splice(0)) f(); };
    clearTimeout(tenta);
    if (!calado) {
      abrindo = true; pendente = null; lidas.clear();
      delete alvo.dataset.pronto; alvo.dataset.carregando = "";
      for (const a of document.querySelectorAll("a[data-tela]"))
        a.dataset.tela === t ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current");
      document.getElementById("abreMais")?.classList.toggle("aqui", MAIS.some(([x]) => x === t));
    }
    let nos, erro;
    try { nos = [await telas[t](q, (f) => minhas.push(f))].flat(Infinity).filter(Boolean); } catch (e) { erro = e; }
    if (minha !== vez) return larga();
    if (erro) {
      larga();
      console.error(erro);
      if (calado === "mudou") return;
      nos = [h("p.aviso", { role: "alert" }, leitura(null))];
      tenta = setTimeout(abrir, 10000, calado);
    }
    const retrato = nos.map((x) => x.outerHTML ?? x.textContent).join("");
    if (calado && calado !== "forca" && retrato === ultimo) return larga();
    const primeira = !noAr, anima = !calado && !primeira && !matchMedia("(prefers-reduced-motion:reduce)").matches;
    const troca = () => {
      if (minha !== vez) return larga(); // outra tela foi pedida antes desta entrar
      const velhas = sair, i = ORDEM.indexOf(noAr), j = ORDEM.indexOf(t);
      sair = minhas; ultimo = retrato; noAr = t; tocou = false;
      document.body.dataset.tela = t;
      document.documentElement.dataset.rumo = j > i ? "frente" : j < i ? "volta" : "mesma";
      alvo.replaceChildren(...nos);
      for (const f of velhas) f();
      if (!calado) { scrollTo(0, volta); abrindo = false; }
      erro ? alvo.dataset.erro = "1" : delete alvo.dataset.erro;
      delete alvo.dataset.carregando;
      alvo.dataset.pronto = t;
      if (pendente) { setTimeout(abrir, 0, pendente); pendente = null; }
    };
    if (anima && document.startViewTransition) {
      const v = document.startViewTransition(troca);
      for (const p of [v.ready, v.finished, v.updateCallbackDone]) p.catch(() => {}); // pulada (aba escondida, outra troca): a tela já entrou
    } else {
      troca();
      if (anima) { alvo.classList.remove("entra"); void alvo.offsetWidth; alvo.classList.add("entra"); }
    }
    if (primeira && !navigator.connection?.saveData) // com a primeira tela pronta, adianta as outras (menos "nunca", que é pesada)
      (window.requestIdleCallback || ((f) => setTimeout(f, 600)))(() => { for (const x of ORDEM) if (x !== "nunca" && x !== t) aquece(x); });
  }

  aoMudar = (k) => { if (lidas.has(k)) { clearTimeout(junta); junta = setTimeout(abrir, 60, "mudou"); } };
  for (const ev of ["pointerdown", "keydown", "input"]) alvo.addEventListener(ev, () => { tocou = true; }, { passive: true });
  const adianta = (so) => (e) => { const a = e.target.closest?.(so); if (a) aquece(...parte(a.hash)); };
  addEventListener("pointerdown", adianta('a[href^="#"]'), { passive: true });
  addEventListener("pointerover", adianta("a[data-tela]"), { passive: true });
  addEventListener("hashchange", () => {
    if (!abrindo) lugares.set(aqui, scrollY);
    marca();
    volta = lugares.get(aqui) || 0;
    abrir();
  });
  addEventListener("refaz", () => abrir("forca"));
  addEventListener("visibilitychange", () => { if (!document.hidden && ["hoje", "numeros"].includes(parte()[0])) { guarda.clear(); abrir("volta"); } });
  abrir();
}

// ---- mais de um servidor na configuração. Com um só a lista vem vazia e nada disto aparece
/** o servidor de uma sessão. O que não tem nome na lista (Stremio) é lido junto com o primeiro */
export const dono = (g, servidores) => servidores.find(s => s.servico === g.servico) || servidores[0];
export const noServidor = (g, servidor, servidores) => !servidor || !servidores?.some(s => s.servico === servidor) || dono(g, servidores).servico === servidor;
export const servidores = async () => dado?.servidores || (await api("agora")).servidores || [];
/** "Todos", "Casa", "Praia"…, para o Hoje, o Histórico e os Números */
export const filtro = (tela, q, l) => l.length > 1 && h("div.periodos.servidores", { role: "group", "aria-label": "Servidor" }, [{ nome: "Todos" }, ...l].map(s =>
  h("a", { href: link(tela, { ...q, servidor: s.servico }), "aria-current": (q.servidor || "") === (s.servico || "") ? "true" : null }, s.nome)));

/** seletor de dia do Hoje */
export function dias(data, agora, servidor) {
  const hoje = iso(agora), ontem = desloca(hoje, -1);
  const nome = data === hoje ? "Hoje" : data === ontem ? "Ontem" : diaLongo(doIso(data));
  return h("div.dias", null,
    h("a.passo", { href: link("hoje", { data: desloca(data, -1), servidor }), "aria-label": "Dia anterior" }, "‹"),
    h("span.nomeDia", null, nome),
    data < hoje ? h("a.passo", { href: link("hoje", { data: desloca(data, 1), servidor }), "aria-label": "Dia seguinte" }, "›")
      : h("span.passo.fim", { "aria-hidden": "true" }, "›"));
}
export const periodos = (q, rota = "numeros") => h("div.periodos", { role: "group", "aria-label": "Período" },
  [["7", "7 dias"], ["30", "30 dias"], ["0", "Tudo"]].map(([v, t]) =>
    h("a", { href: link(rota, { ...q, dias: v }), "aria-current": (q.dias || "30") === v ? "true" : null }, t)));

/** sessões agrupadas por dia, a mais nova primeiro: [[dia, grupos]] */
export function porDia(sessoes) {
  const m = new Map();
  for (const g of agrupar(sessoes)) m.set(g.dia, [...(m.get(g.dia) || []), g]);
  return [...m].map(([d, l]) => [d, l.sort((a, b) => b.inicio - a.inicio)]);
}
/** lista de sessões com "Ver mais": pinta(sessoes) devolve nós */
export function comMais(d, q, pinta) {
  const cx = h("div.sessoes"); let todas = d.sessoes, mais = d.temMais;
  const botao = h("button.mais", { type: "button", onclick: async () => {
    botao.disabled = true;
    try { const r = await api("historico", { ...q, antes: todas.at(-1).fim, antesId: todas.at(-1).id, limite: 200 }); todas = todas.concat(r.sessoes); mais = r.temMais; desenha(); }
    catch { botao.textContent = "Não carregou. Tentar de novo"; }
    botao.disabled = false;
  } }, "Ver mais antigas");
  // enquanto houver mais, o dia mais antigo carregado pode estar pela metade: só aparece quando completar
  const inteiros = () => { const d = iso(todas.at(-1).inicio), l = todas.filter(s => iso(s.inicio) !== d); return mais && l.length ? l : todas; };
  const desenha = () => cx.replaceChildren(...[pinta(inteiros()), mais ? botao : null].flat(Infinity).filter(Boolean));
  desenha();
  return cx;
}

/** gráfico de barras por dia em SVG-livre: colunas de div com dica; `alto` = maior valor */
export function colunas(dias, classe = "") {
  const alto = Math.max(1, ...dias.map(d => d.min)), passo = Math.ceil(dias.length / (innerWidth < 600 ? 4 : 8));
  return h("div.colunas", { class: classe, role: "img", "aria-label": `Horas assistidas por dia, de ${diaCurto(doIso(dias[0].data))} a ${diaCurto(doIso(dias.at(-1).data))}. Maior dia: ${dur(alto)}.` },
    dias.map((d, i) => h("div.col", { "data-dica": `${diaLongo(doIso(d.data))}: ${dur(d.min)}, ${plural(d.pessoas, "pessoa", "pessoas")}, pico de ${d.pico}` },
      h("i", { style: { height: `${100 * d.min / alto}%` }, class: d.min === alto ? "maior" : "" }), d.min === alto ? h("b", null, dur(alto)) : null,
      (dias.length - 1 - i) % passo === 0 ? h("small", null, diaCurto(doIso(d.data))) : null)));
}
/** dia da semana × hora; passos 0–5 de uma matiz só */
export function calor(sem) {
  const alto = Math.max(1, ...sem.flat());
  return h("div.calor", { role: "img", "aria-label": "Minutos assistidos por dia da semana e hora" },
    h("span"), Array.from({ length: 24 }, (_, x) => h("small", null, x % 6 === 0 ? `${x}h` : "")),
    sem.map((l, i) => [h("small.dia", null, DIAS3[i]), l.map((v, x) =>
      h("i", { class: "p" + (v ? Math.max(1, Math.ceil(5 * v / alto)) : 0), "data-dica": `${DIAS[i]}, das ${x}h às ${x + 1}h: ${dur(v)}` }))]));
}
export const tabela = (d) => h("details.tabela", null, h("summary", null, "Ver os dias em tabela"),
  h("table", null, h("thead", null, h("tr", null, ["Dia", "Tempo", "Pessoas", "Pico"].map(t => h("th", null, t)))),
    h("tbody", null, d.dias.slice().reverse().map(x => h("tr", null, h("td", null, diaCurto(doIso(x.data))), h("td", null, dur(x.min)), h("td", null, x.pessoas), h("td", null, x.pico))))));
