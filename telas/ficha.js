// Os textos técnicos de uma sessão: tudo o que o Jellyfin e o Stremio entregam. O que não veio aparece como "não informado".
import * as C from "./comum.js?v={{V}}";
const junta = (...l) => l.filter(Boolean).join(", ") || null;
const forma = (o) => o && junta(o.vcodec && `vídeo ${o.vcodec}`, o.res, o.acodec && `áudio ${o.acodec}`, o.canais, C.mb(o.bitrate));

function entrega(g) {
  const c = g.conversao;
  if (!g.modo) return null;
  if (!c) return g.modo === "direto" ? "Direto, sem conversão" : C.modo(g.modo);
  return junta(C.modo(g.modo), !c.video && "vídeo sem mudança", forma({ vcodec: c.video && c.vcodec, res: c.video && c.res, acodec: c.audio && c.acodec, canais: c.audio && c.canais, bitrate: c.bitrate }),
    c.vezes && `${C.n(c.vezes)}× a velocidade normal`, c.pronto && `${c.pronto}% pronto`, c.video && (c.placa ? `pela placa (${c.placa})` : "pelo processador"));
}
function audio(g) {
  const a = g.arquivo?.audio;
  return a && junta(a.codec, a.canais, a.idioma || "idioma não informado", C.mb(a.bitrate), a.faixas > 1 && `${a.faixas} faixas no arquivo`, a.suposto && "faixa padrão (o app não diz qual está em uso)");
}
function legenda(g) {
  const l = g.arquivo?.legenda;
  return !l ? null : l.desligada ? "Desligada" : junta(l.idioma || l.titulo || "idioma não informado", l.codec, l.forcada && "forçada", l.externa ? "arquivo à parte" : "dentro do arquivo");
}

/** [[rótulo, texto ou null, classe]] */
export function linhas(g, agora, servidores = []) {
  const a = g.arquivo || {}, v = a.video, conv = g.modo && g.modo !== "direto";
  return [
    ["Onde", g.local || g.cidade], ["Aparelho", g.aparelho],
    ["App", junta([g.app, g.versao].filter(Boolean).join(" "), g.servico && g.servico !== g.app && !servidores.some(s => s.servico === g.servico) && `pelo ${g.servico}`)],
    ["Entrega", entrega(g), conv ? "conv" : ""],
    conv && ["Motivo", g.conversao?.motivos?.length ? C.lista(g.conversao.motivos) : null, "conv"],
    ["Vídeo", v ? junta(v.res, v.larg && `${v.larg}×${v.alt}`, v.codec, v.perfil, v.bits && `${v.bits} bits`, v.hdr, v.fps && `${C.n(v.fps)} quadros/s`, C.mb(v.bitrate)) : g.qualidade],
    ["Áudio", audio(g)], ["Legenda", legenda(g)],
    ["Arquivo", junta(a.conteiner, C.gb(a.tamanho), C.mb(a.bitrate))],
    ["Banda", g.banda ? `${C.mb(g.banda)}, estimada pel${g.bandaDe === "arquivo" ? "o arquivo" : "a conversão"}` : null],
    ["Desde", `${C.quando(g.inicio, agora)}, há ${C.dur((agora - g.inicio) / 60)}`],
  ].filter(Boolean);
}

/** onde a pessoa está na obra, neste segundo. Anda sozinho entre as leituras, no máximo 30 s além da última. */
export function posicao(g, agora) {
  const aoVivo = g.tipo === "TvChannel" || g.tipo === "LiveTvChannel";
  if (g.pos == null || !g.dur) return { pct: g.pct, texto: aoVivo ? "Canal ao vivo" : g.pos ? C.relogio(g.pos) : g.pct == null ? "Posição não informada" : C.pct(g), fim: "" };
  const anda = g.pausado || g.aprox || !g.posEm ? 0 : Math.min(30, Math.max(0, agora - g.posEm)), p = Math.min(g.dur, g.pos + anda);
  return { pct: 100 * p / g.dur, texto: `${g.aprox ? "≈ " : ""}${C.relogio(p)} de ${C.relogio(g.dur)}`,
    fim: g.pausado ? "em pausa" : g.aprox ? "posição estimada" : `termina às ${C.hora(agora + g.dur - p)}` };
}
