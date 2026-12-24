"""O que é igual em todo servidor lido por uma linha própria: endereço, chave, a última leitura boa e desde quando está mudo.

Um que não responde nunca atrasa nem apaga os outros. A chave fica num arquivo só do dono (0600) e vai apenas no cabeçalho, nunca em
endereço, erro ou registro."""
import http.client
import re
import threading
import time
from urllib.parse import urlsplit

import conf

VALE = 30            # s: leitura mais velha que isto = servidor sem resposta
TETO = 16 << 20      # bytes por resposta


class Recusou(RuntimeError):
    def __init__(self, codigo, quem="plex"):
        super().__init__(f"{quem} respondeu {codigo}")
        self.codigo = codigo


FALHA = (OSError, http.client.HTTPException, ValueError, Recusou)
LETRA = {"jf": "j", "em": "e", "px": "p"}


def marca(chave):
    """De qual servidor é uma sessão (`jf2:…`, `em1:…`, `px:1:…`) ou uma imagem (`j2-…`, `e1-…`, `p1-…`), em letra e número: "j2".
    Vazio = do primeiro Jellyfin, que não leva marca, ou do Stremio que toca por ele."""
    m = re.match(r"(jf|em)(\d{1,2}):|(px):(\d{1,2}):|([jep])(\d{1,2})-", chave if isinstance(chave, str) else "")
    return LETRA.get(m[1] or m[3], m[5]) + (m[2] or m[4] or m[6]) if m else ""


class Vigia:
    tipo = "Plex"
    porta = 32400

    def __init__(self, n, nome, endereco):
        u = urlsplit(endereco)
        if u.scheme not in ("http", "https") or not u.hostname:
            raise ValueError(f"endereço do {self.tipo}")
        self.n, self.nome, self.etiqueta = n, nome, f"{self.tipo.casefold()} {n}"
        self.casa, self.seguro, self.raiz = (u.hostname, u.port or (443 if u.scheme == "https" else self.porta)), u.scheme == "https", u.path.rstrip("/")
        self.servico = self.tipo
        self.rotulo = nome if self.tipo.casefold() in nome.casefold() else f"{self.tipo} {nome}"
        self.leitura, self.nasceu = (0, {}), time.time()
        self.chave_ruim = False      # a última leitura falhou por causa da chave, não por queda

    def ligar(self, metodo, caminho, cabecalho, corpo=None, prazo=10, teto=TETO):
        """(tipo, corpo). Não segue desvio: a chave só vai ao endereço da configuração."""
        c = (http.client.HTTPSConnection if self.seguro else http.client.HTTPConnection)(*self.casa, timeout=prazo)
        try:
            c.request(metodo, self.raiz + caminho, corpo, cabecalho)
            r = c.getresponse()
            dados = r.read(teto + 1)
        finally:
            c.close()
        if r.status // 100 != 2 or len(dados) > teto:
            raise Recusou(r.status, self.tipo.casefold())
        return r.getheader("Content-Type") or "", dados

    @property
    def comecos(self):
        """Como começam as chaves das sessões daqui."""
        return (self.fonte,)

    @property
    def servicos(self):
        return (self.servico,)

    def atualizar(self):
        t = time.time()
        novas = self.sessoes()
        if t >= self.leitura[0]:
            self.leitura = (t, novas)

    def recente(self, agora=None):
        return (agora or time.time()) - self.leitura[0] <= VALE

    def calado(self, agora=None):
        """Desde quando não responde, para a tela. None = está bem, ou o painel acabou de ligar."""
        desde = max(self.leitura[0], self.nasceu)
        return {"nome": self.nome, "servico": self.servico, "desde": int(desde), **({"chave": True} if self.chave_ruim else {})} \
            if (agora or time.time()) - desde > VALE else None

    def vigiar(self, parar, ritmo, erro):
        ultimo = None
        while not parar.is_set():
            t = time.time()
            try:
                self.atualizar()
                ultimo, self.chave_ruim = None, False
            except Exception as e:  # noqa: BLE001 — servidor fora do ar: a tela avisa e a próxima volta tenta de novo
                if type(e) is not ultimo:      # um registro por tipo de falha, não um a cada 10 s
                    erro(self.etiqueta, e)
                self.chave_ruim = isinstance(e, (conf.SemChave, FileNotFoundError, PermissionError)) or isinstance(e, Recusou) and e.codigo in (401, 403)
                ultimo = type(e)
            while not parar.wait(1) and time.time() - t < ritmo():
                pass

    def comecar(self, parar, ritmo, erro):
        self.nasceu = time.time()
        threading.Thread(target=self.vigiar, args=(parar, ritmo, erro), daemon=True).start()


def batizar(servidores):
    """O nome que vai para o histórico. O primeiro de cada tipo guarda o nome do tipo: acrescentar outro depois não muda o que já foi gravado."""
    usados = set()
    for p in servidores:
        p.servico = p.tipo if not usados else p.rotulo if p.rotulo not in usados else f"{p.tipo} {p.n}"
        usados.add(p.servico)
    return servidores
