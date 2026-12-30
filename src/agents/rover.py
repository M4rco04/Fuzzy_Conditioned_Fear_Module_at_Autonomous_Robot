"""Pioneer rover agent (class name kept from the 3-DX of the 2017 paper;
the drive and traction follow the skid-steered P3-AT of Wang et al. 2015).

The rover owns its physical state, sensors, homeostat, fear memory and radio
behaviour.  It delegates route selection to an external navigation strategy
(``src/navigation/strategies.py``).
"""

from __future__ import annotations

import math
from collections import Counter, deque
from typing import TYPE_CHECKING

import mesa

from src.agents.cues import GROUND_SIGNALS, GroundCue
from src.agents.fear import (
    FearRecord,
    FearView,
    effective_intensity,
    find_matching_record,
)
from src.agents.homeostat import Homeostat, HomeostatReading
from src.communication.radio import RadioPacket
from src.environment.terrain import Boulders, TerrainPatch, TerrainType
from src.environment.traction import turn_energy_factor
from src.model.types import (
    RGB,
    Position,
    clamp,
    hex_distance,
    hex_vector,
    rgb_distance,
    squeezed,
)
from src.navigation.observation import build_observation
from src.navigation.shelter import is_shelter
from src.navigation.types import NavigationDecision, NavigationStrategy

if TYPE_CHECKING:  # pragma: no cover
    from src.model.model import MarsSimulation


# Readings of the usual sky averaged at the start of a mission.
SKY_CALIBRATION_READINGS = 10
LOSS_REASONS = {
    "meteor": "destroyed by a meteorite",
    "lightning": "struck by lightning",
    "rockfall": "crushed by falling rocks",
    "collapse": "fell with a collapsing edge",
    "hull": "hull broken",
    "wheels": "wheels worn out",
    "battery": "battery empty",
}
# The hazards whose damage a rover takes apart from the meteors.
SUDDEN_HAZARDS = ("storm", "rockfall", "collapse")


class Pioneer3DXAgent(mesa.Agent):
    """Autonomous rover with a conditioned-anxiety mechanism."""

    def __init__(
        self,
        unique_id: int,
        model: MarsSimulation,
        *,
        strategy: NavigationStrategy | None = None,
        target: Position | None = None,
        navigation_mode: str | None = None,
        mission_mode: str | None = None,
    ) -> None:
        super().__init__(unique_id, model)
        config = model.config

        self.strategy = strategy
        self.navigation_mode = navigation_mode or config.navigation_mode
        self.mission_mode = mission_mode or config.mission_mode
        self.target = target
        self.homeostat = Homeostat(config.homeostat)

        # Physical state
        self.battery = 100.0
        self.battery_prev = 100.0
        self.hull_prev = 100.0
        self.wheel_prev = 100.0
        self.last_instant_stress = 0.0
        self.last_core_stress = 0.0
        self.base_speed = 1.0
        self.target_speed = 1.0
        self.current_speed = 1.0
        # Slip ratio of the last cell from the traction model, and battery
        # spent on skid-steer turns.
        self.last_slip = 0.0
        self.turn_energy = 0.0
        self.wheel_condition = 100.0
        self.hull_condition = 100.0
        self.stress_level = 0.0
        self.stress_armed = True

        # Perception
        self.base_vision_range = int(config.vision_range)
        self.vision_range = int(config.vision_range)
        self.lidar_range = int(config.lidar_range)
        self.heading: Position = (0, 1)
        # Direction the cameras look in, as a cube-coordinate vector.
        self.heading_cube: tuple[int, int, int] = (0, 1, -1)

        # Environment exposure / safety
        self.shadow_exposure_time = 0
        self.dust_exposure_time = 0
        self.is_overturned = False
        self.recovery_steps_left = 0
        self.recoveries = 0
        self.waypoints_left = 0
        self.waypoints_reached = 0
        self.is_digging = False
        self.dig_steps = 0
        self.stuck_events = 0
        # Short-term memory: (position, terrain signature) of the last steps.
        self.short_term_memory: deque[tuple[Position, RGB]] = deque(
            maxlen=max(1, int(config.stm_steps))
        )
        # Sky readings of the same steps (the sky sign before meteor showers
        # is one of the circumstances, src/environment/events.py).
        self.sky_memory: deque[RGB | None] = deque(maxlen=max(1, int(config.stm_steps)))
        self.exposures: Counter[RGB] = Counter()
        # Stress below the alarm level, added up per terrain (accumulated-
        # stress alarm, see ``HomeostatConfig.chronic_alarm``).
        self.chronic_stress: dict[RGB, float] = {}
        self.chronic_imprints = 0
        self.context_imprints = 0
        self.charging = False
        # Battery level at which the present charging ends (the full
        # ``solar_charge_stop`` in the sun, less in the shade of a storm).
        self.charge_until = float(config.solar_charge_stop)
        # Way to a charging place: "sun", "shade" (of a dust storm) or None.
        self.charging_trip: str | None = None
        # Cells where the solar panels gave little current (a storm nearby).
        self.dim_cells: set[Position] = set()
        self.charging_steps = 0
        self.dust_shaded_charging_steps = 0
        self.energy_charged = 0.0
        self.is_destroyed = False
        # What ended the mission of a lost rover: "meteor", "hull", "wheels",
        # "battery" or "overturned" (None: not lost).
        self.loss_cause: str | None = None

        # Mission state
        self.mission_status = "active"
        self.status_reason: str | None = None
        self.exploration_budget = int(config.exploration_budget)
        self.coverage_target = float(config.coverage_target)
        self.path: list[Position] = []
        # Terrain the rover has seen with its cameras/LIDAR (for route planning).
        self.known_terrain: dict = {}
        # Order in which cells became known, and how much of each peer's map
        # was already received (swarm map sharing transfers only the rest).
        self.known_order: list[Position] = []
        self.map_sync: dict[int, int] = {}
        # Colour of each cell as read by the camera (mean of noisy readings).
        self.perceived: dict[Position, RGB] = {}
        self._reading_sums: dict[Position, list[int]] = {}
        # Terrain version of the cell when its readings began (only for cells
        # whose terrain changed, ``model.terrain_epoch``).
        self._reading_epoch: dict[Position, int] = {}
        self.visited: set[Position] = set()
        self.moves = 0
        self.turns = 0
        self.backtracks = 0
        self.blocked_moves = 0
        self.collisions = 0
        self.overturns = 0
        self.stress_sum = 0.0
        self.stress_samples = 0
        self.critical_events = 0
        self.goal_step: int | None = None
        self.previous_position: Position | None = None
        self.current_terrain_type: TerrainType | None = None
        self.last_effect: dict = {}
        self.last_action_reason = ""

        # Anxiety memory
        self.anxiety_memory: dict[RGB, FearRecord] = {}
        self.fear_events_own = 0
        self.fear_events_received = 0
        self.fear_entries = 0
        self.forced_fear_entries = 0

        # Sky as the camera reads it. ``sky_baseline`` is the mean reading of
        # the usual sky; a reading farther than the recognition tolerance plus
        # a noise margin from it is a change of the sky (``sky_changed``). The rover does
        # not know the true phase of the events, only what its camera reads.
        self.sky_reading: RGB | None = None
        self.sky_baseline: RGB | None = None
        self._sky_sums = [0, 0, 0, 0]
        self.sky_changed = False
        self.sees_shower = False
        # Step of the last meteor hit (the one-act imprint of the sign needs
        # an alarm caused by the meteors, not a terrain accident).
        self.last_meteor_hit_step: int | None = None

        # Conditioned fear of the sky sign: associations keyed by
        # the camera reading of the sign, with the same records, matching and
        # time decay as the fear of terrain, but kept apart from it (they are
        # not route costs). ``cue_trials`` logs every conditioning trial.
        self.cue_memory: dict[RGB, FearRecord] = {}
        self.cue_trials: list[dict] = []
        self.paired_trials = 0
        self.unpaired_trials = 0
        self.cue_imprints_one_act = 0
        self._cue_trial: dict | None = None
        # Sky events this rover has already learnt from (own trial or a
        # peer's radio message): at most one association step per event.
        self._cue_events: set[int] = set()
        # Meteors within reach during the current shower (kept until it ends,
        # so a rover that drove out of reach towards a shelter does not turn
        # back): the event id of that shower, or None.
        self._shower_alert_event: int | None = None

        # Reaction to the sky: driving to or staying in a shelter.
        self.sheltering = False
        # Shelter chosen by the strategy (None: none in reach) and the state
        # of the reaction: "seeking", "in_shelter", "no_shelter" or None.
        self.shelter_target: tuple[int, int] | None = None
        self.shelter_state: str | None = None
        self.shelter_steps = 0
        # Shelter steps spent on warnings that brought no shower.
        self.false_alarm_shelter_steps = 0

        # Meteor showers (src/environment/events.py): impacts within the
        # impact field, and those on the rover's own cell.
        self.meteor_hits = 0
        self.central_meteor_hits = 0
        # Steps with meteors falling within reach while out of shelter: the
        # exposure the anticipatory (conditioned) response is meant to cut.
        self.exposed_shower_steps = 0
        self.meteor_damage = 0.0
        # Hull and wheel damage of any kind taken while a shower falls.
        self.damage_during_shower = 0.0

        # Storms, rockfalls and edge collapses (src/environment/events.py).
        # Step of the last hit from the sky (meteor or lightning) and from any
        # hazard, and which hazard that was: an alarm in that step belongs to
        # the warning signal of that hazard, not to the ground under the rover.
        self.last_sky_hit_step: int | None = None
        self.last_hazard_hit_step: int | None = None
        self.last_hazard_kind: str | None = None
        self.hazard_hit_steps: dict[str, int] = {}
        # Lightning within reach during the current storm (kept until it ends,
        # as ``sees_shower``), with the id of that storm.
        self.sees_storm = False
        self._storm_alert_event: int | None = None
        # Rocks falling within reach (kept until the rockfall ends), and the
        # edge breaking off within reach (the step of the collapse).
        self.sees_rockfall = False
        self._rockfall_alert_event: int | None = None
        self.feels_collapse = False
        # Per hazard: hits within reach, direct hits, damage, steps within
        # reach of the danger out of shelter, falls with a collapsing edge.
        self.hazard_stats: dict[str, dict[str, float]] = {
            name: {"hits": 0, "direct_hits": 0, "damage": 0.0, "exposed_steps": 0, "falls": 0}
            for name in SUDDEN_HAZARDS
        }
        # Reactions started on the warning signal alone, before the danger
        # came (the conditioned response), per hazard.
        self.signal_reactions: dict[str, int] = {
            name: 0 for name in ("meteor", *SUDDEN_HAZARDS)
        }
        # Battery lost to lightning in this step (the homeostat sees it also
        # while the rover charges).
        self._hazard_battery_loss = 0.0
        # Conditioned fear of the ground signals (src/agents/cues.py).
        self.ground_cues: dict[str, GroundCue] = {
            name: GroundCue(name, hazard) for name, hazard in GROUND_SIGNALS.items()
        }
        # Reaction to a ground danger or signal: getting away from the steep
        # walls. The cell chosen by the strategy and "seeking" / "away"
        # (None: no such reaction now).
        self.away_target: Position | None = None
        self.away_state: str | None = None
        self.away_steps = 0
        self.false_alarm_away_steps = 0

        # Radio bookkeeping
        self._received_packet_keys: set[tuple[int, int, RGB, str]] = set()
        self._overturn_counted = False
        self._goal_event_sent = False

        # The two halves of the anxiety mechanism: fear of the terrain and
        # fear of the sky sign. The hybrid rover has only the second one, as
        # its fuzzy rules know the terrain from the start.
        self.terrain_fear_enabled = self.navigation_mode in {
            "emotional",
            "swarm_emotional",
        }
        self.sky_fear_enabled = (
            self.terrain_fear_enabled or self.navigation_mode == "hybrid"
        )
        # Calibrate the usual sky at the start of the mission (the events
        # change the sky only from the first step on): the mean of several
        # readings, so one noisy reading is never taken for the usual sky.
        for _ in range(SKY_CALIBRATION_READINGS):
            self._sense_sky()

    # ------------------------------------------------------------------
    # Status / geometry properties
    # ------------------------------------------------------------------
    @property
    def is_active(self) -> bool:
        if self.is_destroyed or self.battery <= 0.0:
            return False
        if self.is_overturned and self.recovery_steps_left <= 0:
            return False
        return self.mission_status not in {
            "goal_reached",
            "exploration_complete",
            "no_path",
            "destroyed",
            "overturned",
        }

    @property
    def current_terrain(self) -> TerrainPatch | None:
        return self.model.terrain_at(self.pos)

    @property
    def current_slope(self) -> float:
        terrain = self.current_terrain
        if terrain is None:
            return 0.0
        return clamp(terrain.slope, 0.0, self.model.config.max_slope_deg)

    # ------------------------------------------------------------------
    # Sensors
    # ------------------------------------------------------------------
    def read_lidar(self) -> set[Position]:
        """Return LIDAR-visible physical obstacles (primarily boulders)."""

        if self.lidar_range <= 0:
            positions = [self.pos]
        else:
            positions = self.model.grid.get_neighborhood(
                self.pos,
                include_center=True,
                radius=self.lidar_range,
            )
        obstacles: set[Position] = set()
        for position in positions:
            terrain = self.model.terrain_at(position)
            if isinstance(terrain, Boulders):
                obstacles.add(position)
        return obstacles

    def read_rgb_cameras(self) -> dict[Position, RGB]:
        """Read visible terrain signatures through a forward camera FOV.

        Dust storms reduce ``vision_range``; LIDAR is deliberately unaffected.
        The current cell is always visible so the rover can imprint its own
        circumstances even in zero-visibility dust.
        """

        positions: list[Position] = [self.pos]
        if self.vision_range > 0:
            positions = list(
                self.model.grid.get_neighborhood(
                    self.pos,
                    include_center=True,
                    radius=int(self.vision_range),
                )
            )

        readings: dict[Position, RGB] = {}
        fov = float(self.model.config.rgb_fov_deg)
        sigma = float(self.model.config.rgb_noise_sigma)
        cos_limit = (
            math.cos(math.radians(fov / 2.0)) if fov < 359.9 else -2.0
        )
        heading_px = self._hex_to_pixel(self.heading_cube)
        heading_norm = math.hypot(*heading_px) or 1.0

        for position in positions:
            terrain = self.model.terrain_at(position)
            if terrain is None:
                continue
            if position != self.pos and fov < 359.9:
                vector = self._hex_to_pixel(hex_vector(self.pos, position))
                norm = math.hypot(*vector) or 1.0
                cosine = (vector[0] * heading_px[0] + vector[1] * heading_px[1]) / (
                    norm * heading_norm
                )
                if cosine < cos_limit:
                    continue
            readings[position] = self._sensor_signature(
                terrain.optical_signature, sigma
            )
        return readings

    def _sensor_signature(self, signature: RGB, sigma: float) -> RGB:
        if sigma <= 0:
            return signature
        rng = self.model.sensor_rng
        values = [
            int(clamp(channel + float(rng.normal(0.0, sigma)), 0, 255))
            for channel in signature
        ]
        return (values[0], values[1], values[2])

    @staticmethod
    def _hex_to_pixel(vector: tuple[int, int, int]) -> tuple[float, float]:
        q, r = vector[0], vector[1]
        return (
            math.sqrt(3.0) * (q + r / 2.0),
            1.5 * r,
        )

    def integrate_reading(self, position: Position, reading: RGB) -> RGB:
        """Store a camera reading of a cell; return the mean of its readings.

        Repeated readings average the camera noise out, so terrain the rover
        has looked at many times is recognised better. The readings taken
        before the terrain of the cell changed (rocks left a boulder there,
        the edge broke off) are dropped: they show what is no longer there.
        """

        if float(self.model.config.rgb_noise_sigma) <= 0:
            self.perceived[position] = reading
            return reading
        epochs = getattr(self.model, "terrain_epoch", None)
        epoch = epochs.get(position, 0) if epochs else 0
        sums = self._reading_sums.get(position)
        if sums is None or (epoch and self._reading_epoch.get(position) != epoch):
            sums = [0, 0, 0, 0]
            self._reading_sums[position] = sums
            if epoch:
                self._reading_epoch[position] = epoch
        sums[0] += 1
        sums[1] += reading[0]
        sums[2] += reading[1]
        sums[3] += reading[2]
        count = sums[0]
        mean = (
            round(sums[1] / count),
            round(sums[2] / count),
            round(sums[3] / count),
        )
        self.perceived[position] = mean
        return mean

    def look_at(self, position: Position) -> RGB | None:
        """Take one camera reading of a cell and return its mean colour."""

        terrain = self.model.terrain_at(position)
        if terrain is None:
            return None
        reading = self._sensor_signature(
            terrain.optical_signature, float(self.model.config.rgb_noise_sigma)
        )
        return self.integrate_reading(position, reading)

    def current_signature(self) -> RGB | None:
        """Colour of the cell under the rover as its camera reads it."""

        signature = self.perceived.get(self.pos)
        return signature if signature is not None else self.look_at(self.pos)

    # ------------------------------------------------------------------
    # Fear memory
    # ------------------------------------------------------------------
    def learn_fear(
        self,
        signature: RGB,
        *,
        intensity: float = 1.0,
        source: str = "self",
        source_position: Position | None = None,
    ) -> bool:
        if signature is None or len(signature) != 3:
            return False
        signature = tuple(int(clamp(channel, 0, 255)) for channel in signature)  # type: ignore[assignment]
        intensity = clamp(intensity, 0.0, 1.0)
        matched = find_matching_record(
            self.anxiety_memory,
            signature,
            float(self.model.config.fear_rgb_tolerance),
        )
        if matched is not None:
            _, record = matched
            record.intensity = clamp(record.intensity + intensity, 0.0, 1.0)
            record.visits += 1
            record.last_seen_step = int(self.model.step_count)
            if source_position is not None and record.source_position is None:
                record.source_position = source_position
            if record.source != source:
                record.source = "mixed"
        else:
            self.anxiety_memory[signature] = FearRecord(
                signature=signature,
                intensity=intensity,
                visits=1,
                last_seen_step=int(self.model.step_count),
                source_position=source_position,
                source=source,  # type: ignore[arg-type]
            )
        if source == "self":
            self.fear_events_own += 1
        elif source == "radio":
            self.fear_events_received += 1
        return True

    def fear_intensity(self, signature: RGB | None, step: int | None = None) -> float:
        if signature is None or not self.anxiety_memory:
            return 0.0
        matched = find_matching_record(
            self.anxiety_memory,
            signature,
            float(self.model.config.fear_rgb_tolerance),
        )
        if matched is None:
            return 0.0
        record = matched[1]
        return effective_intensity(
            record,
            current_step=self.model.step_count if step is None else step,
            decay=float(self.model.config.fear_decay),
            persistence=float(self.model.config.fear_persistence),
        )

    def current_fear_intensity(self) -> float:
        return self.fear_intensity(self.current_signature())

    def fear_map(self) -> dict[RGB, FearView]:
        return {
            signature: FearView(
                signature=signature,
                intensity=effective_intensity(
                    record,
                    current_step=self.model.step_count,
                    decay=float(self.model.config.fear_decay),
                    persistence=float(self.model.config.fear_persistence),
                ),
                last_seen_step=record.last_seen_step,
                source_position=record.source_position,
                source=record.source,
            )
            for signature, record in self.anxiety_memory.items()
        }

    def receive_signal(self, packet: RadioPacket) -> bool:
        if self.navigation_mode != "swarm_emotional":
            return False
        if (packet.kind == "cue" or packet.kind in self.ground_cues) and not (
            self.conditioning_enabled
        ):
            return False
        if not getattr(self.model, "swarm", None) or not self.model.swarm.enabled:
            return False
        if packet.sender_id == self.unique_id:
            return False
        if packet.key in self._received_packet_keys:
            return False
        if self.mission_status in ("destroyed", "overturned") or self.is_destroyed:
            return False
        max_range = int(self.model.config.R_radio)
        if hex_distance(packet.position, self.pos) > max_range:
            return False
        self._received_packet_keys.add(packet.key)
        if packet.kind in self.ground_cues:
            # As for the sky sign: one step per event, never for an event
            # this rover lives through itself.
            cue = self.ground_cues[packet.kind]
            if packet.event is not None:
                if packet.event in cue.events:
                    return False
                if cue.trial is not None and cue.trial["event"] == packet.event:
                    cue.trial["radio"] = True
                    return True
                cue.events.add(packet.event)
            self.learn_ground_cue(
                packet.kind,
                paired=True,
                rate_scale=float(self.model.config.radio_fear_gain),
                source="radio",
            )
            return True
        if packet.kind == "cue":
            # One step per sky event: not again for an event already learnt,
            # nor for one this rover is living through itself (its own trial
            # counts).
            if packet.event is not None:
                if packet.event in self._cue_events:
                    return False
                trial = self._cue_trial
                if trial is not None and trial["event"] == packet.event:
                    # Living through this event itself: booked when its own
                    # trial closes (own pairing > radio > extinction).
                    trial["radio"] = True
                    return True
                self._cue_events.add(packet.event)
            # A peer's paired trial counts as a weaker paired trial here;
            # extinction is never received, each rover extinguishes on its
            # own experience.
            self.learn_cue(
                packet.signature,
                paired=True,
                rate_scale=float(self.model.config.radio_fear_gain),
                source="radio",
            )
            return True
        return self.learn_fear(
            packet.signature,
            intensity=packet.intensity * float(self.model.config.radio_fear_gain),
            source="radio",
            source_position=packet.position,
        )

    def broadcast_danger(self, signature: RGB, position: Position) -> bool:
        if self.navigation_mode != "swarm_emotional":
            return False
        if not self.model.config.swarm_share_fear:
            return False
        if not getattr(self.model, "swarm", None):
            return False
        # Without the stress of the sky sign (not damage).
        level = max(self.homeostat.previous_core, self.last_core_stress)
        intensity = clamp(level / 100.0, 0.1, 1.0)
        packet = self.model.swarm.radio.create_packet(
            self, signature, position, intensity
        )
        return self.model.swarm.broadcast(packet)

    # ------------------------------------------------------------------
    # Conditioned fear of the sky sign
    # ------------------------------------------------------------------
    @property
    def conditioning_enabled(self) -> bool:
        config = self.model.config
        return bool(
            self.sky_fear_enabled
            and config.conditioned_fear.enabled
            and getattr(self.model, "hazards_enabled", config.meteor.enabled)
        )

    @property
    def sees_sky_danger(self) -> bool:
        """Meteors or lightning come down within reach."""

        return bool(self.sees_shower or self.sees_storm)

    def _cue_value(self, record: FearRecord) -> float:
        config = self.model.config
        decay = config.conditioned_fear.decay
        return effective_intensity(
            record,
            current_step=self.model.step_count,
            decay=float(config.fear_decay if decay is None else decay),
        )

    def cue_association(self, signature: RGB | None = None) -> float:
        """Association of a sky reading with showers (strongest one if None)."""

        if not self.cue_memory:
            return 0.0
        if signature is None:
            return max(self._cue_value(record) for record in self.cue_memory.values())
        matched = find_matching_record(
            self.cue_memory, signature, float(self.model.config.sky_margin)
        )
        return 0.0 if matched is None else self._cue_value(matched[1])

    def cue_fear(self) -> float:
        """Conditioned fear the sky raises now: the association of the sign.

        The sign goes out when the danger comes, but the fear it raised lasts
        until that danger is over (the sign is still held by the open trial).
        A sign learnt only during the danger, by the alarm of a hit, raises
        fear from then on. The danger alone, without a learnt sign, raises
        none.
        """

        if not self.conditioning_enabled:
            return 0.0
        if self.sky_changed:
            return self.cue_association(self.sky_reading)
        trial = self._cue_trial
        if (
            self.sees_sky_danger
            and trial is not None
            and trial["event"] == self.model.sky_event().event_id
        ):
            return self.cue_association(trial["readings"][-1])
        return 0.0

    def learn_cue(
        self,
        signature: RGB,
        *,
        paired: bool,
        rate_scale: float = 1.0,
        source: str = "self",
        one_act: float | None = None,
    ) -> tuple[float, float]:
        """One conditioning trial of a sky sign; returns (V before, V after).

        ``paired``: Rescorla-Wagner acquisition ``V + a (lambda - V)``
        (``a`` = ``learning_rate * rate_scale``); otherwise extinction
        ``V (1 - b)``. ``one_act``: a single-act imprint of that intensity
        (``V + intensity``), as after a homeostat alarm.
        """

        config = self.model.config.conditioned_fear
        signature = tuple(int(clamp(c, 0, 255)) for c in signature)  # type: ignore[assignment]
        # Sky readings are matched with the camera-noise margin (as for the
        # changed sky), so noise does not split one sign into many records.
        tolerance = float(self.model.config.sky_margin)
        matched = find_matching_record(self.cue_memory, signature, tolerance)
        record = matched[1] if matched is not None else None
        before = self._cue_value(record) if record is not None else 0.0
        if one_act is not None:
            after = clamp(before + float(one_act), 0.0, 1.0)
            kind = "one_act"
        elif paired:
            rate = clamp(float(config.learning_rate) * float(rate_scale), 0.0, 1.0)
            after = before + rate * (float(config.asymptote) - before)
            kind = "paired" if source == "self" else source
        else:
            after = before * (1.0 - float(config.extinction_rate))
            kind = "unpaired"
        step = int(self.model.step_count)
        if record is None:
            if after > 0.0:
                self.cue_memory[signature] = FearRecord(
                    signature=signature,
                    intensity=after,
                    visits=1,
                    last_seen_step=step,
                    source_position=self.pos,
                    source=source if source in ("self", "radio") else "self",  # type: ignore[arg-type]
                )
        else:
            record.intensity = clamp(after, 0.0, 1.0)
            # The key moves to the running mean of the readings, which
            # converges on the true colour of the sign.
            key = matched[0]
            merged = tuple(
                round((k * record.visits + c) / (record.visits + 1))
                for k, c in zip(key, signature, strict=True)
            )
            record.visits += 1
            record.last_seen_step = step
            if merged != key:
                del self.cue_memory[key]
                record.signature = merged  # type: ignore[assignment]
                self.cue_memory[merged] = record  # type: ignore[index]
            if record.source != source and source in ("self", "radio"):
                record.source = "mixed"
        trial = {
            "step": step,
            "type": kind,
            "signature": list(signature),
            "V_before": before,
            "V_after": after,
        }
        self.cue_trials.append(trial)
        if kind == "unpaired":
            self.unpaired_trials += 1
            event = "cue_extinction"
        else:
            if kind == "paired":
                self.paired_trials += 1
            elif kind == "one_act":
                self.cue_imprints_one_act += 1
            event = "cue_imprint"
        self.model.record_event(
            event,
            rover_id=self.unique_id,
            position=self.pos,
            signature=signature,
            signal="sky sign",
            hazard=self._sky_hazard_of(signature),
            mode=kind,
            V_before=before,
            V_after=after,
        )
        return before, after

    def _sky_hazard_of(self, signature: RGB) -> str:
        """Name of the sky hazard whose sign looks most like ``signature``
        (a label for the event log; the rover itself does not know it)."""

        sky = [
            hazard
            for hazard in getattr(self.model, "hazards", {}).values()
            if hazard.SKY and hazard.enabled
        ]
        if not sky:
            return "meteor"
        return min(
            sky,
            key=lambda hazard: rgb_distance(signature, tuple(hazard.config.sky_signature)),
        ).NAME

    def _imprint_sky(self, intensity: float) -> None:
        """Single-act imprint of the sky sign held in short-term memory.

        Part of the existing alarm path: an alarm associates all the
        circumstances in short-term memory (Bielecki et al. 2017, 2025). Only
        changed-sky readings are kept there (the usual sky is the habituated
        background), so the calm sky is never conditioned.
        """

        if not self.conditioning_enabled:
            return
        # Contingency: only an alarm caused by the sky (a meteor or lightning
        # hit in this step) belongs to the sign. A terrain accident that
        # happens under the sign or during a shower is not imprinted on it
        # (it is imprinted on the terrain, as before). The imprint belongs to
        # the open trial of this sky event, once.
        step = int(self.model.step_count)
        if step not in (self.last_sky_hit_step, self.last_meteor_hit_step):
            return
        trial = self._cue_trial
        if trial is None or trial["imprinted"]:
            return
        readings = [reading for reading in self.sky_memory if reading is not None]
        if not readings:
            return
        # Same rule as for terrain: a sign already strongly feared is not
        # imprinted again at every step of a lasting alarm.
        reimprint_below = float(self.model.config.homeostat.reimprint_below)
        if self.cue_association(readings[-1]) >= reimprint_below:
            # The trial still closes as a paired one (gradual step).
            return
        self.learn_cue(readings[-1], paired=True, one_act=float(intensity))
        trial["imprinted"] = True
        self._cue_events.add(int(trial["event"]))
        if self.navigation_mode == "swarm_emotional":
            self.broadcast_cue(readings[-1])

    def broadcast_cue(self, signature: RGB) -> bool:
        if self.navigation_mode != "swarm_emotional":
            return False
        if not self.model.config.swarm_share_fear:
            return False
        if not getattr(self.model, "swarm", None):
            return False
        packet = self.model.swarm.radio.create_packet(
            self,
            signature,
            self.pos,
            self.cue_association(signature),
            kind="cue",
            event=int(self.model.sky_event().event_id),
        )
        return self.model.swarm.broadcast(packet)

    def _update_cue_trial(self) -> None:
        """Open, pair and close conditioning trials of the sky sign.

        A trial opens when the camera first reads a changed sky (one trial per
        sky event: a meteor shower or a storm). It is paired when the danger
        of that event comes down within reach of the rover (meteors in the
        zone plus the splash radius, lightning in the zone plus the reach of
        the ground current) or hits it before the trial closes, and it closes
        when it stops (acquisition, unless an alarm already imprinted the sign
        in one act). It closes unpaired when ``pairing_window_steps`` have
        passed since the onset, the sky is back to normal and nothing reached
        the rover (extinction). A trial in which an alarm imprinted the sign
        is never also extinguished.
        """

        if not self.conditioning_enabled:
            return
        config = self.model.config
        step = int(self.model.step_count)
        sky = self.model.sky_event()
        window = config.conditioned_fear.pairing_window_steps
        if window is None:
            window = int(sky.config.warning_steps) + 1
        trial = self._cue_trial
        if trial is not None and trial["event"] != sky.event_id and self.sky_changed:
            # A new sign came before the trial closed: close it now.
            self._close_cue_trial(trial)
            trial = None
        if trial is not None:
            if self.sky_changed and self.sky_reading is not None and trial["event"] == sky.event_id:
                # The sign of a trial is the mean of its readings (less noise
                # than the first one).
                trial["readings"].append(self.sky_reading)
            if not trial["paired"] and (self.sees_sky_danger or trial["hit"]):
                trial["paired"] = True
            if sky.active and sky.event_id == trial["event"]:
                trial["shower_step"] = step
            if trial["paired"]:
                if not self.sees_sky_danger:
                    self._close_cue_trial(trial)
                    trial = None
            elif (
                not self.sky_changed
                and step - trial["start"] >= window
                and step > trial.get("shower_step", -1) + 1
            ):
                # The sign is gone and the shower of this event (if any) has
                # been over for a step without reaching the rover. Waiting for
                # its end keeps a rover that drives into the shower later from
                # booking one event both as extinction and as a pairing, and
                # lets the radio messages of the peers sent at its end arrive
                # first, whatever the order of the rovers.
                self._close_cue_trial(trial)
                trial = None
        if (
            trial is None
            and self._cue_trial is None
            and self.sky_changed
            and self.sky_reading is not None
        ):
            self._cue_trial = {
                "start": step,
                "signature": self.sky_reading,
                "readings": [self.sky_reading],
                "event": sky.event_id,
                "paired": False,
                "imprinted": False,
                "hit": False,
            }

    def _close_cue_trial(self, trial: dict) -> None:
        """Book a finished trial: paired (acquisition), imprinted (already
        learnt in one act) or unpaired (extinction)."""

        self._cue_trial = None
        readings = trial.get("readings") or [trial["signature"]]
        signature = tuple(
            round(sum(r[i] for r in readings) / len(readings)) for i in range(3)
        )
        event = int(trial["event"])
        already = event in self._cue_events
        self._cue_events.add(event)
        if trial["paired"]:
            if trial["imprinted"]:
                # Learnt in one act already; still a paired trial.
                self.paired_trials += 1
            elif not already:
                self.learn_cue(signature, paired=True)  # type: ignore[arg-type]
                # One radio message per trial (an imprint already sent one).
                if self.navigation_mode == "swarm_emotional":
                    self.broadcast_cue(signature)  # type: ignore[arg-type]
        elif trial.get("radio") and not already:
            # No meteors here, but a peer reported them after this sign.
            self.learn_cue(
                signature,  # type: ignore[arg-type]
                paired=True,
                rate_scale=float(self.model.config.radio_fear_gain),
                source="radio",
            )
        elif not trial["imprinted"]:
            self.learn_cue(signature, paired=False)  # type: ignore[arg-type]

    # ------------------------------------------------------------------
    # Conditioned fear of the ground signals (tremor, tilt)
    # ------------------------------------------------------------------
    def _cue_decay(self) -> float:
        config = self.model.config
        decay = config.conditioned_fear.decay
        return float(config.fear_decay if decay is None else decay)

    def ground_association(self, name: str) -> float:
        """Association of a ground signal with the danger that follows it."""

        return self.ground_cues[name].association(int(self.model.step_count), self._cue_decay())

    def ground_fear(self, name: str) -> float:
        """Conditioned fear a ground signal raises now: while it is felt and,
        as for the sky sign, until the danger it warned of is over."""

        cue = self.ground_cues[name]
        if not self.conditioning_enabled:
            return 0.0
        danger = self.sees_rockfall if cue.hazard == "rockfall" else self.feels_collapse
        warned = (
            danger
            and cue.trial is not None
            and cue.trial["event"] == self.model.hazards[cue.hazard].event_id
        )
        return self.ground_association(name) if cue.felt or warned else 0.0

    def ground_cue_fear(self) -> float:
        """Strongest fear the ground signals raise now."""

        return max(self.ground_fear(name) for name in self.ground_cues)

    def learn_ground_cue(
        self,
        name: str,
        *,
        paired: bool,
        rate_scale: float = 1.0,
        source: str = "self",
        one_act: float | None = None,
    ) -> tuple[float, float]:
        """One conditioning trial of a ground signal (rules of ``learn_cue``);
        returns (V before, V after)."""

        config = self.model.config.conditioned_fear
        cue = self.ground_cues[name]
        step = int(self.model.step_count)
        before = self.ground_association(name)
        if one_act is not None:
            after = clamp(before + float(one_act), 0.0, 1.0)
            kind = "one_act"
        elif paired:
            rate = clamp(float(config.learning_rate) * float(rate_scale), 0.0, 1.0)
            after = before + rate * (float(config.asymptote) - before)
            kind = "paired" if source == "self" else source
        else:
            after = before * (1.0 - float(config.extinction_rate))
            kind = "unpaired"
        cue.value = clamp(after, 0.0, 1.0)
        cue.last_step = step
        cue.visits += 1
        if source in ("self", "radio"):
            cue.source = source if cue.visits == 1 or cue.source == source else "mixed"
        cue.trials.append(
            {"step": step, "type": kind, "signal": name, "V_before": before, "V_after": after}
        )
        if kind == "unpaired":
            cue.unpaired_trials += 1
            event = "cue_extinction"
        else:
            if kind == "paired":
                cue.paired_trials += 1
            elif kind == "one_act":
                cue.imprints_one_act += 1
            event = "cue_imprint"
        self.model.record_event(
            event,
            rover_id=self.unique_id,
            position=self.pos,
            signal=name,
            mode=kind,
            V_before=before,
            V_after=after,
        )
        return before, after

    def _ground_danger(self, cue: GroundCue) -> bool:
        """The danger a ground signal warns of came: within reach of the
        rover, or where its cameras see it (rocks falling at the foot it has
        just left, the edge breaking off behind it).

        What is learnt is that the signal is followed by the danger, whether
        the danger hits the rover or not (a stimulus-stimulus association): a
        rover that got away in time keeps its fear of the signal, and only a
        signal followed by nothing extinguishes it.
        """

        if cue.hazard == "rockfall":
            if self.sees_rockfall:
                return True
            hazard = self.model.rockfall
            cells = [hit.position for hit in hazard.rocks_this_step] if hazard.active else []
        else:
            if self.feels_collapse:
                return True
            hazard = self.model.collapse
            cells = list(hazard.collapsed_cells) if hazard.active else []
        if not cells or self.pos is None:
            return False
        sight = int(self.model.config.vision_range)
        position = tuple(self.pos)
        return any(hex_distance(position, tuple(cell)) <= sight for cell in cells)

    def _imprint_ground(self, intensity: float) -> None:
        """Single-act imprint of a ground signal after an alarm caused by its
        danger (rocks, a fall with the edge), once per event: the signal felt
        just before is among the circumstances in short-term memory."""

        if not self.conditioning_enabled:
            return
        step = int(self.model.step_count)
        reimprint_below = float(self.model.config.homeostat.reimprint_below)
        for cue in self.ground_cues.values():
            if self.hazard_hit_steps.get(cue.hazard) != step:
                continue
            trial = cue.trial
            if trial is None or trial["imprinted"]:
                continue
            if self.ground_association(cue.name) >= reimprint_below:
                continue
            self.learn_ground_cue(cue.name, paired=True, one_act=float(intensity))
            trial["imprinted"] = True
            cue.events.add(int(trial["event"]))
            if self.navigation_mode == "swarm_emotional":
                self.broadcast_ground_cue(cue.name)

    def broadcast_ground_cue(self, name: str) -> bool:
        if self.navigation_mode != "swarm_emotional":
            return False
        if not self.model.config.swarm_share_fear:
            return False
        if not getattr(self.model, "swarm", None):
            return False
        hazard = self.model.hazards[self.ground_cues[name].hazard]
        packet = self.model.swarm.radio.create_packet(
            self,
            (0, 0, 0),
            self.pos,
            self.ground_association(name),
            kind=name,
            event=int(hazard.event_id),
        )
        return self.model.swarm.broadcast(packet)

    def _update_ground_trials(self) -> None:
        """Open, pair and close the trials of the ground signals.

        As for the sky sign (``_update_cue_trial``): a trial opens when the
        signal is first felt (one per event); it is paired when the danger of
        that event comes (``_ground_danger``: within reach or in sight) or
        hits the rover, and closes when the danger is over; it closes unpaired
        when the window has passed, the signal is gone and nothing came
        (extinction).
        """

        if not self.conditioning_enabled:
            return
        config = self.model.config
        step = int(self.model.step_count)
        for cue in self.ground_cues.values():
            hazard = self.model.hazards[cue.hazard]
            if not hazard.enabled:
                continue
            window = config.conditioned_fear.pairing_window_steps
            if window is None:
                window = int(hazard.config.warning_steps) + 1
            danger = self._ground_danger(cue)
            trial = cue.trial
            if trial is not None and trial["event"] != hazard.event_id and cue.felt:
                # A new event came before the trial closed: close it now.
                self._close_ground_trial(cue)
                trial = None
            if trial is not None:
                if not trial["paired"] and (danger or trial["hit"]):
                    trial["paired"] = True
                if hazard.active and hazard.event_id == trial["event"]:
                    trial["active_step"] = step
                if trial["paired"]:
                    if not danger:
                        self._close_ground_trial(cue)
                        trial = None
                elif (
                    not cue.felt
                    and step - trial["start"] >= window
                    and step > trial["active_step"] + 1
                ):
                    self._close_ground_trial(cue)
                    trial = None
            if trial is None and cue.trial is None and cue.felt:
                cue.trial = {
                    "start": step,
                    "event": hazard.event_id,
                    "paired": False,
                    "imprinted": False,
                    "hit": False,
                    "radio": False,
                    "active_step": -1,
                }

    def _close_ground_trial(self, cue: GroundCue) -> None:
        trial = cue.trial
        cue.trial = None
        if trial is None:
            return
        event = int(trial["event"])
        already = event in cue.events
        cue.events.add(event)
        if trial["paired"]:
            if trial["imprinted"]:
                cue.paired_trials += 1
            elif not already:
                self.learn_ground_cue(cue.name, paired=True)
                if self.navigation_mode == "swarm_emotional":
                    self.broadcast_ground_cue(cue.name)
        elif trial["radio"] and not already:
            self.learn_ground_cue(
                cue.name,
                paired=True,
                rate_scale=float(self.model.config.radio_fear_gain),
                source="radio",
            )
        elif not trial["imprinted"]:
            self.learn_ground_cue(cue.name, paired=False)

    # ------------------------------------------------------------------
    # Homeostat
    # ------------------------------------------------------------------
    def update_homeostat(
        self,
        delta_battery: float,
        target_speed: float,
        current_speed: float,
        hull_condition: float,
        wheel_condition: float,
        current_slope: float,
        hull_damage: float = 0.0,
        wheel_damage: float = 0.0,
    ) -> HomeostatReading:
        conditioned = 0.0
        if self.conditioning_enabled:
            conditioned = float(self.model.config.conditioned_fear.stress_gain) * max(
                self.cue_fear(), self.ground_cue_fear()
            )
        reading = self.homeostat.update(
            delta_battery=delta_battery,
            target_speed=target_speed,
            current_speed=current_speed,
            hull_condition=hull_condition,
            wheel_condition=wheel_condition,
            current_slope=current_slope,
            hull_damage=hull_damage,
            wheel_damage=wheel_damage,
            conditioned=conditioned,
        )
        self.stress_level = reading.smoothed
        self.last_instant_stress = reading.instantaneous
        self.last_core_stress = reading.instantaneous - reading.components.get(
            "conditioned", 0.0
        )
        return reading

    # ------------------------------------------------------------------
    # Main step
    # ------------------------------------------------------------------
    def _clear_reactions(self) -> None:
        """No shelter and no getting away from the walls in this step."""

        self.sheltering = False
        self.shelter_target = None
        self.shelter_state = None
        self.away_target = None
        self.away_state = None

    def _stop_sensing(self) -> None:
        """A rover out of the mission senses no hazards any more."""

        self._clear_reactions()
        self.sees_shower = False
        self.sees_storm = False
        self.sees_rockfall = False
        self.feels_collapse = False
        for cue in self.ground_cues.values():
            cue.felt = False

    def step(self) -> None:
        if self.mission_status in {
            "goal_reached",
            "exploration_complete",
            "no_path",
            "destroyed",
            "overturned",
        }:
            self._stop_sensing()
            return
        if self.is_destroyed:
            self._stop_sensing()
            return
        self._sense_sky()
        self._sense_ground()
        if self.model.dust_shaded(self.pos):
            self.dim_cells.add(self.pos)
        if self._caught_by_collapse():
            self._clear_reactions()
            self._fall_step()
            return
        if self.is_overturned and self.recovery_steps_left > 0:
            self._clear_reactions()
            self._recovery_step()
            return
        if self.is_digging:
            self._clear_reactions()
            self._dig_step()
            return
        if self.is_overturned or self.battery <= 0.0:
            self._clear_reactions()
            self._update_mission_status()
            return
        if self._should_charge() and not self._hazard_calls():
            self._clear_reactions()
            self._charge_step()
            return

        self.battery_prev = self.battery
        self.hull_prev = self.hull_condition
        self.wheel_prev = self.wheel_condition
        self.previous_position = self.pos
        self.target_speed = 0.0
        self.current_speed = 0.0

        observation = build_observation(self)
        decision = (
            self.strategy.choose_next(self, observation)
            if self.strategy is not None
            else None
        )

        self._note_shelter(decision)
        self._note_away(decision)
        if self._note_charging(decision):
            self._charge_step()
            return
        moved = False
        if decision is not None and decision.next_position is not None:
            moved = self._execute_move(decision)
            if not moved:
                self.mission_status = "blocked"
                self.status_reason = decision.reason
                self.last_action_reason = decision.reason
        else:
            if decision is not None and decision.status in {
                "goal_reached",
                "exploration_complete",
                "no_path",
                "blocked",
            }:
                self.mission_status = decision.status
                self.status_reason = decision.reason
            elif decision is not None and decision.status in {"waiting", "turning"}:
                # Standing still on purpose (waiting for the swarm, or
                # turning the cameras to a neighbour not seen yet).
                if decision.face is not None and decision.face != self.pos:
                    self._face(self.pos, decision.face)
                    self.turns += 1
                self.mission_status = "active"
                self.status_reason = decision.reason
            elif self.target is not None and self.pos == self.target:
                self.mission_status = "goal_reached"
                self.status_reason = "target reached"
            else:
                self.mission_status = "no_path"
                self.status_reason = "strategy returned no move"
            self.last_action_reason = self.status_reason or ""
            self._update_exposure(self.current_terrain_type, moved=False)

        self._apply_environment_hazards()
        reading = self.update_homeostat(
            delta_battery=max(0.0, self.battery_prev - self.battery),
            target_speed=self.target_speed,
            current_speed=self.current_speed,
            hull_condition=self.hull_condition,
            wheel_condition=self.wheel_condition,
            current_slope=self.current_slope,
            hull_damage=max(0.0, self.hull_prev - self.hull_condition),
            wheel_damage=max(0.0, self.wheel_prev - self.wheel_condition),
        )
        self._feel(reading)
        self._check_destruction()
        self._update_mission_status()

        if (
            self.mission_mode == "exploration"
            and self.mission_status == "active"
        ):
            _, discovered = self.model.coverage()
            if (
                discovered >= self.coverage_target
                or self.model.step_count >= self.exploration_budget
            ):
                self.mission_status = "exploration_complete"
                self.status_reason = "exploration budget/coverage reached"

    def _execute_move(self, decision: NavigationDecision) -> bool:
        next_position = decision.next_position
        if next_position is None or not self._is_valid_move(next_position):
            self.blocked_moves += 1
            return False
        if decision.status == "forced_fear_visit":
            self.forced_fear_entries += 1

        old_position = self.pos
        self.target_speed = self.base_speed
        self.current_speed = self.base_speed
        self.model.grid.move_agent(self, next_position)
        self._face(old_position, next_position)
        self.path.append(next_position)
        self.visited.add(next_position)
        self.moves += 1
        self.last_action_reason = decision.reason

        terrain = self.model.terrain_at(next_position)
        if terrain is None:  # pragma: no cover - defensive
            self.is_destroyed = True
            self.mission_status = "destroyed"
            return False

        self.current_terrain_type = terrain.terrain_type
        self._update_exposure(terrain.terrain_type, moved=True)

        before = (
            self.battery,
            self.hull_condition,
            self.wheel_condition,
            self.current_speed,
            self.vision_range,
        )
        terrain.apply_effect(self)
        self.last_effect = {
            "terrain": terrain.terrain_type.value,
            "battery_delta": self.battery - before[0],
            "hull_delta": self.hull_condition - before[1],
            "wheel_delta": self.wheel_condition - before[2],
            "speed_delta": self.current_speed - before[3],
            "vision_before": before[4],
            "vision_after": self.vision_range,
        }

        if self.is_digging:
            self.stuck_events += 1
            self.model.record_event(
                "stuck", rover_id=self.unique_id, position=self.pos
            )

        if terrain.terrain_type == TerrainType.BOULDERS:
            self.collisions += 1
        if self.is_overturned and not self._overturn_counted:
            self._overturn_counted = True
            self.overturns += 1
            config = self.model.config
            recovers = float(self.model.rng.random()) < float(
                config.overturn_recovery_probability
            )
            self.recovery_steps_left = (
                int(config.overturn_recovery_steps) if recovers else 0
            )
            self.model.record_event(
                "overturned", rover_id=self.unique_id, position=self.pos
            )
            if self.recovery_steps_left <= 0:
                self.mission_status = "overturned"
                self.status_reason = "overturned - rover broken"
                self.loss_cause = "overturned"

        signature = self.look_at(next_position)
        if self.fear_intensity(signature) > 0.0:
            self.fear_entries += 1

        if self.target is not None and self.pos == self.target:
            self.mission_status = "goal_reached"
            self.status_reason = "target reached"
            self._send_goal_event()
        return True

    def _is_valid_move(self, position: Position) -> bool:
        if not self.model.is_in_bounds(position):
            return False
        terrain = self.model.terrain_at(position)
        if terrain is None or not terrain.traversable:
            return False
        # The gap between two boulders is narrower than the rover.
        if self.pos is not None and squeezed(self.pos, position, self.model.is_boulder):
            return False
        return not (
            self.model.rover_at(position, exclude_id=self.unique_id) is not None
            and not self.model.config.allow_rover_overlap
        )

    @staticmethod
    def _direction_from_step(old: Position, new: Position) -> Position:
        return (new[0] - old[0], new[1] - old[1])

    def _face(self, old: Position, new: Position) -> None:
        """Point the rover (and its cameras) from ``old`` towards ``new``.

        The P3-AT is skid-steered: turning makes its wheels skid sideways,
        which costs friction work (Wang et al. 2015, ICR coefficient 1.47
        when turning in place). The turn is charged in battery.
        """

        new_cube = hex_vector(old, new)
        self._charge_turn(self.heading_cube, new_cube)
        self.heading = self._direction_from_step(old, new)
        self.heading_cube = new_cube

    def _charge_turn(
        self, old_cube: tuple[int, int, int], new_cube: tuple[int, int, int]
    ) -> None:
        config = self.model.config
        if not getattr(config, "traction_model", False) or old_cube == new_cube:
            return
        a = self._hex_to_pixel(old_cube)
        b = self._hex_to_pixel(new_cube)
        if a == (0.0, 0.0) or b == (0.0, 0.0):
            return
        angle = abs(math.atan2(a[0] * b[1] - a[1] * b[0], a[0] * b[0] + a[1] * b[1]))
        cost = float(config.flat_drain) * turn_energy_factor(
            angle, float(getattr(self.model, "cell_m", config.resolved_cell_m))
        )
        self.battery = clamp(self.battery - cost, 0.0, 100.0)
        self.turn_energy += cost

    def is_facing(self, position: Position) -> bool:
        return hex_vector(self.pos, position) == self.heading_cube

    def _update_exposure(
        self, terrain_type: TerrainType | None, *, moved: bool
    ) -> None:
        if terrain_type == TerrainType.DEEP_SHADOW:
            if moved:
                self.shadow_exposure_time += 1
            self.dust_exposure_time = 0
            if self.vision_range != self.base_vision_range:
                self.vision_range = self.base_vision_range
        elif terrain_type == TerrainType.DUST_STORM:
            if moved:
                self.dust_exposure_time += 1
            self.shadow_exposure_time = 0
        else:
            self.shadow_exposure_time = 0
            self.dust_exposure_time = 0
            self.vision_range = self.base_vision_range

    def _remember_circumstances(self) -> None:
        signature = self.current_signature()
        if signature is not None:
            self.short_term_memory.append((self.pos, signature))
            self.exposures[signature] += 1
            # Only a changed sky is a circumstance; the usual sky is the
            # habituated background and is never conditioned.
            self.sky_memory.append(self.sky_reading if self.sky_changed else None)

    def read_sky(self) -> RGB | None:
        """One camera reading of the sky (None when the sky never changes).

        The noise comes from the events' own stream (``sky_rng``), so turning
        meteors on leaves the terrain camera readings unchanged.
        """

        environment = getattr(self.model, "environment", None)
        if environment is None or not self.model.sky_enabled:
            return None
        sigma = float(self.model.config.rgb_noise_sigma)
        signature = self.model.sky_signature()
        if sigma <= 0:
            return signature
        rng = environment.sky_rng
        values = [
            int(clamp(channel + float(rng.normal(0.0, sigma)), 0, 255))
            for channel in signature
        ]
        return (values[0], values[1], values[2])

    def _sense_sky(self) -> None:
        """Read the sky and tell whether it differs from the usual sky."""

        reading = self.read_sky()
        self.sky_reading = reading
        environment = getattr(self.model, "environment", None)
        # Meteors falling where they can hit the rover (the zone plus the
        # splash radius); a shower elsewhere on the map is not its danger.
        in_reach = self._meteors_in_reach()
        if environment is not None and environment.shower_active:
            if in_reach:
                self._shower_alert_event = int(environment.event_id)
            # Kept until this shower ends: a rover that got out of reach on
            # its way to a shelter must not turn back into the zone.
            self.sees_shower = self._shower_alert_event == int(environment.event_id)
        else:
            self._shower_alert_event = None
            self.sees_shower = False
        # Lightning within reach (the zone plus the reach of the ground
        # current), kept until the storm ends, as the meteors.
        storm = getattr(self.model, "storm", None)
        if storm is not None and storm.enabled and storm.active:
            if storm.danger_in_reach(self.pos):
                self._storm_alert_event = int(storm.event_id)
            self.sees_storm = self._storm_alert_event == int(storm.event_id)
        else:
            self._storm_alert_event = None
            self.sees_storm = False
        if reading is None:
            self.sky_changed = False
            return
        # Recognition tolerance plus three noise deviations per channel (the
        # same margin the config demands between the sign and any terrain):
        # camera noise alone never makes the usual sky look changed.
        config = self.model.config
        margin = float(config.sky_margin)
        self.sky_changed = (
            self.sky_baseline is not None
            and rgb_distance(reading, self.sky_baseline) > margin
        )
        if not self.sky_changed:
            sums = self._sky_sums
            sums[0] += 1
            for index in range(3):
                sums[index + 1] += reading[index]
            self.sky_baseline = (
                round(sums[1] / sums[0]),
                round(sums[2] / sums[0]),
                round(sums[3] / sums[0]),
            )

    def _sense_ground(self) -> None:
        """Feel the ground signals (the tremor, the tilt of the edge) and the
        ground dangers within reach.

        The inertial sensors feel the tremor near the foot of a wall before
        and while rocks fall, and the tilt and cracking of an edge before it
        breaks off. The rover knows what it feels, not the phase of the events.
        """

        model = self.model
        rockfall = getattr(model, "rockfall", None)
        collapse = getattr(model, "collapse", None)
        position = self.pos
        self.ground_cues["tremor"].felt = bool(
            rockfall is not None and rockfall.enabled and rockfall.signal_at(position)
        )
        self.ground_cues["tilt"].felt = bool(
            collapse is not None and collapse.enabled and collapse.signal_at(position)
        )
        if rockfall is not None and rockfall.enabled and rockfall.active:
            if rockfall.danger_in_reach(position):
                self._rockfall_alert_event = int(rockfall.event_id)
            # Kept until the rockfall ends, so a rover that got out of reach
            # does not turn back under the wall.
            self.sees_rockfall = self._rockfall_alert_event == int(rockfall.event_id)
        else:
            self._rockfall_alert_event = None
            self.sees_rockfall = False
        self.feels_collapse = bool(
            collapse is not None and collapse.enabled and collapse.danger_in_reach(position)
        )

    def _caught_by_collapse(self) -> bool:
        """The edge under the rover breaks off in this step."""

        collapse = getattr(self.model, "collapse", None)
        return bool(collapse is not None and collapse.enabled and collapse.falls_at(self.pos))

    def _meteors_in_reach(self) -> bool:
        """Meteors fall where they can hit the rover now (zone + splash)."""

        environment = getattr(self.model, "environment", None)
        return bool(
            environment is not None
            and environment.shower_active
            and self.pos is not None
            and environment.in_zone(
                self.pos, margin=int(self.model.config.meteor.impact_radius)
            )
        )

    def _feel(self, reading: HomeostatReading) -> None:
        """Account one homeostat reading and let the anxiety react to it."""

        self.stress_sum += self.stress_level
        self.stress_samples += 1
        if reading.critical:
            self.critical_events += 1
        self._handle_anxiety(reading)
        self._update_cue_trial()
        self._update_ground_trials()

    def _chronic_alarm(self, signature: RGB, stress: float) -> bool:
        """Add up sub-threshold stress per terrain; True at the alarm level."""

        homeostat = self.model.config.homeostat
        # Leaky accumulator: old sums fade every step, so only a sustained
        # loss reaches the alarm, not occasional mild ones over the mission.
        retention = float(homeostat.chronic_retention)
        if retention < 1.0:
            for known in self.chronic_stress:
                self.chronic_stress[known] *= retention
        limit = float(homeostat.chronic_alarm)
        excess = stress - float(homeostat.chronic_rest)
        if limit <= 0 or excess <= 0:
            return False
        tolerance = float(self.model.config.fear_rgb_tolerance)
        key = next(
            (
                known
                for known in self.chronic_stress
                if rgb_distance(known, signature) <= tolerance
            ),
            signature,
        )
        total = self.chronic_stress.get(key, 0.0) + excess
        if total >= limit:
            self.chronic_stress[key] = 0.0
            return True
        self.chronic_stress[key] = total
        return False

    def _handle_anxiety(self, reading: HomeostatReading) -> None:
        self._remember_circumstances()
        homeostat = self.model.config.homeostat
        if homeostat.imprint_on_instantaneous:
            # Acute event (or accumulated stress): imprint the cell the rover
            # stands on, unless this terrain is already strongly feared
            # (avoids imprinting every step).
            if self.sky_fear_enabled:
                signature = self.current_signature()
                alarm = reading.critical
                intensity = self._acute_intensity(reading)
                # Contingency for the terrain too: an alarm caused by a hit of
                # a hazard (a meteor, lightning, rocks, a fall with the edge)
                # says nothing about the ground (usually the safe regolith of
                # a shelter or of the plateau), so it is not imprinted on it.
                if self._hit_by_hazard_now() or not self.terrain_fear_enabled:
                    signature = None
                if not alarm and signature is not None:
                    # Only real losses add up (battery, slip, damage), not
                    # the slope term, which is a warning and not a loss.
                    losses = (
                        reading.instantaneous
                        - reading.components.get("slope", 0.0)
                        - reading.components.get("conditioned", 0.0)
                    )
                    alarm = self._chronic_alarm(signature, losses)
                    self.chronic_imprints += int(alarm)
                    if homeostat.graded_fear:
                        intensity = float(homeostat.chronic_intensity)
                if (
                    alarm
                    and signature is not None
                    and self.fear_intensity(signature) < homeostat.reimprint_below
                ):
                    self._imprint(signature, intensity)
                if alarm:
                    self._imprint_sky(intensity)
                    self._imprint_ground(intensity)
            self.stress_armed = self.stress_level < (
                homeostat.s_crit * homeostat.rearm_factor
            )
            return

        if reading.critical and self.stress_armed:
            if self.sky_fear_enabled:
                signature = self.current_signature()
                if self._hit_by_hazard_now() or not self.terrain_fear_enabled:
                    signature = None  # a hazard hit says nothing about the ground
                if signature is not None:
                    self.learn_fear(
                        signature,
                        intensity=1.0,
                        source="self",
                        source_position=self.pos,
                    )
                    self.model.record_event(
                        "fear_imprint",
                        rover_id=self.unique_id,
                        position=self.pos,
                        signature=signature,
                    )
                    if self.navigation_mode == "swarm_emotional":
                        self.broadcast_danger(signature, self.pos)
                self._imprint_sky(1.0)
                self._imprint_ground(1.0)
            self.stress_armed = False
        elif self.stress_level < (
            self.model.config.homeostat.s_crit
            * self.model.config.homeostat.rearm_factor
        ):
            self.stress_armed = True

    def _sky_calls_for_shelter(self) -> bool:
        """The strategy would send the rover to a known shelter now (a feared
        sky sign or the danger it warned of): that comes before solar charging.
        With no shelter in reach the rover charges as usual."""

        if not self.sees_sky_danger and not self.sky_changed:
            return False
        takes_shelter = getattr(self.strategy, "takes_shelter", None)
        if takes_shelter is None or not takes_shelter(self):
            return False
        # Stop charging, so it starts again from solar_charge_start later.
        self.charging = False
        return True

    def _ground_calls_away(self) -> bool:
        """The strategy would take the rover away from the steep walls now
        (a feared ground signal or the danger it warned of)."""

        if not (
            self.sees_rockfall
            or self.feels_collapse
            or any(cue.felt for cue in self.ground_cues.values())
        ):
            return False
        takes_away = getattr(self.strategy, "takes_away", None)
        if takes_away is None or not takes_away(self):
            return False
        self.charging = False
        return True

    def _hazard_calls(self) -> bool:
        """A hazard reaction comes before solar charging."""

        return self._ground_calls_away() or self._sky_calls_for_shelter()

    def _should_charge(self) -> bool:
        """Charge here now: go on charging, or start in the sun.

        Near a dust storm the panels give little current. Whether the rover
        charges there at all, and up to which level, depends on the way to a
        better place, so the strategy decides (src/navigation/energy.py).
        """

        config = self.model.config
        terrain = self.current_terrain
        on_safe_ground = (
            terrain is not None
            and terrain.terrain_type == TerrainType.SAFE_REGOLITH
        )
        if not config.solar_charging or config.solar_charge_rate <= 0 or not on_safe_ground:
            self.charging = False
            return False
        if self.charging:
            self.charging = self.battery < self.charge_until
            return self.charging
        if self.battery >= config.solar_charge_start or self.model.dust_shaded(self.pos):
            return False
        self.charge_until = float(config.solar_charge_stop)
        return True

    def _note_charging(self, decision: NavigationDecision | None) -> bool:
        """Book-keeping of the way to a charging place chosen by the strategy;
        True when the decision is to charge here, in the shade of a storm."""

        meta = decision.metadata if decision is not None else {}
        if meta.get("to_sun"):
            self.charging_trip = "sun"
        elif meta.get("to_shade"):
            self.charging_trip = "shade"
        else:
            self.charging_trip = None
        if decision is None or decision.status != "charging":
            return False
        self.charge_until = float(meta["charge_until"])
        return True

    def _charge_step(self) -> None:
        """Stand still on safe ground and recharge from the solar panels.

        The rover does not want to move (target speed 0), so the homeostat
        sees no slip and no battery drop and stress decays while resting.
        """

        config = self.model.config
        self.charging = True
        self.battery_prev = self.battery
        self.hull_prev = self.hull_condition
        self.wheel_prev = self.wheel_condition
        self.previous_position = self.pos
        self.target_speed = 0.0
        self.current_speed = 0.0
        shaded = self.model.dust_shaded(self.pos)
        rate = float(config.solar_charge_rate)
        if shaded:
            rate *= float(config.dust_solar_fraction)
            self.dust_shaded_charging_steps += 1
        self.battery = min(self.charge_until, self.battery + rate)
        self.energy_charged += self.battery - self.battery_prev
        self.charging_steps += 1
        self.last_action_reason = (
            "charging from solar panels (dust storm nearby)"
            if shaded
            else "charging from solar panels"
        )

        self._apply_environment_hazards()
        reading = self.update_homeostat(
            delta_battery=self._hazard_battery_loss,
            target_speed=0.0,
            current_speed=0.0,
            hull_condition=self.hull_condition,
            wheel_condition=self.wheel_condition,
            current_slope=self.current_slope,
            hull_damage=max(0.0, self.hull_prev - self.hull_condition),
        )
        self._feel(reading)
        self._check_destruction()
        if self.is_destroyed:
            self.charging = False
            return

        if self.battery >= self.charge_until:
            self.charging = False
            self.mission_status = "active"
            self.status_reason = (
                "charged enough to leave the dust shade" if shaded else "battery charged"
            )
            self.model.record_event(
                "charged", rover_id=self.unique_id, position=self.pos
            )
        else:
            self.mission_status = "charging"
            self.status_reason = "charging from solar panels"

    def _recovery_step(self) -> None:
        """Spend one step getting back on the wheels after an overturn.

        The rover stays in place: it wants to drive (target speed) but cannot
        (current speed 0), drains battery and still stands on the slope, so
        the homeostat keeps rising and can imprint fear of this terrain.
        """

        self.battery_prev = self.battery
        self.hull_prev = self.hull_condition
        self.wheel_prev = self.wheel_condition
        self.previous_position = self.pos
        self.target_speed = self.base_speed
        self.current_speed = 0.0
        self.battery = clamp(
            self.battery - float(self.model.config.overturn_recovery_battery),
            0.0,
            100.0,
        )
        self.recovery_steps_left -= 1
        self.last_action_reason = "recovering after overturn"

        self._apply_environment_hazards()
        reading = self.update_homeostat(
            delta_battery=max(0.0, self.battery_prev - self.battery),
            target_speed=self.target_speed,
            current_speed=self.current_speed,
            hull_condition=self.hull_condition,
            wheel_condition=self.wheel_condition,
            current_slope=self.current_slope,
            hull_damage=max(0.0, self.hull_prev - self.hull_condition),
        )
        self._feel(reading)
        self._check_destruction()

        if not self.is_destroyed and self.recovery_steps_left <= 0:
            self.is_overturned = False
            self._overturn_counted = False
            self.recoveries += 1
            self.mission_status = "active"
            self.status_reason = "recovered after overturn"
            self.model.record_event(
                "recovered", rover_id=self.unique_id, position=self.pos
            )
        else:
            self._update_mission_status()

    def _fall_step(self) -> None:
        """The edge under the rover broke off: it slides down with it and
        overturns before it can do anything (only the tilt felt before
        could have warned)."""

        model = self.model
        config = model.config
        collapse = model.collapse
        self.battery_prev = self.battery
        self.hull_prev = self.hull_condition
        self.wheel_prev = self.wheel_condition
        self.previous_position = self.pos
        self.target_speed = self.base_speed
        self.current_speed = 0.0
        self.charging = False
        self.is_digging = False
        self.dig_steps = 0
        hull = float(config.collapse.fall_hull_damage)
        wheels = float(config.collapse.fall_wheel_damage)
        self.hull_condition = clamp(self.hull_condition - hull, 0.0, 100.0)
        self.wheel_condition = clamp(self.wheel_condition - wheels, 0.0, 100.0)
        stats = self.hazard_stats["collapse"]
        stats["falls"] += 1
        stats["hits"] += 1
        stats["direct_hits"] += 1
        stats["damage"] += (self.hull_prev - self.hull_condition) + (
            self.wheel_prev - self.wheel_condition
        )
        self._note_hit("collapse")
        trial = self.ground_cues["tilt"].trial
        if trial is not None:
            trial["hit"] = True
        self.current_terrain_type = (
            self.current_terrain.terrain_type if self.current_terrain is not None else None
        )
        self.last_action_reason = "fell with the collapsing edge"
        model.record_event(
            "collapse_fall", rover_id=self.unique_id, position=self.pos, damage=hull + wheels
        )
        # Overturned as after a slope: it gets up with the same chance (drawn
        # from the collapse stream, so the rovers' own stream is untouched).
        self.is_overturned = True
        self._overturn_counted = True
        self.overturns += 1
        recovers = float(collapse.rng.random()) < float(config.overturn_recovery_probability)
        self.recovery_steps_left = int(config.overturn_recovery_steps) if recovers else 0
        model.record_event("overturned", rover_id=self.unique_id, position=self.pos)
        if self.recovery_steps_left <= 0:
            self.mission_status = "overturned"
            self.status_reason = "fell with a collapsing edge - rover broken"
            self.loss_cause = "collapse"
        reading = self.update_homeostat(
            delta_battery=0.0,
            target_speed=self.target_speed,
            current_speed=self.current_speed,
            hull_condition=self.hull_condition,
            wheel_condition=self.wheel_condition,
            current_slope=self.current_slope,
            hull_damage=max(0.0, self.hull_prev - self.hull_condition),
            wheel_damage=max(0.0, self.wheel_prev - self.wheel_condition),
        )
        self._feel(reading)
        self._check_destruction()
        self._update_mission_status()

    def _note_shelter(self, decision: NavigationDecision | None) -> None:
        """Book-keeping of the shelter reaction chosen by the strategy.

        ``no_shelter`` in the metadata: the sky called for a shelter, none is
        known within reach and the rover goes on with its mission.
        """

        sheltering = bool(decision is not None and decision.metadata.get("shelter"))
        if sheltering:
            self.shelter_steps += 1
            sky = self.model.sky_event()
            if sky.cs_active and sky.false_alarm:
                self.false_alarm_shelter_steps += 1
            if not self.sheltering:
                if sky.cs_active and not self.sees_sky_danger:
                    self.signal_reactions[sky.NAME] = self.signal_reactions.get(sky.NAME, 0) + 1
                self.model.record_event(
                    "shelter_sought",
                    rover_id=self.unique_id,
                    position=self.pos,
                    reason=decision.reason,
                    cue_fear=self.cue_fear(),
                )
        self.sheltering = sheltering
        if sheltering:
            meta = decision.metadata  # type: ignore[union-attr]
            self.shelter_target = (int(meta["shelter_x"]), int(meta["shelter_y"]))
            at_target = self.pos is not None and tuple(self.pos) == self.shelter_target
            self.shelter_state = "in_shelter" if at_target else "seeking"
        else:
            self.shelter_target = None
            no_shelter = decision is not None and decision.metadata.get("no_shelter")
            self.shelter_state = "no_shelter" if no_shelter else None

    def _note_away(self, decision: NavigationDecision | None) -> None:
        """Book-keeping of getting away from the steep walls."""

        away = bool(decision is not None and decision.metadata.get("away"))
        if away:
            self.away_steps += 1
            if any(
                self.model.hazards[cue.hazard].cs_active
                and self.model.hazards[cue.hazard].false_alarm
                for cue in self.ground_cues.values()
                if cue.felt
            ):
                self.false_alarm_away_steps += 1
            if self.away_state is None:
                if not (self.sees_rockfall or self.feels_collapse):
                    for cue in self.ground_cues.values():
                        if cue.felt and self.model.hazards[cue.hazard].cs_active:
                            self.signal_reactions[cue.hazard] += 1
                            break
                self.model.record_event(
                    "away_sought",
                    rover_id=self.unique_id,
                    position=self.pos,
                    reason=decision.reason,  # type: ignore[union-attr]
                    ground_fear=self.ground_cue_fear(),
                )
            meta = decision.metadata  # type: ignore[union-attr]
            self.away_target = (int(meta["away_x"]), int(meta["away_y"]))
            at_target = self.pos is not None and tuple(self.pos) == self.away_target
            self.away_state = "away" if at_target else "seeking"
        else:
            self.away_target = None
            self.away_state = None

    def _apply_environment_hazards(self) -> None:
        """Take the damage of this step's hazards.

        Called in every kind of step (driving, charging, digging, recovering)
        after the terrain effect and before the homeostat update, so the
        damage reaches the homeostat like any other damage. ``hull_prev`` /
        ``wheel_prev`` hold the condition at the start of the step. Meteors
        hit the rover where it is after its move; lightning and rocks hit it
        where it stood when they came, at the start of the step.
        """

        self._hazard_battery_loss = 0.0
        if self.pos is None:
            return
        environment = getattr(self.model, "environment", None)
        if environment is not None and environment.enabled:
            self._apply_meteors(environment)
        storm = getattr(self.model, "storm", None)
        if storm is not None and storm.enabled:
            self._apply_lightning(storm)
        rockfall = getattr(self.model, "rockfall", None)
        if rockfall is not None and rockfall.enabled:
            self._apply_rocks(rockfall)

    def _hit_by_hazard_now(self) -> bool:
        """A hazard (meteor, lightning, rocks, a collapsing edge) hit the
        rover in this step."""

        step = int(self.model.step_count)
        return step in (self.last_meteor_hit_step, self.last_hazard_hit_step)

    def _note_hit(self, kind: str) -> None:
        step = int(self.model.step_count)
        self.last_hazard_hit_step = step
        self.last_hazard_kind = kind
        self.hazard_hit_steps[kind] = step

    def _apply_lightning(self, storm) -> None:
        """Lightning strikes of this step: a direct hit when one came down on
        the rover's cell (it drew it, standing in the open), the ground
        current of strikes nearby."""

        config = self.model.config.storm
        start = tuple(self.previous_position or self.pos)
        sheltered = is_shelter(self.model, start)
        stats = self.hazard_stats["storm"]
        if storm.strikes_this_step:
            hull = battery = 0.0
            hits = direct = 0
            for strike in storm.strikes_this_step:
                distance = hex_distance(start, strike.position)
                lost_hull, lost_battery = config.damage(distance)
                if lost_hull <= 0.0 and lost_battery <= 0.0:
                    continue
                hits += 1
                direct += int(distance == 0)
                hull += lost_hull
                battery += lost_battery
            if hits:
                if sheltered:
                    hull *= 1.0 - float(config.shelter_protection)
                    battery *= 1.0 - float(config.shelter_protection)
                before = self.battery
                self.hull_condition = clamp(self.hull_condition - hull, 0.0, 100.0)
                self.battery = clamp(self.battery - battery, 0.0, 100.0)
                self._hazard_battery_loss += before - self.battery
                stats["hits"] += hits
                stats["direct_hits"] += direct
                stats["damage"] += hull + (before - self.battery)
                self.last_sky_hit_step = int(self.model.step_count)
                self._note_hit("storm")
                if self._cue_trial is not None:
                    self._cue_trial["hit"] = True
                self.model.record_event(
                    "lightning_hit",
                    rover_id=self.unique_id,
                    position=start,
                    hull=hull,
                    battery=before - self.battery,
                    direct=direct,
                    sheltered=sheltered,
                )
        if storm.danger_in_reach(start) and not sheltered:
            stats["exposed_steps"] += 1

    def _apply_rocks(self, rockfall) -> None:
        """Rocks of this step: on the rover's cell or next to it."""

        start = tuple(self.previous_position or self.pos)
        stats = self.hazard_stats["rockfall"]
        if rockfall.rocks_this_step:
            damage = 0.0
            hits = direct = 0
            for hit in rockfall.rocks_this_step:
                distance = hex_distance(start, hit.position)
                lost = rockfall.damage(distance)
                if lost <= 0.0:
                    continue
                hits += 1
                direct += int(distance == 0)
                damage += lost
            if hits:
                self.hull_condition = clamp(self.hull_condition - damage, 0.0, 100.0)
                stats["hits"] += hits
                stats["direct_hits"] += direct
                stats["damage"] += damage
                self._note_hit("rockfall")
                trial = self.ground_cues["tremor"].trial
                if trial is not None:
                    trial["hit"] = True
                self.model.record_event(
                    "rock_hit",
                    rover_id=self.unique_id,
                    position=start,
                    damage=damage,
                    direct=direct,
                )
        if rockfall.danger_in_reach(start):
            stats["exposed_steps"] += 1

    def _apply_meteors(self, environment) -> None:
        config = self.model.config.meteor
        if environment.impacts_this_step:
            distances = [
                hex_distance(self.pos, impact.position)
                for impact in environment.impacts_this_step
            ]
            hits = [d for d in distances if d <= int(config.impact_radius)]
            if hits:
                damage = sum(config.hull_damage(distance) for distance in hits)
                sheltered = is_shelter(self.model, self.pos)
                if sheltered:
                    damage *= 1.0 - float(config.shelter_protection)
                self.hull_condition = clamp(self.hull_condition - damage, 0.0, 100.0)
                self.meteor_hits += len(hits)
                self.central_meteor_hits += hits.count(0)
                self.meteor_damage += damage
                self.last_meteor_hit_step = int(self.model.step_count)
                self.last_sky_hit_step = self.last_meteor_hit_step
                self._note_hit("meteor")
                if self._cue_trial is not None:
                    self._cue_trial["hit"] = True
                self.model.record_event(
                    "meteor_hit",
                    rover_id=self.unique_id,
                    position=self.pos,
                    damage=damage,
                    distance=min(hits),
                    sheltered=sheltered,
                )
        if self._meteors_in_reach() and not is_shelter(self.model, self.pos):
            # Where the rover is after its move (where the impacts hit it).
            self.exposed_shower_steps += 1
        if environment.shower_active:
            self.damage_during_shower += max(
                0.0, self.hull_prev - self.hull_condition
            ) + max(0.0, self.wheel_prev - self.wheel_condition)

    def _acute_intensity(self, reading: HomeostatReading) -> float:
        """Imprint intensity of an acute (or slip) alarm.

        Graded fear: the bigger the stress, the stronger the fear, from
        ``acute_min_intensity`` at the threshold up to 1 at
        ``fear_full_stress``. Without grading every imprint is 1.0.
        """

        homeostat = self.model.config.homeostat
        if not homeostat.graded_fear:
            return 1.0
        # The stress the sky sign adds is not damage: it never grades a fear.
        core = reading.instantaneous - reading.components.get("conditioned", 0.0)
        return clamp(
            core / float(homeostat.fear_full_stress),
            float(homeostat.acute_min_intensity),
            1.0,
        )

    def _imprint(self, signature: RGB, intensity: float = 1.0) -> None:
        self.learn_fear(
            signature, intensity=intensity, source="self", source_position=self.pos
        )
        self.model.record_event(
            "fear_imprint",
            rover_id=self.unique_id,
            position=self.pos,
            signature=signature,
        )
        if self.navigation_mode == "swarm_emotional":
            self.broadcast_danger(signature, self.pos)
        self._imprint_context(signature, intensity)

    def _imprint_context(self, signature: RGB, strength: float = 1.0) -> None:
        """Associate the circumstances that preceded the alarm.

        Everything in short-term memory before the current cell is imprinted
        with ``context_imprint_weight`` times the strength of the main imprint,
        weakened for familiar terrain (latent inhibition), so the rover avoids
        also what led to the danger.
        """

        config = self.model.config
        weight = float(config.context_imprint_weight) * float(strength)
        if weight <= 0:
            return
        tolerance = float(config.fear_rgb_tolerance)
        done: list[RGB] = []
        for position, context in list(self.short_term_memory)[:-1]:
            if rgb_distance(context, signature) <= tolerance:
                continue
            if any(rgb_distance(context, other) <= tolerance for other in done):
                continue
            done.append(context)
            # Readings of one terrain differ slightly (camera noise).
            exposures = sum(
                count
                for seen, count in self.exposures.items()
                if rgb_distance(seen, context) <= tolerance
            )
            intensity = weight * math.exp(-exposures / float(config.habituation_steps))
            if intensity < config.min_context_intensity:
                continue
            if self.fear_intensity(context) >= intensity:
                continue
            self.learn_fear(
                context, intensity=intensity, source="context", source_position=position
            )
            self.context_imprints += 1

    def _dig_step(self) -> None:
        """Wheels spin in loose sand: the rover drives but does not move.

        After ``sand_stuck_min_steps`` the rover gets out with a chance that
        falls with wheel wear, and at the latest after ``sand_stuck_max_steps``.
        """

        config = self.model.config
        self.battery_prev = self.battery
        self.hull_prev = self.hull_condition
        self.wheel_prev = self.wheel_condition
        self.previous_position = self.pos
        self.target_speed = self.base_speed
        self.current_speed = 0.0
        self.battery = clamp(
            self.battery - float(config.sand_stuck_battery), 0.0, 100.0
        )
        self.wheel_condition = clamp(
            self.wheel_condition - float(config.sand_stuck_wheel_wear), 0.0, 100.0
        )
        self.dig_steps += 1
        self.last_action_reason = "stuck in loose sand, digging out"

        self._apply_environment_hazards()
        reading = self.update_homeostat(
            delta_battery=max(0.0, self.battery_prev - self.battery),
            target_speed=self.target_speed,
            current_speed=self.current_speed,
            hull_condition=self.hull_condition,
            wheel_condition=self.wheel_condition,
            current_slope=self.current_slope,
            hull_damage=max(0.0, self.hull_prev - self.hull_condition),
            wheel_damage=max(0.0, self.wheel_prev - self.wheel_condition),
        )
        self._feel(reading)
        self._check_destruction()

        if self.is_destroyed:
            return
        escape_chance = float(config.sand_escape_probability) * (
            self.wheel_condition / 100.0
        )
        if self.dig_steps >= int(config.sand_stuck_max_steps) or (
            self.dig_steps >= int(config.sand_stuck_min_steps)
            and float(self.model.rng.random()) < escape_chance
        ):
            self.is_digging = False
            self.dig_steps = 0
            self.mission_status = "active"
            self.status_reason = "dug out of the sand"
            self.model.record_event(
                "dug_out", rover_id=self.unique_id, position=self.pos
            )
        else:
            self.mission_status = "digging_out"

    def _check_destruction(self) -> None:
        if (
            self.battery <= 0.0
            or self.hull_condition <= 0.0
            or self.wheel_condition <= 0.0
        ):
            self.is_destroyed = True
            self.mission_status = "destroyed"
            step = int(self.model.step_count)
            hits = {kind for kind, hit_step in self.hazard_hit_steps.items() if hit_step == step}
            if self.hull_condition <= 0.0:
                hit = self.last_meteor_hit_step == step
                if hit:
                    self.loss_cause = "meteor"
                else:
                    cause = next(
                        (kind for kind in ("collapse", "rockfall", "storm") if kind in hits),
                        None,
                    )
                    self.loss_cause = "hull" if cause is None else (
                        "lightning" if cause == "storm" else cause
                    )
            elif self.wheel_condition <= 0.0:
                self.loss_cause = "collapse" if "collapse" in hits else "wheels"
            else:
                self.loss_cause = "lightning" if "storm" in hits else "battery"
            self.status_reason = LOSS_REASONS[self.loss_cause]
            self.model.record_event(
                "destroyed",
                rover_id=self.unique_id,
                position=self.pos,
                cause=self.loss_cause,
            )

    def _update_mission_status(self) -> None:
        if self.is_destroyed:
            self.mission_status = "destroyed"
        elif self.is_overturned:
            self.mission_status = (
                "recovering" if self.recovery_steps_left > 0 else "overturned"
            )
        elif self.is_digging:
            self.mission_status = "digging_out"
        elif self.battery <= 0.0:
            self.mission_status = "destroyed"
        elif self.target is not None and self.pos == self.target:
            self.mission_status = "goal_reached"
            self._send_goal_event()

    def _send_goal_event(self) -> None:
        if not self._goal_event_sent:
            self._goal_event_sent = True
            self.goal_step = int(self.model.step_count)
            self.model.record_event(
                "goal_reached", rover_id=self.unique_id, position=self.pos
            )



__all__ = ["Pioneer3DXAgent"]
