"""
Fase 1 - Leitor de bateria via UPower/DBus.

Não faz polling: assina os sinais PropertiesChanged do UPower e só reage
quando a porcentagem, o estado da bateria ou o status AC/bateria mudam de
verdade. Duas fontes de dados no barramento system:

- org.freedesktop.UPower                         -> propriedade OnBattery
  (verdadeira fonte de "está na tomada ou não", já agrega todos os
  fornecedores de energia da máquina).
- org.freedesktop.UPower/devices/DisplayDevice    -> Percentage, State,
  TimeToEmpty, TimeToFull, WarningLevel (dispositivo composto que o
  próprio GNOME usa nos indicadores do sistema).
"""
from __future__ import annotations

import sys
from dataclasses import dataclass, replace
from typing import Callable, Optional

import gi

gi.require_version("Gio", "2.0")
gi.require_version("GLib", "2.0")
from gi.repository import Gio, GLib  # noqa: E402

UPOWER_BUS_NAME = "org.freedesktop.UPower"
UPOWER_OBJECT_PATH = "/org/freedesktop/UPower"
UPOWER_INTERFACE = "org.freedesktop.UPower"
DISPLAY_DEVICE_PATH = "/org/freedesktop/UPower/devices/DisplayDevice"
DEVICE_INTERFACE = "org.freedesktop.UPower.Device"

# valores do enum UPower.Device.State (upower.freedesktop.org)
STATE_LABELS = {
    0: "desconhecido",
    1: "carregando",
    2: "descarregando",
    3: "vazia",
    4: "completa",
    5: "carga pendente",
    6: "descarga pendente",
}

# valores do enum UPower.Device.WarningLevel
WARNING_LABELS = {
    0: "desconhecido",
    1: "nenhum",
    2: "descarregando",
    3: "baixa",
    4: "critica",
    5: "acao_necessaria",
}


@dataclass(frozen=True)
class BatteryState:
    percentage: float
    on_battery: bool
    state_code: int
    warning_code: int
    time_to_empty_s: int
    time_to_full_s: int
    is_present: bool

    @property
    def state_label(self) -> str:
        return STATE_LABELS.get(self.state_code, "desconhecido")

    @property
    def warning_label(self) -> str:
        return WARNING_LABELS.get(self.warning_code, "desconhecido")

    def __str__(self) -> str:
        fonte = "bateria" if self.on_battery else "tomada"
        return (
            f"{self.percentage:.0f}% | {fonte} | {self.state_label} "
            f"| aviso={self.warning_label}"
        )


class PowerSource:
    """Observa o UPower e chama on_change(BatteryState) a cada mudança real."""

    def __init__(self) -> None:
        self._upower_proxy: Optional[Gio.DBusProxy] = None
        self._device_proxy: Optional[Gio.DBusProxy] = None
        self._callback: Optional[Callable[[BatteryState], None]] = None
        self._last: Optional[BatteryState] = None

    # -- setup --------------------------------------------------------

    def _connect_proxies(self) -> None:
        self._upower_proxy = Gio.DBusProxy.new_for_bus_sync(
            Gio.BusType.SYSTEM,
            Gio.DBusProxyFlags.NONE,
            None,
            UPOWER_BUS_NAME,
            UPOWER_OBJECT_PATH,
            UPOWER_INTERFACE,
            None,
        )
        self._device_proxy = Gio.DBusProxy.new_for_bus_sync(
            Gio.BusType.SYSTEM,
            Gio.DBusProxyFlags.NONE,
            None,
            UPOWER_BUS_NAME,
            DISPLAY_DEVICE_PATH,
            DEVICE_INTERFACE,
            None,
        )
        self._upower_proxy.connect("g-properties-changed", self._on_properties_changed)
        self._device_proxy.connect("g-properties-changed", self._on_properties_changed)

    # -- leitura --------------------------------------------------------

    def read(self) -> BatteryState:
        """Lê o estado atual direto das propriedades cacheadas do proxy."""
        if self._upower_proxy is None or self._device_proxy is None:
            self._connect_proxies()

        on_battery = bool(self._upower_proxy.get_cached_property("OnBattery").unpack())

        def prop(name: str, default):
            v = self._device_proxy.get_cached_property(name)
            return v.unpack() if v is not None else default

        return BatteryState(
            percentage=float(prop("Percentage", 0.0)),
            on_battery=on_battery,
            state_code=int(prop("State", 0)),
            warning_code=int(prop("WarningLevel", 0)),
            time_to_empty_s=int(prop("TimeToEmpty", 0)),
            time_to_full_s=int(prop("TimeToFull", 0)),
            is_present=bool(prop("IsPresent", True)),
        )

    # -- eventos --------------------------------------------------------

    def _on_properties_changed(self, proxy, changed: GLib.Variant, invalidated) -> None:
        new_state = self.read()
        if new_state != self._last:
            self._last = new_state
            if self._callback is not None:
                self._callback(new_state)

    def start(self, callback: Callable[[BatteryState], None]) -> BatteryState:
        """Conecta ao UPower, entrega o snapshot inicial e passa a notificar mudanças."""
        self._callback = callback
        self._connect_proxies()
        initial = self.read()
        self._last = initial
        callback(initial)
        return initial


def _main() -> None:
    print("[power_source] conectando ao UPower via DBus (system bus)...", flush=True)

    def on_change(state: BatteryState) -> None:
        print(f"[power_source] {state}", flush=True)

    source = PowerSource()
    source.start(on_change)

    print("[power_source] escutando mudanças em tempo real (Ctrl+C para sair)...", flush=True)
    loop = GLib.MainLoop()
    try:
        loop.run()
    except KeyboardInterrupt:
        print("\n[power_source] encerrado.", flush=True)
        sys.exit(0)


if __name__ == "__main__":
    _main()
