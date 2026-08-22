#!/usr/bin/env bash
# Desfaz o que scripts/install.sh fez: para o serviço, desabilita e
# remove o unit de ~/.config/systemd/user/. Não mexe no código do repo
# nem em ~/.config/battery-notifier/config.toml (se você tiver criado um).
set -euo pipefail

UNIT_DST="$HOME/.config/systemd/user/battery-notifier.service"

if systemctl --user list-unit-files battery-notifier.service &>/dev/null; then
    systemctl --user disable --now battery-notifier.service
else
    echo "serviço não estava registrado no systemd -- nada pra parar/desabilitar."
fi

if [ -e "$UNIT_DST" ] || [ -L "$UNIT_DST" ]; then
    rm -f "$UNIT_DST"
    echo "removido: $UNIT_DST"
fi

systemctl --user daemon-reload

echo
echo "desinstalado. o repositório e o .venv continuam no lugar -- rode"
echo "scripts/install.sh de novo quando quiser reativar o autostart."
