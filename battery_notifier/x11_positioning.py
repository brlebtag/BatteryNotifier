"""
Ancoragem de janela em coordenadas absolutas via XWayland.

O GTK4 removeu qualquer API de posicionamento absoluto de janela (nem
Gtk.Window nem GdkX11.X11Surface expõem um "move"). A saída, validada no
spike da Fase 0 (spikes/RESULTS.md), é pegar o XID real da superfície via
GdkX11 e mover a janela X por baixo do GTK com XMoveWindow através do
python-xlib. Isso só existe quando o processo roda com GDK_BACKEND=x11
(XWayland) -- em Wayland nativo não há XID nenhum, e pin_to_top_right
não faz nada nesse caso.
"""
from __future__ import annotations

import re
import subprocess
from typing import NamedTuple, Tuple

import gi

gi.require_version("GdkX11", "4.0")
from gi.repository import GdkX11, GLib  # noqa: E402

from Xlib import display as xlib_display  # noqa: E402


class Rect(NamedTuple):
    x: int
    y: int
    width: int
    height: int


_FALLBACK_MONITOR = Rect(0, 0, 1920, 1080)


def primary_monitor_geometry() -> Rect:
    """Geometria do monitor primário via xrandr -- o mesmo espaço de
    coordenadas que o X11/XWayland usa pra posicionar janelas. Não usa
    Gdk.Display.get_monitors() porque o GTK4 não expõe mais "primário"
    e pode reportar unidades lógicas em telas com escala fracionária,
    o que bagunçaria a matemática do XMoveWindow (que é sempre em
    pixels físicos)."""
    try:
        out = subprocess.run(
            ["xrandr", "--query"], capture_output=True, text=True, timeout=2
        ).stdout
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        return _FALLBACK_MONITOR

    primary = re.search(r"^\S+ connected primary (\d+)x(\d+)\+(\d+)\+(\d+)", out, re.M)
    match = primary or re.search(r"^\S+ connected (\d+)x(\d+)\+(\d+)\+(\d+)", out, re.M)
    if not match:
        return _FALLBACK_MONITOR
    w, h, x, y = (int(v) for v in match.groups())
    return Rect(x, y, w, h)


def _absolute_position(win, root) -> Tuple[int, int]:
    """Soma os offsets de win até a root, subindo pela árvore de pais --
    mais confiável que translate_coords quando o WM reparenta a janela."""
    x, y = 0, 0
    w = win
    while True:
        geom = w.get_geometry()
        x += geom.x
        y += geom.y
        parent = w.query_tree().parent
        if parent is None or parent.id == root.id:
            break
        w = parent
    return x, y


def pin_to_top_right(surface, margin: int = 24) -> None:
    """Move a surface GTK4 (pelo XID X11 real) pro canto superior
    direito do monitor primário. Faz uma passada de calibração ~60ms
    depois pra compensar o desvio vertical fixo que o GTK4 introduz
    mesmo com decorated=False (visto no spike da Fase 0: ~16px)."""
    if not isinstance(surface, GdkX11.X11Surface):
        return  # Wayland nativo -- sem XID, nada a fazer

    monitor = primary_monitor_geometry()
    xid = surface.get_xid()

    d = xlib_display.Display()
    root = d.screen().root
    win = d.create_resource_object("window", xid)

    width = surface.get_width() or 340
    target_x = monitor.x + monitor.width - width - margin
    target_y = monitor.y + margin

    def move(x: int, y: int) -> None:
        win.configure(x=x, y=y)
        d.sync()

    move(target_x, target_y)

    def calibrate():
        actual_x, actual_y = _absolute_position(win, root)
        dy = actual_y - target_y
        if dy:
            move(target_x, target_y - dy)
        d.close()
        return False

    GLib.timeout_add(60, calibrate)
