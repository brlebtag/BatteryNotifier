#!/usr/bin/env python3
"""
Fase 0 - Spike de posicionamento de janela.

Testa se uma janela GTK4, rodando via XWayland (GDK_BACKEND=x11), consegue
ser ancorada em coordenadas absolutas na tela e se o GNOME Shell / Mutter
respeita essa posição (ou "puxa" a janela de volta).

Uso:
    GDK_BACKEND=x11 .venv/bin/python spikes/position_test.py

O que o script faz:
1. Cria uma janela GTK4 sem decoração (340x180), com um rótulo colorido.
2. Assim que ela é mapeada, pega o XID real via GdkX11 e usa python-xlib
   para mover a janela com XMoveWindow para o canto superior direito do
   monitor primário -- algo que o Gtk.Window do GTK4 nao expoe mais.
3. Fica reamostrando a posicao real (via translate_coords ate a root
   window) por alguns segundos, pra ver se o Mutter aceita a posicao ou
   se ela "volta" pro lugar que o WM escolheria.
4. Imprime um veredito no final e fecha sozinha.
"""
import os
import sys

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("GdkX11", "4.0")

from gi.repository import Gtk, Gdk, GdkX11, GLib  # noqa: E402

from Xlib import display as xlib_display  # noqa: E402

# --- alvo: canto superior direito do monitor primario (DP-1, 3840x2160 @ 2560,0) ---
MONITOR_X, MONITOR_Y, MONITOR_W, MONITOR_H = 2560, 0, 3840, 2160
POPUP_W, POPUP_H = 340, 180
MARGIN = 24
TARGET_X = MONITOR_X + MONITOR_W - POPUP_W - MARGIN
TARGET_Y = MONITOR_Y + MARGIN

observed = []  # (t_ms, x, y)
verdict = {"moved": False, "held": False, "xid": None}


def log(msg):
    print(f"[spike] {msg}", flush=True)


def absolute_position(win, root):
    """Soma os offsets de win ate a root, subindo pela arvore de pais.
    Mais confiavel que translate_coords quando o WM reparenta a janela."""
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


def move_via_xlib(xid):
    d = xlib_display.Display()
    root = d.screen().root
    win = d.create_resource_object("window", xid)
    win.configure(x=TARGET_X, y=TARGET_Y)
    d.sync()
    ax, ay = absolute_position(win, root)
    d.close()
    return ax, ay


def sample_position(xid, root_win_holder):
    d, win, root = root_win_holder
    d.sync()
    return absolute_position(win, root)


def on_activate(app):
    win = Gtk.ApplicationWindow(application=app, title="BatteryNotifier Spike")
    win.set_decorated(False)
    win.set_default_size(POPUP_W, POPUP_H)
    win.set_resizable(False)

    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    box.set_margin_top(20)
    box.set_margin_bottom(20)
    box.set_margin_start(20)
    box.set_margin_end(20)
    label = Gtk.Label(label="Fase 0 - teste de posicao\n(canto sup. direito)")
    label.set_wrap(True)
    box.append(label)
    win.set_child(box)

    css = Gtk.CssProvider()
    css.load_from_data(b"""
        window { background-color: #b5620d; }
        label { color: white; font-weight: bold; font-size: 14px; }
    """)
    Gtk.StyleContext.add_provider_for_display(
        Gdk.Display.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
    )

    def on_map(widget):
        try:
            _on_map_body(widget)
        except Exception:
            import traceback

            traceback.print_exc()
            GLib.timeout_add(300, lambda: (app.quit(), False)[1])

    def _on_map_body(widget):
        surface = win.get_surface()
        backend = type(surface).__name__
        log(f"backend da surface: {backend}")

        if not isinstance(surface, GdkX11.X11Surface):
            log("NAO e X11Surface -> rodando Wayland nativo, sem XID, sem como mover.")
            verdict["moved"] = False
            GLib.timeout_add(1500, lambda: (app.quit(), False)[1])
            return

        xid = surface.get_xid()
        verdict["xid"] = xid
        log(f"XID obtido via GdkX11: {xid} (0x{xid:x})")
        log(f"movendo para x={TARGET_X}, y={TARGET_Y} via XMoveWindow (python-xlib)...")

        ax, ay = move_via_xlib(xid)
        log(f"posicao logo apos mover (relativa a root): x={ax}, y={ay}")
        observed.append((0, ax, ay))
        verdict["moved"] = True

        d = xlib_display.Display()
        root = d.screen().root
        xwin = d.create_resource_object("window", xid)
        holder = (d, xwin, root)

        ticks = {"n": 0}

        def sample():
            ticks["n"] += 1
            ax2, ay2 = sample_position(xid, holder)
            observed.append((ticks["n"] * 500, ax2, ay2))
            log(f"t=+{ticks['n']*500}ms -> x={ax2}, y={ay2}")
            if ticks["n"] >= 6:
                held = abs(ax2 - TARGET_X) <= 2 and abs(ay2 - TARGET_Y) <= 2
                verdict["held"] = held
                d.close()
                GLib.timeout_add(300, lambda: (app.quit(), False)[1])
                return False
            return True

        GLib.timeout_add(500, sample)

    win.connect("map", on_map)
    win.present()


def main():
    log(f"XDG_SESSION_TYPE={os.environ.get('XDG_SESSION_TYPE')}  GDK_BACKEND={os.environ.get('GDK_BACKEND')}")
    log(f"alvo: x={TARGET_X}, y={TARGET_Y} (canto sup. direito do monitor primario)")

    app = Gtk.Application(application_id="com.batterynotifier.spike.position")
    app.connect("activate", on_activate)
    GLib.timeout_add(9000, lambda: (log("safety timeout atingido, forcando saida"), app.quit(), False)[2])
    app.run(None)

    print()
    print("=" * 60)
    print("VEREDITO DA FASE 0")
    print("=" * 60)
    if verdict["xid"] is None:
        print("Backend nao era X11 -> sem XID -> sem posicionamento absoluto.")
        print("Confirma: no Wayland nativo o GTK4 nao da nenhum controle de posicao.")
        sys.exit(2)
    print(f"XID da janela: 0x{verdict['xid']:x}")
    print(f"Posicao alvo:  x={TARGET_X}, y={TARGET_Y}")
    if observed:
        last_t, last_x, last_y = observed[-1]
        print(f"Posicao final (t=+{last_t}ms): x={last_x}, y={last_y}")
    if verdict["held"]:
        print("RESULTADO: a janela ficou onde foi posicionada. XWayland + XMoveWindow FUNCIONA.")
        sys.exit(0)
    else:
        print("RESULTADO: a janela NAO ficou na posicao pedida -- o Mutter/WM reposicionou.")
        print("Proximo passo: setar _NET_WM_WINDOW_TYPE_DOCK/NOTIFICATION antes de mapear,")
        print("ou partir para a rota de extensao GNOME Shell.")
        sys.exit(1)


if __name__ == "__main__":
    main()
