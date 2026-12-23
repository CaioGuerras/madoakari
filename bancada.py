"""Só para a bancada: remonta um instante real do histórico, para desenhar a tela quando ninguém está assistindo.
Do histórico vêm pessoa, obra, aparelho, modo e hora. O arquivo é o que está na biblioteca. Cidade (a mais recente da pessoa),
faixas e posição (tempo corrido) são estimativas, e a resposta diz isso em `remontado`. Conversão sai sem detalhe: não foi gravada."""
import re

import dados
import fontes
import mapa

_ler, _cache = fontes.Fontes(), {}
SEM = {"video": False, "audio": False, "motivos": [], "conteiner": None, "vcodec": None, "acodec": None, "canais": None, "res": None,
       "bitrate": None, "fps": None, "vezes": None, "pronto": None, "placa": None}


def arquivo(obra, ep, item):
    """(MediaSource, duração em s) do episódio ou filme, pela biblioteca."""
    if not item:      # biblioteca ainda sem ler: não guardar o vazio
        return {}, None
    if (obra, ep) not in _cache:
        m = re.match(r"S(\d+)E(\d+)", ep or "")
        if m and item:
            t = fontes.pedir(f"/Shows/{item}/Episodes?season={int(m[1])}")["Items"]
            item = next((x["Id"] for x in t if x.get("IndexNumber") == int(m[2])), None)
        _cache[obra, ep] = _ler.tentar(item, None) if item else ({}, None)
    return _cache[obra, ep]


def cidades():
    if "cidades" not in _cache:
        r = {}
        for s in sorted(fontes.pedir("/Sessions"), key=lambda s: s.get("LastActivityDate") or ""):
            onde = fontes.cidade(s.get("RemoteEndPoint"))
            if s.get("UserName") and "," in (onde or ""):
                r[s["UserName"].casefold()] = onde
        _cache["cidades"] = r
    return _cache["cidades"]


def mapa_estimado(c, dias, em):
    """Mapa com o histórico antigo, que não tem cidade: usa a cidade mais recente de cada pessoa."""
    if "pontos" not in _cache:
        onde = [fontes.lugar(s.get("RemoteEndPoint")) for s in fontes.pedir("/Sessions")]
        _cache["pontos"] = {cid: (round(p[0], 1), round(p[1], 1)) for cid, p in onde if p}
    linhas = [{"usuario": s["usuario"], "obra": s["obra"], "segundos": s["minutos"] * 60, "visto": s["fim"], "cidade": cidades().get(s["pessoa"])}
              for s in dados.buscar(c, em - dias * 86400 if dias else None, em)]
    return {"desde": None, "remontado": True, **mapa.montar(linhas, _cache["pontos"])}


def instante(c, em):
    capas, onde, gente = dados.capas(c), cidades(), []
    for s in dados.buscar(c, em, em + 1):
        p = dados.publico(s, capas)
        fonte, dur = arquivo(s["obra"], s["episodio"], p["capa"])
        arq, pos = fontes.descrever(fonte), em - s["inicio"]
        conv = {**SEM, "video": "vídeo" in s["modo"], "audio": "áudio" in s["modo"]} if s["modo"] != "direto" else None
        gente.append({**p, "servico": s["servico"], "pausado": False, "tipo": None, "versao": None, "qualidade": fontes.qualidade(arq),
                      "arquivo": arq, "conversao": conv, "banda": None if conv else arq["bitrate"], "bandaDe": "arquivo", "dur": dur,
                      "pos": min(pos, dur) if dur else pos, "posEm": em, "pct": min(99, round(100 * pos / dur)) if dur else None, "aprox": True,
                      "cidade": dados.cidade_curta(onde.get(s["pessoa"])), "local": onde.get(s["pessoa"])})
    return {"agora": em, "atraso": 3, "vivo": True, "gente": gente, "remontado": True, "carga": None}
