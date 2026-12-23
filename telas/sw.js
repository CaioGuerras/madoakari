// Deixa o painel instalável e mostra um aviso quando a rede cai. Nenhum dado de pessoa fica guardado no aparelho.
const SEM_REDE = `<!doctype html><html lang="pt-BR"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{{NOME}}</title>
<body style="margin:0;min-height:100vh;display:grid;place-items:center;background:#17264a;color:#f6f1e6;font:500 17px/1.45 system-ui">
<div style="width:min(320px,86vw)"><h1 style="font-size:32px;margin:0 0 8px">Sem conexão</h1><p style="color:#b9c4e2;margin:0 0 22px">O painel não respondeu. Confira a internet e tente de novo.</p>
<a href="/" style="display:block;text-align:center;padding:15px;background:#ffd58a;color:#33240a;font-weight:800;text-decoration:none;border-radius:3px">Tentar de novo</a></div>`;
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (e) => e.waitUntil(self.clients.claim()));
self.addEventListener("fetch", (e) => {
  if (e.request.mode === "navigate") e.respondWith(fetch(e.request).catch(() => new Response(SEM_REDE, { headers: { "Content-Type": "text/html; charset=utf-8" } })));
});
