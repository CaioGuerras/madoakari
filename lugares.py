"""Mesma conta em dois lugares ao mesmo tempo: sinal de conta que pode estar dividida. Só informa, nunca bloqueia nem avisa a pessoa.

A cidade vem do endereço de internet e pode errar (4G, VPN, operadora que sai por outra cidade). Por isso só conta o caso com lugares
longe um do outro e os dois tocando juntos por um bom tempo. IP e coordenada ficam só na memória: no banco entra a cidade, como no resto."""
import json
import math
import time

import dados
import vigia

LONGE = 60           # km: cidades vizinhas (Goiânia e Aparecida, Niterói e Rio) não são sinal de nada
FIRME = 600          # s tocando juntos: o Jellyfin segura por até 5 min a sessão de quem saiu, e ninguém anda 60 km em 10 min
EMENDA = 300         # s: pausa ou queda curta não abre caso novo
SALTO = 60           # s: leitura mais espaçada que isso não prova que os dois ficaram tocando no meio


def km(a, b):
    """Distância em linha reta entre dois (lat, lon)."""
    (la1, lo1), (la2, lo2) = (map(math.radians, x) for x in (a, b))
    x = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 12742 * math.asin(math.sqrt(min(1, x)))


def separados(atuais, lugar):
    """{(pessoa, teste): (usuario, [ponto])} de quem está tocando em dois lugares longe um do outro nesta leitura."""
    gente = {}      # por pessoa e por servidor: o mesmo nome em dois servidores pode ser gente diferente
    for k, s in atuais.items():
        if s["pausado"]:
            continue
        cidade, onde = lugar(s.get("ip"))
        if onde:
            gente.setdefault((s["usuario"].casefold(), dados.eh_teste(s["usuario"], s["app"]), vigia.marca(k)), []).append((s, cidade, onde))
    r = {}
    for (*quem, _), l in gente.items():
        longe = [(s, cidade) for s, cidade, onde in l if any(km(onde, o) >= LONGE for _, _, o in l)]
        if longe:
            r.setdefault(tuple(quem), (longe[0][0]["usuario"], []))[1].extend(ponto(s, cidade) for s, cidade in longe)
    return r


def ponto(s, cidade):
    app, _, aparelho = (s["app"] or "").partition(" · ")
    return {"cidade": cidade, "app": app, "aparelho": aparelho, "obra": dados.separar(s["titulo"])[0]}


def olhar(c, atuais, lugar, agora=None):
    """Uma leitura: abre, continua ou encerra casos. O que acabou sem chegar a FIRME era ruído e sai."""
    agora = int(time.time() if agora is None else agora)
    achados = separados(atuais, lugar)
    velhos = c.execute("select 1 from lugares where juntos < ? and visto < ? limit 1", (FIRME, agora - EMENDA)).fetchone()
    if not achados and not velhos:
        return
    with c:
        c.execute("delete from lugares where juntos < ? and visto < ?", (FIRME, agora - EMENDA))
        for (pessoa, teste), (usuario, pontos) in achados.items():
            v = c.execute("select * from lugares where pessoa=? and teste=? and visto>=? order by visto desc limit 1",
                          (pessoa, int(teste), agora - EMENDA)).fetchone()
            tudo = {(p["cidade"], p["app"], p["aparelho"]): p for p in json.loads(v["pontos"])} if v else {}
            tudo.update({(p["cidade"], p["app"], p["aparelho"]): {**p, "visto": agora} for p in pontos})
            texto = json.dumps(list(tudo.values()), ensure_ascii=False)
            if v:
                passou = max(0, agora - v["visto"])
                c.execute("update lugares set usuario=?, visto=?, juntos=?, pontos=? where id=?",
                          (usuario, agora, v["juntos"] + (passou if passou <= SALTO else 0), texto, v["id"]))
            else:
                c.execute("insert into lugares(pessoa, usuario, desde, visto, juntos, pontos, teste) values(?,?,?,?,0,?,?)",
                          (pessoa, usuario, agora, agora, texto, int(teste)))


def publico(l, agora):
    vivo = agora - l["visto"] <= SALTO
    pontos = [p for p in json.loads(l["pontos"]) if not vivo or p["visto"] == l["visto"]]      # ao vivo, só quem está lá neste momento
    nome = dados.cidade_curta
    if len({nome(p["cidade"]) for p in pontos}) < 2:      # xarás em estados diferentes: "Bom Jesus, Goiás"
        def nome(cidade):
            return ", ".join(cidade.split(", ")[:2])
    return {"quem": l["usuario"], "desde": l["desde"], "ate": l["visto"], "min": l["juntos"] // 60, "vivo": vivo,
            "cidades": list(dict.fromkeys(nome(p["cidade"]) for p in pontos)),
            "pontos": [{**{k: p[k] for k in ("app", "aparelho", "obra")}, "cidade": nome(p["cidade"])} for p in pontos]}


def ao_vivo(c, agora, com_teste=False):
    return [publico(l, agora) for l in c.execute("select * from lugares where juntos>=? and visto>=? and teste<=? order by desde",
                                                 (FIRME, agora - SALTO, int(com_teste)))]


def tela(c, agora, com_teste=False, limite=100):
    """Quantas vezes por conta e os últimos casos."""
    filtro = (FIRME, int(com_teste))
    contas = c.execute("select usuario, count(*) vezes, sum(juntos) juntos, max(visto) ultimo from lugares where juntos>=? and teste<=? "
                       "group by pessoa order by vezes desc, juntos desc", filtro)
    casos = c.execute("select * from lugares where juntos>=? and teste<=? order by visto desc, id desc limit ?", (*filtro, limite))
    return {"desde": int(dados.meta(c, "lugares_desde", 0)) or None,
            "contas": [{"quem": x["usuario"], "vezes": x["vezes"], "min": x["juntos"] // 60, "ultimo": x["ultimo"]} for x in contas],
            "casos": [publico(l, agora) for l in casos]}
