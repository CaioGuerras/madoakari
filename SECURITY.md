# Segurança

## Como avisar uma falha

Não abra uma issue. Na aba **Security** deste repositório, use **Report a vulnerability**: só quem cuida do projeto lê.
Conte o que dá para fazer com a falha e como repetir, de preferência com `python3 demo.py`. Não mande dado de verdade:
nem nome, nem IP, nem token, nem chave.

## O que conta como falha

- Ver qualquer dado, ou mandar mensagem e encerrar sessão, sem login.
- Entrar sem a passkey ou a senha, ou reaproveitar um convite vencido ou já usado.
- Chave, token, IP ou coordenada exata de alguém aparecer na tela, no registro, em um erro ou no banco.
- Uma página de outro site conseguir agir no painel de quem está logado.
- Nome de filme, de pessoa ou de aparelho virar código na tela.
- O painel mandar dado de quem assiste para fora, além do aviso do Telegram que você ligou.

## O que já é assim de propósito

- Quem tem login vê tudo. O painel é de quem cuida do servidor; não há perfil com menos acesso.
- O modo demonstração (`demo.py`) e a opção `--bancada` abrem sem login de verdade. São para testar no próprio
  computador e só atendem nele.
- O limite de tentativas de senha separa os endereços pelo `X-Real-IP` que o seu proxy manda. Sem esse cabeçalho, o
  limite é um só para todos.
- "Dois lugares" é uma pista, não uma prova: a cidade vem do IP e pode errar.

## Versões

Só a mais nova do ramo `main` recebe correção.

---

**In English:** please don't open an issue for a security flaw. Use **Security → Report a vulnerability** in this
repository, describe the impact and the steps to reproduce (ideally with `python3 demo.py`), and leave real names, IPs,
tokens and keys out. Only the latest `main` gets fixes.
