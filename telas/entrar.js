// Entrada por passkey ou por usuário e senha, e cadastro por convite (#convite=…). Nada daqui mostra dado de ninguém: esta página abre sem login.
const $ = (s) => document.querySelector(s);
const botao = $("#entrar"), texto = $("#texto"), forma = $("#senha");
const recado = (t) => { $("#recado").textContent = t; };
const b64u = (b) => btoa(String.fromCharCode(...new Uint8Array(b))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
const d64u = (s) => Uint8Array.from(atob(s.replace(/-/g, "+").replace(/_/g, "/")), (c) => c.charCodeAt(0));
let convite = new URLSearchParams(location.hash.slice(1)).get("convite");
if (convite) history.replaceState(null, "", "/"); // o convite não fica no histórico do navegador

const noApp = /MadoakariApp\//.test(navigator.userAgent);
function aparelho() {
  const u = navigator.userAgent;
  if (noApp) return "Android, aplicativo";
  const so = /iPhone/.test(u) ? "iPhone" : /iPad/.test(u) ? "iPad" : /Android/.test(u) ? "Android" : /Windows/.test(u) ? "Windows" : /Mac/.test(u) ? "Mac" : /Linux/.test(u) ? "Linux" : "Aparelho";
  const nav = /Edg\//.test(u) ? "Edge" : /SamsungBrowser/.test(u) ? "Samsung Internet" : /Firefox\//.test(u) ? "Firefox" : /Chrome\//.test(u) ? "Chrome" : /Safari\//.test(u) ? "Safari" : "";
  return nav ? `${so}, ${nav}` : so;
}
async function enviar(rota, corpo = {}) {
  let r;
  try { r = await fetch(rota, { method: "POST", headers: { "X-Painel": "1", "Content-Type": "application/json" }, body: JSON.stringify(corpo) }); }
  catch { throw new Error("Sem conexão com o painel. Confira a internet e tente de novo."); }
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.erro || `O painel respondeu com o erro ${r.status}.`);
  return j;
}
async function entrar() {
  const o = await enviar("/api/entrar/opcoes");
  const c = await navigator.credentials.get({ publicKey: { ...o, challenge: d64u(o.challenge) } });
  await enviar("/api/entrar", { id: c.id, clientDataJSON: b64u(c.response.clientDataJSON), authenticatorData: b64u(c.response.authenticatorData),
    signature: b64u(c.response.signature), aparelho: aparelho() });
}
async function cadastrar() {
  const o = await enviar("/api/cadastro/opcoes", { convite });
  const c = await navigator.credentials.create({ publicKey: { ...o, challenge: d64u(o.challenge), user: { ...o.user, id: d64u(o.user.id) },
    excludeCredentials: o.excludeCredentials.map((x) => ({ ...x, id: d64u(x.id) })) } });
  await enviar("/api/cadastro", { convite, id: c.id, clientDataJSON: b64u(c.response.clientDataJSON), authenticatorData: b64u(c.response.getAuthenticatorData()),
    publicKey: b64u(c.response.getPublicKey()), alg: c.response.getPublicKeyAlgorithm(), aparelho: aparelho() });
}
const ERROS = { NotAllowedError: "Cancelado, ou este aparelho não tem passkey deste painel.", InvalidStateError: "Este aparelho já está cadastrado. Entre com a passkey dele.",
  SecurityError: "Este endereço não é o do painel.", NotSupportedError: "Este aparelho não cria passkey." };

const temPasskey = !!window.PublicKeyCredential;
function modo() {
  texto.hidden = !convite || !temPasskey; forma.hidden = !!convite && temPasskey; botao.hidden = !temPasskey;
  texto.textContent = "Convite para cadastrar este aparelho. A passkey fica guardada nele.";
  botao.textContent = convite ? "Cadastrar este aparelho" : "Entrar com a passkey";
  forma.querySelector("p").textContent = temPasskey ? "Ou com usuário e senha:" : "Entre com usuário e senha:";
  if (convite && !temPasskey) recado(noApp ? "Neste aparelho o app não usa passkey. Entre com usuário e senha." : "Este navegador não usa passkey. Abra no Chrome, Edge, Safari ou Firefox atualizado, ou entre com usuário e senha.");
}
modo();
/** um pedido por vez: trava os botões, mostra o que está acontecendo e abre o painel no fim */
async function tenta(espera, pedido, falhou) {
  const botoes = [botao, forma.querySelector("button")];
  for (const b of botoes) b.disabled = true;
  recado(espera);
  try {
    await pedido();
    recado("Pronto. Abrindo…");
    location.reload();
  } catch (e) {
    recado(ERROS[e.name] || e.message);
    for (const b of botoes) b.disabled = false;
    falhou?.(e);
  }
}
botao.addEventListener("click", () => tenta("Esperando a passkey…", () => convite ? cadastrar() : entrar(), (e) => {
  if (convite && e.name === "InvalidStateError") { convite = null; modo(); }
  if (noApp) forma.hidden = false; // no app a passkey depende do Android; a senha entra sempre
}));
forma.addEventListener("submit", (ev) => {
  ev.preventDefault();
  const { usuario, senha } = forma.elements;
  tenta("Conferindo…", () => enviar("/api/entrar/senha", { usuario: usuario.value, senha: senha.value, aparelho: aparelho() }), () => { senha.focus(); senha.select(); });
});
