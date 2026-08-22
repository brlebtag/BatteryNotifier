"""
Fase 4 - Integração: PowerSource -> RulesEngine -> PopupManager, num
processo só, rodando continuamente. Um único loop GLib compartilhado
entre os sinais do UPower (DBus), o timer periódico e a UI do GTK4.

O tick do motor de regras é disparado de duas formas:
1. sempre que o PowerSource reporta uma mudança real (evento);
2. a cada PERIODIC_TICK_S, reaplicando o último estado conhecido --
   necessário pros avisos de cadência por tempo (10min/2min) e pra
   folga do popup de sucesso, que não dependem de nada mudar no UPower.
"""
from __future__ import annotations

import os

os.environ.setdefault("GDK_BACKEND", "x11")

import sys  # noqa: E402
from typing import Optional  # noqa: E402

import gi  # noqa: E402

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, GLib  # noqa: E402

from battery_notifier.config import Config, load_config  # noqa: E402
from battery_notifier.power_source import BatteryState, PowerSource  # noqa: E402
from battery_notifier.popup import PopupManager  # noqa: E402
from battery_notifier.rules_engine import RulesEngine  # noqa: E402

PERIODIC_TICK_S = 20  # folga confortável frente aos timers de 10min/2min/2min


class BatteryNotifierApp:
    def __init__(self, application_id: str = "com.batterynotifier.app", simulate: bool = False) -> None:
        self.config = self._simulation_config() if simulate else load_config()
        self.simulate = simulate
        self.source = PowerSource()
        self.engine = RulesEngine(self.config)
        self.app = Adw.Application(application_id=application_id)
        self.app.connect("activate", self._on_activate)
        self._manager: Optional[PopupManager] = None
        self._latest_state: Optional[BatteryState] = None

    @staticmethod
    def _simulation_config() -> Config:
        """Config com intervalos comprimidos só pra --simulate: dá pra ver
        as três regras (10min/2min/1%) e o popup de sucesso em segundos,
        sem precisar esperar a bateria de verdade cair nem plugar/desplugar
        o carregador."""
        return Config(
            low_battery_percent=20,
            critical_battery_percent=10,
            normal_interval_s=3,
            low_interval_s=2,
            sound_enabled=True,
            success_grace_s=3,
        )

    def _on_activate(self, app: Adw.Application) -> None:
        # sem isso, o GApplication encerra sozinho assim que "activate"
        # retorna se nenhuma janela tiver sido criada ainda -- o caso
        # comum aqui, já que o popup só aparece quando há alerta (ex.:
        # ligado na tomada no momento em que o serviço sobe).
        app.hold()
        self._manager = PopupManager(app, sound_enabled=self.config.sound_enabled)
        if self.simulate:
            self._run_simulation()
        else:
            initial = self.source.start(self._on_battery_event)
            print(f"[app] iniciado -- {initial}", flush=True)
            GLib.timeout_add_seconds(PERIODIC_TICK_S, self._on_periodic_tick)

    def _on_battery_event(self, state: BatteryState) -> None:
        self._latest_state = state
        self._dispatch(state)

    def _on_periodic_tick(self) -> bool:
        if self._latest_state is not None:
            self._dispatch(self._latest_state)
        return True  # GLib.SOURCE_CONTINUE

    def _dispatch(self, state: BatteryState) -> None:
        alert = self.engine.tick(state)
        if alert is not None:
            print(f"[app] alerta: {alert.kind}/{alert.zone} -- {alert.title}", flush=True)
            self._manager.show(alert)

    def _run_simulation(self) -> None:
        """--simulate: injeta uma sequência sintética de BatteryState no
        lugar do UPower real, pra ver as três regras + o popup de sucesso
        rodando de ponta a ponta em ~15s."""

        def synthetic(percentage: float, on_battery: bool) -> BatteryState:
            return BatteryState(
                percentage=percentage,
                on_battery=on_battery,
                state_code=2 if on_battery else 1,
                warning_code=0,
                time_to_empty_s=0,
                time_to_full_s=0,
                is_present=True,
            )

        # (atraso em ms, porcentagem, on_battery)
        script = [
            (0, 100, True),  # desconecta -> aviso imediato
            (3200, 90, True),  # ~3s depois -> aviso repete (normal_interval_s=3)
            (5000, 20, True),  # cruza pra <=20% -> aviso imediato (zona "low")
            (7300, 19, True),  # ~2s depois -> aviso repete (low_interval_s=2)
            (9000, 10, True),  # cruza pra <=10% -> urgência imediata (crítica)
            (10200, 9, True),  # cai 1% -> urgência de novo
            (11400, 8, True),  # cai 1% -> urgência de novo
            (13000, 8, False),  # conecta o carregador -> sucesso imediato
            (17000, None, None),  # fim da simulação
        ]

        print("[app] --simulate: rodando sequência sintética (~17s)", flush=True)
        for delay_ms, pct, on_battery in script:
            if pct is None:
                GLib.timeout_add(delay_ms, lambda: (self.app.quit(), False)[1])
                continue
            state = synthetic(pct, on_battery)
            GLib.timeout_add(delay_ms, lambda s=state: (self._on_battery_event(s), False)[1])

    def run(self) -> int:
        return self.app.run(None)


def main(argv: Optional[list] = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    simulate = "--simulate" in argv
    return BatteryNotifierApp(simulate=simulate).run()


if __name__ == "__main__":
    raise SystemExit(main())
