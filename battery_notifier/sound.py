"""
Sinal sonoro pro alerta -- pra perceber o popup mesmo olhando pro outro
monitor. Toca via libcanberra (canberra-gtk-play), que respeita o tema
de som escolhido pelo usuário (Yaru, por padrão no Ubuntu) em vez de um
arquivo fixo. Cai pra paplay com um som do freedesktop se o canberra
não estiver instalado. Som é um extra: se nenhum tocador existir, só
loga um aviso uma vez e segue em silêncio -- nunca derruba o popup.
"""
from __future__ import annotations

import shutil
import subprocess

# nomes de evento da freedesktop sound naming spec -- mesma distinção
# semântica dos ícones/cores do popup (âmbar=aviso, vermelho=urgência).
_EVENT_ID = {
    "aviso": "dialog-warning",
    "urgencia": "dialog-error",
    "sucesso": "complete",
}

_FALLBACK_FILE = {
    "aviso": "/usr/share/sounds/freedesktop/stereo/dialog-warning.oga",
    "urgencia": "/usr/share/sounds/freedesktop/stereo/dialog-error.oga",
    "sucesso": "/usr/share/sounds/freedesktop/stereo/complete.oga",
}

_warned_no_player = False


def play(kind: str) -> None:
    """Dispara o som em segundo plano (não bloqueia o loop do GTK)."""
    global _warned_no_player
    event_id = _EVENT_ID.get(kind, "dialog-warning")
    try:
        if shutil.which("canberra-gtk-play"):
            subprocess.Popen(
                ["canberra-gtk-play", "-i", event_id],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return
        if shutil.which("paplay"):
            path = _FALLBACK_FILE.get(kind, _FALLBACK_FILE["aviso"])
            subprocess.Popen(
                ["paplay", path],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return
    except OSError:
        pass

    if not _warned_no_player:
        print(
            "[sound] nenhum tocador de som encontrado "
            "(canberra-gtk-play/paplay) -- alertas ficam silenciosos."
        )
        _warned_no_player = True
