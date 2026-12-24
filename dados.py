"""Banco do painel: guarda o histórico (e importa o de outro programa, se houver) e responde às telas.

Regras que o código garante:
- o IP nunca entra no banco (só a cidade);
- histórico importado (JSONL): cada linha vale uma sessão, mesmo repetida: a chave é a posição da linha, não o conteúdo;
- conta e aparelho de teste ficam guardados (a soma bate com o JSONL), mas fora das telas (coluna `teste`);
- `corte` evita contar em dobro: até ele vale o JSONL, depois dele vale o coletor. Com JSONL e sem corte, só ele
  grava histórico. Sem JSONL na configuração, quem grava é sempre o coletor.
"""
import collections
import datetime as dt
import json
import os
import re
import sqlite3
import time
from zoneinfo import ZoneInfo

import conf

FUSO = ZoneInfo(conf.FUSO)
JSONL, PASTA, CONTAS_TESTE, INFANTIL = conf.REGISTRO, conf.PASTA, conf.CONTAS_TESTE, conf.INFANTIL
BANCO = f"{PASTA}/assistindo.db"
APARELHO_TESTE = re.compile("|".join([r"\bsdk[_ ]", *map(re.escape, conf.APARELHOS_TESTE)]), re.I)      # emulador: o app já mandou "sdk_", "Sdk_" e "Android SDK built for"
MIN_TELA = 1      # minutos: abaixo disso a pessoa só abriu e fechou; não aparece nas telas

ESQUEMA = """
create table if not exists meta(chave text primary key, valor text);
create table if not exists sessoes(
  id integer primary key, origem text not null, linha integer, inicio integer not null, fim integer not null,
  minutos integer not null, servico text, pessoa text not null, usuario text not null, obra text not null,
  episodio text, nome_ep text, app text, aparelho text, modo text, teste integer not null, cidade text,
  unique(origem, linha));
create index if not exists i_fim on sessoes(teste, fim);
create index if not exists i_pessoa on sessoes(pessoa, fim);
create index if not exists i_obra on sessoes(obra, fim);
create table if not exists agora(chave text primary key, inicio integer, visto integer, saiu integer, dados text);
create table if not exists obras(nome text primary key, item text, ano integer, tipo text, capa integer, fundo integer,
  desde integer, visto integer);
create table if not exists contas(pessoa text primary key);
create table if not exists presenca(pessoa text primary key, visto integer, nome text);
create table if not exists aparelhos(pessoa text, aparelho text, primary key(pessoa, aparelho));
create table if not exists avisos(id integer primary key, chave text not null unique, quando integer, criado integer, tentar integer,
  estado text not null, texto text not null);
create table if not exists carga(minuto integer primary key, nucleos real, conversao real, memoria integer, processos integer,
  banda integer, gente integer);
create table if not exists conversoes(chave text, inicio integer, quando integer, usuario text, obra text, episodio text, app text,
  aparelho text, video integer, audio integer, motivos text, teste integer, primary key(chave, inicio, motivos));
create table if not exists lugares(id integer primary key, pessoa text not null, usuario text not null, desde integer not null,
  visto integer not null, juntos integer not null, pontos text not null, teste integer not null);
create index if not exists i_lugares on lugares(pessoa, visto);
create table if not exists onde(id integer primary key, pessoa text not null, usuario text not null, obra text, sessao integer not null,
  desde integer not null, visto integer not null, cidade text, teste integer not null);
create index if not exists i_onde on onde(pessoa, sessao);
create index if not exists i_onde_visto on onde(visto);
create table if not exists cidades(cidade text primary key, lat real not null, lon real not null);
"""


def abrir(caminho=BANCO):
    pasta = os.path.dirname(caminho)
    if pasta:
        os.makedirs(pasta, mode=0o700, exist_ok=True)
    antes = os.umask(0o077)      # banco e WAL nascem 0600: a máquina é compartilhada
    try:
        c = sqlite3.connect(caminho, timeout=15)
        c.row_factory = sqlite3.Row
        c.execute("pragma journal_mode=wal")
        if {r[1] for r in c.execute("pragma table_info(obras)")} == {"nome", "item", "ano", "tipo", "capa", "fundo"}:
            c.execute("drop table obras")      # formato antigo; é só cópia da biblioteca, o coletor refaz
        c.executescript(ESQUEMA)
    finally:
        os.umask(antes)
    return c


def meta(c, chave, padrao=None):
    r = c.execute("select valor from meta where chave=?", (chave,)).fetchone()
    return r[0] if r else padrao


def gravar_meta(c, chave, valor):
    c.execute("insert into meta values(?,?) on conflict(chave) do update set valor=excluded.valor", (chave, str(valor)))


def separar(titulo):
    """'Obra S01E02 · Nome' -> (obra, 'S01E02', nome); filme -> (titulo, '', '')."""
    m = re.match(r"(.*?) (S\d{2,}E\d{2,})(?: · (.*))?$", titulo, re.S)
    obra, ep, nome = (m.group(1), m.group(2), m.group(3) or "") if m else (titulo, "", "")
    return re.sub(r"( \(\d{4}\))\1$", r"\1", obra), ep, nome      # o registro antigo repetia o ano


def cidade_curta(t):
    """'London (Central London), Ontario, CA' -> 'London'; frase sem vírgula fica como está."""
    return re.sub(r"\s*\(.*?\)", "", t.split(",")[0]).strip() if t and "," in t else t or None


def eh_teste(usuario, app):
    return usuario.casefold() in CONTAS_TESTE or bool(APARELHO_TESTE.search(app or ""))


def registro(d, inicio, fim, origem, linha=None, cidade=None):
    obra, ep, nome = separar(d["titulo"])
    app, _, aparelho = (d.get("app") or "").partition(" · ")
    return (origem, linha, int(inicio), int(fim), d["minutos"], d.get("servico"), d["usuario"].casefold(), d["usuario"],
            obra, ep, nome, app, aparelho, d.get("modo"), int(eh_teste(d["usuario"], d.get("app"))), cidade)


CAMPOS = "origem,linha,inicio,fim,minutos,servico,pessoa,usuario,obra,episodio,nome_ep,app,aparelho,modo,teste,cidade"
GRAVAR = f"insert into sessoes({CAMPOS}) values(" + ",".join("?" * 16) + ")"


def fechada(c, v):
    """A linha do histórico para uma leitura de `agora` que acabou, ou None quando quem grava é o histórico importado.
    Com JSONL, só vale depois do corte: antes dele contaria em dobro. O Plex não passa por ele: aqui é o único registro."""
    corte = meta(c, "corte")
    if JSONL and v["chave"].startswith(("jf:", "st:")) and (not corte or v["visto"] <= float(corte)):
        return None
    d, fim = v["dados"], v["visto"]
    if v["chave"].startswith("px:") and d.get("pos") and not d.get("pausado") and d.get("pos_em", 0) > v["inicio"]:
        fim = min(fim, d["pos_em"])      # aparelho que cai fica até 3 min na lista do Plex, "tocando" sem sair do lugar
    return registro(dict(d, minutos=round((fim - v["inicio"]) / 60)), v["inicio"], fim, "coletor", None, d["cidade"])


def saindo(c, de, ate, servicos=None):
    """Quem parou há menos de 5 min: ainda pode voltar, então não está em `sessoes`, mas o dia já conta."""
    grafia, r = nomes(c), []
    for l in c.execute("select * from agora where saiu is not null order by inicio"):
        linha = fechada(c, dict(l, dados=json.loads(l["dados"])))
        s = linha and dict(zip(CAMPOS.split(","), linha), id=None)
        if s and not s["teste"] and s["minutos"] >= MIN_TELA and s["fim"] > de and s["inicio"] < ate and (not servicos or s["servico"] in servicos):
            r.append(dict(s, usuario=grafia.get(s["pessoa"], s["usuario"])))
    return r


def correndo(c, agora=None, servicos=None):
    """Quem está assistindo, no formato de `sessoes`, até a última leitura. Leitura velha não vale como "agora"."""
    grafia, r = nomes(c), []
    for l in c.execute("select * from agora where saiu is null order by inicio"):
        d = json.loads(l["dados"])
        linha = registro(dict(d, minutos=round((l["visto"] - l["inicio"]) / 60)), l["inicio"], l["visto"], "coletor", None, d["cidade"])
        s = dict(zip(CAMPOS.split(","), linha), id=None, vivo=(agora or time.time()) - l["visto"] <= 300)
        if not s["teste"] and (not servicos or s["servico"] in servicos):
            r.append(dict(s, usuario=grafia.get(s["pessoa"], s["usuario"])))
    return r


def importar(c, caminho=JSONL):
    """Lê só o que é novo no JSONL. Devolve (novas, ruins). Linha pela metade espera a próxima vez."""
    if not caminho:
        return 0, 0
    pos, linha = int(meta(c, "jsonl_byte", 0)), int(meta(c, "jsonl_linha", 0))
    corte = meta(c, "corte")
    novas = ruins = 0
    try:
        f = open(caminho, "rb")
    except FileNotFoundError:
        return 0, 0
    with f:
        if os.fstat(f.fileno()).st_size < pos:
            raise RuntimeError("o JSONL encolheu: foi trocado ou cortado; conferir antes de importar de novo")
        f.seek(pos)
        with c:
            c.execute("begin immediate")
            if int(meta(c, "jsonl_byte", 0)) != pos:      # outro processo importou no meio
                return 0, 0
            for bruta in f:
                if not bruta.endswith(b"\n"):
                    break
                pos += len(bruta)
                linha += 1
                try:
                    d = json.loads(bruta)
                    fim = dt.datetime.fromisoformat(d["fim"]).timestamp()
                    if corte and fim > float(corte):
                        continue
                    c.execute(GRAVAR, registro(d, fim - d["minutos"] * 60, fim, "jsonl", linha))
                    novas += 1
                except (ValueError, KeyError, TypeError, AttributeError):
                    ruins += 1
            gravar_meta(c, "jsonl_byte", pos)
            gravar_meta(c, "jsonl_linha", linha)
            gravar_meta(c, "jsonl_ruins", int(meta(c, "jsonl_ruins", 0)) + ruins)
    return novas, ruins


# ---------- leitura para as telas ----------

def nomes(c):
    """pessoa (sem caixa) -> grafia mais recente: ana e Ana são a mesma pessoa."""
    return {r["pessoa"]: r["usuario"] for r in c.execute("select pessoa, usuario, max(fim) from sessoes group by pessoa")}


def moradores(c, infantis=False, servicos=None):
    """As janelas do prédio: quem já assistiu e ainda tem conta. Quem saiu some da grade; o histórico dela continua.

    A conta infantil que o aplicativo cria ("Ana-kids", da Ana) só ganha janela enquanto alguém assiste nela."""
    vivas = {r[0] for r in c.execute("select pessoa from contas")}
    ja = {s["pessoa"] for s in buscar(c, servicos=servicos)}
    grade = {p: n for p, n in nomes(c).items() if p in ja and (p in vivas or not vivas)}
    return [n for p, n in grade.items() if infantis or not (INFANTIL and p.endswith(INFANTIL) and p.removesuffix(INFANTIL) in (vivas or grade))]


def buscar(c, de=None, ate=None, pessoa=None, obra=None, minimo=MIN_TELA, servicos=None):
    """`servicos`: só as sessões desses (um servidor pode ter mais de um: o primeiro Jellyfin e o Stremio que toca por ele)."""
    q, v = "select * from sessoes where teste=0 and minutos>=?", [minimo]
    for cond, valor in (("fim>?", de), ("inicio<?", ate), ("pessoa=?", pessoa and pessoa.casefold()), ("obra=?", obra)):
        if valor is not None:
            q, v = q + f" and {cond}", v + [valor]
    if servicos:
        q, v = q + f" and servico in ({','.join('?' * len(servicos))})", v + list(servicos)
    grafia = nomes(c)
    return [dict(r, usuario=grafia[r["pessoa"]]) for r in c.execute(q + " order by inicio, id", v)]


def pico(sessoes):
    """(máximo de pessoas diferentes ao mesmo tempo, instante). Quem sai no segundo em que outro entra não soma."""
    eventos = sorted([(s["inicio"], 1, s["pessoa"]) for s in sessoes] + [(s["fim"], 0, s["pessoa"]) for s in sessoes])
    vivos, melhor, quando = collections.Counter(), 0, None
    for t, entra, p in eventos:
        vivos[p] += 1 if entra else -1
        if not vivos[p]:
            del vivos[p]
        if len(vivos) > melhor:
            melhor, quando = len(vivos), t
    return melhor, quando


def meia_noite(dia):
    return int(dt.datetime.combine(dia, dt.time(), FUSO).timestamp())


def dia_de(t):
    return dt.datetime.fromtimestamp(t, FUSO).date()


def publico(s, capas):
    o = capas.get(s["obra"], {})
    return {"id": s["id"], "quem": s["usuario"], "obra": s["obra"], "ep": s["episodio"], "nomeEp": s["nome_ep"],
            "inicio": s["inicio"], "fim": s["fim"], "min": s["minutos"], "app": s["app"], "aparelho": s["aparelho"],
            "modo": s["modo"], "servico": s["servico"], "vivo": s.get("vivo", False), "capa": o.get("item") if o.get("capa") else None,
            "fundo": o.get("item") if o.get("fundo") else None}


def capas(c):
    return {r["nome"]: dict(r) for r in c.execute("select * from obras")}


def dia(c, data, servicos=None):
    de, ate = meia_noite(data), meia_noite(data + dt.timedelta(days=1))
    s = sorted(buscar(c, de, ate, servicos=servicos) + saindo(c, de, ate, servicos), key=lambda x: x["inicio"])
    k = capas(c)
    minutos = sum((min(x["fim"], ate) - max(x["inicio"], de)) / 60 for x in s)
    maximo, quando = pico([dict(x, inicio=max(x["inicio"], de), fim=min(x["fim"], ate)) for x in s])
    return {"data": data.isoformat(), "de": de, "ate": ate, "sessoes": [publico(x, k) for x in s],
            "minutos": round(minutos), "pessoas": len({x["pessoa"] for x in s}), "pico": maximo, "picoEm": quando}


def historico(c, pessoa=None, obra=None, antes=None, limite=60, antes_id=0, servicos=None, agora=None):
    """`antes` e `antes_id` são o fim e o id da última linha mostrada: o cron grava várias sessões com o mesmo fim.
    A primeira página começa por quem está assistindo e por quem acabou de parar, que ainda não estão em `sessoes`."""
    k, todas = capas(c), buscar(c, pessoa=pessoa, obra=obra, servicos=servicos)
    lista = [s for s in reversed(sorted(todas, key=lambda x: (x["fim"], x["id"]))) if not antes or (s["fim"], s["id"]) < (antes, antes_id)]
    abertas = [] if antes else [s for s in correndo(c, agora, servicos) + saindo(c, 0, 1 << 40, servicos)
                                if (not pessoa or s["pessoa"] == pessoa.casefold()) and (not obra or s["obra"] == obra)]
    todas += abertas
    return {"sessoes": [publico(s, k) for s in abertas + lista[:limite]], "temMais": len(lista) > limite,
            "total": len(todas), "minutos": sum(s["minutos"] for s in todas), "desde": todas[0]["inicio"] if todas else None,
            "pessoas": resumo(todas, "usuario"), "obras": resumo(todas, "obra", k)}


def resumo(sessoes, campo, capas_=None):
    g = collections.defaultdict(lambda: [0, 0, 0, collections.Counter()])
    for s in sessoes:
        x = g[s[campo]]
        x[0] += s["minutos"]
        x[1] += 1
        x[2] = max(x[2], s["fim"])
        x[3][s["obra" if campo == "usuario" else "usuario"]] += s["minutos"]
    r = [{"nome": n, "min": m, "vezes": v, "ultima": u, "mais": mais.most_common(1)[0][0], "outros": len(mais)}
         for n, (m, v, u, mais) in g.items()]
    if capas_ is not None:
        for x in r:
            o = capas_.get(x["nome"], {})
            x["capa"] = o.get("item") if o.get("capa") else None
    return sorted(r, key=lambda x: (-x["min"], x["nome"]))


def numeros(c, dias=30, agora=None, servicos=None):
    """Tudo do período [hoje-dias+1, agora]. Minutos partidos por hora do relógio, não jogados na hora do início."""
    agora = agora or int(time.time())
    hoje = dia_de(agora)
    de = meia_noite(hoje - dt.timedelta(days=dias - 1)) if dias else None
    s = [x for x in buscar(c, de, servicos=servicos) if x["inicio"] < agora]
    if not s:
        return {"dias": [], "horas": [0] * 24, "semana": [[0] * 24 for _ in range(7)], "minutos": 0, "pessoas": [], "obras": [],
                "pico": 0, "picoEm": None, "picoQuem": [], "sessoes": 0, "modos": {}}
    de = de or meia_noite(dia_de(s[0]["inicio"]))
    por_dia = {}
    d = dia_de(de)
    while d <= hoje:
        por_dia[d] = {"data": d.isoformat(), "min": 0.0, "quem": set(), "s": []}
        d += dt.timedelta(days=1)
    grade = [[0.0] * 24 for _ in range(7)]
    for x in s:
        t = max(x["inicio"], de)
        while t < min(x["fim"], agora):
            ate = min((t // 3600 + 1) * 3600, x["fim"], agora)
            q = dt.datetime.fromtimestamp(t, FUSO)
            p = por_dia[q.date()]
            p["min"] += (ate - t) / 60
            p["quem"].add(x["pessoa"])
            if not p["s"] or p["s"][-1] is not x:
                p["s"].append(x)
            grade[q.weekday()][q.hour] += (ate - t) / 60
            t = ate
    maximo, quando = pico(s)
    linhas = []
    for d, p in por_dia.items():
        a, b = meia_noite(d), meia_noite(d + dt.timedelta(days=1))
        m, _ = pico([dict(x, inicio=max(x["inicio"], a), fim=min(x["fim"], b)) for x in p["s"]])
        linhas.append({"data": p["data"], "min": round(p["min"]), "pessoas": len(p["quem"]), "pico": m})
    return {"dias": linhas, "semana": [[round(v) for v in l] for l in grade],
            "horas": [round(sum(l[h] for l in grade)) for h in range(24)],
            "minutos": round(sum(p["min"] for p in por_dia.values())), "sessoes": len(s), "pico": maximo, "picoEm": quando,
            "picoQuem": sorted({x["usuario"] for x in s if quando is not None and x["inicio"] <= quando < x["fim"]}),
            "pessoas": resumo(s, "usuario"), "obras": resumo(s, "obra", capas(c)),
            "modos": dict(collections.Counter(x["modo"] for x in s))}


def nunca_vistos(c):
    """Obras da biblioteca que ninguém abriu: nem marcada em conta do Jellyfin, nem no histórico (que inclui o Stremio)."""
    vistas = {r[0] for r in c.execute("select distinct obra from sessoes where teste=0 and minutos>=?", (MIN_TELA,))}
    tudo = [r for r in c.execute("select * from obras where visto is not null order by desde desc, nome")]
    r = [{"nome": o["nome"], "tipo": "filme" if o["tipo"] == "Movie" else "série", "desde": o["desde"],
          "capa": o["item"] if o["capa"] else None} for o in tudo if not o["visto"] and o["nome"] not in vistas]
    lido = meta(c, "vistos_lido")
    return {"obras": r, "filmes": sum(o["tipo"] == "Movie" for o in tudo), "series": sum(o["tipo"] == "Series" for o in tudo),
            "lido": int(lido) if lido else None}
