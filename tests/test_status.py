"""Status derivation."""

from custom_components.recteq_smoker.status import SmokerStatus as S, StatusTracker


def test_full_cook():
    tracker = StatusTracker()

    def step(now, power, actual, target=225, **kwargs):
        return tracker.update(now, online=True, power=power, actual=actual, target=target, **kwargs)

    assert step(0, False, None) is S.READY
    assert step(10, True, 70) is S.IGNITING
    assert step(300, True, 80) is S.IGNITING
    assert step(400, True, 95) is S.HEATING
    assert step(900, True, 216) is S.AT_TEMPERATURE
    assert step(950, True, 245) is S.AT_TEMPERATURE  # Normal swing
    assert step(1000, True, 190) is S.RECOVERING  # Lid opened
    assert step(1100, True, 220) is S.AT_TEMPERATURE
    assert step(1200, True, 225, target=350) is S.HEATING
    assert step(1300, True, 350, target=225) is S.COOLING
    assert step(1400, True, 225, error=True) is S.ERROR
    assert step(1500, False, 220) is S.SHUTTING_DOWN
    assert step(1600, False, 100) is S.READY


def test_ignition_timeout_and_missing_values():
    tracker = StatusTracker()
    tracker.update(0, online=True, power=False)
    assert tracker.update(0, online=True, power=True) is S.IGNITING
    assert tracker.update(1000, online=True, power=True, actual=70, target=225) is S.HEATING


def test_offline_depends_on_last_known_state():
    tracker = StatusTracker()
    assert tracker.update(0, online=False) is S.OFFLINE
    tracker.update(1, online=True, power=False)
    assert tracker.update(2, online=False) is S.OFF
    tracker.update(3, online=True, power=True, actual=200, target=225)
    assert tracker.update(4, online=False) is S.OFFLINE
