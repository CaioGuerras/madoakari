"""Quanto o servidor de mídia (Jellyfin, ou Plex sem ele) e as conversões pesam no servidor, lido do /proc.

A medida é em núcleos usados e vai com o total da máquina: a tela mostra em %. A carga da máquina inteira vem à parte. Com `maquina_dividida` na configuração, só conta processo desta
conta: é a máquina alugada junto com outros clientes, onde o ffmpeg do vizinho também aparece na lista."""
import json
import os
import time

import conf
import dados

HZ, PAGINA = os.sysconf("SC_CLK_TCK"), os.sysconf("SC_PAGE_SIZE")
TOTAL = os.cpu_count() or 1        # núcleos da máquina: o 100% da tela
NOMES = {"Jellyfin": ("jellyfin", "ffmpeg"), "Emby": ("EmbyServer", "ffmpeg"), "Plex": ("Plex Media Serv", "Plex Transcoder")}      # o /proc corta em 15 letras


class Carga:
    def __init__(self, raiz="/proc", dono=None):
        self.raiz, self.dono, self.antes, self.quando = raiz, os.getuid() if dono is None and conf.DIVIDIDA else dono, {}, None
        self.programa = conf.SERVIDOR

    def _processos(self):
        """{pid: (nome, estado, pai, tiques de CPU, memória)}. Sem /proc (macOS), nada: fica sem medida."""
        r = {}
        try:
            todos = list(os.scandir(self.raiz))
        except OSError:
            return r
        for e in todos:
            if not e.name.isdigit():
                continue
            try:
                if self.dono is not None and e.stat().st_uid != self.dono:
                    continue
                with open(f"{e.path}/stat") as f:
                    nome, _, resto = f.read().partition("(")[2].rpartition(")")
            except (OSError, ValueError):      # o processo acabou no meio da leitura
                continue
            p = resto.split()
            r[int(e.name)] = (nome, p[0], int(p[1]), int(p[11]) + int(p[12]), int(p[21]) * PAGINA)
        return r

    def ler(self, relogio=time.monotonic):
        ps, t, (servidor, conversor) = self._processos(), relogio(), NOMES[self.programa]
        jf = next((k for k, p in ps.items() if p[0] == servidor and p[1] != "Z"), None)
        # a conversão é filha direta do servidor; "Z" é processo morto que ninguém recolheu
        ff = [k for k, p in ps.items() if jf and p[2] == jf and p[0].startswith(conversor) and p[1] != "Z"]
        passou = t - self.quando if self.quando is not None else 0

        def nucleos(pids):
            return round(sum(max(0, ps[k][3] - self.antes[k]) for k in pids if k in self.antes) / HZ / passou, 2) if passou > 0 else None
        # o servidor pode estar em outra máquina ou contêiner: não achar o processo é falta de medida. Só é queda quando ele roda nesta conta
        r = {"programa": self.programa, "ligado": True if jf else False if self.programa == "Jellyfin" and conf.DIVIDIDA else None,
             "nucleos": nucleos([jf] + ff) if jf else None, "nucleosConversao": nucleos(ff) if jf else None,
             "total": TOTAL, "memoria": sum(ps[k][4] for k in [jf] + ff) if jf else None, "processos": len(ff),
             "maquina": round(100 * os.getloadavg()[0] / TOTAL)}
        self.antes, self.quando = {k: ps[k][3] for k in ([jf] + ff if jf else [])}, t
        return r


def guardar(c, r, banda, gente, agora):
    """Uma linha por minuto, com o pico do minuto. Guarda 8 dias. Servidor sem medida fica vazio, nunca zero."""
    m = int(agora) // 60 * 60
    medido = [None if r.get("ligado", True) is None else r[x] or 0 for x in ("nucleos", "nucleosConversao", "memoria", "processos")]
    c.execute("insert into carga values(?,?,?,?,?,?,?) on conflict(minuto) do update set " +
              ",".join(f"{x}=max({x},excluded.{x})" for x in ("nucleos", "conversao", "memoria", "processos", "banda", "gente")),
              (m, *medido, banda, gente))
    c.execute("delete from carga where minuto<?", (m - 8 * 86400,))


def serie(c, agora, horas=24, passo=600):
    """Pico de cada 10 minutos. Faixa sem leitura sai None: coletor desligado não é carga zero."""
    ini = (int(agora) - horas * 3600) // passo * passo
    v = {r["t"]: dict(r) for r in c.execute(
        "select minuto/?*? t, max(nucleos) nucleos, max(conversao) conversao, max(memoria) memoria, max(processos) processos, max(banda) banda, "
        "max(gente) gente from carga where minuto>=? group by 1", (passo, passo, ini))}
    return [v.get(t) or {"t": t, "nucleos": None} for t in range(ini, int(agora) // passo * passo + 1, passo)]


def motivos(c, agora, dias=30, limite=30):
    """Por que o servidor converteu: motivos somados e as últimas conversões."""

    soma, ult = {}, []
    for r in c.execute("select * from conversoes where teste=0 and quando>=? order by quando desc", (agora - dias * 86400,)):
        ms = json.loads(r["motivos"])
        for m in ms or [None]:
            x = soma.setdefault(m, {"motivo": m, "vezes": 0, "apps": {}})
            x["vezes"] += 1
            x["apps"][r["app"]] = x["apps"].get(r["app"], 0) + 1
        if len(ult) < limite:
            ult.append({"quando": r["quando"], "quem": r["usuario"], "obra": r["obra"], "ep": r["episodio"], "app": r["app"],
                        "aparelho": r["aparelho"], "video": bool(r["video"]), "audio": bool(r["audio"]), "motivos": ms})
    for x in soma.values():
        x["apps"] = sorted(x["apps"], key=lambda a: -x["apps"][a])[:3]
    desde = dados.meta(c, "conversoes_desde")
    return {"motivos": sorted(soma.values(), key=lambda x: -x["vezes"]), "ultimas": ult, "desde": int(desde) if desde else None}
