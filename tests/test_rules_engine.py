"""
Testa o motor de regras com uma sequência simulada de eventos e um
relógio falso -- não depende de UPower, DBus nem GTK.
"""
import unittest

from battery_notifier.config import Config
from battery_notifier.power_source import BatteryState
from battery_notifier.rules_engine import RulesEngine, ZONE_CRITICAL, ZONE_LOW, ZONE_NORMAL


class FakeClock:
    def __init__(self) -> None:
        self.t = 0.0

    def __call__(self) -> float:
        return self.t

    def advance(self, seconds: float) -> None:
        self.t += seconds


def battery(percentage: float, on_battery: bool) -> BatteryState:
    return BatteryState(
        percentage=percentage,
        on_battery=on_battery,
        state_code=2 if on_battery else 1,
        warning_code=0,
        time_to_empty_s=0,
        time_to_full_s=0,
        is_present=True,
    )


def make_engine(clock: FakeClock) -> RulesEngine:
    config = Config(
        low_battery_percent=20,
        critical_battery_percent=10,
        normal_interval_s=600,
        low_interval_s=120,
    )
    return RulesEngine(config, now_fn=clock)


class RulesEngineTest(unittest.TestCase):
    def test_no_alert_while_on_ac(self):
        clock = FakeClock()
        engine = make_engine(clock)
        self.assertIsNone(engine.tick(battery(100, on_battery=False)))
        clock.advance(3600)
        self.assertIsNone(engine.tick(battery(100, on_battery=False)))

    def test_unplug_fires_immediate_normal_alert(self):
        clock = FakeClock()
        engine = make_engine(clock)
        alert = engine.tick(battery(100, on_battery=True))
        self.assertIsNotNone(alert)
        self.assertEqual(alert.zone, ZONE_NORMAL)
        self.assertEqual(alert.kind, "aviso")

    def test_normal_zone_repeats_every_10_minutes(self):
        clock = FakeClock()
        engine = make_engine(clock)
        engine.tick(battery(90, on_battery=True))  # alerta imediato ao entrar

        clock.advance(599)
        self.assertIsNone(engine.tick(battery(90, on_battery=True)))

        clock.advance(1)  # total 600s
        alert = engine.tick(battery(89, on_battery=True))
        self.assertIsNotNone(alert)
        self.assertEqual(alert.zone, ZONE_NORMAL)

    def test_crossing_into_low_zone_fires_immediately_ignoring_normal_cadence(self):
        clock = FakeClock()
        engine = make_engine(clock)
        engine.tick(battery(50, on_battery=True))  # entra em "normal"
        clock.advance(5)  # bem antes dos 10 min

        alert = engine.tick(battery(20, on_battery=True))  # cruza pra <=20%
        self.assertIsNotNone(alert)
        self.assertEqual(alert.zone, ZONE_LOW)

    def test_low_zone_repeats_every_2_minutes(self):
        clock = FakeClock()
        engine = make_engine(clock)
        engine.tick(battery(20, on_battery=True))  # imediato

        clock.advance(119)
        self.assertIsNone(engine.tick(battery(19, on_battery=True)))

        clock.advance(1)  # total 120s
        alert = engine.tick(battery(18, on_battery=True))
        self.assertIsNotNone(alert)
        self.assertEqual(alert.zone, ZONE_LOW)

    def test_crossing_into_critical_fires_immediately(self):
        clock = FakeClock()
        engine = make_engine(clock)
        engine.tick(battery(15, on_battery=True))
        alert = engine.tick(battery(10, on_battery=True))
        self.assertIsNotNone(alert)
        self.assertEqual(alert.zone, ZONE_CRITICAL)
        self.assertEqual(alert.kind, "urgencia")

    def test_critical_zone_fires_on_every_percentage_drop_not_on_time(self):
        clock = FakeClock()
        engine = make_engine(clock)
        engine.tick(battery(10, on_battery=True))  # imediato ao entrar

        # tempo passa, porcentagem igual -> sem alerta (não é baseado em tempo)
        clock.advance(3600)
        self.assertIsNone(engine.tick(battery(10, on_battery=True)))

        # cai 1% -> novo alerta
        alert = engine.tick(battery(9, on_battery=True))
        self.assertIsNotNone(alert)
        self.assertEqual(alert.percentage, 9)

        # mesma porcentagem de novo -> sem alerta
        self.assertIsNone(engine.tick(battery(9, on_battery=True)))

        # cada queda subsequente dispara de novo
        for pct in (8, 7, 6):
            alert = engine.tick(battery(pct, on_battery=True))
            self.assertIsNotNone(alert)
            self.assertEqual(alert.percentage, pct)

    def test_plugging_in_resets_state_for_next_time(self):
        clock = FakeClock()
        engine = make_engine(clock)
        engine.tick(battery(9, on_battery=True))  # crítico
        engine.tick(battery(9, on_battery=False))  # conecta o carregador -> reset

        # desconecta de novo, mesma porcentagem de antes -> deve alertar de novo
        alert = engine.tick(battery(9, on_battery=True))
        self.assertIsNotNone(alert)
        self.assertEqual(alert.zone, ZONE_CRITICAL)


if __name__ == "__main__":
    unittest.main()
