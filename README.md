<p align="center">
  <img src="docs/imagens/capa.svg" alt="Madoakari 窓明かり: um prédio à noite em que cada janela acesa é uma pessoa assistindo" width="100%">
</p>

<p align="center">
  <a href="README.en.md">English</a> · <b>Português</b>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/licen%C3%A7a-MIT-ffd58a?labelColor=17264a" alt="Licença MIT">
  <img src="https://img.shields.io/badge/python-3.10%2B-ffd58a?labelColor=17264a" alt="Python 3.10 ou mais novo">
  <img src="https://img.shields.io/badge/depend%C3%AAncia-1%20(cryptography)-ffd58a?labelColor=17264a" alt="Uma dependência: cryptography">
  <img src="https://img.shields.io/badge/servidores-Jellyfin%20%2B%20Emby%20%2B%20Plex-ffd58a?labelColor=17264a" alt="Jellyfin, Emby e Plex">
</p>

**Veja, ao vivo, quem está assistindo no seu Jellyfin, no seu Emby e no seu Plex, do computador ou do celular.**

*Madoakari* (窓明かり) é a luz que sai de uma janela à noite. No painel, cada pessoa do seu servidor é uma janela de um
prédio. Quando ela dá o play, a janela acende com a capa do filme.

<p>
<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/imagens/agora.webp">
  <img src="docs/imagens/acende.webp" alt="Tela Agora: uma pessoa começa a assistir, a janela dela acende com a capa e a ficha dela entra ao lado" width="100%">
</picture>
</p>

> Todas as imagens desta página saem do modo demonstração. As pessoas, os filmes e as cidades são inventados.

## Experimente em um minuto

Não precisa de servidor, de login nem de instalar pacote. Só do Python.

```bash
git clone https://github.com/CaioGuerras/madoakari.git
cd madoakari
python3 demo.py
```

Abra `http://localhost:8302`. Em uns 20 segundos, mais uma janela acende.

## O que ele mostra

### Agora

O que cada pessoa vê, em qual aparelho, em que minuto está e a que horas termina. A ficha diz se o vídeo vai direto ou se
o servidor está convertendo, e **por quê**. Dali mesmo você manda uma mensagem para a tela da pessoa ou encerra a sessão,
sempre com confirmação.

Tem mais de um servidor? Cada um vira um prédio da mesma rua, na mesma tela. Toque em um prédio para ver só o que é dele.
Se um servidor cair, o prédio dele avisa e os outros continuam.

### Hoje

O dia inteiro numa linha do tempo: as janelas de cada pessoa, a hora mais cheia e quanta gente assistiu ao mesmo tempo.

![Tela Hoje: a linha do tempo do dia, com os trechos em que cada pessoa assistiu](docs/imagens/hoje.webp)

### Histórico e números

Cada sessão fica guardada. Toque em uma pessoa ou em uma obra para ver só o que é dela. Nos números, quem mais assiste e em
que horas as janelas acendem.

![Tela Histórico: a lista das últimas sessões, com capa, pessoa, aparelho e duração](docs/imagens/historico.webp)

![Tela Números: quem mais assiste e a grade de horas da semana, em que a vidraça mais clara é a hora com mais tempo assistido](docs/imagens/numeros.webp)

### Mapa

As cidades de onde estão assistindo, com quem está em cada uma e o que mais viram por lá. O mapa é desenhado pelo próprio
painel: nenhum pedido sai para um serviço de mapas.

![Tela Mapa: cidades acesas no mapa e a lista de pessoas de cada uma](docs/imagens/mapa.webp)

### Servidor

Processador, memória, banda estimada e conversões, com o gráfico de 24 horas e a lista do que fez o servidor converter.

![Tela Servidor: carga da máquina, gráfico de 24 horas e os motivos das conversões](docs/imagens/servidor.webp)

### E mais

- **Nunca vistos:** o que está na biblioteca e ninguém abriu.
- **Dois lugares:** a mesma conta assistindo em cidades distantes ao mesmo tempo. O painel só informa, não bloqueia ninguém.
- **Avisos no Telegram,** sem som: alguém começou, terminou, recorde de pessoas, vídeo convertendo, aparelho novo. Você
  escolhe quais, de quem, e em que horário ficam quietos.

![Tela Ajustes: quais avisos mandar e de quem](docs/imagens/ajustes.webp)

### No celular

Abra o painel no navegador do celular e use "Adicionar à tela inicial": ele vira um aplicativo.

Prefere um APK? Há um [aplicativo para Android](#aplicativo-para-android).

<p align="center">
  <img src="docs/imagens/celular-agora.webp" alt="Tela Agora no celular" width="31%">
  <img src="docs/imagens/celular-historico.webp" alt="Tela Histórico no celular" width="31%">
  <img src="docs/imagens/celular-mapa.webp" alt="Tela Mapa no celular" width="31%">
</p>

## Instalar

Você precisa de Linux e Python 3.10 ou mais novo. O painel não usa servidor de banco de dados: guarda tudo em um arquivo.

**1. Baixe e crie a configuração**

```bash
git clone https://github.com/CaioGuerras/madoakari.git
cd madoakari
python3 -m venv .venv && . .venv/bin/activate
pip install cryptography
cp config.exemplo.json config.json
mkdir -p -m 700 ~/.config/madoakari
```

**2. Guarde a chave do servidor**

No Jellyfin, crie uma chave em Painel › Chaves de API. Depois rode a linha abaixo, cole a chave, aperte Enter e Ctrl+D:

```bash
(umask 077; cat > ~/.config/madoakari/jellyfin.chave)
```

A chave fica nesse arquivo, que só você lê. O painel recusa o arquivo se outra conta da máquina conseguir abrir.

<details>
<summary><b>Tenho Plex</b> (junto com o Jellyfin ou sozinho)</summary>

<br>

Guarde o token do **dono** do servidor em `~/.config/madoakari/plex.chave`, do mesmo jeito. Há dois jeitos de achar
esse token:

- **Na máquina do servidor:** abra o arquivo `Preferences.xml` do Plex e copie o que está entre aspas em
  `PlexOnlineToken="…"`. No Linux ele costuma ficar em
  `/var/lib/plexmediaserver/Library/Application Support/Plex Media Server/Preferences.xml` e pedir `sudo` para abrir.
  O campo só existe se o servidor já estiver ligado à sua conta Plex.
- **Pelo navegador:** o próprio Plex explica
  [como achar o token](https://support.plex.tv/articles/204059436-finding-an-authentication-token-x-plex-token/).

Esse token vale como a senha do servidor: não mostre em foto de tela nem em pedido de ajuda. Depois, no `config.json`:

```json
"plex": [
  { "nome": "Plex", "endereco": "http://127.0.0.1:32400", "segredo": "~/.config/madoakari/plex.chave" }
]
```

Só tem Plex? Troque também `"jellyfin": { … }` por `"jellyfin": false`.

O que muda no Plex:

- Encerrar uma sessão pede Plex Pass no servidor. Sem ele, o painel avisa na tela.
- O Plex não recebe mensagem na tela sem encerrar o vídeo, então esse botão não aparece.
- O Plex diz o que está convertendo, mas não diz o motivo.

</details>

<details>
<summary><b>Tenho Emby</b> (junto com os outros ou sozinho)</summary>

<br>

No Emby, crie uma chave em Painel › Avançado › Chaves de API e guarde em `~/.config/madoakari/emby.chave`, do mesmo jeito.
Depois, no `config.json`:

```json
"emby": [
  { "nome": "Emby", "endereco": "http://127.0.0.1:8096", "segredo": "~/.config/madoakari/emby.chave" }
]
```

Só tem Emby? Troque também `"jellyfin": { … }` por `"jellyfin": false`. O painel não precisa do Emby Premiere.

</details>

<details>
<summary><b>Tenho mais de um servidor</b></summary>

<br>

`jellyfin` também aceita uma lista. `emby` e `plex` já são listas: é só pôr mais um item. O `nome` é o que aparece na tela.

```json
"jellyfin": [
  { "nome": "Casa", "endereco": "http://127.0.0.1:8096", "segredo": "~/.config/madoakari/jellyfin.chave" },
  { "nome": "Praia", "endereco": "http://192.168.1.20:8096", "segredo": "~/.config/madoakari/jellyfin2.chave" }
]
```

Cada servidor tem a sua chave, no seu arquivo. A tela Servidor mede só a máquina do primeiro.

</details>

**3. Confira e ligue**

```bash
python3 servidor.py --conferir   # testa a chave e os endereços, só com leitura
python3 servidor.py
```

**4. Faça o primeiro login**

Em outro terminal, na mesma pasta (com o `.venv` ativado):

```bash
python3 servidor.py --convite
```

Abra o link que aparecer. Ele vale 10 minutos, uma vez só, e cadastra a sua passkey (digital, rosto ou PIN do aparelho).
Se preferir, crie depois um usuário e uma senha em Ajustes.

### Abrir no celular e fora de casa

A passkey só funciona com https, fora do próprio computador. Escolha um caminho e ponha o endereço final em `origem`, no
`config.json`:

| Caminho | Quando serve |
|---|---|
| `tailscale serve` | Só você usa. Nada fica aberto na internet. |
| Cloudflare Tunnel | Você tem um domínio e não quer abrir porta em casa. |
| nginx ou Caddy | Você já tem um proxy com certificado. |
| `rodar.exemplo.sh` | Você tem uma VPS: o script leva o painel até ela por um túnel SSH. |

<details>
<summary>Exemplo de nginx e de Caddy</summary>

<br>

```nginx
location / {
    proxy_pass http://127.0.0.1:18097;
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
}
```

```caddy
painel.exemplo.com {
    reverse_proxy 127.0.0.1:18097 {
        header_up X-Real-IP {remote_host}
    }
}
```

O `X-Real-IP` é o que separa as tentativas de senha de cada endereço. Sem ele, quem erra muito trava o login por senha
de todo mundo por um tempo.

</details>

### Aplicativo para Android

O APK está em [Releases](https://github.com/CaioGuerras/madoakari/releases). Ele pede Android 9 ou mais novo. Na primeira
vez, digite o endereço do **seu** painel, o mesmo que você pôs em `origem`: o aplicativo não traz nenhum endereço pronto e
não fala com mais ninguém. Para trocar depois, vá em Ajustes › Aplicativo.

- Dentro da sua rede ele aceita `http`. Fora dela, só `https`.
- Entre com usuário e senha. A passkey também aparece quando o Android do aparelho permite.
- Os avisos continuam no Telegram: o aplicativo não manda notificação.

<details>
<summary>Conferir a assinatura ou montar o seu</summary>

<br>

O certificado do APK tem esta impressão SHA-256:

```
35:4D:67:B8:12:A3:56:A7:B8:78:96:F8:99:41:6B:A9:32:B0:C0:4D:94:45:F2:16:C4:52:B7:F1:07:5F:D4:56
```

O código está em [`android/`](android). Para montar, com o Android SDK e o Gradle instalados:

```bash
cd android && gradle assembleRelease
```

Se você assinar com a sua chave, troque a impressão em `telas/.well-known/assetlinks.json`. Sem isso, a passkey não abre no
aplicativo.

</details>

### Docker

O repositório traz um `Dockerfile` e um `compose.exemplo.yml`:

```bash
mkdir -p dados/.config/madoakari
cp config.exemplo.json dados/config.json
(umask 077; cat > dados/.config/madoakari/jellyfin.chave)   # cole a chave, Enter, Ctrl+D
cp compose.exemplo.yml compose.yml
docker compose up -d
docker compose exec madoakari python3 servidor.py --convite
```

O contêiner usa a rede da máquina, então `http://127.0.0.1:8096` continua valendo para o Jellyfin.

## Configuração

Só `nome`, `origem` e `porta` são obrigatórios. O resto tem um padrão que funciona.

| Chave | Para que serve |
|---|---|
| `nome` | O nome do painel. Telas, título e aplicativo instalado leem daqui. |
| `origem` | O endereço que o navegador mostra. A passkey fica presa a ele. |
| `porta` | A porta local. O painel só atende em `127.0.0.1`. |
| `pasta` | Onde ficam o histórico e os logins. |
| `fuso` | O fuso das telas, no formato `America/Sao_Paulo`. |
| `dono` | A sua conta no servidor. Ela já nasce fora dos avisos. |
| `jellyfin` | `endereco` e `segredo` (o arquivo da chave), uma lista deles, ou `false`. |
| `emby` | Lista de servidores Emby, cada um com `nome`, `endereco` e `segredo`. |
| `plex` | Lista de servidores Plex, cada um com `nome`, `endereco` e `segredo`. |
| `cidades` | Base de cidades em `.mmdb`. Sem ela, a cidade aparece como "não informada". |
| `vps` | IP da máquina que repassa o seu servidor, para ela não virar a cidade de ninguém. |
| `telegram` | `segredo` (arquivo com o token do bot), `conversa` e `topico`. Vazio, nenhum aviso sai. |

<details>
<summary>Chaves opcionais</summary>

<br>

| Chave | Para que serve |
|---|---|
| `cabecalho` | O título da mensagem que aparece na TV da pessoa. Sem ele, vai o `nome`. |
| `infantil` | Final do nome das contas infantis (por exemplo, `-kids`). Elas só ganham janela quando estão acesas. |
| `maquina_dividida` | `true` se a máquina é alugada junto com outras pessoas: a tela Servidor conta só os seus processos. |
| `contas_teste`, `aparelhos_teste` | Listas do que fica fora das telas. |
| `stremio` | Estado de um addon do Stremio que toca pelo Jellyfin. |
| `registro` | Histórico de outro programa, para importar. |

</details>

**Para ter as cidades,** baixe a base gratuita [DB-IP City Lite](https://db-ip.com/db/download/ip-to-city-lite) em
formato MMDB, rode `pip install maxminddb` e ponha o caminho do arquivo em `cidades`.

## Como funciona

```mermaid
flowchart LR
  J[Jellyfin] -- sessões --> C[Coletor]
  E[Emby] -- sessões --> C
  P[Plex] -- sessões --> C
  C --> B[(assistindo.db)]
  C -- ao vivo --> S[Servidor web]
  B --> S
  S --> T[Computador e celular]
  C -. se você ligar .-> A[Avisos no Telegram]
```

O coletor lê os servidores a cada 10 segundos, ou a cada 3 com o painel aberto em alguma tela. O histórico fica em um
arquivo SQLite. As telas são HTML, CSS e JavaScript puros, sem etapa de montagem.

## Privacidade e segurança

- **O histórico fica na sua máquina.** Não há telemetria. Para fora, o painel só fala com o Telegram, e só se você ligar
  os avisos.
- **O IP de quem assiste não é guardado.** Ele vira cidade na hora, na sua máquina, e no banco entra só a cidade.
- **Tudo pede login:** passkey, ou usuário e senha com limite de tentativas.
- **As chaves ficam fora do `config.json`,** em arquivos que só a sua conta lê.
- **O painel não abre porta para a rede.** Ele atende em `127.0.0.1`, e o acesso de fora passa pelo seu proxy.

O painel mostra o hábito de outras pessoas. Conte a quem usa o seu servidor que ele existe.

Achou uma falha? Veja o [SECURITY.md](SECURITY.md).

## Quando escolher outro

Há projetos muito bons, e um deles pode servir melhor para você. Conferido nas páginas de cada um em 24/12/2026:

| Projeto | Escolha se |
|---|---|
| [Tracearr](https://github.com/connorgallopo/Tracearr) | Você quer regras contra conta compartilhada ou avisos em muitos canais. Pede TimescaleDB e Redis. |
| [Streamystats](https://github.com/fredrikburmester/streamystats) | Você só tem Jellyfin e quer estatísticas em mais de um servidor. Pede PostgreSQL. |
| [Tautulli](https://github.com/Tautulli/Tautulli) | Você só tem Plex e quer avisos do seu jeito. |
| [JellyWatch](https://jellywatch.app/) | Você prefere um aplicativo de Android, com widgets. |

O Madoakari é para quem quer pouco para manter: um programa em Python, um arquivo de banco, Jellyfin, Emby e Plex na
mesma tela, em português.

**O que ele ainda não faz:** avisos fora do Telegram e outros idiomas na interface.

## Perguntas frequentes

<details>
<summary>Preciso de Plex Pass, de Emby Premiere ou de plugin no Jellyfin?</summary>

<br>

Não. O Plex Pass só faz falta para encerrar uma sessão do Plex pelo painel.

</details>

<details>
<summary>Ele aproveita o histórico que o servidor já tem?</summary>

<br>

Em parte. A tela "Nunca vistos" usa o que os servidores já marcaram como visto. Histórico, números e mapa contam a
partir do dia em que você liga o painel.

</details>

<details>
<summary>A tela Servidor está sem medida. Por quê?</summary>

<br>

Ela lê os processos da máquina em que o painel roda e, com vários servidores, mede só o primeiro. Se o Jellyfin está em outra máquina, ou se o painel está em um
contêiner sem `pid: host`, não há o que medir. As outras telas continuam normais.

</details>

<details>
<summary>Funciona no Windows ou no macOS?</summary>

<br>

No Windows, não, fora do WSL. No macOS ninguém testou ainda, e a tela Servidor ficaria sem medida. O projeto é feito e
testado em Linux.

</details>

## Testes e contribuição

```bash
PAINEL_CONFIG=testes/config.json python3 -m unittest discover -s testes -p 'test_*.py'
```

Os testes não precisam de servidor: usam servidores de mentira. Quer ajudar? Leia o
[CONTRIBUTING.md](CONTRIBUTING.md). Este projeto é escrito com ajuda de IA, e contribuição feita assim é bem-vinda,
desde que você entenda e teste o que mandou.

## Créditos

- Contorno do mapa: [Natural Earth](https://www.naturalearthdata.com/), domínio público.
- Cidades (opcional, você baixa): [IP Geolocation by DB-IP](https://db-ip.com), CC BY 4.0.
- Letra das telas: [Manrope](https://github.com/googlefonts/manrope), [SIL OFL 1.1](telas/fontes/OFL.txt).
- Os caracteres 窓明かり da capa foram desenhados a partir da WenQuanYi Micro Hei, Apache 2.0.

Jellyfin, Emby, Plex, Android e Telegram são marcas dos seus donos. Este projeto não tem ligação com eles.

## Licença

[MIT](LICENSE). Pode usar, mudar e vender, inclusive em empresa, desde que mantenha o aviso de licença.
