// Mandar mensagem na tela e encerrar, em cada janela. O primeiro toque só abre o pedido; nada sai dele.
import * as C from "./comum.js?v={{V}}";
const { h } = C;
const maiuscula = (t) => t[0].toUpperCase() + t.slice(1);

/** os botões de uma janela. `some(texto)` avisa fora dela: ao encerrar, a janela sai da tela */
export function acoes(some) {
  const pedido = h("div"), recado = h("p.recado", { role: "status" }), no = h("div.acoes", { hidden: true }, pedido, recado);
  let g, antes, aberto = false;
  const botao = (texto, classe, onclick) => h("button.mais" + classe, { type: "button", onclick }, texto);
  // no celular a barra de baixo cobre o fim da tela: depois de um toque, rola até a caixa inteira aparecer
  const mostra = () => no.scrollIntoView({ block: "nearest" });
  const fecha = (texto = "", foco = false) => {
    aberto = false; recado.textContent = texto;
    const pode = g.aceita || [];
    pedido.replaceChildren(pode.length ? h("div.botoes", null, pode.includes("mensagem") && botao("Mandar mensagem", "", () => abre("mensagem")),
      pode.includes("encerrar") && botao("Encerrar", "", () => abre("encerrar"))) : h("p.nota", null, g.id.startsWith("px:")
        ? "Encerrar pelo painel exige Plex Pass neste servidor." : "Este aparelho não aceita mensagem nem encerrar pelo painel."));
    if (foco) { pedido.querySelector("button")?.focus(); mostra(); }
  };
  const abre = (tipo) => {
    aberto = true; recado.textContent = "";
    const { quem, obra } = g, msg = tipo === "mensagem";
    const campo = (msg || g.aceita.includes("mensagem") || g.aceita.includes("motivo")) && h("input", { type: "text", maxlength: 200, autocomplete: "off", enterkeyhint: msg ? "send" : "done" });
    const vai = botao(msg ? "Enviar" : "Encerrar agora", msg ? ".forte" : ".certeza", () => manda()), nao = botao("Cancelar", "", () => fecha("", true));
    const manda = async () => {
      const texto = campo ? campo.value.trim() : "";
      if (msg && !texto) { recado.textContent = "Escreva a mensagem."; campo.focus(); mostra(); return; }
      vai.disabled = nao.disabled = true; vai.textContent = msg ? "Enviando" : "Encerrando"; recado.textContent = "";
      try {
        const r = await C.enviar(tipo, { id: g.id, quem, texto });
        if (msg) fecha(`Mensagem enviada para ${quem}. O aparelho não confirma se ela apareceu.`, true);
        else if (r.parou) { fecha(); some(`Encerrado: ${obra}, de ${quem}.`); }
        else fecha("O aparelho não obedeceu e continua tocando.", true);
      } catch (e) {
        vai.disabled = nao.disabled = false; vai.textContent = msg ? "Enviar" : "Encerrar agora"; recado.textContent = maiuscula(e.message) + "."; mostra();
      }
    };
    // Enter envia a mensagem, mas nunca encerra: isso só pelo botão
    pedido.replaceChildren(h("form", { onsubmit: (e) => { e.preventDefault(); if (msg && !vai.disabled) manda(); }, onkeydown: (e) => { if (e.key === "Escape" && !nao.disabled) fecha("", true); } },
      !msg && h("p.pergunta", null, `Encerrar ${obra}, de ${quem}?`),
      campo && h("label", null, msg ? `Mensagem na tela de ${quem}` : "Motivo que aparece na tela, se quiser", campo), h("div.botoes", null, vai, nao)));
    (campo && msg ? campo : nao).focus(); mostra();
  };
  return { no, pinta(novo) {
    g = novo; no.hidden = !g.id; // o instante remontado do histórico não tem sessão para receber nada
    const s = JSON.stringify([g.id, g.aceita]);
    if (s !== antes) { antes = s; if (!aberto) fecha(recado.textContent); }
  } };
}
