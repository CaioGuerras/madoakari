<p align="center">
  <img src="docs/imagens/capa.en.svg" alt="Madoakari 窓明かり: a building at night where every lit window is someone watching" width="100%">
</p>

<p align="center">
  <b>English</b> · <a href="README.md">Português</a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/license-MIT-ffd58a?labelColor=17264a" alt="MIT license">
  <img src="https://img.shields.io/badge/python-3.10%2B-ffd58a?labelColor=17264a" alt="Python 3.10 or newer">
  <img src="https://img.shields.io/badge/dependency-1%20(cryptography)-ffd58a?labelColor=17264a" alt="One dependency: cryptography">
  <img src="https://img.shields.io/badge/servers-Jellyfin%20%2B%20Emby%20%2B%20Plex-ffd58a?labelColor=17264a" alt="Jellyfin, Emby and Plex">
</p>

**See, live, who is watching on your Jellyfin, your Emby and your Plex, from your computer or your phone.**

*Madoakari* (窓明かり) is the light that comes out of a window at night. In the panel, each person on your server is a
window in a building. When they press play, the window lights up with the movie's poster.

<p>
<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/imagens/agora.webp">
  <img src="docs/imagens/acende.webp" alt="Now screen: someone starts watching, their window lights up with the poster and their card slides in" width="100%">
</picture>
</p>

> Every picture on this page comes from the demo mode. The people, the movies and the cities are made up.
> The interface is in **Brazilian Portuguese only**, for now.

## Try it in one minute

No server, no login and no package to install. Just Python.

```bash
git clone https://github.com/CaioGuerras/madoakari.git
cd madoakari
python3 demo.py
```

Open `http://localhost:8302`. In about 20 seconds, one more window lights up.

## What it shows

### Now (*Agora*)

What each person is watching, on which device, how far in, and when it ends. The card tells you whether the video plays
directly or the server is transcoding, and **why**. From there you can send a message to that person's screen or stop the
session, always with a confirmation.

More than one server? Each becomes a building on the same street, on the same screen. Tap a building to see only what is
in it. If a server goes down, its building says so and the others keep going.

### Today (*Hoje*)

The whole day on a timeline: each person's windows, the busiest hour and how many people watched at the same time.

![Today screen: the day's timeline, with the stretches each person watched](docs/imagens/hoje.webp)

### History and numbers (*Histórico, Números*)

Every session is kept. Tap a person or a title to see only theirs. The numbers show who watches the most and at what
hours the windows light up.

![History screen: the latest sessions, with poster, person, device and length](docs/imagens/historico.webp)

![Numbers screen: who watches the most, and the week's hours as window panes, brighter for more watch time](docs/imagens/numeros.webp)

### Map (*Mapa*)

The cities people are watching from, who is in each one and what they watched the most. The panel draws the map itself:
no request goes out to a map service.

![Map screen: lit cities on the map and the people in each one](docs/imagens/mapa.webp)

### Server (*Servidor*)

CPU, memory, estimated bandwidth and transcodes, with a 24-hour chart and the list of what made the server transcode.

![Server screen: machine load, 24-hour chart and the reasons for transcoding](docs/imagens/servidor.webp)

### And more

- **Never watched** (*Nunca vistos*): what sits in the library and nobody opened.
- **Two places** (*Dois lugares*): the same account watching in distant cities at the same time. It only tells you; it
  never blocks anyone.
- **Telegram alerts,** silent: someone started, finished, a new record of people, a video being transcoded, a new device.
  You choose which ones, about whom, and the quiet hours.

![Settings screen: which alerts to send and about whom](docs/imagens/ajustes.webp)

### On the phone

Open the panel in your phone's browser and use "Add to Home screen": it becomes an app.

Would you rather have an APK? There is an [Android app](#android-app).

<p align="center">
  <img src="docs/imagens/celular-agora.webp" alt="Now screen on a phone" width="31%">
  <img src="docs/imagens/celular-historico.webp" alt="History screen on a phone" width="31%">
  <img src="docs/imagens/celular-mapa.webp" alt="Map screen on a phone" width="31%">
</p>

## Install

You need Linux and Python 3.10 or newer. There is no database server: everything lives in one file.

**1. Download it and create the configuration**

```bash
git clone https://github.com/CaioGuerras/madoakari.git
cd madoakari
python3 -m venv .venv && . .venv/bin/activate
pip install cryptography
cp config.exemplo.json config.json
mkdir -p -m 700 ~/.config/madoakari
```

Set `fuso` in `config.json` to your time zone, such as `Europe/Lisbon`.

**2. Store the server key**

In Jellyfin, create a key in Dashboard › API Keys. Then run the line below, paste the key, press Enter and Ctrl+D:

```bash
(umask 077; cat > ~/.config/madoakari/jellyfin.chave)
```

Only you can read that file. The panel refuses it if another account on the machine is able to open it.

<details>
<summary><b>I have Plex</b> (next to Jellyfin or on its own)</summary>

<br>

Store the server **owner's** token in `~/.config/madoakari/plex.chave`, the same way. There are two ways to find it:

- **On the server machine:** open Plex's `Preferences.xml` and copy what is between the quotes in
  `PlexOnlineToken="…"`. On Linux the file is usually at
  `/var/lib/plexmediaserver/Library/Application Support/Plex Media Server/Preferences.xml` and needs `sudo` to open.
  The field only exists if the server is already linked to your Plex account.
- **In the browser:** Plex explains
  [how to find the token](https://support.plex.tv/articles/204059436-finding-an-authentication-token-x-plex-token/).

This token works like the server's password: keep it out of screenshots and help requests. Then, in `config.json`:

```json
"plex": [
  { "nome": "Plex", "endereco": "http://127.0.0.1:32400", "segredo": "~/.config/madoakari/plex.chave" }
]
```

Plex only? Also replace `"jellyfin": { … }` with `"jellyfin": false`.

What is different with Plex:

- Stopping a session needs Plex Pass on the server. Without it, the panel says so.
- Plex cannot show a message without stopping the video, so that button is not there.
- Plex tells what it is transcoding, but not the reason.

</details>

<details>
<summary><b>I have Emby</b> (next to the others or on its own)</summary>

<br>

In Emby, create a key in Dashboard › Advanced › API Keys and store it in `~/.config/madoakari/emby.chave`, the same way.
Then, in `config.json`:

```json
"emby": [
  { "nome": "Emby", "endereco": "http://127.0.0.1:8096", "segredo": "~/.config/madoakari/emby.chave" }
]
```

Emby only? Also replace `"jellyfin": { … }` with `"jellyfin": false`. The panel does not need Emby Premiere.

</details>

<details>
<summary><b>I have more than one server</b></summary>

<br>

`jellyfin` also takes a list. `emby` and `plex` already are lists: just add another item. `nome` is what shows on screen.

```json
"jellyfin": [
  { "nome": "Home", "endereco": "http://127.0.0.1:8096", "segredo": "~/.config/madoakari/jellyfin.chave" },
  { "nome": "Beach", "endereco": "http://192.168.1.20:8096", "segredo": "~/.config/madoakari/jellyfin2.chave" }
]
```

Each server has its own key, in its own file. The Server screen measures only the first one's machine.

</details>

**3. Check and start**

```bash
python3 servidor.py --conferir   # tests the key and the addresses, read-only
python3 servidor.py
```

**4. Sign in for the first time**

In another terminal, in the same folder (with `.venv` activated):

```bash
python3 servidor.py --convite
```

Open the link it prints. It lasts 10 minutes, works once, and registers your passkey (fingerprint, face or device PIN).
If you prefer, create a username and password later in Settings (*Ajustes*).

### On your phone and away from home

Outside the computer itself, passkeys only work over https. Pick one way and put the final address in `origem`, in
`config.json`:

| Way | When it fits |
|---|---|
| `tailscale serve` | Only you use it. Nothing is open to the internet. |
| Cloudflare Tunnel | You have a domain and don't want to open a port at home. |
| nginx or Caddy | You already run a proxy with a certificate. |
| `rodar.exemplo.sh` | You have a VPS: the script takes the panel there through an SSH tunnel. |

<details>
<summary>nginx and Caddy examples</summary>

<br>

```nginx
location / {
    proxy_pass http://127.0.0.1:18097;
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
}
```

```caddy
panel.example.com {
    reverse_proxy 127.0.0.1:18097 {
        header_up X-Real-IP {remote_host}
    }
}
```

`X-Real-IP` is what keeps password attempts apart by address. Without it, someone who fails too often locks password
sign-in for everyone for a while.

</details>

### Android app

The APK is in [Releases](https://github.com/CaioGuerras/madoakari/releases). It needs Android 9 or newer. The first time,
type the address of **your** panel, the same one you set in `origem`: the app ships with no address and talks to nobody
else. To change it later, go to Ajustes (Settings) › Aplicativo.

- Inside your own network it accepts `http`. Outside it, only `https`.
- Sign in with a user name and password. The passkey also shows up when the device's Android allows it.
- Alerts stay on Telegram: the app sends no notifications.

<details>
<summary>Check the signature or build your own</summary>

<br>

The APK certificate has this SHA-256 fingerprint:

```
35:4D:67:B8:12:A3:56:A7:B8:78:96:F8:99:41:6B:A9:32:B0:C0:4D:94:45:F2:16:C4:52:B7:F1:07:5F:D4:56
```

The code is in [`android/`](android). To build it, with the Android SDK and Gradle installed:

```bash
cd android && gradle assembleRelease
```

If you sign it with your own key, change the fingerprint in `telas/.well-known/assetlinks.json`. Otherwise the passkey will
not open in the app.

</details>

### Docker

The repository has a `Dockerfile` and a `compose.exemplo.yml`:

```bash
mkdir -p dados/.config/madoakari
cp config.exemplo.json dados/config.json
(umask 077; cat > dados/.config/madoakari/jellyfin.chave)   # paste the key, Enter, Ctrl+D
cp compose.exemplo.yml compose.yml
docker compose up -d
docker compose exec madoakari python3 servidor.py --convite
```

The container uses the machine's network, so `http://127.0.0.1:8096` still reaches Jellyfin.

## Configuration

Only `nome`, `origem` and `porta` are required. Everything else has a default that works.

| Key | What it is for |
|---|---|
| `nome` | The panel's name. Screens, title and installed app read it from here. |
| `origem` | The address the browser shows. The passkey is tied to it. |
| `porta` | The local port. The panel only listens on `127.0.0.1`. |
| `pasta` | Where history and logins are kept. |
| `fuso` | The screens' time zone, such as `America/Sao_Paulo`. |
| `dono` | Your own account on the server. It starts out of the alerts. |
| `jellyfin` | `endereco` (address) and `segredo` (the key file), a list of them, or `false`. |
| `emby` | A list of Emby servers, each with `nome`, `endereco` and `segredo`. |
| `plex` | A list of Plex servers, each with `nome`, `endereco` and `segredo`. |
| `cidades` | City database, in `.mmdb`. Without it, the city shows as "não informada" (not given). |
| `vps` | IP of the machine that relays your server, so it doesn't become anyone's city. |
| `telegram` | `segredo` (file with the bot token), `conversa` (chat) and `topico` (topic). Empty means no alerts. |

<details>
<summary>Optional keys</summary>

<br>

| Key | What it is for |
|---|---|
| `cabecalho` | The title of the message shown on the person's TV. Defaults to `nome`. |
| `infantil` | How the kids' account names end (for example, `-kids`). They only get a window while lit. |
| `maquina_dividida` | `true` if you rent the machine along with other people: the Server screen counts only your processes. |
| `contas_teste`, `aparelhos_teste` | Accounts and devices to keep out of the screens. |
| `stremio` | State of a Stremio addon that plays through Jellyfin. |
| `registro` | Another program's history, to import. |

</details>

**To get the cities,** download the free [DB-IP City Lite](https://db-ip.com/db/download/ip-to-city-lite) database in
MMDB format, run `pip install maxminddb` and put the file's path in `cidades`.

## How it works

```mermaid
flowchart LR
  J[Jellyfin] -- sessions --> C[Collector]
  E[Emby] -- sessions --> C
  P[Plex] -- sessions --> C
  C --> B[(assistindo.db)]
  C -- live --> S[Web server]
  B --> S
  S --> T[Computer and phone]
  C -. if you turn it on .-> A[Telegram alerts]
```

The collector reads the servers every 10 seconds, or every 3 while the panel is open somewhere. History lives in one
SQLite file. The screens are plain HTML, CSS and JavaScript, with no build step.

## Privacy and security

- **History stays on your machine.** There is no telemetry. The only outside service the panel talks to is Telegram, and
  only if you turn alerts on.
- **Viewers' IPs are not stored.** An IP becomes a city on the spot, on your machine, and only the city goes to the
  database.
- **Everything needs a login:** a passkey, or a username and password with an attempt limit.
- **Keys stay out of `config.json`,** in files only your account can read.
- **The panel opens no port to the network.** It listens on `127.0.0.1`, and outside access goes through your proxy.

The panel shows other people's habits. Tell the people who use your server that it exists.

Found a flaw? See [SECURITY.md](SECURITY.md).

## When to pick something else

There are very good projects, and one of them may suit you better. Checked on each project's page on 2026-12-24:

| Project | Pick it if |
|---|---|
| [Tracearr](https://github.com/connorgallopo/Tracearr) | You want rules against account sharing or alerts in many channels. Needs TimescaleDB and Redis. |
| [Streamystats](https://github.com/fredrikburmester/streamystats) | You only have Jellyfin and want statistics across more than one server. Needs PostgreSQL. |
| [Tautulli](https://github.com/Tautulli/Tautulli) | You only have Plex and want alerts your own way. |
| [JellyWatch](https://jellywatch.app/) | You would rather have an Android app, with widgets. |

Madoakari is for people who want little to maintain: one Python program, one database file, Jellyfin, Emby and Plex
on the same screen.

**What it doesn't do yet:** alerts outside Telegram and other interface languages.

## Questions

<details>
<summary>Do I need Plex Pass, Emby Premiere or a Jellyfin plugin?</summary>

<br>

No. Plex Pass is only needed to stop a Plex session from the panel.

</details>

<details>
<summary>Does it use the history my server already has?</summary>

<br>

Partly. "Never watched" uses what the servers already marked as watched. History, numbers and map start counting on
the day you turn the panel on.

</details>

<details>
<summary>The Server screen shows no readings. Why?</summary>

<br>

It reads the processes of the machine the panel runs on and, with several servers, measures only the first. If Jellyfin is on another machine, or the panel is in a container
without `pid: host`, there is nothing to read. The other screens work as usual.

</details>

<details>
<summary>Does it run on Windows or macOS?</summary>

<br>

Not on Windows, except inside WSL. Nobody has tried macOS yet, and the Server screen would have no readings there. The
project is built and tested on Linux.

</details>

## Tests and contributing

```bash
PAINEL_CONFIG=testes/config.json python3 -m unittest discover -s testes -p 'test_*.py'
```

The tests need no server: they use fake servers. Want to help? Read
[CONTRIBUTING.md](CONTRIBUTING.md); English is fine. This project is written with help from AI, and contributions made that
way are welcome, as long as you understand and test what you send.

## Credits

- Map outline: [Natural Earth](https://www.naturalearthdata.com/), public domain.
- Cities (optional, you download it): [IP Geolocation by DB-IP](https://db-ip.com), CC BY 4.0.
- Screen typeface: [Manrope](https://github.com/googlefonts/manrope), [SIL OFL 1.1](telas/fontes/OFL.txt).
- The 窓明かり characters on the cover were drawn from WenQuanYi Micro Hei, Apache 2.0.

Jellyfin, Emby, Plex, Android and Telegram are trademarks of their owners. This project is not affiliated with them.

## License

[MIT](LICENSE). Use it, change it and sell it, at work too, as long as you keep the license notice.
