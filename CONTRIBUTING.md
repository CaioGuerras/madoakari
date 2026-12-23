# Como contribuir

Obrigado por querer ajudar. *(English is welcome in issues and pull requests.)*

## Antes de começar

- Problema ou ideia: abra uma issue. Para mudança grande, combine antes de escrever o código.
- Falha de segurança: siga o [SECURITY.md](SECURITY.md).

## Rodar e testar

```bash
python3 demo.py                                          # o painel com dados inventados, em http://localhost:8302
python3 -m venv .venv && . .venv/bin/activate && pip install cryptography
PAINEL_CONFIG=testes/config.json python3 -m unittest discover -s testes -p 'test_*.py'
```

Os testes não falam com servidor nenhum. Quem mexe em HTML, CSS ou JavaScript só precisa recarregar a página.

## Regras do projeto

- **Uma dependência só,** a `cryptography`. A `maxminddb` é opcional e serve apenas para as cidades. Nada de etapa de
  montagem nem de biblioteca de JavaScript.
- **Sem dado de verdade.** Nome, cidade, IP, token e chave não entram em código, teste, imagem nem issue.
- **O IP de quem assiste nunca vai para o banco,** nem para a tela, nem para fora da máquina.
- **As imagens saem da demonstração,** com `docs/capturar.py` (pede o Playwright).
- **A interface é em português do Brasil,** com frases curtas.
- **Python 3.10 ou mais novo.**
- Correção de defeito vem com um teste que falhava antes.

## Pull request

- Um assunto por vez.
- Os testes passam.
- Mudou algo que o README conta? Atualize o `README.md` e o `README.en.md`.
- Usou IA? Tudo bem. Leia, entenda e teste o que mandou.

Ao enviar, você aceita que a sua contribuição siga a [licença MIT](LICENSE) do projeto.
