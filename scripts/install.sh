#!/usr/bin/env bash
# Instala o BatteryNotifier como serviço systemd --user, rodando direto
# desta pasta (sem copiar pra outro lugar -- editar o código aqui já
# vale na próxima vez que o serviço reiniciar).
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
UNIT_SRC="$REPO_DIR/data/battery-notifier.service"
UNIT_DST_DIR="$HOME/.config/systemd/user"
UNIT_DST="$UNIT_DST_DIR/battery-notifier.service"

if [ ! -x "$REPO_DIR/.venv/bin/python" ]; then
    echo "erro: $REPO_DIR/.venv não existe -- crie com:" >&2
    echo "  python3 -m venv --system-site-packages .venv && .venv/bin/pip install python-xlib" >&2
    exit 1
fi

mkdir -p "$UNIT_DST_DIR"
ln -sf "$UNIT_SRC" "$UNIT_DST"
echo "unit linkado: $UNIT_DST -> $UNIT_SRC"

systemctl --user daemon-reload
systemctl --user enable --now battery-notifier.service

echo
echo "instalado. comandos úteis:"
echo "  systemctl --user status battery-notifier"
echo "  journalctl --user -u battery-notifier -f"
echo "  systemctl --user restart battery-notifier   # depois de editar o código"
echo "  systemctl --user disable --now battery-notifier   # desinstalar"
