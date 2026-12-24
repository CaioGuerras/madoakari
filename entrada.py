"""Entrada do painel: passkey (Face ID, digital, PIN do aparelho) ou usuário e senha.

- A senha é criada pela própria pessoa, já dentro do painel (Mais > Ajustes). Aqui fica só o nome e o scrypt dela; errar demais
  fecha a porta da senha por um tempo, e a passkey continua entrando.
- A primeira passkey entra por um convite de uso único: `python3 servidor.py --convite` mostra um link que vale 10 minutos.
  Quem já entrou gera convite para outro aparelho pela própria tela.
- O arquivo de login (0600) guarda a chave PÚBLICA da passkey e o hash do cookie, do convite e da senha. IP não é guardado:
  a contagem de erros fica só na memória e usa um código que não volta a ser endereço.
- O desafio da passkey é assinado e tem hora marcada, em vez de ficar numa lista: enchente de pedidos não derruba quem entra.
Adaptado do painel das IAs (10/12). Só ES256, RS256 e Ed25519."""
import base64
import contextlib
import fcntl
import hashlib
import hmac
import ipaddress
import json
import os
import secrets
import struct
import threading
import time

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, ed25519, padding, rsa

import conf
import dados

ARQ = f"{dados.PASTA}/login.json"
COOKIE = "__Host-sessao" if conf.SEGURO else "sessao"
DIAS, CONVITE, DESAFIO = 90, 600, 180       # validade: sessão em dias; convite e desafio em segundos
ALGS = {-7: ec.EllipticCurvePublicKey, -257: rsa.RSAPublicKey, -8: ed25519.Ed25519PublicKey}
ERROS, ESPERA, TETO = 5, 900, 60      # senha: erros por origem, segundos fechada, erros por hora somando todo mundo
SENHA_MINIMA = 8
_SEGREDO, _USADOS, _TRAVA = secrets.token_bytes(32), {}, threading.Lock()
_FALHAS, _CONTA, _UMA = {}, threading.Lock(), threading.Lock()      # origem -> horas dos erros; _UMA = um cálculo por vez


def b64u(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def d64u(s):
    return base64.urlsafe_b64decode(str(s) + "=" * (-len(str(s)) % 4))


def _h(t):
    return hashlib.sha256((t or "").encode()).hexdigest()


def _ler():
    try:
        with open(ARQ) as f:
            d = json.load(f)
    except FileNotFoundError:
        d = {}
    return {"usuario": b64u(secrets.token_bytes(16)), "sessoes": {}, "chaves": [], "convites": {}, **d}


@contextlib.contextmanager
def _mudar():
    """Lê, deixa mudar e grava inteiro. A trava vale entre processos: o --convite roda fora do servidor."""
    os.makedirs(os.path.dirname(ARQ), mode=0o700, exist_ok=True)
    with _TRAVA, os.fdopen(os.open(ARQ + ".trava", os.O_WRONLY | os.O_CREAT, 0o600), "w") as t:
        fcntl.flock(t, fcntl.LOCK_EX)
        d = _ler()
        yield d
        agora = time.time()
        d["sessoes"] = {k: v for k, v in d["sessoes"].items() if v["exp"] > agora}
        d["convites"] = {k: v for k, v in d["convites"].items() if v > agora}
        with os.fdopen(os.open(ARQ + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
        os.replace(ARQ + ".tmp", ARQ)


# ---------- sessão (cookie) ----------

def token(cabecalho):
    for parte in (cabecalho or "").split(";"):
        k, _, v = parte.strip().partition("=")
        if k == COOKIE and 0 < len(v) <= 100:
            return v
    return ""


def sessao(tk):
    """A sessão deste cookie, ou None. Usar renova por mais 90 dias (grava no máximo uma vez por hora)."""
    k, agora = _h(tk), time.time()
    s = _ler()["sessoes"].get(k) if tk else None
    if not s or s["exp"] < agora:
        return None
    if agora - s["visto"] > 3600:
        with _mudar() as d:
            if k in d["sessoes"]:
                d["sessoes"][k].update(visto=agora, exp=agora + DIAS * 86400)
    return s


def cookie(tk, dura=DIAS * 86400):
    return f"{COOKIE}={tk}; Path=/; HttpOnly; SameSite=Lax; Max-Age={dura}" + ("; Secure" if conf.SEGURO else "")


def _nova_sessao(d, aparelho, passkey):
    tk, agora = secrets.token_urlsafe(32), time.time()
    d["sessoes"][_h(tk)] = {"id": secrets.token_hex(6), "criada": agora, "visto": agora, "exp": agora + DIAS * 86400,
                            "aparelho": str(aparelho or "aparelho")[:60], "passkey": passkey}
    return tk


def sair(tk):
    with _mudar() as d:
        d["sessoes"].pop(_h(tk), None)


# ---------- convite ----------

def convite():
    tk = secrets.token_urlsafe(24)
    with _mudar() as d:
        d["convites"][_h(tk)] = time.time() + CONVITE
    return f"{conf.ORIGEM}/#convite={tk}"      # depois do #: não chega ao servidor nem a log


def convite_vale(tk):
    return bool(tk) and _ler()["convites"].get(_h(tk), 0) > time.time()


# ---------- passkey ----------

def _assina(sorteio, tipo, dono):
    return hmac.digest(_SEGREDO, sorteio + f"{tipo}|{dono}".encode(), "sha256")


def _desafio(tipo, dono=""):
    s = secrets.token_bytes(16) + struct.pack(">Q", int(time.time()) + DESAFIO)
    return b64u(s + _assina(s, tipo, dono))


def _do_app():
    """No app do Android a passkey pode vir com a impressão da chave que assinou o app, em vez do endereço. Vale só a do assetlinks.json."""
    with open(f"{os.path.dirname(os.path.realpath(__file__))}/telas/.well-known/assetlinks.json") as f:
        return {"android:apk-key-hash:" + b64u(bytes.fromhex(i.replace(":", ""))) for a in json.load(f) for i in a["target"]["sha256_cert_fingerprints"]}


def _cliente(cdj, tipo, dono=""):
    """Confere o que o navegador (ou o app) assinou: tipo, endereço e desafio. Devolve (bytes, desafio)."""
    cru = d64u(cdj)
    c = json.loads(cru)
    if c.get("type") != tipo or c.get("origin") not in {conf.ORIGEM, *_do_app()} or c.get("crossOrigin"):
        raise ValueError("endereço ou tipo errado")
    d = d64u(c.get("challenge", ""))
    if len(d) != 56 or not hmac.compare_digest(d[24:], _assina(d[:24], tipo, dono)) or struct.unpack(">Q", d[16:24])[0] < time.time():
        raise ValueError("desafio vencido; tente de novo")
    return cru, d


def _gastar(desafio):
    """Desafio vale uma vez. Só entra na lista depois da assinatura conferida, então ninguém de fora a enche."""
    agora = time.time()
    with _TRAVA:
        for k in [k for k, v in _USADOS.items() if v < agora]:
            del _USADOS[k]
        if desafio in _USADOS:
            raise ValueError("desafio repetido")
        _USADOS[desafio] = agora + DESAFIO


def _autenticador(ad, cadastro=False):
    if len(ad) < 37 or not hmac.compare_digest(ad[:32], hashlib.sha256(conf.HOST.encode()).digest()):
        raise ValueError("endereço errado")
    if ad[32] & 0x05 != 0x05:
        raise ValueError("faltou confirmar com digital, rosto ou PIN")
    if cadastro and not ad[32] & 0x40:
        raise ValueError("sem chave no cadastro")
    return int.from_bytes(ad[33:37], "big")


def opcoes_cadastro(convite_tk):
    if not convite_vale(convite_tk):
        return 403, {"erro": "Este convite venceu ou já foi usado."}
    with _mudar() as d:      # grava o identificador sorteado na primeira vez
        pass
    return 200, {"challenge": _desafio("webauthn.create", _h(convite_tk)), "rp": {"id": conf.HOST, "name": conf.NOME},
                 "user": {"id": d["usuario"], "name": conf.NOME, "displayName": conf.NOME},
                 "pubKeyCredParams": [{"type": "public-key", "alg": a} for a in (-7, -8, -257)],
                 "authenticatorSelection": {"residentKey": "required", "requireResidentKey": True, "userVerification": "required"},
                 "excludeCredentials": [{"type": "public-key", "id": c["id"]} for c in d["chaves"]], "attestation": "none", "timeout": 120000}


def cadastrar(corpo):
    """{convite, id, clientDataJSON, authenticatorData, publicKey (SPKI), alg, aparelho} -> (código, resposta, cookie ou None)."""
    try:
        dono = _h(corpo["convite"])
        _, desafio = _cliente(corpo["clientDataJSON"], "webauthn.create", dono)
        ad = d64u(corpo["authenticatorData"])
        _autenticador(ad, cadastro=True)
        n = int.from_bytes(ad[53:55], "big")
        if not n or b64u(ad[55:55 + n]) != corpo["id"]:
            raise ValueError("a chave não confere")
        alg, pub = int(corpo["alg"]), d64u(corpo["publicKey"])
        if alg not in ALGS or not isinstance(serialization.load_der_public_key(pub), ALGS[alg]):
            raise ValueError("tipo de chave não aceito")
        _gastar(desafio)
        nome = str(corpo.get("aparelho") or "passkey")[:60]
        with _mudar() as d:
            if d["convites"].pop(dono, 0) < time.time():
                raise ValueError("este convite venceu ou já foi usado")
            if any(c["id"] == corpo["id"] for c in d["chaves"]) or len(d["chaves"]) >= 20:
                raise ValueError("passkey repetida ou passkeys demais")
            d["chaves"].append({"id": corpo["id"], "pub": b64u(pub), "alg": alg, "nome": nome, "criada": time.time(), "usada": 0, "contador": 0})
            return 200, {"ok": True}, _nova_sessao(d, nome, corpo["id"])
    except Exception as e:  # noqa: BLE001 — resposta torta do navegador vira recusa, nunca erro 500
        return 400, {"erro": "Não deu para cadastrar" + (f": {e}" if type(e) is ValueError else "") + "."}, None


def opcoes_entrada():
    return 200, {"challenge": _desafio("webauthn.get"), "rpId": conf.HOST, "allowCredentials": [], "userVerification": "required",
                 "timeout": 120000}


def entrar(corpo):
    """{id, clientDataJSON, authenticatorData, signature, aparelho} -> (código, resposta, cookie ou None)."""
    try:
        cru, desafio = _cliente(corpo["clientDataJSON"], "webauthn.get")
        ad = d64u(corpo["authenticatorData"])
        cont = _autenticador(ad)
        c = next((x for x in _ler()["chaves"] if x["id"] == corpo["id"]), None)
        if not c:
            raise ValueError("esta passkey não está cadastrada aqui")
        k, msg, sig = serialization.load_der_public_key(d64u(c["pub"])), ad + hashlib.sha256(cru).digest(), d64u(corpo["signature"])
        extra = {-7: (ec.ECDSA(hashes.SHA256()),), -257: (padding.PKCS1v15(), hashes.SHA256()), -8: ()}[c["alg"]]
        k.verify(sig, msg, *extra)
        _gastar(desafio)
        with _mudar() as d:
            c = next((x for x in d["chaves"] if x["id"] == corpo["id"]), None)
            if not c:
                raise ValueError("esta passkey não está cadastrada aqui")
            if (cont or c["contador"]) and cont <= c["contador"]:
                raise ValueError("a passkey parece copiada")
            c.update(usada=time.time(), contador=cont)
            return 200, {"ok": True}, _nova_sessao(d, corpo.get("aparelho"), c["id"])
    except Exception as e:  # noqa: BLE001
        return 401, {"erro": "Não deu para entrar" + (f": {e}" if type(e) is ValueError else "") + "."}, None


# ---------- usuário e senha ----------

def _calcular(senha, sal):
    with _UMA:      # cada cálculo pede 32 MB e ~0,1 s: um por vez, para uma enchente não pesar na máquina
        return hashlib.scrypt(senha.encode(), salt=sal, n=2 ** 15, r=8, p=1, maxmem=2 ** 26, dklen=32)


def _origem(ip):
    """Código da rede de quem tenta, que só vale até o servidor religar. No IPv6 conta o bloco /64, que é de uma casa só."""
    try:
        r = ipaddress.ip_address(ip or "")
        ip = str(ipaddress.ip_network((ip, 64), strict=False)) if r.version == 6 else str(r)
    except ValueError:
        ip = "sem"
    return hmac.digest(_SEGREDO, ip.encode(), "sha256")[:12]


def _reservar(quem, agora):
    """Segundos até poder tentar de novo; 0 = pode. Já conta como erro, e acertar desconta: pedidos juntos não furam o limite."""
    with _CONTA:
        for k in list(_FALHAS):
            _FALHAS[k] = [x for x in _FALHAS[k] if x > agora - 3600]
            if not _FALHAS[k]:
                del _FALHAS[k]
        meus = [x for x in _FALHAS.get(quem, []) if x > agora - ESPERA]
        todos = sorted(x for v in _FALHAS.values() for x in v)
        falta = max(meus[-ERROS] + ESPERA - agora if len(meus) >= ERROS else 0, todos[-TETO] + 3600 - agora if len(todos) >= TETO else 0)
        if falta <= 0:
            _FALHAS.setdefault(quem, []).append(agora)
        return falta


def entrar_senha(corpo, ip):
    """{usuario, senha, aparelho} -> (código, resposta, cookie ou None). Não diz qual dos dois está errado."""
    nome, senha = str(corpo.get("usuario") or "").strip(), str(corpo.get("senha") or "")
    if not nome or not senha or len(nome) > 60 or len(senha) > 200:
        return 400, {"erro": "Preencha usuário e senha."}, None
    s = _ler().get("senha")
    if not s:
        return 409, {"erro": "Este painel ainda não tem senha. Entre com a passkey e crie uma em Ajustes."}, None
    quem, agora = _origem(ip), time.time()
    falta = _reservar(quem, agora)
    if falta > 0:
        return 429, {"erro": f"Muitas tentativas. Espere {int(falta // 60) + 1} min ou entre com a passkey."}, None
    certo = (hmac.compare_digest(_calcular(senha, d64u(s["sal"])), d64u(s["hash"]))
             & hmac.compare_digest(nome.casefold().encode(), s["nome"].casefold().encode()))
    if not certo:
        return 401, {"erro": "Usuário ou senha não conferem."}, None
    with _CONTA:
        _FALHAS.pop(quem, None)
    with _mudar() as d:
        if (d.get("senha") or {}).get("hash") != s["hash"]:      # trocada enquanto conferia
            return 401, {"erro": "Usuário ou senha não conferem."}, None
        d["senha"]["usada"] = agora
        return 200, {"ok": True}, _nova_sessao(d, corpo.get("aparelho"), "senha")


def mudar_senha(corpo, tk):
    """{usuario, senha} cria ou troca; {tirar: true} tira. As outras sessões abertas pela senha antiga acabam na hora."""
    nova = None
    if not corpo.get("tirar"):
        nome, senha = str(corpo.get("usuario") or "").strip(), str(corpo.get("senha") or "")
        if not 1 <= len(nome) <= 60:
            return 400, {"erro": "Escreva um usuário de até 60 letras."}
        if not SENHA_MINIMA <= len(senha) <= 200:
            return 400, {"erro": f"A senha precisa de pelo menos {SENHA_MINIMA} letras ou números."}
        if senha.casefold() == nome.casefold():
            return 400, {"erro": "A senha não pode ser igual ao usuário."}
        sal = secrets.token_bytes(16)
        nova = {"nome": nome, "sal": b64u(sal), "hash": b64u(_calcular(senha, sal)), "criada": time.time(), "usada": 0}
    with _mudar() as d:
        if not nova and not d.get("senha"):
            return 404, {"erro": "Não há senha para tirar."}
        if not nova and not d["chaves"]:
            return 409, {"erro": "Sem passkey cadastrada, a senha é a única entrada."}
        d["senha"], eu = nova, _h(tk)
        d["sessoes"] = {k: s for k, s in d["sessoes"].items() if s.get("passkey") != "senha" or k == eu}
    return 200, {"ok": True}


# ---------- aparelhos ----------

def conta(tk):
    d, agora, atual = _ler(), time.time(), _h(tk)
    senha = d.get("senha")
    return {"passkeys": [{x: c[x] for x in ("id", "nome", "criada", "usada")} for c in d["chaves"]],
            "senha": {x: senha[x] for x in ("nome", "criada", "usada")} if senha else None,
            "sessoes": sorted(({"id": s["id"], "aparelho": s["aparelho"], "criada": s["criada"], "visto": s["visto"], "atual": k == atual,
                                "senha": s.get("passkey") == "senha"}
                               for k, s in d["sessoes"].items() if s["exp"] > agora), key=lambda x: -x["visto"])}


def remover(ident):
    """Tira uma passkey (e as sessões abertas por ela) ou encerra uma sessão. A última passkey não sai: trancaria todo mundo do lado de fora."""
    with _mudar() as d:
        if any(c["id"] == ident for c in d["chaves"]):
            if len(d["chaves"]) == 1:
                return 409, {"erro": "Esta é a única passkey. Cadastre outra antes de tirar esta."}
            d["chaves"] = [c for c in d["chaves"] if c["id"] != ident]
            d["sessoes"] = {k: s for k, s in d["sessoes"].items() if s.get("passkey") != ident}
            return 200, {"ok": True}
        antes = len(d["sessoes"])
        d["sessoes"] = {k: s for k, s in d["sessoes"].items() if s["id"] != ident}
        return (200, {"ok": True}) if len(d["sessoes"]) < antes else (404, {"erro": "Não achei."})
