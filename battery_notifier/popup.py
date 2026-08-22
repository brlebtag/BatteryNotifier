"""
Fase 3 - Popup lateral (GTK4 + libadwaita).

Mostra um Alert (vindo do rules_engine) como um cartão ancorado no
canto superior direito da tela: listra colorida + ícone + título +
texto + rodapé com a cadência, nas duas variantes definidas no plano
(aviso âmbar / urgência vermelha).

Precisa rodar com GDK_BACKEND=x11 -- ver spikes/RESULTS.md (Fase 0):
é o jeito validado de ancorar a janela de verdade nesta máquina
(GNOME/Wayland via XWayland). Setar isso é responsabilidade de quem
inicia o processo (systemd unit na Fase 5); aqui só garantimos um
fallback via os.environ.setdefault pra rodar direto com "python -m".
"""
import os

os.environ.setdefault("GDK_BACKEND", "x11")

import math  # noqa: E402

import gi  # noqa: E402

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gdk, GLib, Gtk  # noqa: E402

from battery_notifier.rules_engine import Alert  # noqa: E402
from battery_notifier.x11_positioning import pin_to_top_right  # noqa: E402
from battery_notifier import sound  # noqa: E402

AUTO_DISMISS_MS = 8000  # só pro estilo "aviso" -- urgência fica até ser fechada
CARD_WIDTH = 420  # monitor grande -> popup maior, senão fica ilegível de longe

_STYLE = """
window.popup-window {
    background: transparent;
}
.popup-card {
    background-color: #ffffff;
    border-radius: 14px;
    box-shadow: 0 14px 32px rgba(0, 0, 0, 0.35);
}
.popup-stripe {
    min-height: 5px;
    border-radius: 14px 14px 0 0;
}
.popup-stripe.aviso { background-color: #b5620d; }
.popup-stripe.urgencia { background-color: #c23b2f; }
.popup-stripe.sucesso { background-color: #2f7d4f; }

.popup-icon {
    min-width: 56px;
    min-height: 56px;
    border-radius: 12px;
}
.popup-icon.aviso { background-color: #f6e3c7; }
.popup-icon.urgencia { background-color: #fbdcd7; }
.popup-icon.sucesso { background-color: #d9efe0; }

.popup-title {
    font-weight: 700;
    font-size: 17pt;
    color: #211d17;
}
.popup-text {
    font-size: 13pt;
    color: #6f6555;
}
.popup-meta {
    font-size: 11pt;
    color: #6f6555;
    padding: 10px 4px 2px 4px;
}
.popup-meta.urgencia { color: #c23b2f; }
.popup-meta.sucesso { color: #2f7d4f; }

.popup-close {
    min-width: 28px;
    min-height: 28px;
    padding: 0;
    border-radius: 999px;
    color: #6f6555;
    font-size: 12pt;
}
"""

_css_loaded = False


def _ensure_css() -> None:
    global _css_loaded
    if _css_loaded:
        return
    provider = Gtk.CssProvider()
    provider.load_from_data(_STYLE.encode("utf-8"))
    Gtk.StyleContext.add_provider_for_display(
        Gdk.Display.get_default(),
        provider,
        Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
    )
    _css_loaded = True


_ICON_COLORS = {
    "aviso": (0.71, 0.38, 0.05),
    "urgencia": (0.76, 0.23, 0.18),
    "sucesso": (0.18, 0.49, 0.31),
}


def _draw_icon(area, cr, w, h, kind: str) -> None:
    """Desenha o ícone de bateria (raio pro aviso, alerta pra urgência,
    check pro sucesso) num sistema de coordenadas 0..24, igual ao SVG
    do plano."""
    color = _ICON_COLORS.get(kind, _ICON_COLORS["aviso"])
    cr.save()
    cr.scale(w / 24, h / 24)
    cr.set_line_width(1.6)
    cr.set_line_cap(1)  # round
    cr.set_line_join(1)  # round
    cr.set_source_rgb(*color)

    # corpo da bateria (retângulo arredondado 2,7 -> 18,17)
    x, y, bw, bh, r = 2, 7, 16, 10, 2
    cr.new_sub_path()
    cr.arc(x + bw - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + bw - r, y + bh - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + bh - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()
    cr.stroke()

    # terminal (+) da bateria
    cr.move_to(20, 10)
    cr.line_to(20, 14)
    cr.stroke()

    if kind == "aviso":
        cr.move_to(8, 9.5)
        cr.line_to(6, 12.5)
        cr.line_to(8.5, 12.5)
        cr.line_to(7, 15.5)
        cr.stroke()
    elif kind == "sucesso":
        cr.move_to(5.5, 12)
        cr.line_to(8.5, 15)
        cr.line_to(15, 8.5)
        cr.stroke()
    else:
        cr.move_to(7, 9.5)
        cr.line_to(7, 13)
        cr.stroke()
        cr.arc(7, 15, 0.9, 0, 2 * math.pi)
        cr.fill()

    cr.restore()


class PopupWindow(Gtk.ApplicationWindow):
    def __init__(self, app: Gtk.Application, alert: Alert, on_closed=None) -> None:
        super().__init__(application=app, title=alert.title)
        _ensure_css()
        self.add_css_class("popup-window")
        self.set_decorated(False)
        self.set_resizable(False)
        self._on_closed = on_closed

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        outer.add_css_class("popup-card")
        outer.set_size_request(CARD_WIDTH, -1)

        stripe = Gtk.Box()
        stripe.add_css_class("popup-stripe")
        stripe.add_css_class(alert.kind)
        outer.append(stripe)

        body = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=16)
        body.set_margin_top(20)
        body.set_margin_bottom(18)
        body.set_margin_start(20)
        body.set_margin_end(20)

        icon_area = Gtk.DrawingArea()
        icon_area.add_css_class("popup-icon")
        icon_area.add_css_class(alert.kind)
        icon_area.set_content_width(56)
        icon_area.set_content_height(56)
        icon_area.set_draw_func(_draw_icon, alert.kind)
        body.append(icon_area)

        text_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        text_box.set_hexpand(True)

        header_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        title = Gtk.Label(label=alert.title, xalign=0)
        title.add_css_class("popup-title")
        title.set_wrap(True)
        title.set_hexpand(True)
        header_row.append(title)

        close_btn = Gtk.Button(label="✕")
        close_btn.add_css_class("popup-close")
        close_btn.add_css_class("flat")
        close_btn.connect("clicked", lambda *_: self.close())
        header_row.append(close_btn)

        text_box.append(header_row)

        message = Gtk.Label(label=alert.message, xalign=0)
        message.add_css_class("popup-text")
        message.set_wrap(True)
        text_box.append(message)

        body.append(text_box)
        outer.append(body)

        meta = Gtk.Label(label=alert.meta, xalign=0)
        meta.add_css_class("popup-meta")
        meta.add_css_class(alert.kind)
        outer.append(meta)

        self.set_child(outer)
        self.connect("map", self._on_map)
        self.connect("close-request", self._on_close_request)

        if alert.kind != "urgencia":  # aviso e sucesso somem sozinhos; urgência não
            GLib.timeout_add(AUTO_DISMISS_MS, self._auto_dismiss)

    def _on_map(self, *_args) -> None:
        pin_to_top_right(self.get_surface())

    def _auto_dismiss(self) -> bool:
        self.close()
        return False

    def _on_close_request(self, *_args) -> bool:
        if self._on_closed is not None:
            self._on_closed()
        return False


class PopupManager:
    """Mantém no máximo um popup visível por vez -- um alerta novo
    substitui o anterior. É essa a API que o Fase 4 vai chamar."""

    def __init__(self, app: Gtk.Application, sound_enabled: bool = True) -> None:
        self._app = app
        self._sound_enabled = sound_enabled
        self._current: Gtk.Window | None = None

    def show(self, alert: Alert) -> None:
        if self._current is not None:
            self._current.close()
        self._current = PopupWindow(self._app, alert, on_closed=self._forget)
        self._current.present()
        if self._sound_enabled:
            sound.play(alert.kind)

    def _forget(self) -> None:
        self._current = None


def _demo() -> None:
    """python -m battery_notifier.popup -- mostra as duas variantes em
    sequência pra conferir visualmente o estilo e o posicionamento."""
    from battery_notifier.rules_engine import Alert

    app = Adw.Application(application_id="com.batterynotifier.popup.demo")

    def on_activate(app: Adw.Application) -> None:
        manager = PopupManager(app)

        aviso = Alert(
            kind="aviso",
            zone="normal",
            title="Rodando na bateria",
            message="82% restantes, sem previsão de carregar. Conecte o carregador quando puder.",
            meta="próximo aviso em 10 min",
            percentage=82,
        )
        urgencia = Alert(
            kind="urgencia",
            zone="critical",
            title="Bateria crítica — 8%",
            message="O notebook pode desligar a qualquer momento. Conecte o carregador agora.",
            meta="alerta a cada 1% de queda",
            percentage=8,
        )
        sucesso = Alert(
            kind="sucesso",
            zone="ac",
            title="Conectado à tomada",
            message="34% e carregando normalmente.",
            meta="",
            percentage=34,
        )

        manager.show(aviso)
        GLib.timeout_add(4000, lambda: (manager.show(urgencia), False)[1])
        GLib.timeout_add(9000, lambda: (manager.show(sucesso), False)[1])
        GLib.timeout_add(14000, lambda: (app.quit(), False)[1])

    app.connect("activate", on_activate)
    app.run(None)


if __name__ == "__main__":
    _demo()
