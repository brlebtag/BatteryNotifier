# Fase 0 — Resultado do spike de posicionamento

**Ambiente testado:** Ubuntu 24.04.4 LTS, sessão `wayland`, GNOME/Mutter, dois monitores
(`eDP-1` 2560x1600 + `DP-1` 3840x2160 primário).

## O que foi testado

| Rota | Resultado |
|---|---|
| `Gtk.Window` nativo (Wayland puro, sem `GDK_BACKEND`) | **Inviável.** A surface é `GdkWaylandToplevel`, sem XID e sem nenhuma API de posicionamento absoluta — confirmado tanto na API (`Gtk.Window` não tem `move`/`set_position` em GTK4, em nenhum backend) quanto em runtime. |
| `GDK_BACKEND=x11` (força XWayland) + `XMoveWindow` via `python-xlib` no XID real (`GdkX11.X11Surface.get_xid()`) | **Funciona.** A janela foi movida para `x=6036` (canto direito do monitor primário) e ficou exatamente ali por 3s de amostragem (6 leituras, sem o Mutter "puxar" de volta). O eixo Y teve um desvio fixo de ~16px, provavelmente margem de sombra reservada pelo GTK4 mesmo com `decorated=False` — dá pra calibrar medindo o desvio uma vez em runtime e compensando, não é um bloqueio. |

## Decisão

Seguir com **Python + GTK4/libadwaita rodando via XWayland** (`GDK_BACKEND=x11` no processo do
popup) para o posicionamento lateral, usando `GdkX11.X11Surface.get_xid()` + uma chamada
direta de `XMoveWindow` (via `python-xlib` ou `ctypes` + `libX11`) logo após o `map` da janela.

Isso evita a rota mais pesada de extensão GNOME Shell (GJS) cogitada no plano original — o app
continua 100% Python/GTK, um único processo, sem depender da versão do GNOME Shell instalada.

**Pendências para a Fase 3 (implementação do popup real):**
- Encapsular a lógica deste spike em um helper reutilizável (`popup.py` → `_pin_to_edge(surface, x, y)`).
- Calibrar o offset vertical automaticamente (comparar posição pedida vs. medida após o primeiro `configure`).
- Definir `_NET_WM_WINDOW_TYPE` (`DOCK` ou `NOTIFICATION`) e `set_skip_taskbar_hint`/`set_skip_pager_hint`
  para a janela não aparecer no alt-tab nem na lista de janelas.
- Repetir o teste depois de instalar em uma sessão **X11 nativa** (login screen → engrenagem → "Ubuntu on Xorg"),
  já que hoje só validamos via XWayland dentro de uma sessão Wayland — o comportamento tende a ser igual
  ou mais simples lá, mas vale confirmar.

## Como reproduzir

```bash
cd /home/brlebtag/Projects/BatteryNotifier
GDK_BACKEND=x11 .venv/bin/python spikes/position_test.py
```
