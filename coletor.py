"""Coletor único: lê as fontes (fontes.py) e mantém a tabela `agora`. Não manda mensagem a ninguém.
O IP vira cidade em memória e é descartado antes de gravar."""
import json
import sys
import threading
import time

import avisos
import carga
import conf
import dados
import fontes
import lugares
import mapa
import plex

sys.dont_write_bytecode = True
EMENDA = 300          # s: voltar ao mesmo título nesse intervalo é a mesma sessão
GUARDAR = ("servico", "usuario", "titulo", "tipo", "app", "versao", "modo", "pausado", "pos", "dur", "pct", "pct_aprox", "qualidade",
           "capa", "capa2", "tem_fundo", "arquivo", "conversao", "banda", "banda_de", "aceita")      # sem IP
RITMO, RITMO_OLHANDO = 10, 3      # s entre leituras: ninguém na tela / alguém com a tela aberta


def inicios_de_fora(caminho=conf.REGISTRO_AGORA):
    """Início já visto pelo outro registro, para o coletor recém-ligado não dizer que todo mundo começou agora."""
    if not caminho:
        return {}
    try:
        with open(caminho) as f:
            return {k: s["inicio"] for k, s in json.load(f).get("ativos", {}).items()}
    except (OSError, ValueError, KeyError):
        return {}


def aplicar(c, atuais, cidade, agora=None, inicios=None, cegos=()):
    """Compara a leitura com a tabela `agora`. Devolve (entraram, saíram) desta leitura.
    `cegos` = começo das chaves dos servidores que não responderam: quem estava neles fica como estava, até EMENDA."""
    agora = int(agora or time.time())
    inicios = inicios or {}
    entraram, sairam = [], []
    with c:
        c.execute("begin immediate")
        antes = {r["chave"]: dict(r, dados=json.loads(r["dados"])) for r in c.execute("select * from agora")}
        for k in [k for k, v in antes.items() if k in atuais and agora - v["visto"] > EMENDA]:
            encerrar(c, antes.pop(k))      # coletor ficou desligado: a leitura velha termina onde parou, não emenda
        for k, s in atuais.items():
            velho = antes.get(k)
            if not velho:      # reconectou ou trocou de aparelho no mesmo título: continua a sessão
                volta = next((x for x, v in antes.items() if v["saiu"] and x not in atuais and agora - v["visto"] <= EMENDA
                              and (v["dados"]["usuario"], v["dados"]["titulo"]) == (s["usuario"], s["titulo"])), None)
                if volta:
                    velho = antes.pop(volta)
                    c.execute("delete from agora where chave=?", (volta,))
            limpo = {**{x: s.get(x) for x in GUARDAR}, "cidade": cidade(s.get("ip")), "pos_em": agora}
            v = velho["dados"] if velho else {}
            for x in ("pct", "pos"):
                limpo[x] = v.get(x) if limpo[x] is None else limpo[x]
            if v and (v.get("pos"), v.get("pausado")) == (limpo["pos"], limpo["pausado"]):
                limpo["pos_em"] = v.get("pos_em", agora)      # a posição não andou: a tela conta a partir da última que andou
            inicio = velho["inicio"] if velho else int(min(inicios.get(k, agora), agora))
            c.execute("insert or replace into agora values(?,?,?,null,?)", (k, inicio, agora, json.dumps(limpo, ensure_ascii=False)))
            if limpo["conversao"]:
                anotar_conversao(c, k, inicio, agora, limpo)
            if not velho:
                entraram.append(k)
        for k, v in antes.items():
            if k in atuais or not v["saiu"] and k.startswith(tuple(cegos)) and agora - v["visto"] <= EMENDA:
                continue
            if not v["saiu"]:
                c.execute("update agora set saiu=? where chave=?", (agora, k))
                sairam.append(k)
            elif agora - v["visto"] > EMENDA:
                encerrar(c, v)
                c.execute("delete from agora where chave=?", (k,))
    return entraram, sairam


def encerrar(c, v):
    """Com histórico importado (JSONL), só grava depois do corte: antes dele quem grava é o outro, e contaria em dobro.
    O Plex não passa por ele: aqui é o único registro."""
    corte = dados.meta(c, "corte")
    if dados.JSONL and not v["chave"].startswith("px:") and (not corte or v["visto"] <= float(corte)):
        return
    d, fim = v["dados"], v["visto"]
    if v["chave"].startswith("px:") and d.get("pos") and not d.get("pausado") and d.get("pos_em", 0) > v["inicio"]:
        fim = min(fim, d["pos_em"])      # aparelho que cai fica até 3 min na lista do Plex, "tocando" sem sair do lugar
    d = dict(d, minutos=round((fim - v["inicio"]) / 60))
    c.execute(dados.GRAVAR, dados.registro(d, v["inicio"], fim, "coletor", None, d["cidade"]))


def anotar_conversao(c, chave, inicio, agora, s):
    """Uma linha por sessão e motivo: é daqui que sai o "por que o servidor converteu"."""
    obra, ep, _ = dados.separar(s["titulo"])
    app, _, aparelho = (s["app"] or "").partition(" · ")
    k = s["conversao"]
    c.execute("insert or ignore into conversoes values(?,?,?,?,?,?,?,?,?,?,?,?)",
              (chave, inicio, agora, s["usuario"], obra, ep, app, aparelho, int(k["video"]), int(k["audio"]),
               json.dumps(k["motivos"], ensure_ascii=False), int(dados.eh_teste(s["usuario"], s["app"]))))


def atualizar_contas(c, pedir=fontes.pedir, servidores=None):
    """Quem tem conta agora, somando os servidores Plex. Lista vazia é leitura ruim: fica a anterior. Sem `pedir`, só Plex."""
    gente, faltou = {u["Name"].casefold() for u in pedir("/Users")} if pedir else set(), False
    if pedir and not gente:
        return
    for p in (plex.SERVIDORES if servidores is None else servidores).values():
        try:
            gente |= p.contas()
        except plex.FALHA:
            faltou = True      # sem a lista deste servidor, ninguém sai da lista
    with c:
        if gente and not faltou:
            c.execute("delete from contas")
        c.executemany("insert or ignore into contas values(?)", [(x,) for x in gente])


def do_jellyfin(pedir):
    """Filmes e séries do Jellyfin, com o que alguém já abriu lá. Uns 15 s de leitura leve."""
    r = pedir("/Items?Recursive=true&IncludeItemTypes=Series,Movie&Fields=DateCreated&EnableImages=true")["Items"]
    if not r:
        return []
    vistos = set()
    for u in pedir("/Users"):
        if dados.eh_teste(u["Name"], ""):
            continue
        for f in ("IsPlayed", "IsResumable"):
            vistos |= {i.get("SeriesId") or i["Id"] for i in pedir(
                f"/Users/{u['Id']}/Items?Recursive=true&IncludeItemTypes=Movie,Episode&Filters={f}"
                "&EnableImages=false&EnableTotalRecordCount=false")["Items"]}
    obras = []
    for i in r:
        if i["Type"] not in ("Movie", "Series"):
            continue
        nome = i["Name"] + (f" ({i['ProductionYear']})" if i["Type"] == "Movie" and i.get("ProductionYear") else "")
        quando = i.get("DateCreated")
        quando = int(fontes.instante(quando)) if quando else None
        obras.append((nome, i["Id"], i.get("ProductionYear"), i["Type"], int("Primary" in (i.get("ImageTags") or {})),
                      int(bool(i.get("BackdropImageTags"))), quando, int(i["Id"] in vistos)))
    return obras


def origem():
    """De onde a biblioteca é lida. Mudou a configuração: vale ler de novo na hora."""
    return json.dumps([conf.JELLYFIN, *(p.nome for p in plex.SERVIDORES.values())], ensure_ascii=False)


def atualizar_obras(c, pedir=fontes.pedir, servidores=None):
    """Biblioteca (capa, data de entrada) e o que alguém já abriu; roda fora do laço ao vivo. Fonte que falhou, veio vazia ou não foi pedida
    fica com a cópia anterior. Devolve os servidores Plex que falharam. A fonte 0 é o Jellyfin; as outras, o número do servidor Plex."""
    lidas, falhou = {0: do_jellyfin(pedir)} if pedir else {}, {}
    for n, p in (plex.SERVIDORES if servidores is None else servidores).items():
        try:
            lidas[n] = p.biblioteca()
        except Exception as e:  # noqa: BLE001 — um servidor com defeito não segura os outros
            erro(f"biblioteca do plex {n}", e)
            falhou[n] = p
    lidas = {n: l for n, l in lidas.items() if l}
    if not lidas:
        return falhou
    todas = {*plex.SERVIDORES, *([0] if conf.JELLYFIN else [])}
    guarda = todas - set(lidas) if dados.meta(c, "vistos_de") == origem() else {0} & todas - set(lidas)
    antes = [tuple(r) for r in c.execute("select nome,item,ano,tipo,capa,fundo,desde,visto from obras")]
    for r in antes:
        n = int(r[1][1:].partition("-")[0]) if r[1][0] == "p" else 0
        if n in guarda:
            lidas.setdefault(n, []).append(r)
    # a mesma obra em duas bibliotecas: vista em uma, vista nas duas; se faltou ler uma fonte, o visto de antes continua valendo
    obras, vistos = {}, {r[0] for r in antes if r[7]} if guarda else set()
    for n in sorted(lidas):
        for r in lidas[n]:
            outra = obras.get(r[0])
            visto = int(bool(r[7] or r[0] in vistos or outra and outra[7]))
            obras[r[0]] = (*(outra if outra and n else r)[:7], visto)      # entre fontes, fica a primeira
    with c:
        c.execute("delete from obras")
        c.executemany("insert into obras values(?,?,?,?,?,?,?,?)", obras.values())
        dados.gravar_meta(c, "vistos_lido", int(time.time()))
        dados.gravar_meta(c, "vistos_de", origem())
    return falhou


def ao_vivo(c, agora=None, validade=60, com_teste=False):
    """Quem está assistindo. `atraso` diz há quantos segundos foi a última leitura boa: a tela não finge estar viva."""
    agora = int(agora or time.time())
    lido = int(dados.meta(c, "lido", 0))
    capas, r = dados.capas(c), []
    for l in c.execute("select * from agora where saiu is null order by inicio"):
        s = json.loads(l["dados"])
        if dados.eh_teste(s["usuario"], s["app"]) and not com_teste:
            continue
        obra, ep, nome = dados.separar(s["titulo"])
        app, _, aparelho = (s["app"] or "").partition(" · ")
        o = capas.get(obra, {})
        item = o.get("item") or s.get("capa")
        r.append({"id": l["chave"], "aceita": s.get("aceita") or [], "quem": s["usuario"], "obra": obra, "ep": ep, "nomeEp": nome, "tipo": s.get("tipo"), "inicio": l["inicio"], "app": app,
                  "aparelho": aparelho, "versao": s.get("versao"), "servico": s["servico"], "modo": s["modo"], "pausado": s["pausado"],
                  "pct": s["pct"], "aprox": bool(s.get("pct_aprox")), "pos": s.get("pos"), "dur": s.get("dur"), "posEm": s.get("pos_em"),
                  "cidade": dados.cidade_curta(s["cidade"]), "local": s["cidade"], "qualidade": s["qualidade"], "arquivo": s.get("arquivo"),
                  "conversao": s.get("conversao"), "banda": s.get("banda"), "bandaDe": s.get("banda_de"),
                  "capa": item, "fundo": item if (o.get("fundo") if o.get("item") else s.get("tem_fundo")) else None})
    return {"agora": agora, "atraso": agora - lido if lido else None, "vivo": bool(lido) and agora - lido <= validade, "gente": r,
            "cegas": json.loads(dados.meta(c, "cegas", "[]")), "carga": json.loads(dados.meta(c, "carga", "null")), "lugares": lugares.ao_vivo(c, agora, com_teste)}


class Pulso:
    """Avisa as telas abertas a cada leitura e acelera o coletor enquanto alguém olha."""

    def __init__(self):
        self.cond, self.volta, self.olhando, self.acorda = threading.Condition(), 0, 0, threading.Event()

    def bateu(self):
        with self.cond:
            self.volta += 1
            self.cond.notify_all()

    def entrar(self):
        with self.cond:
            self.olhando += 1
        self.acorda.set()

    def sair(self):
        with self.cond:
            self.olhando -= 1

    def esperar(self, volta, limite):
        with self.cond:
            self.cond.wait_for(lambda: self.volta != volta, limite)
            return self.volta


def erro(onde, e):
    print(f"{time.strftime('%F %T')} {onde}: {type(e).__name__} {getattr(e, 'filename', None) or ''}".rstrip(), file=sys.stderr, flush=True)


def manutencao(caminho, parar):
    """Histórico e lista de contas a cada minuto; biblioteca e vistos a cada 6 h. Fora do laço ao vivo para ele nunca esperar por isto."""
    c, jellyfin = dados.abrir(caminho), fontes.pedir if conf.JELLYFIN else None
    obras = float(dados.meta(c, "vistos_lido", 0)) if dados.meta(c, "vistos_de") == origem() else 0
    abertos = tentou = 0
    falhou = {}
    while not parar.is_set():
        try:
            dados.importar(c)
            atualizar_contas(c, jellyfin)
            if jellyfin and time.time() - abertos > 1800:
                mapa.abriram(c, fontes.abertos(), fontes.lugar)
                abertos = time.time()
            if time.time() - obras > 6 * 3600:
                falhou = atualizar_obras(c, jellyfin)
                obras = tentou = time.time()
            elif falhou and time.time() - tentou > 1800:
                falhou, tentou = atualizar_obras(c, None, falhou), time.time()
        except Exception as e:  # noqa: BLE001 — tenta de novo no minuto seguinte
            erro("manutenção", e)
        parar.wait(60)


def rodar(caminho=dados.BANCO, pulso=None, parar=None, enviar=None):
    """Laço ao vivo do servidor. Sem `enviar`, nenhum aviso é criado nem enviado."""
    pulso, parar = pulso or Pulso(), parar or threading.Event()
    for p in plex.SERVIDORES.values():
        p.comecar(parar, lambda: RITMO_OLHANDO if pulso.olhando else RITMO, erro)
    threading.Thread(target=manutencao, args=(caminho, parar), daemon=True).start()
    if enviar:
        threading.Thread(target=avisos.carteiro, args=(caminho, enviar, parar), daemon=True).start()
    c, ler, medir = dados.abrir(caminho), fontes.Fontes(), carga.Carga()
    with c:
        for x in ("conversoes_desde", "lugares_desde", "onde_desde"):
            c.execute("insert or ignore into meta values(?,?)", (x, str(int(time.time()))))
    while not parar.is_set():
        t = time.time()
        try:
            atuais = {**(ler.jellyfin() if conf.JELLYFIN else {}), **(ler.nuvio() if conf.STREMIO else {})}
            vistos = {p: p.recente() for p in plex.SERVIDORES.values()}
            for p, bom in vistos.items():
                atuais.update(p.leitura[1] if bom else {})
            antes = {"": float(dados.meta(c, "lido", 0)), **{p.fonte: float(dados.meta(c, f"lido:{p.fonte}", 0)) for p, bom in vistos.items() if bom}}
            aplicar(c, atuais, fontes.cidade, inicios=inicios_de_fora(), cegos=[p.fonte for p, bom in vistos.items() if not bom])
            m = medir.ler()
            m["banda"] = sum(s["banda"] or 0 for s in atuais.values() if not s["pausado"])
            m["conversoes"] = sum(bool(s["conversao"]) for s in atuais.values())
            with c:
                carga.guardar(c, m, m["banda"], len(atuais), t)
                dados.gravar_meta(c, "carga", json.dumps(m))
                dados.gravar_meta(c, "lido", int(time.time()))
                dados.gravar_meta(c, "cegas", json.dumps([x for x in (p.calado() for p in vistos) if x], ensure_ascii=False))
                for p, bom in vistos.items():
                    if bom:
                        dados.gravar_meta(c, f"lido:{p.fonte}", int(p.leitura[0]))
        except Exception as e:  # noqa: BLE001 — uma leitura ruim não derruba o coletor; a tela mostra o atraso
            erro("coletor", e)
        else:
            for nome, modulo in (("lugares", lugares), ("mapa", mapa)):
                try:
                    modulo.olhar(c, atuais, fontes.lugar, t)
                except Exception as e:  # noqa: BLE001 — é só um registro a mais: com defeito, o resto segue
                    erro(nome, e)
            if enviar:
                try:
                    avisos.olhar(c, t, antes.pop(""), antes, [p.servico for p, bom in vistos.items() if not bom])
                except Exception as e:  # noqa: BLE001 — aviso com defeito não atrapalha a tela
                    erro("avisos", e)
        pulso.bateu()
        pulso.acorda.clear()
        ritmo = RITMO_OLHANDO if pulso.olhando else RITMO
        pulso.acorda.wait(max(1, ritmo - (time.time() - t)))
