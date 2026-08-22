"""
Fase 2 - Motor de regras (máquina de estados).

Decide QUANDO disparar um alerta a partir dos snapshots de BatteryState
vindos do power_source.py e dos limiares/intervalos do config.toml.
Não sabe desenhar nada na tela — só entrega um Alert pronto pro popup.

Puro (sem GLib, sem UI, sem tocar em relógio real por padrão), então dá
pra testar com uma sequência de eventos simulada e um relógio falso —
ver tests/test_rules_engine.py.

tick() precisa ser chamado tanto quando o PowerSource reporta uma
mudança real quanto periodicamente (ex.: a cada 20-30s) por um driver
externo, porque os avisos de 10min/2min são baseados em tempo parado,
não em mudança de porcentagem.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Callable, Dict, Optional

from battery_notifier.config import Config
from battery_notifier.power_source import BatteryState

ZONE_AC = "ac"
ZONE_NORMAL = "normal"
ZONE_LOW = "low"
ZONE_CRITICAL = "critical"


@dataclass(frozen=True)
class Alert:
    kind: str  # "aviso" | "urgencia"
    zone: str  # "normal" | "low" | "critical"
    title: str
    message: str
    meta: str  # legenda curta da cadência, pro rodapé do popup
    percentage: float


def _zone_for(state: BatteryState, config: Config) -> str:
    if not state.on_battery:
        return ZONE_AC
    if state.percentage <= config.critical_battery_percent:
        return ZONE_CRITICAL
    if state.percentage <= config.low_battery_percent:
        return ZONE_LOW
    return ZONE_NORMAL


def _alert_for_zone(zone: str, percentage: float) -> Alert:
    if zone == ZONE_NORMAL:
        return Alert(
            kind="aviso",
            zone=zone,
            title="Rodando na bateria",
            message=(
                f"{percentage:.0f}% restantes, sem previsão de carregar. "
                "Conecte o carregador quando puder."
            ),
            meta="próximo aviso em 10 min",
            percentage=percentage,
        )
    if zone == ZONE_LOW:
        return Alert(
            kind="aviso",
            zone=zone,
            title=f"Bateria baixa — {percentage:.0f}%",
            message="Ainda na bateria. Considere conectar o carregador em breve.",
            meta="próximo aviso em 2 min",
            percentage=percentage,
        )
    if zone == ZONE_CRITICAL:
        return Alert(
            kind="urgencia",
            zone=zone,
            title=f"Bateria crítica — {percentage:.0f}%",
            message="O notebook pode desligar a qualquer momento. Conecte o carregador agora.",
            meta="alerta a cada 1% de queda",
            percentage=percentage,
        )
    raise ValueError(f"zona sem alerta: {zone}")


def _success_alert(percentage: float) -> Alert:
    return Alert(
        kind="sucesso",
        zone=ZONE_AC,
        title="Conectado à tomada",
        message=f"{percentage:.0f}% e carregando normalmente.",
        meta="",
        percentage=percentage,
    )


class RulesEngine:
    def __init__(self, config: Config, now_fn: Callable[[], float] = time.monotonic) -> None:
        self._config = config
        self._now_fn = now_fn
        self._zone = ZONE_AC
        self._last_alert_at: Dict[str, float] = {}
        self._last_critical_pct: Optional[float] = None
        # rastreiam o popup de sucesso (verde), independente das zonas de bateria
        self._prev_on_battery: Optional[bool] = None
        self._success_deadline: Optional[float] = None

    def tick(self, state: BatteryState) -> Optional[Alert]:
        now = self._now_fn()
        zone = _zone_for(state, self._config)

        if zone == ZONE_AC:
            success = self._check_success(state, now)
            self._reset()
            self._zone = ZONE_AC
            return success

        # na bateria: zera o rastreio do popup de sucesso, pra alertar de
        # novo na próxima vez que conectar o carregador.
        self._prev_on_battery = True
        self._success_deadline = None

        entered_new_zone = zone != self._zone
        self._zone = zone

        if zone == ZONE_CRITICAL:
            return self._tick_critical(state.percentage, entered_new_zone, now)
        return self._tick_timed(zone, state.percentage, entered_new_zone, now)

    def _check_success(self, state: BatteryState, now: float) -> Optional[Alert]:
        """Só é chamado quando o estado atual é "na tomada". Popup verde
        "conectado à tomada": uma vez ao detectar a transição
        bateria->tomada, ou uma vez após a folga de startup se o processo
        já nasceu com o carregador conectado (sem transição pra detectar)."""
        if self._prev_on_battery is None:
            # primeira leitura desde que o motor subiu, e já na tomada --
            # só agenda a folga, não dispara na hora.
            self._prev_on_battery = False
            self._success_deadline = now + self._config.success_grace_s
            return None

        transitioned_to_ac = self._prev_on_battery is True
        self._prev_on_battery = False

        if transitioned_to_ac:
            self._success_deadline = None
            return _success_alert(state.percentage)

        if self._success_deadline is not None and now >= self._success_deadline:
            self._success_deadline = None
            return _success_alert(state.percentage)

        return None

    def _tick_critical(self, percentage: float, entered_new_zone: bool, now: float) -> Optional[Alert]:
        if entered_new_zone or self._last_critical_pct is None or percentage < self._last_critical_pct:
            self._last_critical_pct = percentage
            return self._fire(ZONE_CRITICAL, percentage, now)
        return None

    def _tick_timed(
        self, zone: str, percentage: float, entered_new_zone: bool, now: float
    ) -> Optional[Alert]:
        interval = (
            self._config.normal_interval_s if zone == ZONE_NORMAL else self._config.low_interval_s
        )
        last = self._last_alert_at.get(zone)
        if entered_new_zone or last is None or (now - last) >= interval:
            return self._fire(zone, percentage, now)
        return None

    def _fire(self, zone: str, percentage: float, now: float) -> Alert:
        self._last_alert_at[zone] = now
        return _alert_for_zone(zone, percentage)

    def _reset(self) -> None:
        self._last_alert_at.clear()
        self._last_critical_pct = None
