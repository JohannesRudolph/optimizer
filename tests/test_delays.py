import copy
import json
import pathlib

import pytest

from optimizer.app import app

CASE = 'test_cases/031-c_min-short-first-slot-from-home-battery.json'


@pytest.fixture
def solve(monkeypatch):
    monkeypatch.setenv("OPTIMIZER_GAP_ABS", "0")
    client = app.test_client()
    return lambda request: client.post('/optimize/charge-schedule', json=request).get_json()


@pytest.fixture
def request_without_delays():
    """A 24 s first step, a full home battery and a vehicle whose c_min only fits there (#365)."""
    request = json.loads(pathlib.Path(CASE).read_text())['request']
    del request['batteries'][0]['c_disable_delay']
    return request


def with_vehicle(request, **fields):
    changed = copy.deepcopy(request)
    changed['batteries'][0].update(fields)
    return changed


def test_short_first_step_holds_a_charge_without_delays(solve, request_without_delays):
    assert solve(request_without_delays)['batteries'][0]['charging_power'][0] > 0


@pytest.mark.parametrize('delays', [{'c_disable_delay': 180}, {'c_disable_delay': 600}, {'c_enable_delay': 60}])
def test_delays_keep_a_stopped_vehicle_off_in_a_short_first_step(solve, request_without_delays, delays):
    assert solve(with_vehicle(request_without_delays, **delays))['batteries'][0]['charging_power'][0] == 0


def test_delays_do_not_hold_a_vehicle_that_charges_already(solve, request_without_delays):
    plain = solve(with_vehicle(request_without_delays, c_active=True))
    delayed = solve(with_vehicle(request_without_delays, c_active=True, c_enable_delay=60, c_disable_delay=600))
    assert delayed['objective_value'] == pytest.approx(plain['objective_value'], abs=1e-4)


def test_disable_delay_does_not_hold_a_vehicle_full_before_the_next_step(solve, request_without_delays):
    """A vehicle that c_min fills within the first step stops by itself, so the delay must not keep it on."""
    nearly_full = with_vehicle(request_without_delays, s_initial=request_without_delays['batteries'][0]['s_max'] - 5,
                               p_a=1e-3, c_disable_delay=600)
    nearly_full['time_series']['p_N'][0] = 0
    assert solve(nearly_full)['batteries'][0]['charging_power'][0] > 0
