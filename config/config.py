"""Simulation configuration for the Mars rover anxiety project.

This module is the single source of truth for numerical parameters.  The
defaults follow ``src/agents/instruction.md`` and are intentionally explicit
so that every experiment can be reproduced from a serialized configuration.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Mapping
from dataclasses import asdict, dataclass, field, fields, replace
from pathlib import Path
from typing import Any, ClassVar

NAVIGATION_MODES = ("scaffold", "online", "emotional", "fuzzy", "swarm_emotional", "hybrid")
MISSION_MODES = ("exploration", "goal_navigation")
# Terrain source: windows of the real maps in ``real_maps/`` (Jezero crater on
# Mars, the Atacama Desert on Earth).
MAP_SOURCES = ("mars", "atacama", "procedural")
# Size of one hex cell [m] when ``cell_m`` is not set (see real_maps.py).
DEFAULT_CELL_M = {"mars": 50.0, "atacama": 20.0, "procedural": 50.0}

DEFAULT_TERRAIN_COSTS: dict[str, float] = {
    "SafeRegolith": 1.0,
    "LooseSand": 2.0,
    "Ventifacts": 1.8,
    "SteepSlope": 2.5,
    "DeepShadow": 2.0,
    "DustStorm": 1.8,
    "Boulders": math.inf,
}

# Spread (std) of the route cost. ``terrain_costs`` is the mean; the std is
# the mean times the coefficient of variation of the battery drain of one
# entry (Monte Carlo of ``apply_effect`` with the traction and sand-slope models over the
# slopes of the real-map cells; shadow and dust over exposures 0-3; see
# ``uv run validate``). Only energy: multi-step events (stuck in sand,
# overturn recovery) and damage are what the anxiety has to learn, so they
# are left out. Safe regolith varies most: its drain follows the slope.
DEFAULT_TERRAIN_COST_STD: dict[str, float] = {
    "SafeRegolith": 0.70,
    "LooseSand": 0.71,
    "Ventifacts": 0.76,
    "SteepSlope": 0.92,
    "DeepShadow": 0.38,
    "DustStorm": 0.66,
    "Boulders": 0.0,
}

DEFAULT_TERRAIN_RISK: dict[str, float] = {
    "SafeRegolith": 0.0,
    "LooseSand": 0.15,
    "Ventifacts": 0.35,
    "SteepSlope": 0.5,
    "DeepShadow": 0.2,
    "DustStorm": 0.15,
    "Boulders": 1.0,
}


@dataclass(frozen=True)
class HomeostatConfig:
    """Parameters of the homeostat equation from ``instruction.md`` section 6."""

    w1: float = 5.0
    w2: float = 15.0
    w3: float = 3.0
    w4: float = 2.5
    w5: float = 3.0
    k: float = 0.05
    # Traction limit of the Pioneer P3-AT: the steepest slope it can climb
    # with the mean friction of Wang et al. (2015), sin a + f_r cos a = mu
    # -> 19.7 deg (15.7-23.9 over the measured mu). Steeper ground is felt
    # as dangerous. (Before: 25 deg, a hand-picked value; spec: 15 deg.)
    alpha_safe: float = 20.0
    beta: float = 0.7
    # Raised from 40 so that only a larger danger is recorded as stress
    # (fear imprint); ordinary bumps and mild losses no longer trigger it.
    s_crit: float = 55.0
    rearm_factor: float = 0.8

    # Model changes against the specification (see README "Homeostat"):
    # damage_based - hull/wheel terms come from damage taken in this step
    #   (w_hull_damage * dC_hull + w_wheel_damage * dC_wheel) instead of the
    #   overall condition, so stress points at the terrain that hurts now.
    # imprint_on_instantaneous - imprint fear when the instantaneous stress
    #   crosses s_crit (acute event on the current cell) instead of the
    #   smoothed stress, which lags behind and imprints the wrong cell.
    # reimprint_below - a terrain can be imprinted again only when its fear
    #   has decayed below this intensity (replaces the global re-arm).
    damage_based: bool = True
    w_hull_damage: float = 4.0
    # Same weight as the hull: with 8 one entry into sharp rocks (ventifacts,
    # ~6% wheel wear) imprinted fear almost every time.
    w_wheel_damage: float = 4.0
    imprint_on_instantaneous: bool = True
    reimprint_below: float = 0.8
    # Slip alarm (Bielecki & Bielecki 2025): "a noticeable drop in velocity
    # despite constant motor force" is an alarming inner-detector state on its
    # own. Slip >= slip_alarm for slip_alarm_steps steps in a row triggers an
    # imprint even when the stress is below s_crit. 0 steps = disabled.
    slip_alarm: float = 0.8
    slip_alarm_steps: int = 3
    # Accumulated-stress alarm (chronic danger): stress below s_crit adds up
    # per terrain. Every step without an acute alarm adds
    # max(0, S_loss - chronic_rest) to the sum of the terrain the rover
    # stands on; when the sum reaches chronic_alarm, that terrain is
    # imprinted like after an acute event. So terrain that harms slowly
    # (dust, sand, a deepening shadow) is learned too, and earlier. S_loss
    # is S_inst without the slope term: only real losses add up.
    # chronic_alarm = 0 disables it.
    chronic_rest: float = 15.0
    chronic_alarm: float = 60.0
    # Optional leaky accumulator: every step all sums are multiplied by
    # ``chronic_retention`` (e.g. 0.9 = half-life of ~6.6 steps), so
    # occasional mild losses are forgotten. 1.0 = no leak (default): the sums
    # grow during the whole mission. Off because on maps 0-199 the leak cost
    # the anxious rover 4-5 points of survival in exploration (it learned
    # sand and shadow later) and gained nothing significant in the goal test.
    chronic_retention: float = 1.0
    # Graded fear: the imprint intensity follows the size of the danger
    # instead of always being 1.0. An acute or slip alarm imprints
    # clamp(S_inst / fear_full_stress, acute_min_intensity, 1); a chronic
    # alarm imprints ``chronic_intensity``. Repeated imprints of the same
    # terrain add up (``learn_fear``), so a fear grows with experience.
    # graded_fear = False restores the all-or-nothing imprint (1.0).
    graded_fear: bool = True
    fear_full_stress: float = 110.0
    acute_min_intensity: float = 0.5
    chronic_intensity: float = 0.35

    @classmethod
    def specification(cls) -> HomeostatConfig:
        """Original model from instruction.md section 6."""

        return cls(
            w5=2.0,
            alpha_safe=15.0,
            s_crit=75.0,
            damage_based=False,
            imprint_on_instantaneous=False,
            slip_alarm_steps=0,
            chronic_alarm=0.0,
            graded_fear=False,
        )

    def validate(self) -> None:
        non_negative = {
            "w1": self.w1,
            "w2": self.w2,
            "w3": self.w3,
            "w4": self.w4,
            "w5": self.w5,
            "k": self.k,
            "s_crit": self.s_crit,
            "w_hull_damage": self.w_hull_damage,
            "w_wheel_damage": self.w_wheel_damage,
            "chronic_rest": self.chronic_rest,
            "chronic_alarm": self.chronic_alarm,
        }
        for name, value in non_negative.items():
            if not math.isfinite(value) or value < 0:
                raise ValueError(f"Homeostat parameter {name} must be finite and >= 0")
        if not 0.0 <= self.beta <= 1.0:
            raise ValueError("Homeostat beta must be in [0, 1]")
        if not 0.0 <= self.rearm_factor <= 1.0:
            raise ValueError("Homeostat rearm_factor must be in [0, 1]")
        if not 0.0 <= self.slip_alarm <= 1.0:
            raise ValueError("Homeostat slip_alarm must be in [0, 1]")
        if self.slip_alarm_steps < 0:
            raise ValueError("Homeostat slip_alarm_steps must be >= 0")
        if not 0.0 <= self.reimprint_below <= 1.0:
            raise ValueError("Homeostat reimprint_below must be in [0, 1]")
        if not 0.0 <= self.s_crit <= 100.0:
            raise ValueError("Homeostat s_crit must be in [0, 100]")
        if not 0.0 <= self.chronic_retention <= 1.0:
            raise ValueError("Homeostat chronic_retention must be in [0, 1]")
        if not math.isfinite(self.fear_full_stress) or self.fear_full_stress <= 0:
            raise ValueError("Homeostat fear_full_stress must be positive")
        for name in ("acute_min_intensity", "chronic_intensity"):
            if not 0.0 < getattr(self, name) <= 1.0:
                raise ValueError(f"Homeostat {name} must be in (0, 1]")


EVENT_TRIGGERS = ("random", "scheduled", "manual")
# Older name of the same tuple (command line, studies).
METEOR_TRIGGERS = EVENT_TRIGGERS


def _rgb_ok(value: tuple[int, ...]) -> bool:
    return len(value) == 3 and all(0 <= channel <= 255 for channel in value)


@dataclass(frozen=True)
class HazardEventConfig:
    """Timing of a sudden hazard, shared by all four of them.

    An event is a warning signal (``warning_steps``) followed by the danger
    itself (``duration_steps``) in a zone, then ``cooldown_steps`` of calm;
    a false alarm is the signal without the danger. Off by default: with
    ``enabled=False`` the simulation is exactly as before. Every hazard draws
    from its own random stream, so switching one on changes neither the
    terrain nor the outcomes of the others.
    """

    LABEL: ClassVar[str] = "hazard"

    enabled: bool = False
    # random: an event starts with ``rate_per_step`` per idle step;
    # scheduled: at the steps in ``schedule`` / ``false_alarm_schedule``;
    # manual: only the ``trigger_*`` methods of the event machine (API,
    # panel buttons). Manual triggers also work in the other two modes.
    trigger: str = "random"
    rate_per_step: float = 0.01
    schedule: tuple[int, ...] = ()
    false_alarm_schedule: tuple[int, ...] = ()
    false_alarm_probability: float = 0.0
    cooldown_steps: int = 30
    warning_steps: int = 3
    duration_steps: int = 8
    # Zone of the event in hex cells around ``zone_center`` (None = the whole
    # map). ``zone_center``: "random" (a random cell where the hazard can
    # happen), "rover" (around a random active rover) or a fixed (x, y).
    zone_radius: int | None = 8
    zone_center: str | tuple[int, int] = "random"

    def __post_init__(self) -> None:
        object.__setattr__(self, "schedule", tuple(int(s) for s in self.schedule))
        object.__setattr__(
            self, "false_alarm_schedule", tuple(int(s) for s in self.false_alarm_schedule)
        )
        if not isinstance(self.zone_center, str):
            object.__setattr__(self, "zone_center", tuple(int(v) for v in self.zone_center))

    def _check_amounts(self, *names: str) -> None:
        for name in names:
            value = getattr(self, name)
            if not math.isfinite(value) or value < 0:
                raise ValueError(f"{self.LABEL} {name} must be finite and >= 0")

    def validate(self) -> None:
        label = self.LABEL
        if self.trigger not in EVENT_TRIGGERS:
            raise ValueError(f"{label} trigger must be one of {EVENT_TRIGGERS}")
        for name in ("rate_per_step", "false_alarm_probability"):
            if not 0.0 <= getattr(self, name) <= 1.0:
                raise ValueError(f"{label} {name} must be in [0, 1]")
        for name in ("cooldown_steps", "warning_steps"):
            if getattr(self, name) < 0:
                raise ValueError(f"{label} {name} must be >= 0")
        if self.duration_steps < 1:
            raise ValueError(f"{label} duration_steps must be >= 1")
        if any(step < 1 for step in self.schedule + self.false_alarm_schedule):
            raise ValueError(f"{label} schedule steps must be >= 1")
        if self.zone_radius is not None and self.zone_radius < 0:
            raise ValueError(f"{label} zone_radius must be >= 0 or None")
        if isinstance(self.zone_center, str):
            if self.zone_center not in ("random", "rover"):
                raise ValueError(f"{label} zone_center must be 'random', 'rover' or (x, y)")
        elif len(self.zone_center) != 2:
            raise ValueError(f"{label} zone_center must be 'random', 'rover' or (x, y)")


@dataclass(frozen=True)
class MeteorConfig(HazardEventConfig):
    """Meteor showers: a sudden change of the sky.

    An event is a warning sign in the sky (``warning_steps``) followed by a
    shower (``duration_steps``) of on average ``intensity`` impacts per step
    in a zone; a false alarm is the sign without the shower. Off by default:
    with ``enabled=False`` the simulation is exactly as before. The events
    use their own random stream, so switching them on does not change the
    terrain or the start positions.
    """

    LABEL: ClassVar[str] = "meteor"

    # Mean number of impacts per shower step (Poisson).
    intensity: float = 2.0
    # Cost of a hit = the impact field (``hull_damage``). A meteorite that
    # falls on the rover's own cell destroys it. Fragments fly out of the
    # impact and spread, so a rover ``d`` cells away loses
    # ``splash_hull_damage / d**2`` of its hull, up to ``impact_radius``: 35
    # next to the impact, 8.75 two cells away, 3.89 three cells away. The near
    # miss is what a rover learns from (stress 4 * 35 = 140 is an alarm, and it
    # is still alive); two or three cells away (stress 35 or 15.6) it feels the
    # hit, but one such hit is no alarm.
    impact_radius: int = 3
    direct_hull_damage: float = 100.0
    splash_hull_damage: float = 35.0
    # Part of the damage that the rocks of a shelter take (a cell next to
    # large boulders, src/navigation/shelter.py): there a rover
    # survives even a hit on its own cell, with 20 of its hull lost.
    shelter_protection: float = 0.8
    # Colour of the sky as the camera reads it: bluish flashes before a
    # shower (the Martian sky is blue near the sun), dusty butterscotch
    # otherwise. The sign must not be confused with any terrain colour.
    # ``calm_sky_signature`` is the usual sky of every sky hazard (storms too).
    sky_signature: tuple[int, int, int] = (140, 180, 255)
    calm_sky_signature: tuple[int, int, int] = (200, 150, 120)

    def __post_init__(self) -> None:
        super().__post_init__()
        for name in ("sky_signature", "calm_sky_signature"):
            object.__setattr__(self, name, tuple(int(v) for v in getattr(self, name)))

    def hull_damage(self, distance: int) -> float:
        """Hull a rover in the open loses to an impact ``distance`` cells away."""

        if distance <= 0:
            return float(self.direct_hull_damage)
        if distance > self.impact_radius:
            return 0.0
        return float(self.splash_hull_damage) / distance**2

    def validate(self) -> None:
        super().validate()
        if not 0.0 <= self.shelter_protection <= 1.0:
            raise ValueError("meteor shelter_protection must be in [0, 1]")
        if self.impact_radius < 0:
            raise ValueError("meteor impact_radius must be >= 0")
        self._check_amounts("intensity", "direct_hull_damage", "splash_hull_damage")
        for name in ("sky_signature", "calm_sky_signature"):
            if not _rgb_ok(getattr(self, name)):
                raise ValueError(f"meteor {name} must be an RGB triple 0..255")


@dataclass(frozen=True)
class StormConfig(HazardEventConfig):
    """Electrical storm with lightning: a sudden change of the sky.

    The sky darkens to ``sky_signature`` (the warning sign, seen also while
    the storm lasts), then lightning strikes the zone: on average
    ``intensity`` strikes per storm step (Poisson). A rover in the open is
    the highest point around, so a strike that comes down within
    ``attraction_radius`` of it goes into the rover: a direct hit costs
    hull (``direct_hull_damage``) and battery (``direct_battery_damage``).
    Next to large boulders the rocks are higher and take the strikes, so a
    sheltered rover draws none and loses only ``1 - shelter_protection`` of
    the current that spreads through the ground (up to ``strike_radius``,
    falling with the squared distance). Stress of a direct hit:
    4 * 35 + 5 * 15 = 215, an alarm the rover survives; the ground current
    one cell away (24 + 10) is felt but is no alarm.
    """

    LABEL: ClassVar[str] = "storm"

    rate_per_step: float = 0.005
    zone_radius: int | None = 6
    intensity: float = 1.0
    attraction_radius: int = 1
    strike_radius: int = 2
    direct_hull_damage: float = 35.0
    direct_battery_damage: float = 15.0
    ground_hull_damage: float = 6.0
    ground_battery_damage: float = 2.0
    shelter_protection: float = 0.8
    # Violet glow of the discharges in a darkened, dusty sky; checked
    # against the calm sky, the meteor sign and every terrain colour.
    sky_signature: tuple[int, int, int] = (120, 40, 140)

    def __post_init__(self) -> None:
        super().__post_init__()
        object.__setattr__(self, "sky_signature", tuple(int(v) for v in self.sky_signature))

    def damage(self, distance: int) -> tuple[float, float]:
        """(hull, battery) a rover in the open loses to a strike ``distance``
        cells away."""

        if distance <= 0:
            return float(self.direct_hull_damage), float(self.direct_battery_damage)
        if distance > self.strike_radius:
            return 0.0, 0.0
        scale = 1.0 / distance**2
        return (
            float(self.ground_hull_damage) * scale,
            float(self.ground_battery_damage) * scale,
        )

    def validate(self) -> None:
        super().validate()
        if not 0.0 <= self.shelter_protection <= 1.0:
            raise ValueError("storm shelter_protection must be in [0, 1]")
        for name in ("attraction_radius", "strike_radius"):
            if getattr(self, name) < 0:
                raise ValueError(f"storm {name} must be >= 0")
        self._check_amounts(
            "intensity",
            "direct_hull_damage",
            "direct_battery_damage",
            "ground_hull_damage",
            "ground_battery_damage",
        )
        if not _rgb_ok(self.sky_signature):
            raise ValueError("storm sky_signature must be an RGB triple 0..255")


@dataclass(frozen=True)
class RockfallConfig(HazardEventConfig):
    """Rock avalanche in a gorge: rocks fall from its walls onto its floor.

    The bottom of a gorge is a traversable cell with a wall higher than it on
    both sides along one hex axis, each at most ``gorge_width`` cells away; a
    wall is a connected stretch of at least ``wall_min_cells`` steep cells
    (src/environment/relief.py). A lone steep block or the slip face of a
    dune is a rock, not a wall: nothing falls from it on a rover beside it.
    With the random trigger the rocks come down over a rover at the bottom of
    a gorge: every step it stands there, an avalanche starts with
    ``rate_per_step`` (nowhere else). A tremor of the ground (the warning,
    ``warning_steps``) precedes the fall of rocks (``duration_steps``) onto
    the foot of the gorge walls: the cells of the floor within
    ``runout_cells`` of a wall that lie lower than it. The zone is the foot
    within ``zone_radius`` of its centre; the tremor is felt up to
    ``tremor_radius`` cells farther. In every step of the fall rocks hit
    each cell of the zone with ``hit_probability``: a rover on that cell
    loses ``direct_hull_damage`` (stress 120, an alarm), one next to it
    ``splash_hull_damage``. Boulders give no cover here (they are what
    falls). A rock that stops on an empty cell leaves a large boulder there
    with ``boulder_probability``: the terrain changes. Scheduled and manual
    events pick the place by ``zone_center``, at the nearest gorge.
    """

    LABEL: ClassVar[str] = "rockfall"

    rate_per_step: float = 0.02
    warning_steps: int = 2
    duration_steps: int = 3
    zone_radius: int | None = 4
    runout_cells: int = 1
    tremor_radius: int = 2
    hit_probability: float = 0.2
    direct_hull_damage: float = 30.0
    splash_hull_damage: float = 8.0
    boulder_probability: float = 0.2
    # A floor up to ``gorge_width - 1`` cells wide counts whole as the bottom
    # of a gorge (the Atacama ravines are 1 cell wide, the procedural gorges
    # up to 5).
    gorge_width: int = 6
    wall_min_cells: int = 6

    def validate(self) -> None:
        super().validate()
        for name in ("hit_probability", "boulder_probability"):
            if not 0.0 <= getattr(self, name) <= 1.0:
                raise ValueError(f"rockfall {name} must be in [0, 1]")
        if self.runout_cells < 1:
            raise ValueError("rockfall runout_cells must be >= 1")
        if self.tremor_radius < 0:
            raise ValueError("rockfall tremor_radius must be >= 0")
        for name in ("gorge_width", "wall_min_cells"):
            if getattr(self, name) < 1:
                raise ValueError(f"rockfall {name} must be >= 1")
        self._check_amounts("direct_hull_damage", "splash_hull_damage")


@dataclass(frozen=True)
class CollapseConfig(HazardEventConfig):
    """Edge collapse (a landslide): the rim of a steep wall gives way.

    The rim is the traversable cells next to a steep slope that lie higher
    than it (the top edge of a gorge or crater wall). With the random
    trigger the edge starts to give way under a rover that stands on the rim
    (``rate_per_step`` per such step): the ground tilts and cracks (the
    warning, ``warning_steps``), then the stretch of rim within
    ``zone_radius`` of that cell slides down and becomes a steep slope. A
    rover still on the stretch falls with it: it overturns (it gets up with
    ``overturn_recovery_probability``, as after a slope) and loses
    ``fall_hull_damage`` and ``fall_wheel_damage`` (stress 200, an alarm).
    The tilt is felt on the stretch and ``tilt_radius`` cells around it; a
    false alarm is the tilt without the collapse (the ground settles).
    Scheduled and manual events pick the stretch by ``zone_center``.
    """

    LABEL: ClassVar[str] = "collapse"

    rate_per_step: float = 0.05
    warning_steps: int = 2
    duration_steps: int = 1
    zone_radius: int | None = 1
    zone_center: str | tuple[int, int] = "rover"
    tilt_radius: int = 1
    fall_hull_damage: float = 30.0
    fall_wheel_damage: float = 20.0

    def validate(self) -> None:
        super().validate()
        if self.tilt_radius < 0:
            raise ValueError("collapse tilt_radius must be >= 0")
        self._check_amounts("fall_hull_damage", "fall_wheel_damage")


# The four sudden hazards by their name in ``SimulationConfig``; the signal
# that warns of each one, as the rover senses it.
HAZARD_NAMES = ("meteor", "storm", "rockfall", "collapse")
SKY_HAZARDS = ("meteor", "storm")
HAZARD_SIGNALS = {
    "meteor": "sky sign",
    "storm": "sky sign",
    "rockfall": "tremor",
    "collapse": "tilt",
}


@dataclass(frozen=True)
class ConditionedFearConfig:
    """Conditioned fear of the warning signals (classical conditioning).

    A danger that comes unannounced or after a signal not learnt yet only
    causes damage and stress. Conditioning makes the signal that comes before
    it (the sky sign, the tremor, the tilt) raise fear, and the stress of that
    fear triggers a pre-programmed reflex: to the rocks (a shelter by large
    boulders) from meteors and lightning, away from the wall or the rim from
    rocks and a breaking edge. Without conditioning there is no flight. Two ways
    of acquisition (Bielecki & Bielecki 2025): an event survived without a
    homeostat alarm adds ``learning_rate * (asymptote - V)`` (Pavlovian;
    Rescorla-Wagner); one that raised an alarm imprints the signal from
    short-term memory in one act (graded by the alarm). Fear conditioning is
    one-trial learning (Fanselow 1990; Maren 2001): the learning rate lies
    above the response threshold, so one pairing of the signal with the
    danger is enough for the signal alone to raise the conditioned stress
    and trigger the response. A signal without the danger extinguishes:
    ``V *= 1 - extinction_rate``. Off by default.
    """

    enabled: bool = False
    # One pairing gives V = 0.75, above ``response_threshold`` (one-trial
    # learning); the second 0.94. Two signals without the danger bring it
    # below the threshold again (0.6, 0.48).
    learning_rate: float = 0.75
    extinction_rate: float = 0.2
    asymptote: float = 1.0
    # Steps after the onset of the signal within which the danger pairs with
    # it (None = warning_steps of that hazard + 1).
    pairing_window_steps: int | None = None
    # The signal triggers the reflex from this association (the
    # same level as ``retreat_fear_threshold``); a sky sign slows the rover
    # down from ``slowdown_threshold``.
    response_threshold: float = 0.5
    slowdown_threshold: float = 0.25
    # Conditioned stress: ``stress_gain * V`` while the signal is sensed and
    # until the danger it warned of is over. It
    # raises caution but never an alarm (no fear of the terrain under the
    # wheels).
    stress_gain: float = 40.0
    # How far (moves) the rover looks for a shelter, or for a cell away from
    # the foot of a wall or from the rim.
    shelter_search_radius: int = 6
    # Forgetting with time, per step: ``V * exp(-decay * age)``. A learned
    # fear is long-lasting and is weakened mainly by extinction (Maren 2001),
    # so it fades slower than the terrain fears (half-life ~690 steps;
    # None = ``fear_decay`` of the terrain fears).
    decay: float | None = 0.001

    def validate(self) -> None:
        for name in (
            "learning_rate",
            "extinction_rate",
            "asymptote",
            "response_threshold",
            "slowdown_threshold",
        ):
            if not 0.0 <= getattr(self, name) <= 1.0:
                raise ValueError(f"conditioned_fear {name} must be in [0, 1]")
        if self.slowdown_threshold > self.response_threshold:
            raise ValueError("conditioned_fear slowdown_threshold must be <= response_threshold")
        if not math.isfinite(self.stress_gain) or self.stress_gain < 0:
            raise ValueError("conditioned_fear stress_gain must be finite and >= 0")
        if self.shelter_search_radius < 0:
            raise ValueError("conditioned_fear shelter_search_radius must be >= 0")
        if self.pairing_window_steps is not None and self.pairing_window_steps < 1:
            raise ValueError("conditioned_fear pairing_window_steps must be >= 1")
        if self.decay is not None and (not math.isfinite(self.decay) or self.decay < 0):
            raise ValueError("conditioned_fear decay must be finite and >= 0 (or None)")


@dataclass(frozen=True)
class SimulationConfig:
    """Complete, serializable simulation configuration."""

    # Grid and population
    width: int = 50
    height: int = 50
    seed: int | None = None
    num_rovers: int = 3

    # Terrain source (src/environment/real_maps.py). For a real map the seed
    # picks the window of the map; ``real_map_origin_m`` fixes it instead
    # (metres from the south-west corner of the map). ``real_map_overlays``
    # adds what a geological map does not contain: shadows of steep slopes
    # and dust storms (weather). ``real_map_relief`` adds landforms smaller
    # than the mapped units (craters, dunes, outcrops, ravines, boulder fields; see
    # ``RealMapGenerator``). ``cell_m`` = size of one hex cell [m]
    # (None = the map's default, ``DEFAULT_CELL_M``).
    map_source: str = "mars"
    real_map_origin_m: tuple[float, float] | None = None
    real_map_overlays: bool = True
    real_map_relief: bool = True
    cell_m: float | None = None
    procedural_safe_coverage: float = 0.44
    procedural_hazard_density: float = 0.53
    procedural_dune_density: float = 0.10
    procedural_boulder_density: float = 0.16
    procedural_sharp_rock_density: float = 0.18
    procedural_topographic_variation: float = 1.0
    procedural_slope_intensity: float = 0.75
    procedural_gorges_enabled: bool = False
    procedural_gorge_extent: str = "full"
    procedural_gorge_length_fraction: float = 0.6
    procedural_gorge_trunk_count: int = 1
    procedural_gorge_meander: float = 0.5
    procedural_gorge_branch_probability: float = 0.5
    procedural_gorge_max_branch_depth: int = 2
    procedural_gorge_trunk_width: int = 5
    procedural_gorge_branch_width: int = 3
    procedural_gorge_wall_thickness: int = 1
    procedural_gorge_wall_slope_deg: float = 36.0
    procedural_gorge_depth_m: float | None = None
    procedural_gorge_depth_variation: float = 0.10
    procedural_gorge_ramp_spacing: int = 14
    procedural_gorge_ramp_width: int = 2
    procedural_gorge_ramp_max_slope_deg: float = 14.0
    procedural_gorge_ramp_geometry: str = "gradual"
    procedural_gorge_min_separation: int = 3
    procedural_gorge_max_area_fraction: float = 0.35
    procedural_gorge_floor_sand_bias: float = 1.5
    procedural_gorge_floor_boulder_bias: float = 1.3

    # Mission and navigation
    navigation_mode: str = "scaffold"
    mission_mode: str = "exploration"
    targets: tuple[tuple[int, int], ...] | None = None
    max_steps: int = 500
    exploration_budget: int = 500
    coverage_target: float = 0.8
    allow_exploration_fallback: bool = False
    goal_target_fraction: float = 0.7
    # Exploration starts around the rover: it drives to the nearest unseen
    # cell, and the explored area grows outwards from the start like a disc.
    # Unseen cells up to ``explore_home_slack`` cells farther from the start
    # than the nearest unseen one cost nothing extra; each cell beyond that
    # costs ``explore_home_weight``. Weight 0 = nearest unseen cell only
    # (on open ground the rover then drifts away in a line).
    explore_home_weight: float = 1.0
    explore_home_slack: float = 4.0
    # Exploration is optional, so a rover does not cross much terrain it
    # fears (or distrusts) only to see more: routes whose summed aversion
    # exceeds this many fully feared cells are not taken. When nothing else
    # is left, the rover stops exploring.
    explore_max_aversion: float = 1.0
    # Before driving onto a neighbour it has never seen (outside the camera
    # field of view), the rover turns in place to look at it first.
    look_before_step: bool = True

    # Sensors
    vision_range: int = 3
    lidar_range: int = 2
    rgb_fov_deg: float = 120.0
    # Camera noise (std per RGB channel). Real cameras never read a colour
    # exactly, so recognising a feared terrain is imperfect.
    rgb_noise_sigma: float = 5.0
    signature_jitter: int = 0

    # Anxiety
    # Route cost of a fully feared cell. Checked on the real maps (uv run
    # tune, seeds 0-99, S_crit x fear_weight x alpha_safe): all 27 settings
    # scored within 0.8 points, inside the noise of 100 maps, so the value
    # was kept (only S_crit = 30 was consistently, slightly worse).
    fear_weight: float = 30.0
    # A fear of the terrain fades at ``fear_decay * (1 - fear_persistence * I)``
    # per step (``src/agents/fear.py``): the stronger it is, the slower it
    # fades. Strong emotional experiences are consolidated more strongly and
    # remembered longer (McGaugh 2004). A full fear (after an overturn) halves
    # in ~358 steps instead of ~139 and stays above the retreat threshold for
    # most of the mission; an accumulated-stress fear (0.35) halves in ~174
    # steps. 0 = plain exponential decay (before 18 December).
    fear_decay: float = 0.005
    fear_persistence: float = 0.8
    fear_rgb_tolerance: float = 24.0
    radio_fear_gain: float = 0.8
    retreat_fear_threshold: float = 0.5
    allow_forced_fear_visit: bool = True
    # Fuzzy rover (no learning): expert rules give every cell a caution
    # 0..1 (src/navigation/fuzzy.py). ``fuzzy_weight`` * caution is the extra
    # route cost; the rover steps back when the retreat rule fires at least
    # to ``fuzzy_retreat_level``.
    fuzzy_weight: float = 30.0
    fuzzy_retreat_level: float = 0.5

    # Short-term memory (Bielecki et al. 2017, 2025): the rover keeps the
    # circumstances of the last ``stm_steps`` steps. On an alarm the current
    # terrain is imprinted with full intensity and the terrain seen just
    # before it (the preceding circumstances) with ``context_imprint_weight``.
    # Familiar terrain is conditioned weakly (latent inhibition): the context
    # intensity is multiplied by exp(-exposures / habituation_steps) and
    # skipped below ``min_context_intensity``.
    stm_steps: int = 5
    context_imprint_weight: float = 0.5
    habituation_steps: float = 3.0
    min_context_intensity: float = 0.15

    # Radio
    R_radio: int = 20
    radio_enabled: bool = True
    # Swarm components (for control experiments): share imprinted fears by
    # radio, and share the map of visited cells.
    swarm_share_fear: bool = True
    swarm_share_map: bool = True
    # Swarm exploration: each rover explores the part of the terrain that is
    # closer to it than to its radio peers (its own area), and does not pick
    # targets farther than ``swarm_cohesion_radius`` from any peer, so the
    # swarm stays together within radio range. A rover that loses contact
    # drives back to where it last heard the others.
    swarm_split_area: bool = True
    swarm_cohesion_radius: int = 12

    # Terrain interpretation
    terrain_costs: Mapping[str, float] = field(
        default_factory=lambda: dict(DEFAULT_TERRAIN_COSTS)
    )
    terrain_cost_std: Mapping[str, float] = field(
        default_factory=lambda: dict(DEFAULT_TERRAIN_COST_STD)
    )
    terrain_risk: Mapping[str, float] = field(
        default_factory=lambda: dict(DEFAULT_TERRAIN_RISK)
    )
    max_slope_deg: float = 90.0
    # Wheel-ground traction of the Pioneer P3-AT (Wang et al. 2015,
    # src/environment/traction.py): slip and slope work on every cell from
    # the measured rolling resistance, shear modulus and friction; overturns
    # on crater walls when the side force exceeds lateral grip; turning in
    # place costs skid work. False = the previous slope-free effects.
    traction_model: bool = True
    # Battery drain of driving one cell of flat firm ground [%]; the slope
    # work and turns are charged in this unit.
    flat_drain: float = 0.3
    # Risk-sensitive route cost: the planners use
    #     (mean + lambda * std) / (1 + lambda * std_SafeRegolith)
    # (terrain_costs, terrain_cost_std) instead of the mean alone, so a
    # terrain with an uncertain cost looks more expensive; safe regolith stays
    # at 1, the unit of all other route constants. ``risk_aversion`` is lambda for every variant. The
    # anxious variants add ``stress_risk_aversion`` * min(1, S / S_crit):
    # a stressed anxious rover is more cautious (0 = off).
    risk_aversion: float = 0.5
    stress_risk_aversion: float = 1.5

    # Loose sand can bog the rover down (the Spirit scenario from Bielecki &
    # Bielecki 2025). On entering sand the rover gets stuck with
    # ``sand_stuck_probability`` and spins its wheels (full slip, battery
    # drain, wheel wear, stress). After ``sand_stuck_min_steps`` it digs out
    # each step with ``sand_escape_probability`` x wheel condition / 100,
    # and at the latest after ``sand_stuck_max_steps``. The rover is never
    # trapped for good: it is lost only if its battery or wheels run out
    # while digging, so it lives to learn the fear of sand.
    sand_stuck_probability: float = 0.12
    sand_escape_probability: float = 0.35
    sand_stuck_min_steps: int = 3
    sand_stuck_max_steps: int = 12
    sand_stuck_battery: float = 2.5
    sand_stuck_wheel_wear: float = 1.0
    # Sand on a slope (field data, see LooseSand.slope_risk): slip and the
    # chance to get stuck rise with (slope / sand_embed_slope_deg) **
    # sand_slope_exponent, from the flat-sand values to full slip and
    # certain embedding at 17 deg (analog rover in cohesionless sand:
    # moderate slip on 10 deg, embedding on 17 deg; Curiosity's slip model
    # reaches 100% at 18 deg). False = slope-independent sand.
    sand_slope_model: bool = True
    sand_embed_slope_deg: float = 17.0
    sand_slope_exponent: float = 4.0

    # Goal test: prefer targets whose shortest route crosses at least this
    # many hazardous cells, as in the 2025 experiment where the sand pits lay
    # on the way to the goal. 0 = any target.
    goal_min_hazard_cells: int = 2
    # Goal test: goals lie on safe regolith (a place to stop at); the danger
    # is on the way there. False = any traversable cell (before real maps).
    goal_on_safe_ground: bool = True
    # Goal test: prefer goals that can also be reached without crossing
    # hazardous terrain, so the danger on the shortest route can be learned
    # and avoided (the 2025 experiment: the robot can go around the sand
    # pits). On the real maps wide hazardous belts would otherwise force
    # every variant through them.
    goal_requires_detour: bool = True
    # Goal test: number of consecutive goals (legs); the simulation ends when
    # every rover has reached all of them. The fear memory is kept
    # between legs, so what the rover learns on one leg protects it later.
    goal_waypoints: int = 3
    # Goal navigation uses LRTA* (LSS-LRTA*, Koenig & Sun 2009): the number
    # of cells searched around the rover before every step, whose h values
    # are learned at once. 1 = the classic LRTA* of Korf (1990).
    lrta_lookahead: int = 100

    # Overturn recovery: an overturned rover spends this many steps getting
    # back on its wheels (standing still, draining battery, stress rising)
    # and then continues the mission. 0 = an overturn ends the mission.
    # ``overturn_recovery_probability``: chance that the rover gets back up
    # at all; otherwise the overturn breaks it and ends its mission.
    overturn_recovery_steps: int = 3
    overturn_recovery_probability: float = 0.7
    overturn_recovery_battery: float = 2.0
    # Chance that a rover entering a steep slope falls (overturns), for
    # scenario studies. None = the physical model: the traction model's
    # lateral slide (Wang et al. 2015), or the logistic curve of the slope
    # angle with ``traction_model=False``.
    steep_slope_fall_probability: float | None = None

    # Solar charging: a rover whose battery drops below ``solar_charge_start``
    # drives to the nearest known SafeRegolith cell (src/navigation/energy.py),
    # stops there and charges ``solar_charge_rate`` percent per step until it
    # reaches ``solar_charge_stop``.
    solar_charging: bool = True
    solar_charge_rate: float = 5.0
    solar_charge_start: float = 40.0
    solar_charge_stop: float = 90.0
    # Dust storms block sunlight: charging within ``dust_shading_radius``
    # cells of a dust storm runs at ``dust_solar_fraction`` of the normal
    # rate. Opportunity's arrays gave ~700 Wh/sol in clear air and 148 Wh/sol
    # in the 2007 storm (JPL, 20 Jul 2007): 148 / 700 = 0.21.
    dust_solar_fraction: float = 0.21
    dust_shading_radius: int = 2
    # So a rover does not charge next to a storm while its battery covers the
    # way out: it keeps ``solar_reserve`` percent on top of what the way to
    # the next charging place takes, and looks for one in the sun as long as
    # it has more than that. In the shade it charges only as much as it needs
    # to leave.
    solar_reserve: float = 20.0

    # Spawning
    spawn_on_safe: bool = True
    min_spawn_distance: int = 2
    allow_rover_overlap: bool = False

    # Presentation only; never affects simulation physics.
    display_tick_ms: int = 450

    homeostat: HomeostatConfig = field(default_factory=HomeostatConfig)
    meteor: MeteorConfig = field(default_factory=MeteorConfig)
    conditioned_fear: ConditionedFearConfig = field(default_factory=ConditionedFearConfig)
    storm: StormConfig = field(default_factory=StormConfig)
    rockfall: RockfallConfig = field(default_factory=RockfallConfig)
    collapse: CollapseConfig = field(default_factory=CollapseConfig)

    def __post_init__(self) -> None:
        # Frozen dataclasses can still contain mutable mappings.  Normalize
        # them once so callers cannot accidentally share/update a dictionary.
        object.__setattr__(self, "terrain_costs", dict(self.terrain_costs))
        object.__setattr__(self, "terrain_risk", dict(self.terrain_risk))
        object.__setattr__(self, "terrain_cost_std", dict(self.terrain_cost_std))
        if self.targets is not None:
            object.__setattr__(self, "targets", tuple(tuple(p) for p in self.targets))
        if self.real_map_origin_m is not None:
            object.__setattr__(
                self,
                "real_map_origin_m",
                tuple(float(v) for v in self.real_map_origin_m),
            )

    def validate(self) -> None:
        if self.width <= 0 or self.height <= 0:
            raise ValueError("Grid dimensions must be positive")
        if self.num_rovers < 0:
            raise ValueError("num_rovers must be >= 0")
        if self.navigation_mode not in NAVIGATION_MODES:
            raise ValueError(
                f"Unknown navigation_mode {self.navigation_mode!r}; "
                f"expected one of {NAVIGATION_MODES}"
            )
        if self.mission_mode not in MISSION_MODES:
            raise ValueError(
                f"Unknown mission_mode {self.mission_mode!r}; "
                f"expected one of {MISSION_MODES}"
            )
        if self.map_source not in MAP_SOURCES:
            raise ValueError(
                f"Unknown map_source {self.map_source!r}; expected one of {MAP_SOURCES}"
            )
        if self.cell_m is not None and not (
            math.isfinite(self.cell_m) and self.cell_m > 0
        ):
            raise ValueError("cell_m must be positive")
        procedural_ratios = (
            "procedural_safe_coverage",
            "procedural_hazard_density",
            "procedural_dune_density",
            "procedural_boulder_density",
            "procedural_sharp_rock_density",
        )
        for name in procedural_ratios:
            value = getattr(self, name)
            if not math.isfinite(value) or not 0.0 <= value <= 1.0:
                raise ValueError(f"{name} must be finite and between 0 and 1")
        for name in (
            "procedural_topographic_variation",
            "procedural_slope_intensity",
        ):
            value = getattr(self, name)
            if not math.isfinite(value) or value < 0:
                raise ValueError(f"{name} must be finite and >= 0")
        if self.procedural_gorges_enabled and self.map_source != "procedural":
            raise ValueError(
                "Gorges exist only on the procedural map: add --map procedural "
                "or --no-gorges"
            )
        if (self.width < 16 or self.height < 16) and self.procedural_gorges_enabled:
            raise ValueError("Gorge generation requires a map at least 16x16 cells")
        if self.procedural_gorge_extent not in ("full", "partial"):
            raise ValueError("procedural_gorge_extent must be 'full' or 'partial'")
        if not 0.1 <= self.procedural_gorge_length_fraction <= 1.0:
            raise ValueError("procedural_gorge_length_fraction must be in [0.1, 1.0]")
        if self.procedural_gorge_trunk_count < 1:
            raise ValueError("procedural_gorge_trunk_count must be >= 1")
        if not 0.0 <= self.procedural_gorge_meander <= 1.0:
            raise ValueError("procedural_gorge_meander must be in [0, 1]")
        if not 0.0 <= self.procedural_gorge_branch_probability <= 1.0:
            raise ValueError("procedural_gorge_branch_probability must be in [0, 1]")
        if self.procedural_gorge_max_branch_depth < 0:
            raise ValueError("procedural_gorge_max_branch_depth must be >= 0")
        if not 2 <= self.procedural_gorge_trunk_width <= 5:
            raise ValueError("procedural_gorge_trunk_width must be in [2, 5]")
        if not 1 <= self.procedural_gorge_branch_width <= 3:
            raise ValueError("procedural_gorge_branch_width must be in [1, 3]")
        if not 1 <= self.procedural_gorge_wall_thickness <= 3:
            raise ValueError("procedural_gorge_wall_thickness must be in [1, 3]")
        if not 30.0 <= self.procedural_gorge_wall_slope_deg <= 42.0:
            raise ValueError("procedural_gorge_wall_slope_deg must be in [30, 42]")
        if self.procedural_gorge_depth_m is not None:
            if not math.isfinite(self.procedural_gorge_depth_m):
                raise ValueError("procedural_gorge_depth_m must be finite")
            if self.procedural_gorge_depth_m < 20.0:
                raise ValueError("procedural_gorge_depth_m must be >= 20")
        if not 0.0 <= self.procedural_gorge_depth_variation <= 1.0:
            raise ValueError("procedural_gorge_depth_variation must be in [0, 1]")
        if self.procedural_gorge_ramp_spacing < 1:
            raise ValueError("procedural_gorge_ramp_spacing must be >= 1")
        if self.procedural_gorge_ramp_width < 1:
            raise ValueError("procedural_gorge_ramp_width must be >= 1")
        if not 0.0 <= self.procedural_gorge_ramp_max_slope_deg <= 18.0:
            raise ValueError("procedural_gorge_ramp_max_slope_deg must be in [0, 18]")
        if self.procedural_gorge_ramp_geometry not in ("gradual", "compact"):
            raise ValueError(
                "procedural_gorge_ramp_geometry must be 'gradual' or 'compact'"
            )
        if self.procedural_gorge_min_separation < 0:
            raise ValueError("procedural_gorge_min_separation must be >= 0")
        if not 0.0 <= self.procedural_gorge_max_area_fraction <= 1.0:
            raise ValueError("procedural_gorge_max_area_fraction must be in [0, 1]")
        if self.procedural_gorge_floor_sand_bias < 0:
            raise ValueError("procedural_gorge_floor_sand_bias must be >= 0")
        if self.procedural_gorge_floor_boulder_bias < 0:
            raise ValueError("procedural_gorge_floor_boulder_bias must be >= 0")
        if self.flat_drain < 0:
            raise ValueError("flat_drain must be >= 0")
        if self.max_steps <= 0:
            raise ValueError("max_steps must be positive")
        if self.exploration_budget <= 0:
            raise ValueError("exploration_budget must be positive")
        if not 0.0 <= self.coverage_target <= 1.0:
            raise ValueError("coverage_target must be in [0, 1]")
        if not 0.0 <= self.goal_target_fraction <= 1.0:
            raise ValueError("goal_target_fraction must be in [0, 1]")
        if self.vision_range < 0 or self.lidar_range < 0:
            raise ValueError("Sensor ranges must be >= 0")
        if not 0.0 <= self.rgb_fov_deg <= 360.0:
            raise ValueError("rgb_fov_deg must be in [0, 360]")
        if self.rgb_noise_sigma < 0:
            raise ValueError("rgb_noise_sigma must be >= 0")
        if self.signature_jitter < 0:
            raise ValueError("signature_jitter must be >= 0")
        if self.fear_weight < 0 or self.fear_decay < 0:
            raise ValueError("fear_weight and fear_decay must be >= 0")
        if not 0.0 <= self.fear_persistence < 1.0:
            raise ValueError("fear_persistence must be in [0, 1)")
        if self.fear_rgb_tolerance < 0:
            raise ValueError("fear_rgb_tolerance must be >= 0")
        if self.explore_home_weight < 0 or self.explore_home_slack < 0:
            raise ValueError("explore_home_weight and explore_home_slack must be >= 0")
        if self.explore_max_aversion < 0:
            raise ValueError("explore_max_aversion must be >= 0")
        if self.fuzzy_weight < 0 or not 0.0 <= self.fuzzy_retreat_level <= 1.0:
            raise ValueError("fuzzy_weight >= 0 and fuzzy_retreat_level in [0, 1]")
        if self.R_radio < 0:
            raise ValueError("R_radio must be >= 0")
        if not 1 <= self.swarm_cohesion_radius <= max(1, self.R_radio):
            raise ValueError("swarm_cohesion_radius must be in [1, R_radio]")
        if self.solar_charge_rate < 0:
            raise ValueError("solar_charge_rate must be >= 0")
        if not 0.0 <= self.solar_charge_start <= self.solar_charge_stop <= 100.0:
            raise ValueError(
                "solar charge thresholds must satisfy 0 <= start <= stop <= 100"
            )
        if not 0.0 <= self.solar_reserve <= self.solar_charge_start:
            raise ValueError("solar_reserve must be in [0, solar_charge_start]")
        if self.stm_steps < 1:
            raise ValueError("stm_steps must be >= 1")
        if self.context_imprint_weight < 0 or self.habituation_steps <= 0:
            raise ValueError("context_imprint_weight >= 0 and habituation_steps > 0")
        for name in ("sand_stuck_probability", "sand_escape_probability"):
            if not 0.0 <= getattr(self, name) <= 1.0:
                raise ValueError(f"{name} must be in [0, 1]")
        if not 1 <= self.sand_stuck_min_steps <= self.sand_stuck_max_steps:
            raise ValueError("sand stuck steps must satisfy 1 <= min <= max")
        if not 0.0 <= self.dust_solar_fraction <= 1.0 or self.dust_shading_radius < 0:
            raise ValueError(
                "dust_solar_fraction in [0, 1] and dust_shading_radius >= 0"
            )
        if self.sand_embed_slope_deg <= 0 or self.sand_slope_exponent <= 0:
            raise ValueError(
                "sand_embed_slope_deg and sand_slope_exponent must be positive"
            )
        if self.lrta_lookahead < 1:
            raise ValueError("lrta_lookahead must be >= 1")
        if self.goal_waypoints < 1:
            raise ValueError("goal_waypoints must be >= 1")
        if self.goal_min_hazard_cells < 0:
            raise ValueError("goal_min_hazard_cells must be >= 0")
        if self.overturn_recovery_steps < 0:
            raise ValueError("overturn_recovery_steps must be >= 0")
        if not 0.0 <= self.overturn_recovery_probability <= 1.0:
            raise ValueError("overturn_recovery_probability must be in [0, 1]")
        if self.overturn_recovery_battery < 0:
            raise ValueError("overturn_recovery_battery must be >= 0")
        if self.max_slope_deg <= 0:
            raise ValueError("max_slope_deg must be positive")
        if self.min_spawn_distance < 0:
            raise ValueError("min_spawn_distance must be >= 0")
        if self.display_tick_ms <= 0:
            raise ValueError("display_tick_ms must be positive")
        if not 0.0 <= self.retreat_fear_threshold <= 1.0:
            raise ValueError("retreat_fear_threshold must be in [0, 1]")

        for name, costs in self.terrain_costs.items():
            if costs < 0 or (math.isinf(costs) and costs < 0):
                raise ValueError(f"Terrain cost for {name} must be non-negative")
        for name, risk in self.terrain_risk.items():
            if not 0.0 <= risk <= 1.0:
                raise ValueError(f"Terrain risk for {name} must be in [0, 1]")
        for name, std in self.terrain_cost_std.items():
            if not math.isfinite(std) or std < 0:
                raise ValueError(f"Terrain cost std for {name} must be finite and >= 0")
        if self.risk_aversion < 0 or self.stress_risk_aversion < 0:
            raise ValueError("risk_aversion and stress_risk_aversion must be >= 0")

        if self.mission_mode == "exploration" and self.targets is not None:
            raise ValueError(
                "Explicit targets are only allowed in goal_navigation mode"
            )
        if self.targets is not None:
            if len(self.targets) < self.num_rovers:
                raise ValueError("Not enough explicit targets for all rovers")
            for x, y in self.targets:
                if not (0 <= x < self.width and 0 <= y < self.height):
                    raise ValueError(f"Target {(x, y)} is outside the grid")

        self.homeostat.validate()
        for hazard in self.hazards.values():
            hazard.validate()
        self.conditioned_fear.validate()
        fall = self.steep_slope_fall_probability
        if fall is not None and not 0.0 <= fall <= 1.0:
            raise ValueError("steep_slope_fall_probability must be in [0, 1] or None")
        if self.meteor.enabled or self.storm.enabled:
            self._validate_sky()
        self._validate_events()

    @property
    def hazards(self) -> dict[str, HazardEventConfig]:
        """The four sudden hazards by name (``HAZARD_NAMES``)."""

        return {name: getattr(self, name) for name in HAZARD_NAMES}

    @property
    def hazards_enabled(self) -> bool:
        """At least one sudden hazard is switched on."""

        return any(hazard.enabled for hazard in self.hazards.values())

    def _validate_events(self) -> None:
        """Settings of the hazards and of conditioning that cannot work together."""

        for name, hazard in self.hazards.items():
            if not hazard.enabled:
                continue
            if isinstance(hazard.zone_center, tuple):
                x, y = hazard.zone_center
                if not (0 <= x < self.width and 0 <= y < self.height):
                    raise ValueError(
                        f"{name} zone_center {hazard.zone_center} lies outside the "
                        f"{self.width}x{self.height} grid"
                    )
            if not self.conditioned_fear.enabled:
                continue
            signal = HAZARD_SIGNALS[name]
            if hazard.warning_steps < 1:
                raise ValueError(
                    f"conditioned fear needs a {signal}: {name} warning_steps must be >= 1"
                )
            window = self.conditioned_fear.pairing_window_steps
            if window is not None and window < hazard.warning_steps:
                raise ValueError(
                    f"conditioned_fear pairing_window_steps must be >= {name} warning_steps "
                    f"(a trial would close while the {signal} is still sensed)"
                )

    @property
    def sky_margin(self) -> float:
        """Recognition tolerance plus three camera-noise deviations per channel.

        Used to tell a changed sky from the usual one, to recognise the sign
        (a noisy reading against the remembered sign) and by the validation
        below, so the three always agree.
        """

        return float(self.fear_rgb_tolerance) + 3.0 * math.sqrt(3.0) * float(
            self.rgb_noise_sigma
        )

    def _validate_sky(self) -> None:
        """A sky sign must not look like any terrain, the usual sky or the
        sign of the other sky hazard to the camera.

        A margin of three camera-noise deviations per channel on top of the
        recognition tolerance keeps noisy readings apart.
        """

        from src.environment.terrain import TerrainPatch
        from src.model.types import hex_to_rgb, rgb_distance

        margin = self.sky_margin
        signs = {
            name: self.hazards[name].sky_signature  # type: ignore[attr-defined]
            for name in SKY_HAZARDS
            if self.hazards[name].enabled
        }
        for name, sky in signs.items():
            if rgb_distance(sky, self.meteor.calm_sky_signature) <= margin:
                raise ValueError(f"{name} sky_signature is too close to calm_sky_signature")
            for cls in TerrainPatch.__subclasses__():
                color = hex_to_rgb(cls.color)
                if rgb_distance(sky, color) <= margin:
                    raise ValueError(
                        f"{name} sky_signature is too close to the colour of {cls.__name__}"
                    )
        if len(signs) == 2 and rgb_distance(signs["meteor"], signs["storm"]) <= margin:
            raise ValueError("storm sky_signature is too close to the meteor sky_signature")

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        # asdict handles nested dataclasses; normalize Infinity for JSON.
        data["terrain_costs"] = {
            key: (None if math.isinf(value) else value)
            for key, value in data["terrain_costs"].items()
        }
        return data

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> SimulationConfig:
        raw = dict(data)
        homeostat_data = raw.get("homeostat")
        if isinstance(homeostat_data, Mapping):
            raw["homeostat"] = HomeostatConfig(**homeostat_data)
        for name, part_cls in (
            ("meteor", MeteorConfig),
            ("conditioned_fear", ConditionedFearConfig),
            ("storm", StormConfig),
            ("rockfall", RockfallConfig),
            ("collapse", CollapseConfig),
        ):
            data_part = raw.get(name)
            if isinstance(data_part, Mapping):
                known_part = {item.name for item in fields(part_cls)}
                raw[name] = part_cls(
                    **{k: v for k, v in data_part.items() if k in known_part}
                )
        costs = raw.get("terrain_costs")
        if isinstance(costs, Mapping):
            raw["terrain_costs"] = {
                key: (math.inf if value is None else float(value))
                for key, value in costs.items()
            }
        risk = raw.get("terrain_risk")
        if isinstance(risk, Mapping):
            raw["terrain_risk"] = {key: float(value) for key, value in risk.items()}
        cost_std = raw.get("terrain_cost_std")
        if isinstance(cost_std, Mapping):
            raw["terrain_cost_std"] = {
                key: float(value) for key, value in cost_std.items()
            }
        if raw.get("targets") is not None:
            raw["targets"] = tuple(tuple(p) for p in raw["targets"])
        if raw.get("real_map_origin_m") is not None:
            raw["real_map_origin_m"] = tuple(raw["real_map_origin_m"])
        # Ignore unknown keys from older/newer experiment files when possible.
        known = {item.name for item in fields(cls)}
        raw = {key: value for key, value in raw.items() if key in known}
        return cls(**raw)

    @property
    def resolved_cell_m(self) -> float:
        """Size of one hex cell [m] for this map source."""

        if self.cell_m is not None:
            return float(self.cell_m)
        return DEFAULT_CELL_M[self.map_source]

    def replace(self, **changes: Any) -> SimulationConfig:
        return replace(self, **changes)

    def config_hash(self) -> str:
        data = self.to_dict()
        if not self.procedural_gorges_enabled:
            for name in list(data):
                if name.startswith("procedural_gorge"):
                    data.pop(name, None)
        payload = json.dumps(data, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]

    def save(self, path: str | Path) -> None:
        Path(path).write_text(
            json.dumps(self.to_dict(), indent=2, sort_keys=True),
            encoding="utf-8",
        )

    @classmethod
    def load(cls, path: str | Path) -> SimulationConfig:
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))


DEFAULT_CONFIG = SimulationConfig()
DEFAULT_CONFIG.validate()


__all__ = [
    "DEFAULT_CELL_M",
    "DEFAULT_CONFIG",
    "DEFAULT_TERRAIN_COSTS",
    "DEFAULT_TERRAIN_COST_STD",
    "DEFAULT_TERRAIN_RISK",
    "EVENT_TRIGGERS",
    "HAZARD_NAMES",
    "HAZARD_SIGNALS",
    "MAP_SOURCES",
    "METEOR_TRIGGERS",
    "MISSION_MODES",
    "NAVIGATION_MODES",
    "SKY_HAZARDS",
    "CollapseConfig",
    "ConditionedFearConfig",
    "HazardEventConfig",
    "HomeostatConfig",
    "MeteorConfig",
    "RockfallConfig",
    "SimulationConfig",
    "StormConfig",
]
