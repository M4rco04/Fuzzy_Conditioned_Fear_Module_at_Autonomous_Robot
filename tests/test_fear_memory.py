"""Fear memory and radio tests."""

from __future__ import annotations

import pytest

from src.agents.homeostat import HomeostatReading
from src.communication.radio import RadioPacket
from tests.conftest import add_rover, make_model


def test_learn_fear_and_rgb_tolerance():
    model = make_model(width=4, height=4, num_rovers=0, seed=1)
    rover = add_rover(model, (0, 0), navigation_mode="emotional")
    assert rover.learn_fear((120, 80, 40), intensity=0.8, source="self")
    assert rover.fear_intensity((121, 82, 41)) > 0
    assert rover.fear_intensity((0, 0, 0)) == 0
    assert rover.fear_events_own == 1
    record = next(iter(rover.anxiety_memory.values()))
    assert record.visits == 1


def test_fear_reinforcement_and_decay():
    model = make_model(width=4, height=4, num_rovers=0, seed=1)
    rover = add_rover(model, (0, 0), navigation_mode="emotional")
    rover.learn_fear((120, 80, 40), intensity=0.4, source="self")
    rover.learn_fear((120, 80, 40), intensity=0.3, source="self")
    record = next(iter(rover.anxiety_memory.values()))
    assert record.visits == 2
    assert record.intensity == pytest.approx(0.7)
    model.step_count = 100
    assert rover.fear_intensity((120, 80, 40)) < 0.7


def test_one_imprint_per_critical_event_with_rearm():
    from config.config import HomeostatConfig

    model = make_model(
        width=4,
        height=4,
        num_rovers=0,
        seed=1,
        homeostat=HomeostatConfig.specification(),
    )
    rover = add_rover(model, (0, 0), navigation_mode="emotional")
    rover.stress_level = 80.0
    rover.stress_armed = True
    critical = HomeostatReading(
        instantaneous=100.0, smoothed=80.0, components={}, critical=True
    )
    rover._handle_anxiety(critical)
    assert rover.fear_events_own == 1
    rover._handle_anxiety(critical)
    assert rover.fear_events_own == 1
    rover.stress_level = 10.0
    noncritical = HomeostatReading(
        instantaneous=0.0, smoothed=10.0, components={}, critical=False
    )
    rover._handle_anxiety(noncritical)
    assert rover.stress_armed is True
    rover.stress_level = 80.0
    rover._handle_anxiety(critical)
    assert rover.fear_events_own == 2


def test_receive_signal_does_not_damage_rover():
    model = make_model(width=8, height=8, num_rovers=0, seed=1)
    rover = add_rover(model, (1, 1), navigation_mode="swarm_emotional")
    before = (rover.battery, rover.hull_condition, rover.wheel_condition)
    packet = RadioPacket(
        signature=(200, 50, 40),
        position=(2, 1),
        intensity=0.7,
        sender_id=99,
        created_at=1,
    )
    assert rover.receive_signal(packet)
    assert rover.fear_events_received == 1
    assert (rover.battery, rover.hull_condition, rover.wheel_condition) == before
    assert not rover.receive_signal(packet)  # duplicate


def test_radio_range_and_no_damage():
    model = make_model(width=30, height=10, num_rovers=0, seed=1)
    sender = add_rover(model, (0, 0), navigation_mode="swarm_emotional")
    near = add_rover(model, (20, 0), navigation_mode="swarm_emotional")
    far = add_rover(model, (22, 0), navigation_mode="swarm_emotional")
    assert near.unique_id in {r.unique_id for r in model.rovers_in_range((0, 0), 20)}
    assert far.unique_id not in {
        r.unique_id for r in model.rovers_in_range((0, 0), 20)
    }
    packet = RadioPacket((10, 20, 30), (0, 0), 0.9, sender.unique_id, 1)
    before = far.battery
    assert near.receive_signal(packet)
    assert not far.receive_signal(packet)
    assert far.battery == before


def test_strategy_fear_cost_uses_decayed_intensity(safe_model):
    import math
    from dataclasses import replace

    from src.navigation.observation import build_observation
    from src.navigation.strategies import EmotionalStrategy

    rover = safe_model.rovers()[0]
    rover.learn_fear((255, 102, 102), intensity=0.9, source="self")
    safe_model.step_count = 100
    config = safe_model.config
    cost = EmotionalStrategy(config)._cell_cost(rover, build_observation(rover))
    cell = rover.known_terrain[rover.pos]

    fade = math.exp(-config.fear_decay * 100)
    strength = config.fear_persistence * 0.9
    expected = config.fear_weight * 0.9 * fade / (1.0 - strength + strength * fade)
    assert cost(replace(cell, rgb_signature=(255, 102, 102))) == pytest.approx(expected)
    # A similar colour (within the tolerance) is the same feared terrain.
    assert cost(replace(cell, rgb_signature=(250, 100, 100))) == pytest.approx(expected)
    assert cost(replace(cell, rgb_signature=(0, 0, 0))) == 0.0


def _faded(intensity: float, age: int, persistence: float, decay: float = 0.005) -> float:
    from src.agents.fear import FearRecord, effective_intensity

    record = FearRecord(signature=(255, 102, 102), intensity=intensity, last_seen_step=0)
    return effective_intensity(record, current_step=age, decay=decay, persistence=persistence)


def test_without_persistence_a_fear_fades_exponentially():
    import math

    assert _faded(0.9, 100, 0.0) == pytest.approx(0.9 * math.exp(-0.5))


def test_a_strong_fear_fades_slower_than_a_weak_one():
    import math
    from itertools import pairwise

    from config.config import SimulationConfig

    persistence = SimulationConfig().fear_persistence
    assert persistence == pytest.approx(0.8)
    # A full fear (an overturn) halves in ln 6 / 0.005 ~ 358 steps instead of
    # ln 2 / 0.005 ~ 139; an accumulated-stress fear (0.35) in ~174 steps.
    assert _faded(1.0, round(math.log(6) / 0.005), persistence) == pytest.approx(0.5, abs=0.002)
    assert _faded(0.35, 174, persistence) == pytest.approx(0.175, abs=0.001)
    assert _faded(1.0, 139, 0.0) == pytest.approx(0.5, abs=0.002)
    # The stronger the fear, the larger the part of it that is left.
    for age in (50, 139, 300, 500):
        assert _faded(1.0, age, persistence) / 1.0 > _faded(0.35, age, persistence) / 0.35
        assert _faded(0.35, age, persistence) > _faded(0.35, age, 0.0)
    # It still fades, step by step, and never grows.
    values = [_faded(1.0, age, persistence) for age in range(0, 2000, 50)]
    assert all(later < earlier for earlier, later in pairwise(values))
    assert values[-1] < 0.01


def test_fear_persistence_must_stay_below_one():
    from config.config import SimulationConfig

    for value in (-0.1, 1.0):
        with pytest.raises(ValueError, match="fear_persistence"):
            SimulationConfig(fear_persistence=value).validate()


def test_the_rover_keeps_a_strong_fear_above_the_retreat_threshold_longer():
    model = make_model(width=4, height=4, num_rovers=0, seed=1)
    rover = add_rover(model, (0, 0), navigation_mode="emotional")
    rover.learn_fear((255, 102, 102), intensity=1.0, source="self")
    rover.learn_fear((120, 80, 40), intensity=0.35, source="self")
    threshold = model.config.retreat_fear_threshold
    # 200 steps later: plain exponential decay would leave 0.37 of the full
    # fear, below the retreat threshold.
    model.step_count = 200
    assert rover.fear_intensity((255, 102, 102)) == pytest.approx(0.744, abs=0.001)
    assert rover.fear_intensity((255, 102, 102)) >= threshold
    assert rover.fear_intensity((120, 80, 40)) == pytest.approx(0.156, abs=0.001)
    view = rover.fear_map()[(255, 102, 102)]
    assert view.intensity == pytest.approx(rover.fear_intensity((255, 102, 102)))
