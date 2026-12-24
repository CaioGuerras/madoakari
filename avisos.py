#!/usr/bin/env python3
"""Avisos no Telegram: um por pessoa quando ela começa, outro só depois de 30 min parada.
Pausa, retomada e episódio seguinte não avisam. O coletor chama `olhar` a cada leitura; quem envia é o `carteiro`, em outra
linha, porque o Telegram pode demorar um minuto e a tela ao vivo não espera. `avisos.py --teste` manda um aviso de teste."""
import datetime as dt
import html
import http.client
import json
import re
import sys
import time

import conf
import dados

sys.dont_write_bytecode = True
PARADA = 1800        # s sem ninguém na tela para o próximo começo valer aviso
FIRME = 60           # s: antes disso a pessoa só abriu e fechou
BURACO = 300         # s sem leitura: não dá para saber quando cada um começou; quem já está na tela não é avisado
DESISTE = 900        # s tentando enviar
TIPOS = ("comecou", "recorde", "convertendo", "aparelho", "terminou")
PADRAO = {"ligado": True, "tipos": {t: t == "comecou" for t in TIPOS}, "silenciados": [conf.DONO] if conf.DONO else [], "silencio": None}
HORA = re.compile(r"([01]\d|2[0-3]):[0-5]\d")


# ---------- preferências ----------

def preferencias(c):
    p = json.loads(dados.meta(c, "avisos", "{}"))
    return {**PADRAO, **p, "tipos": {**PADRAO["tipos"], **p.get("tipos", {})}}


def mudar(c, m):
    """Uma mudança por vez: {ligado}, {tipo, avisar}, {pessoa, avisar} ou {silencio: {de, ate} | null}."""
    with c:
        c.execute("begin immediate")
        p, campos = preferencias(c), set(m)
        if campos == {"ligado"} and isinstance(m["ligado"], bool):
            p["ligado"] = m["ligado"]
        elif campos == {"tipo", "avisar"} and m["tipo"] in TIPOS and isinstance(m["avisar"], bool):
            p["tipos"][m["tipo"]] = m["avisar"]
        elif campos == {"pessoa", "avisar"} and isinstance(m["pessoa"], str) and isinstance(m["avisar"], bool):
            quem = m["pessoa"].casefold()
            if quem not in {conf.DONO, *dados.nomes(c), *(r[0] for r in c.execute("select pessoa from contas"))}:
                raise ValueError("pessoa")
            p["silenciados"] = sorted(set(p["silenciados"]) - {quem} | (set() if m["avisar"] else {quem}))
        elif campos == {"silencio"}:
            if m["silencio"] is not None and not horario(m["silencio"]):
                raise ValueError("o silêncio precisa começar e terminar em horas diferentes")
            p["silencio"] = m["silencio"]
        else:
            raise ValueError("preferência")
        dados.gravar_meta(c, "avisos", json.dumps(p, ensure_ascii=False))


def horario(s):
    return (isinstance(s, dict) and set(s) == {"de", "ate"} and all(isinstance(x, str) and HORA.fullmatch(x) for x in s.values())
            and s["de"] != s["ate"])


def calado(silencio, quando):
    if not silencio:
        return False
    h, de, ate = hora(quando), silencio["de"], silencio["ate"]
    return de <= h < ate if de < ate else h >= de or h < ate


def hora(t):
    return dt.datetime.fromtimestamp(t, dados.FUSO).strftime("%H:%M")


# ---------- o que vale aviso ----------

def olhar(c, agora, anterior=None, servidores=None, cegos=()):
    """Depois de cada leitura. `anterior` = hora da leitura de antes. Presença, aparelhos e recorde seguem mesmo com o aviso calado:
    ligar um aviso depois não solta os atrasados. `servidores` = {começo da chave: leitura de antes} de cada servidor que respondeu;
    `cegos` = nome dos que não responderam."""
    with c:
        c.execute("begin immediate")
        p = preferencias(c)
        calada = not p["ligado"] or calado(p["silencio"], agora)
        desde = int(dados.meta(c, "vigiando_desde", 0))
        if not desde or agora - (anterior or 0) > BURACO:
            desde = max(int(agora), c.execute("select coalesce(max(inicio),0) from agora").fetchone()[0])     # a leitura pode demorar
            dados.gravar_meta(c, "vigiando_desde", desde)
        for f, lido in (servidores or {}).items():
            if agora - lido > BURACO:      # o mesmo cuidado, só para o servidor que voltou agora
                dados.gravar_meta(c, f"vigiando_desde:{f}", max(int(agora), c.execute(
                    "select coalesce(max(inicio),0) from agora where substr(chave,1,?)=?", (len(f), f)).fetchone()[0]))
        marcas = {f: int(dados.meta(c, f"vigiando_desde:{f}", 0)) for f in servidores or {}}

        def avisar(tipo, resto, quando, texto, pessoa=None):
            if not calada and p["tipos"][tipo] and pessoa not in p["silenciados"]:
                c.execute("insert or ignore into avisos(chave,quando,criado,tentar,estado,texto) values(?,?,?,?,'fila',?)",
                          (f"{tipo}|{resto}", int(quando), int(agora), int(agora), texto))

        vistos = {r["pessoa"]: r["visto"] for r in c.execute("select * from presenca")}
        presentes = set()
        for l in c.execute("select * from agora where saiu is null order by inicio").fetchall():
            s = json.loads(l["dados"])
            if dados.eh_teste(s["usuario"], s["app"]) or agora - l["inicio"] < FIRME:
                continue
            pessoa, nome = s["usuario"].casefold(), f"<b>{html.escape(s['usuario'], False)}</b>"
            aparelho, onde = lugar(s["app"])
            ultimo = max(vistos.get(pessoa) or 0, c.execute("select coalesce(max(fim),0) from sessoes where pessoa=? and minutos>=?",
                                                            (pessoa, dados.MIN_TELA)).fetchone()[0]) if pessoa not in presentes else agora
            if l["inicio"] > max([desde, *(m for f, m in marcas.items() if l["chave"].startswith(f))]) and l["inicio"] - ultimo > PARADA:
                avisar("comecou", f"{pessoa}|{l['inicio']}", l["inicio"], f"▶️ {nome} começou a assistir\n{titulo(s)}\n{onde}", pessoa)
            if aparelho and c.execute("insert or ignore into aparelhos values(?,?)", (pessoa, aparelho)).rowcount and not c.execute(
                    "select 1 from sessoes where pessoa=? and aparelho=? limit 1", (pessoa, aparelho)).fetchone():
                avisar("aparelho", f"{pessoa}|{aparelho}", l["inicio"], f"📱 {nome} está em um aparelho novo\n{onde}", pessoa)
            if (s.get("conversao") or {}).get("video"):
                avisar("convertendo", f"{l['chave']}|{l['inicio']}", agora, f"⚙️ O servidor está convertendo o vídeo de {nome}\n{titulo(s)}\n{onde}", pessoa)
            presentes.add(pessoa)
            c.execute("insert into presenca values(?,?,?) on conflict(pessoa) do update set visto=excluded.visto, nome=excluded.nome",
                      (pessoa, int(agora), s["usuario"]))

        for r in c.execute("select * from presenca where visto>=? and visto between ? and ?", (desde, agora - PARADA - DESISTE, agora - PARADA)).fetchall():
            onde = c.execute("select servico from sessoes where pessoa=? order by fim desc limit 1", (r["pessoa"],)).fetchone()
            if onde and onde[0] in cegos:
                continue      # o servidor dela não responde: não dá para dizer que terminou
            avisar("terminou", f"{r['pessoa']}|{r['visto']}", r["visto"],
                   f"⏹ <b>{html.escape(r['nome'], False)}</b> terminou de assistir às {hora(r['visto'])}", r["pessoa"])

        maior = dados.meta(c, "recorde_gente")
        maior = int(maior) if maior else dados.pico(dados.buscar(c))[0]
        if len(presentes) > maior or not dados.meta(c, "recorde_gente"):
            dados.gravar_meta(c, "recorde_gente", max(maior, len(presentes)))
        if len(presentes) > maior:
            avisar("recorde", len(presentes), agora, f"🏮 Recorde: {len(presentes)} pessoas assistindo ao mesmo tempo")


def titulo(s):
    obra, ep, _ = dados.separar(s["titulo"])
    m = re.fullmatch(r"S(\d+)E(\d+)", ep)
    return html.escape(obra + (f", T{int(m[1])} E{int(m[2])}" if m else ""), False)


def lugar(app):
    """(nome do aparelho, texto como na tela)."""
    app, _, aparelho = (app or "").partition(" · ")
    app = app.split(" (")[0]
    texto = (f"{app} no navegador" if aparelho == "Navegador" else f"{aparelho}, com {app}" if app and aparelho
             else aparelho or app or "Aparelho não informado")
    return aparelho, html.escape(texto, False)


# ---------- envio ----------

def entregar(c, enviar, agora):
    """Uma passada na fila. Falhou, tenta de novo a cada minuto; depois de 15 min o aviso já não serve."""
    for a in c.execute("select * from avisos where estado='fila' and tentar<=? order by id", (agora,)).fetchall():
        atraso = agora - a["criado"]
        if atraso > DESISTE:
            fim = ("perdido", a["tentar"])
        else:
            texto = a["texto"]
            if atraso > 120 and not a["chave"].startswith("terminou|"):
                texto = re.sub(r"$", f" (às {hora(a['quando'])})", texto, count=1, flags=re.M)
            try:
                enviar(texto)
                fim = ("enviado", a["tentar"])
            except (Exception, SystemExit) as e:  # noqa: BLE001 — ferramenta de fora pode desistir com SystemExit
                print(f"aviso não saiu: {type(e).__name__}", file=sys.stderr, flush=True)
                fim = ("fila", int(agora) + 60)
        with c:
            c.execute("update avisos set estado=?, tentar=? where id=?", (*fim, a["id"]))


def carteiro(caminho, enviar, parar):
    c = dados.abrir(caminho)
    while not parar.is_set():
        try:
            entregar(c, enviar, time.time())
        except Exception as e:  # noqa: BLE001 — banco ocupado: tenta na próxima volta
            print(f"fila de avisos: {type(e).__name__}", file=sys.stderr, flush=True)
        parar.wait(5)


def telegram(texto):
    """Uma mensagem, sem som. O token só vai no endereço do pedido: por isso o erro sai sem ele."""
    if hasattr(conf.DA_CASA, "telegram"):
        return conf.DA_CASA.telegram(texto)
    corpo = {"chat_id": conf.TELEGRAM_CONVERSA, "text": texto, "parse_mode": "HTML", "disable_notification": True,
             **({"message_thread_id": conf.TELEGRAM_TOPICO} if conf.TELEGRAM_TOPICO else {})}
    c = http.client.HTTPSConnection("api.telegram.org", timeout=20)
    try:
        c.request("POST", f"/bot{conf.segredo(conf.TELEGRAM_SEGREDO)}/sendMessage", json.dumps(corpo), {"Content-Type": "application/json"})
        r = c.getresponse()
        r.read()
    finally:
        c.close()
    if r.status != 200:
        raise RuntimeError(f"telegram respondeu {r.status}")


# ---------- tela ----------

def tela(c):
    p = preferencias(c)
    nomes = {n.casefold(): n for n in dados.moradores(c, infantis=True)}
    for q in p["silenciados"]:
        nomes.setdefault(q, dados.nomes(c).get(q, q))
    ultimos = [{"texto": html.unescape(re.sub(r"<[^>]+>", "", a["texto"].split("\n")[0])).split(" ", 1)[1], "quando": a["quando"], "estado": a["estado"]}
               for a in c.execute("select * from avisos order by id desc limit 5")]
    return {"canal": conf.AVISA, "ligado": p["ligado"], "tipos": p["tipos"], "silencio": p["silencio"], "ultimos": ultimos,
            "pessoas": [{"nome": n, "avisar": q not in p["silenciados"]} for q, n in sorted(nomes.items())]}


if __name__ == "__main__":
    if sys.argv[1:] != ["--teste"]:
        sys.exit(__doc__)
    if not conf.AVISA:
        sys.exit("config.json: falta o bloco telegram")
    telegram(f"🔔 Teste dos avisos do {html.escape(conf.NOME)}\nDaqui em diante, um aviso por pessoa quando ela começa a assistir.")
