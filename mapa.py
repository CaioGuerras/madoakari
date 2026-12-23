"""De onde as pessoas assistem: soma o tempo por cidade, para o mapa.

A cidade vem do endereço de internet, pela base local, e pode errar (4G, VPN, operadora que sai por outra cidade).
No banco entram a cidade e o meio dela, arredondado (uns 10 km). O endereço de internet nunca é guardado.
O registro antigo não tinha cidade: por isso a conta começa em `onde_desde`, e a tela diz isso."""
import time

import dados

SEM = "cidade não informada"
FORA = ("pela VPS", "rede local")      # lugares que a base conhece, mas que não são uma cidade


def olhar(c, atuais, lugar, agora=None):
    """Uma leitura ao vivo: continua a linha de cada sessão ou, se a pessoa mudou de cidade, abre outra a partir daqui."""
    if not atuais:
        return
    agora = int(time.time() if agora is None else agora)
    inicios = {r["chave"]: r["inicio"] for r in c.execute("select chave, inicio from agora")}
    with c:
        for k, s in atuais.items():
            cidade, ponto = lugar(s.get("ip"))
            obra, sessao = dados.separar(s["titulo"])[0], inicios.get(k, agora)
            quem = (s["usuario"].casefold(), obra, sessao, int(dados.eh_teste(s["usuario"], s["app"])))
            v = c.execute("select id, cidade from onde where pessoa=? and obra=? and sessao=? and teste=? order by id desc limit 1", quem).fetchone()
            if v and v["cidade"] == cidade:
                c.execute("update onde set visto=? where id=?", (agora, v["id"]))
            else:
                c.execute("insert into onde(pessoa, obra, sessao, teste, usuario, desde, visto, cidade) values(?,?,?,?,?,?,?,?)",
                          (*quem, s["usuario"], agora if v else sessao, agora, cidade))
                marcar(c, cidade, ponto)


def abriram(c, sessoes, lugar):
    """Quem só abriu o app: o Jellyfin lembra dos últimos dias. Entra sem tempo, como janela apagada no mapa."""
    with c:
        for s in sessoes:
            nome, visto = s["usuario"], int(s["visto"])
            cidade, ponto = lugar(s["ip"])
            if not ponto:
                continue
            quem = (nome.casefold(), cidade, int(dados.eh_teste(nome, s["app"])))
            v = c.execute("select id, visto from onde where pessoa=? and cidade=? and teste=? and obra is null", quem).fetchone()
            if not v:
                c.execute("insert into onde(pessoa, cidade, teste, usuario, sessao, desde, visto) values(?,?,?,?,0,?,?)", (*quem, nome, visto, visto))
                marcar(c, cidade, ponto)
            elif v["visto"] < visto:
                c.execute("update onde set desde=?, visto=? where id=?", (visto, visto, v["id"]))


def marcar(c, cidade, ponto):
    if ponto:
        c.execute("insert or ignore into cidades values(?,?,?)", (cidade, round(ponto[0], 1), round(ponto[1], 1)))


def montar(linhas, pontos):
    """Soma linhas (usuario, obra, segundos, visto, cidade) em cidades com posição e no que ficou fora do mapa."""
    lugares = {}
    for l in linhas:
        chave = l["cidade"] if l["cidade"] in pontos or l["cidade"] in FORA else SEM
        x = lugares.setdefault(chave, {"s": 0, "ultimo": 0, "gente": {}, "obras": {}})
        g = x["gente"].setdefault(l["usuario"].casefold(), {"quem": l["usuario"], "s": 0, "ultimo": 0})
        x["s"] += l["segundos"]
        g["s"] += l["segundos"]
        x["ultimo"] = max(x["ultimo"], l["visto"])
        if l["visto"] >= g["ultimo"]:
            g.update(quem=l["usuario"], ultimo=l["visto"])
        if l["obra"]:
            x["obras"][l["obra"]] = x["obras"].get(l["obra"], 0) + l["segundos"]
    curtos = [dados.cidade_curta(k) for k in lugares]

    def nome(k):      # xarás em estados diferentes: "Bom Jesus, Goiás"
        curto = dados.cidade_curta(k)
        return curto if k not in pontos or curtos.count(curto) < 2 else ", ".join(k.split(", ")[:2])

    def linha(k, x):
        gente = sorted(x["gente"].values(), key=lambda g: (-g["s"], -g["ultimo"], g["quem"].casefold()))
        obras = sorted(x["obras"].items(), key=lambda o: (-o[1], o[0]))[:3]
        return {"nome": nome(k), "local": k, "min": round(x["s"] / 60), "ultimo": x["ultimo"],
                "gente": [{"quem": g["quem"], "min": round(g["s"] / 60), "ultimo": g["ultimo"]} for g in gente],
                "obras": [{"obra": o, "min": round(s / 60)} for o, s in obras]}

    ordem = sorted(lugares.items(), key=lambda i: (-i[1]["s"], -i[1]["ultimo"], i[0]))
    return {"cidades": [{**linha(k, x), "lat": pontos[k][0], "lon": pontos[k][1]} for k, x in ordem if k in pontos],
            "fora": [linha(k, x) for k, x in ordem if k not in pontos]}


def tela(c, dias, agora, com_teste=False):
    de = agora - dias * 86400 if dias else 0
    pontos = {r["cidade"]: (r["lat"], r["lon"]) for r in c.execute("select * from cidades")}
    linhas = [{**dict(r), "segundos": r["visto"] - max(r["desde"], de)} for r in c.execute(
        "select usuario, obra, desde, visto, cidade from onde where teste<=? and visto>=? order by visto", (int(com_teste), de))]
    return {"desde": int(dados.meta(c, "onde_desde", 0)) or None, **montar(linhas, pontos)}
