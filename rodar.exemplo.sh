#!/bin/bash
# Mantém o painel no ar e, se você quiser, leva até uma VPS por um túnel SSH, sem abrir porta em casa.
# Copie para rodar.sh, preencha as três linhas de baixo e rode dentro de um tmux ou de um serviço do systemd.
cd "$(dirname "$0")" || exit 1
VPS="${PAINEL_VPS:-}"                          # usuario@endereco; vazio = sem túnel, atende só neste computador
VPS_PORTA="${PAINEL_VPS_PORTA:-22}"            # porta do SSH da VPS
PORTA_REMOTA="${PAINEL_PORTA_REMOTA:-18097}"   # porta que o proxy da VPS (nginx, Caddy) vai procurar

if [ -z "$VPS" ]; then exec python3 servidor.py; fi

# Aberto na internet sem https, a senha viajaria às claras.
python3 -c 'import conf, sys; sys.exit(not conf.SEGURO)' || { echo "origem precisa começar com https:// no config.json"; exit 1; }
SOCK="$(python3 -c 'import conf; print(conf.PASTA)')/site.sock"
SRV="" TUNEL=""
trap 'kill $SRV $TUNEL 2>/dev/null' EXIT
vivo() { [ -n "$1" ] && kill -0 "$1" 2>/dev/null; }
while :; do
  vivo "$SRV" || { python3 servidor.py --socket "$SOCK" & SRV=$!; }
  vivo "$TUNEL" || {
    ssh -N -o BatchMode=yes -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 -o ServerAliveCountMax=3 \
      -p "$VPS_PORTA" -R 127.0.0.1:"$PORTA_REMOTA":"$SOCK" "$VPS" & TUNEL=$!
  }
  while vivo "$SRV" && vivo "$TUNEL"; do sleep 5; done
  vivo "$SRV" && QUEM="o túnel" || QUEM="o servidor"
  echo "$(date '+%F %T') $QUEM caiu; religo em 20 s"
  sleep 20
done
