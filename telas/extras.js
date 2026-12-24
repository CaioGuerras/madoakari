// As telas que o desenho escolhido não tinha: servidor, nunca vistos e ajustes.
import * as C from "./comum.js?v={{V}}";
const { h } = C;
const cab = (t, ...x) => h("div.cab", null, h("h1", null, t), ...x);

// ---- servidor: quanto trabalha e por quê
const fatos = (l) => h("dl.fatos.linha", null, l.map(([k, v, x]) => h("div", null, h("dt", null, k), h("dd", null, h("b", null, v), h("span", null, x)))));
const agoraServidor = (d) => {
  const c = d.carga, tocando = d.gente.filter(g => !g.pausado), banda = tocando.reduce((t, g) => t + (g.banda || 0), 0), sem = tocando.filter(g => !g.banda).length;
  if (!c) return h("p.soma", null, "Ainda sem leitura do servidor.");
  const l = d.servidores || [], nome = l.length ? `servidor ${l[0].nome}` : c.programa || "Jellyfin", grande = (n) => C.uso(n, c.total).replace("menos de", "<");      // em letra grande, "menos de 1%" parte em duas linhas
  const saindo = ["Banda", C.mb(banda) || "0", `estimada, para ${C.plural(tocando.length, "tela", "telas")}${l.length ? ` em ${l.length} servidores` : ""}${sem ? `; ${sem} sem dado` : ""}`];
  if (c.ligado === false) return [h("p.aviso", null, `O ${nome} está fora do ar.`), l.length > 0 && fatos([saindo])];
  if (!c.ligado) return [fatos([saindo]), h("p.nota", null, `Processador e memória ficam sem medida: o ${nome} não aparece nesta máquina.`)];
  return [fatos([["Processador", grande(c.nucleos), `usado pelo ${nome} e suas conversões`], ["Conversão", c.processos ? grande(c.nucleosConversao) : "0%", `do processador, em ${C.plural(c.processos || 0, "processo", "processos")}`],
    ["Memória", C.gb(c.memoria) || "não informada", `do ${nome} e das conversões`], saindo]),
    c.maquina != null && h("p.nota", null, `A máquina inteira${d.dividida ? ", dividida com outros clientes," : ""} está em ${c.maquina}% da capacidade.`)];
};
/** 24 h em passos de 10 min. partes = [[campo, classe]] empilhadas de baixo para cima; sem leitura fica vazio */
function perfil(serie, partes, alto, rotulo, dica, topo) {
  return h("div.perfil", { role: "img", "aria-label": rotulo }, h("b.teto", null, topo), h("div.trilha", null, serie.map(p => partes[0][0](p) == null
    ? h("span.vago", { "data-dica": `${C.hora(p.t)}: sem leitura` })
    : h("span", { "data-dica": `${C.hora(p.t)}: ${dica(p)}` }, partes.map(([campo, classe]) => h("i", { class: classe, style: { height: `${100 * Math.max(0, campo(p)) / alto}%` } }))))),
    h("div.eixo", null, serie.map((p, i) => i % 36 === 0 && h("small", { style: i > serie.length - 18 ? { right: "0" } : { left: `${100 * i / serie.length}%` } }, C.hora(p.t)))));
}
const maior = (l, f) => Math.max(0, ...l.map(f).filter(v => v != null));
export async function servidor(q, aoSair) {
  const [d, l] = await Promise.all([C.api("servidor"), C.servidores()]), s = d.serie, lidos = s.filter(p => p.nucleos != null).length, minutos = s.filter(p => p.banda != null).length;
  const vivo = h("div"), topo = maior(s, p => p.nucleos), banda = maior(s, p => p.banda);
  await new Promise((ok, falha) => aoSair(C.aoVivo((a) => { vivo.replaceChildren(...[agoraServidor(a)].flat().filter(Boolean)); ok(); }, falha)));
  const vezes = d.motivos[0]?.vezes || 1, pc = (n) => C.uso(n, d.total, true);
  return [cab("Servidor"), vivo,
    (lidos > 0 || !minutos) && h("section", null, h("h3", null, "Processador nas últimas 24 horas"), lidos < 2 ? h("p.soma", null, "As leituras começaram agora. O gráfico aparece em alguns minutos.") : [
      h("p.legenda", null, h("i.conversao"), "Conversão", h("i.resto"), `Resto do ${l.length ? `servidor ${l[0].nome}` : d.programa}`),
      perfil(s, [[p => p.nucleos == null ? null : p.nucleos - (p.conversao || 0), "resto"], [p => p.conversao || 0, "conversao"]], topo || 1, `Uso do processador nas últimas 24 horas. Maior valor: ${pc(topo)}.`,
        p => `${pc(p.nucleos)} do processador, ${p.conversao ? pc(p.conversao) : "0%"} em conversão, ${C.plural(p.gente || 0, "tela", "telas")}`, pc(topo))]),
    minutos > 1 && h("section", null, h("h3", null, "Banda estimada nas últimas 24 horas"), banda
      ? perfil(s, [[p => p.banda, "resto"]], banda, `Banda estimada nas últimas 24 horas. Maior valor: ${C.mb(banda)}.`, p => `${C.mb(p.banda || 0)}, ${C.plural(p.gente || 0, "tela", "telas")}`, C.mb(banda))
      : h("p.soma", null, "Ninguém assistiu desde que as leituras começaram.")),
    h("div.duas", null,
      h("section", null, h("h3", null, "Por que o servidor converte"), d.motivos.length ? [h("ol.ranque.motivos", null, d.motivos.map(m => h("li", null, h("div", null, h("span.nome", null, m.motivo ? maiuscula(m.motivo) : "Motivo não informado"),
        h("span.val", null, C.plural(m.vezes, "vez", "vezes")), h("span.barra", { "aria-hidden": "true" }, h("i", { style: { width: `${100 * m.vezes / vezes}%` } })), h("small", null, C.lista(m.apps))))))] : h("p.soma", null, "Nenhuma conversão registrada até agora."),
        d.desde && h("p.nota", null, `Contado desde ${C.diaCurto(d.desde)}. Antes disso o motivo não era guardado.`)),
      d.ultimas.length > 0 && h("section", null, h("h3", null, "Últimas conversões"), d.ultimas.map(u => h("div.item", null, h("div", null, h("p.obra", null, [u.obra, C.ep(u.ep)].filter(Boolean).join(", ")),
        h("p", null, `${u.quem}, ${C.onde(u)}`), h("p.conv", null, `${[u.video && "vídeo", u.audio && "áudio"].filter(Boolean).join(" e ") || "só o formato"}: ${u.motivos?.length ? C.lista(u.motivos) : "motivo não informado"}`)), h("div.val", null, h("time", null, C.quando(u.quando, d.agora)))))))];
}
const maiuscula = (t) => t[0].toUpperCase() + t.slice(1);

// ---- nunca vistos: o que está guardado e ninguém abriu
export async function nunca(q) {
  const d = await C.api("nunca"), tipo = q.tipo || "", velho = q.ordem === "antigos";
  if (!d.lido) return [cab("Nunca vistos"), h("p.soma", null, "A biblioteca ainda está sendo lida. Volte em alguns minutos.")];
  const so = (t) => d.obras.filter(o => o.tipo === t).length, filmes = so("filme"), series = so("série");
  const l = d.obras.filter(o => !tipo || o.tipo === tipo); if (velho) l.reverse();
  const ir = (campo, v, t) => h("a", { href: C.link("nunca", { ...q, [campo]: v }), "aria-current": (q[campo] || "") === v ? "true" : null }, t);
  const ul = h("ol.cartazes"), botao = h("button.mais", { type: "button", onclick: () => poe() }, "Ver mais");
  let ate = 0;
  const poe = () => { ul.append(...l.slice(ate, ate += 60).map(o => h("li", null, C.arte("capa", o.capa, 240, o.nome), h("span.nome", null, o.nome), h("span.val", null, o.desde ? `desde ${mes(o.desde)}` : "data não informada")))); botao.hidden = ate >= l.length; };
  poe();
  return [cab("Nunca vistos", h("p.soma", null, `${C.n(filmes)} de ${C.plural(d.filmes, "filme", "filmes")} e ${C.n(series)} de ${C.plural(d.series, "série", "séries")} que ninguém abriu, em nenhuma conta.`)),
    h("div.filtros", null, h("div.periodos", { role: "group", "aria-label": "Tipo" }, ir("tipo", "", "Tudo"), ir("tipo", "filme", "Filmes"), ir("tipo", "série", "Séries")),
      h("div.periodos", { role: "group", "aria-label": "Ordem" }, ir("ordem", "", "Mais novos"), ir("ordem", "antigos", "Mais antigos"))),
    l.length ? ul : h("p.soma", null, "Tudo aqui já foi aberto por alguém."), botao, h("p.nota", null, `Biblioteca lida ${C.quando(d.lido, Date.now() / 1000)}. "Desde" é quando entrou no servidor.`)];
}
const mes = (ts) => new Intl.DateTimeFormat("pt-BR", { timeZone: C.TZ, month: "short", year: "numeric" }).format(ts * 1000).replace(".", "").replace(" de ", " ");

// ---- dois lugares: a mesma conta tocando em cidades distantes ao mesmo tempo
/** linha da tela Agora; leva aos casos anotados */
export const sinal = (l) => h("a.faixa.sinal", { href: "#lugares" }, h("span", null, h("b", null, l.quem), `: ${C.lista(l.cidades)} ao mesmo tempo, há ${C.dur(l.min)}. Possível conta compartilhada.`));
export async function lugares() {
  const d = await C.api("lugares"), vezes = d.contas[0]?.vezes || 1;
  const nota = [h("p.nota", null, "A cidade vem do endereço de internet e pode errar com 4G ou VPN. Família também pode dividir a mesma conta. O painel só mostra: não bloqueia nem avisa a pessoa."),
    h("p.nota", null, `Entra aqui quem ficou pelo menos 10 minutos tocando em cidades a mais de 60 km uma da outra.${d.desde ? ` Contado desde ${C.diaCurto(d.desde)}.` : ""}`)];
  if (!d.casos.length) return [cab("Em dois lugares", h("p.soma", null, "Nenhum caso até agora.")), nota];
  return [cab("Em dois lugares", h("p.soma", null, "A mesma conta tocando em cidades distantes ao mesmo tempo.")), h("div.duas", null,
    h("section", null, h("h3", null, "Vezes por conta"), h("ol.ranque", null, d.contas.map(p => h("li", null, h("a", { href: C.link("historico", { pessoa: p.quem }) }, h("span.nome", null, p.quem),
      h("span.val", null, C.plural(p.vezes, "vez", "vezes")), h("span.barra", { "aria-hidden": "true" }, h("i", { style: { width: `${100 * p.vezes / vezes}%` } })), h("small", null, `${C.dur(p.min)} no total`))))), nota),
    h("section", null, h("h3", null, "Casos"), d.casos.map(l => h("div.item.caso", null, h("div", null, h("p.obra", null, `${l.quem}: ${C.lista(l.cidades)}`),
      l.pontos.map(p => h("p", null, `${p.cidade}: ${p.obra}, ${C.onde(p)}`))), h("div.val", null, C.dur(l.min), h("time", null, l.vivo ? "agora" : C.quando(l.desde, d.agora)))))))];
}

// ---- ajustes: avisos no Telegram e quem entra no painel
const TIPOS = [["comecou", "Alguém começou a assistir", "Um por pessoa. Outro só depois de 30 minutos parada."], ["terminou", "Alguém terminou", "Sai 30 minutos depois do fim."],
  ["recorde", "Recorde de pessoas ao mesmo tempo"], ["convertendo", "Vídeo convertendo", "O servidor está refazendo o vídeo para o aparelho."], ["aparelho", "Aparelho novo", "A pessoa abriu em um aparelho que nunca usou."]];
const NAO_SAIU = { fila: "ainda não saiu", perdido: "não chegou ao Telegram" };

function avisos(d) {
  const falha = h("p.aviso", { role: "status", hidden: true });
  const mudar = async (corpo, perto) => { // a resposta traz tudo de novo; o erro aparece junto do que foi tocado
    falha.hidden = true;
    try { d = await C.enviar("avisos", corpo); return true; } catch (e) { perto.after(falha); falha.hidden = false; falha.textContent = `Não mudou. ${maiuscula(e.message.replace("pedido inválido: ", ""))}.`; return false; }
  };
  const chave = (nome, texto, valor, corpo, depois) => {
    const b = h("button.chave", { type: "button", role: "switch", "aria-checked": String(valor), onclick: async () => {
      if (b.getAttribute("aria-busy")) return;
      const novo = b.getAttribute("aria-checked") !== "true";
      b.setAttribute("aria-busy", "true");
      if (await mudar(corpo(novo), b)) { b.setAttribute("aria-checked", String(novo)); depois?.(novo); }
      b.removeAttribute("aria-busy");
    } }, h("span", null, h("b", null, nome), texto && h("small", null, texto)), h("i"));
    return b;
  };
  const horas = h("div.horas"), faixa = () => {
    horas.hidden = !d.silencio;
    if (!d.silencio) return;
    const campo = (k) => h("input", { type: "time", required: true, value: d.silencio[k], onchange: async (e) => {
      if (e.target.value && !await mudar({ silencio: { ...d.silencio, [k]: e.target.value } }, horas)) e.target.value = d.silencio[k];
    } });
    horas.replaceChildren(h("label", null, "Das ", campo("de")), h("label", null, "até ", campo("ate")));
  };
  faixa();
  const resto = h("div.duas", { class: d.ligado ? "" : "parado" },
    h("div", null, h("section", null, h("h3", null, "O que avisar"), TIPOS.map(([t, nome, texto]) => chave(nome, texto, d.tipos[t], avisar => ({ tipo: t, avisar }))),
      chave("Silêncio por horário", "O que acontecer nesse intervalo não vira aviso, nem depois.", !!d.silencio, v => ({ silencio: v ? { de: "23:00", ate: "07:00" } : null }), faixa), horas),
    h("section", null, h("h3", null, "Últimos avisos"), d.ultimos.length ? d.ultimos.map(a => h("div.item", null, h("div", null, h("p", null, a.texto), h("p", { class: a.estado === "perdido" ? "conv" : "" }, [C.quando(a.quando, d.agora), NAO_SAIU[a.estado]].filter(Boolean).join(", ")))))
      : h("p.soma", null, "Nenhum aviso saiu ainda."))),
    h("section", null, h("h3", null, "De quem avisar"), d.pessoas.length ? d.pessoas.map(p => chave(p.nome, "", p.avisar, avisar => ({ pessoa: p.nome, avisar }))) : h("p.soma", null, "Ninguém assistiu ainda.")));
  if (!d.canal) return [h("section", null, h("h3", null, "Avisos no Telegram"), h("p.soma", null, "Falta dizer para onde mandar. Preencha “telegram” no config.json e ligue o painel de novo."))];
  return [h("section.duas", null, chave("Avisos no Telegram", "Chegam sem som.", d.ligado, ligado => ({ ligado }), v => resto.classList.toggle("parado", !v))), resto];
}

export async function aparelhos() {
  const [d, av] = await Promise.all([C.api("conta"), C.api("avisos")]), agora = Date.now() / 1000, recado = h("p.aviso", { role: "status", hidden: true });
  const diz = (t) => { recado.textContent = t; recado.hidden = !t; };
  const tirar = (rota, corpo, texto, certeza) => { // dois toques: o primeiro só pergunta
    let certo, volta;
    const b = h("button.mais", { type: "button", onclick: async () => {
      if (!certo) { certo = true; b.textContent = certeza; b.classList.add("certeza"); volta = setTimeout(() => { certo = false; b.textContent = texto; b.classList.remove("certeza"); }, 5000); return; }
      clearTimeout(volta); b.disabled = true;
      try { await C.enviar(rota, corpo); C.refazer(); } catch (e) { diz(maiuscula(e.message)); b.disabled = certo = false; b.textContent = texto; b.classList.remove("certeza"); }
    } }, texto);
    return b;
  };
  const linha = (nome, texto, botao) => h("div.item", null, h("div", null, h("p.obra", null, nome), h("p", null, texto)), botao);
  const convite = h("div.convite");
  const chamar = h("button.mais.forte", { type: "button", onclick: async () => {
    try {
      const c = await C.enviar("convite"), campo = h("input", { type: "text", readonly: true, value: c.link, "aria-label": "Link do convite", onfocus: (e) => e.target.select() });
      const copiar = h("button.mais", { type: "button", onclick: async () => { try { await navigator.clipboard.writeText(c.link); copiar.textContent = "Copiado"; } catch { campo.focus(); } } }, "Copiar link");
      convite.replaceChildren(h("p", null, `Abra este link no outro aparelho. Vale por ${c.minutos} minutos e só uma vez.`), campo, copiar);
    } catch (e) { diz(maiuscula(e.message)); }
  } }, "Adicionar outro aparelho");
  const campo = (nome, atrib) => { const i = h("input", { required: true, ...atrib }); return [h("label", null, nome, i), i]; };
  const [lUsuario, usuario] = campo("Usuário", { type: "text", autocomplete: "username", autocapitalize: "none", spellcheck: "false", maxlength: 60, value: d.senha?.nome || "" });
  const [lNova, nova] = campo("Senha nova", { type: "password", autocomplete: "new-password", minlength: 8, maxlength: 200 });
  const falha = h("p.recado.conv", { role: "status" }), salvar = h("button.mais.forte", { type: "submit" }, d.senha ? "Salvar a senha nova" : "Criar senha");
  const ver = h("button.mais", { type: "button", "aria-pressed": "false", onclick: () => { const v = nova.type === "password"; nova.type = v ? "text" : "password"; ver.setAttribute("aria-pressed", v); ver.textContent = v ? "Esconder" : "Mostrar"; } }, "Mostrar");
  const forma = h("form.acoes", { hidden: !!d.senha, onsubmit: async (e) => {
    e.preventDefault(); salvar.disabled = true; falha.textContent = "";
    try { await C.enviar("senha", { usuario: usuario.value, senha: nova.value }); C.refazer(); } catch (x) { falha.textContent = maiuscula(x.message); salvar.disabled = false; }
  } }, lUsuario, lNova, h("p.nota", null, "Pelo menos 8 letras ou números. O painel fica aberto na internet: use uma senha forte."), h("div.botoes", null, salvar, ver), falha);
  const trocar = h("button.mais", { type: "button", onclick: () => { forma.hidden = false; trocar.remove(); nova.focus(); } }, "Trocar usuário ou senha");
  const senha = h("div.senha", null, h("h3", null, "Usuário e senha"), d.senha
    ? [linha(d.senha.nome, `Criada em ${C.diaCurto(d.senha.criada)}, ${d.senha.usada ? `usada ${C.quando(d.senha.usada, agora)}` : "ainda não usada"}`, tirar("senha", { tirar: true }, "Remover", "Remover mesmo")), trocar]
    : h("p.soma", null, "Ainda não há senha. Com ela você entra em qualquer computador, sem passkey."), forma);
  return [cab("Ajustes"), avisos(av), recado,
    h("div.duas", null,
      h("section", null, h("h3", null, "Passkeys"), h("p.soma.antes", null, "Entram sem senha, com o dedo, o rosto ou o PIN do aparelho."), d.passkeys.length ? d.passkeys.map(p => linha(p.nome, `Criada em ${C.diaCurto(p.criada)}, ${p.usada ? `usada ${C.quando(p.usada, agora)}` : "ainda não usada"}`, tirar("remover", { id: p.id }, "Remover", "Remover mesmo"))) : h("p.soma", null, "Nenhuma passkey cadastrada."), chamar, convite, senha),
      h("section", null, h("h3", null, "Onde está aberto"), d.sessoes.length ? d.sessoes.map(s => linha(s.aparelho, [s.atual ? "Este aparelho" : `Visto ${C.quando(s.visto, agora)}`, s.senha && "entrou com a senha"].filter(Boolean).join(", "),
        s.atual ? h("button.mais", { type: "button", onclick: async () => { await C.enviar("sair"); location.reload(); } }, "Sair") : tirar("remover", { id: s.id }, "Encerrar", "Encerrar mesmo"))) : h("p.soma", null, "Nenhuma sessão aberta."))),
    /MadoakariApp\//.test(navigator.userAgent) && h("section", null, h("h3", null, "Aplicativo"), linha(location.host, "É o painel que este app abre.",
      h("button.mais", { type: "button", onclick: () => { location.href = "madoakari://trocar"; } }, "Trocar")))];
}
