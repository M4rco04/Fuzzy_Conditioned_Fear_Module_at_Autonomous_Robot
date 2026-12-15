"""The viewer's demonstration rover fears with the numbers of the simulated
rover (server/js/hazards/ConditionedFear.js against config/config.py)."""

from __future__ import annotations

import re
from pathlib import Path

from config.config import ConditionedFearConfig, HomeostatConfig

MODULE = Path(__file__).resolve().parents[1] / "server" / "js" / "hazards" / "ConditionedFear.js"


def _constants() -> dict[str, float]:
    text = MODULE.read_text(encoding="utf-8")
    return {
        name: float(value)
        for name, value in re.findall(r"export const ([A-Z_]+) = ([0-9.]+);", text)
    }


def test_the_demonstration_rover_uses_the_numbers_of_the_simulated_rover():
    js = _constants()
    homeostat, conditioned = HomeostatConfig(), ConditionedFearConfig()
    assert js == {
        "STRESS_PER_HULL_POINT": homeostat.w_hull_damage,
        "ALARM_STRESS": homeostat.s_crit,
        "FULL_FEAR_STRESS": homeostat.fear_full_stress,
        "MIN_IMPRINT": homeostat.acute_min_intensity,
        "RESPONSE_LEVEL": conditioned.response_threshold,
        "EXTINCTION_RATE": conditioned.extinction_rate,
    }
