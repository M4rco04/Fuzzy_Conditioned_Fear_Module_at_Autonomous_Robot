/**
 * What the sudden hazards of the simulation do to one rover, told in the
 * hazard panel: its fear of the warning signal (short-term memory, fear
 * memory, response) and a log of the events that concern it.
 *
 * Four hazards (src/environment/events.py), each with its warning signal:
 *   meteor shower  - a sign in the sky,
 *   storm          - a darkened, violet sky, then lightning,
 *   rock avalanche - a tremor of the ground at the foot of a steep wall,
 *   edge collapse  - the rim of a wall tilts and cracks, then breaks off.
 * Only the conditioned fear of a learnt signal sends a rover to the rocks
 * (sky) or away from the wall (ground), until the danger is over. The danger
 * itself only causes damage and stress. Snapshots saved before that rule may
 * still say "unconditioned": flight from the danger itself.
 *
 * Everything comes from the snapshots of the Python simulation
 * (src/agents/rover.py, src/simulation/session.py); these are pure
 * functions, tested without a browser (__tests__/MeteorReport.test.js).
 */

/** Used when a snapshot does not say (ConditionedFearConfig.response_threshold). */
export const DEFAULT_RESPONSE_THRESHOLD = 0.5;
/** Used when a snapshot does not say (ConditionedFearConfig.slowdown_threshold). */
export const DEFAULT_SLOWDOWN_THRESHOLD = 0.25;

/** The hazards, in the order of the panel buttons. */
export const HAZARDS = {
  meteor: { title: "Meteor shower", sky: true, signal: "sign", hits: "meteor_hits" },
  storm: { title: "Storm", sky: true, signal: "dark sky", hits: "lightning_hits" },
  rockfall: { title: "Rock avalanche", sky: false, signal: "tremor", hits: "rock_hits" },
  collapse: { title: "Edge collapse", sky: false, signal: "tilt", hits: "collapse_falls" },
};

const LOSS_TEXT = {
  meteor: "destroyed by a meteorite",
  lightning: "destroyed by lightning",
  rockfall: "crushed by falling rocks",
  collapse: "fell with a collapsing edge",
  hull: "hull broken",
  wheels: "wheels worn out",
  battery: "battery empty",
  overturned: "overturned",
};

const SUMMARY = {
  sky: {
    none: "does not react to the sky",
    unconditioned: "unconditioned fear: flees to the rocks only while the danger falls (sign not learnt)",
    conditioned: "conditioned fear: flees to the rocks only once the sign is learnt",
  },
  ground: {
    none: "does not react to the ground",
    unconditioned: "unconditioned fear: gets away from the wall only while rocks fall or the edge breaks (signal not learnt)",
    conditioned: "conditioned fear: gets away from the wall only once the tremor or the tilt is learnt",
  },
};

// What the danger of each signal is, in the log.
const DANGER = {
  tremor: "rocks",
  tilt: "the edge breaking off",
};

function plural(count, word) {
  return `${count} ${word}${count === 1 ? "" : "s"}`;
}

function cell(position) {
  return Array.isArray(position) ? `(${position[0]}, ${position[1]})` : "";
}

/** "none", "unconditioned" or "conditioned" (older snapshots: "innate"). */
export function responseOf(rover) {
  const value = rover?.hazard_response ?? rover?.sky_response ?? "none";
  return value === "innate" ? "unconditioned" : value;
}

/** States of the four hazards by name (the meteors at the top level). */
export function hazardStates(env) {
  return { meteor: env ?? {}, ...(env?.hazards ?? {}) };
}

/** The signal or the danger of the hazard is on now. */
export function hazardBusy(state) {
  return Boolean(state?.enabled && (state.cs_active || state.active || state.phase === "warning"
    || state.phase === "shower"));
}

/**
 * The hazard the panel tells about: one whose signal or danger is on (the
 * latest one first), else the one that happened last.
 */
export function currentHazard(env) {
  let best = null;
  for (const [name, state] of Object.entries(hazardStates(env))) {
    if (!state?.enabled || !HAZARDS[name]) {
      continue;
    }
    const rank = [hazardBusy(state) ? 1 : 0, Number(state.event_id ?? 0)];
    if (!best || rank[0] > best.rank[0] || (rank[0] === best.rank[0] && rank[1] > best.rank[1])) {
      best = { name, rank };
    }
  }
  return best?.name ?? "meteor";
}

/**
 * Panel view of one rover during the hazards, or null when they are off or
 * the rover is not in the snapshot.
 *
 * @param {object} snapshot Simulation snapshot (src/simulation/session.py).
 * @param {number} roverId Rover shown.
 * @param {string|null} hazard Hazard to tell about (null: the current one).
 */
export function meteorHud(snapshot, roverId, hazard = null) {
  const env = snapshot?.environment ?? {};
  const rover = (snapshot?.rovers ?? []).find((item) => item.rover_id === roverId);
  if (!(env.hazards_enabled ?? env.enabled) || !rover) {
    return null;
  }
  const name = hazard ?? currentHazard(env);
  const info = HAZARDS[name] ?? HAZARDS.meteor;
  const state = hazardStates(env)[name] ?? {};
  const kind = info.sky ? "sky" : "ground";
  const mode = responseOf(rover);
  const threshold = Number(env.response_threshold ?? DEFAULT_RESPONSE_THRESHOLD);
  const association = Number(
    info.sky ? rover.cue_association ?? 0 : rover[`${info.signal}_association`] ?? 0,
  );
  const lost = Boolean(rover.loss_cause) || rover.mission_status === "destroyed";
  return {
    source: "simulation",
    hazard: name,
    title: `${info.title} · rover R${rover.rover_id}`,
    summary: SUMMARY[kind][mode] ?? "",
    memory: shortTermMemory(name, state, rover),
    fear: {
      value: association,
      threshold,
      text: mode === "conditioned"
        ? `${association.toFixed(2)} (acts from ${threshold.toFixed(2)})`
        : "not learnt by this rover",
    },
    response: response(name, state, env, rover, threshold),
    hull: Number(rover.hull_condition ?? 0),
    hits: Number(rover[info.hits] ?? 0),
    outcome: lost
      ? { text: `Rover lost: ${LOSS_TEXT[rover.loss_cause] ?? rover.mission_status}.`, tone: "bad" }
      : null,
  };
}

/** Alias with the newer name. */
export const hazardHud = meteorHud;

function shortTermMemory(name, state, rover) {
  const warning = state.phase === "warning";
  const active = Boolean(state.active) || state.phase === "shower";
  switch (name) {
    case "storm":
      if (warning) {
        return { text: "sky: dark and violet, the sign before lightning", active: true };
      }
      if (active) {
        return rover.sees_storm
          ? { text: "sky: lightning within reach", active: true }
          : { text: "sky: lightning elsewhere on the map", active: false };
      }
      return { text: "sky: as usual", active: false };
    case "rockfall":
      if (active && rover.sees_rockfall) {
        return { text: "ground: rocks falling within reach", active: true };
      }
      if (rover.feels_tremor) {
        return { text: "ground: trembling near a steep wall", active: true };
      }
      return active
        ? { text: "ground: rocks falling elsewhere on the map", active: false }
        : { text: "ground: still", active: false };
    case "collapse":
      if (active && rover.feels_collapse) {
        return { text: "ground: the edge is breaking off", active: true };
      }
      if (rover.feels_tilt) {
        return { text: "ground: the edge tilts and cracks", active: true };
      }
      return { text: "ground: still", active: false };
    default:
      if (warning) {
        return { text: "sky: bluish flashes, the sign before a shower", active: true };
      }
      if (active) {
        return rover.sees_shower
          ? { text: "sky: meteors falling within reach", active: true }
          : { text: "sky: meteors falling elsewhere on the map", active: false };
      }
      return { text: "sky: as usual", active: false };
  }
}

function skyResponse(name, state, env, rover, threshold, mode) {
  if (rover.shelter_state === "seeking") {
    return { text: `drives to the shelter at ${cell(rover.shelter_target)}`, tone: "ok" };
  }
  if (rover.shelter_state === "in_shelter") {
    return { text: "waits in a shelter: the rocks take most of a hit", tone: "ok" };
  }
  if (rover.shelter_state === "no_shelter") {
    return { text: "no shelter known nearby: drives on and looks for one", tone: "warn" };
  }
  const danger = name === "storm" ? "lightning strikes" : "meteors fall";
  if (state.phase === "warning" && mode === "conditioned") {
    const fear = Number(rover.cue_fear ?? 0);
    const slowdown = Number(env.slowdown_threshold ?? DEFAULT_SLOWDOWN_THRESHOLD);
    if (fear >= slowdown) {
      return { text: `fear ${fear.toFixed(2)} below ${threshold.toFixed(2)}: slows down, keeps to known ground`, tone: "warn" };
    }
    return fear > 0
      ? { text: `fear ${fear.toFixed(2)} below ${slowdown.toFixed(2)}: drives on`, tone: "info" }
      : { text: "the sign means nothing yet: drives on", tone: "info" };
  }
  if (rover.sees_shower || rover.sees_storm) {
    if (mode === "conditioned") {
      return { text: "stress only: the sign is not learnt yet, so no flight", tone: "warn" };
    }
  }
  if (state.phase === "warning" && mode === "unconditioned") {
    return { text: `the sign is not learnt: drives on until ${danger}`, tone: "info" };
  }
  if (mode === "none" && hazardBusy(state)) {
    return { text: "drives on: this rover does not react to the sky", tone: "warn" };
  }
  return { text: "carries on with its mission", tone: "info" };
}

function groundResponse(name, state, rover, threshold, mode) {
  if (rover.away_state === "seeking") {
    return { text: `drives away from the wall to ${cell(rover.away_target)}`, tone: "ok" };
  }
  if (rover.away_state === "away") {
    return { text: "holds clear of the steep walls", tone: "ok" };
  }
  const signal = HAZARDS[name].signal;
  const felt = name === "rockfall" ? rover.feels_tremor : rover.feels_tilt;
  const danger = name === "rockfall" ? "rocks fall" : "the edge breaks";
  if (felt && mode === "conditioned") {
    const fear = Number(rover.ground_fear ?? 0);
    return fear > 0
      ? { text: `fear ${fear.toFixed(2)} below ${threshold.toFixed(2)}: drives on`, tone: "info" }
      : { text: `the ${signal} means nothing yet: drives on`, tone: "info" };
  }
  if (felt && mode === "unconditioned") {
    return { text: `the ${signal} is not learnt: stays until ${danger}`, tone: "info" };
  }
  if (mode === "none" && hazardBusy(state)) {
    return { text: "drives on: this rover does not react to the ground", tone: "warn" };
  }
  return { text: "carries on with its mission", tone: "info" };
}

function response(name, state, env, rover, threshold) {
  if (rover.loss_cause || rover.mission_status === "destroyed") {
    return { text: "none: the rover is lost", tone: "bad" };
  }
  const mode = responseOf(rover);
  return HAZARDS[name]?.sky === false
    ? groundResponse(name, state, rover, threshold, mode)
    : skyResponse(name, state, env, rover, threshold, mode);
}

function hitText(event) {
  const damage = Math.round(Number(event.damage ?? 0));
  const distance = Number(event.distance ?? 0);
  if (distance === 0) {
    return event.sheltered
      ? `Direct hit on the shelter: the rocks took most of it, hull −${damage}.`
      : `Direct hit on the rover, hull −${damage}.`;
  }
  const where = `${plural(distance, "cell")} away`;
  return event.sheltered
    ? `Impact ${where}, in a shelter: hull −${damage}.`
    : `Impact ${where}: hull −${damage}.`;
}

function lightningText(event) {
  const hull = Math.round(Number(event.hull ?? 0));
  const battery = Math.round(Number(event.battery ?? 0));
  if (Number(event.direct ?? 0) > 0) {
    return event.sheltered
      ? `Lightning struck the shelter: the rocks took most of it, hull −${hull}.`
      : `Lightning struck the rover: hull −${hull}, battery −${battery}.`;
  }
  return event.sheltered
    ? `Ground current of a strike nearby, in a shelter: hull −${hull}.`
    : `Ground current of a strike nearby: hull −${hull}, battery −${battery}.`;
}

function association(event) {
  return `${Number(event.V_before ?? 0).toFixed(2)} → ${Number(event.V_after ?? 0).toFixed(2)}`;
}

function cueText(event) {
  const values = association(event);
  const signal = event.signal;
  if (signal === "tremor" || signal === "tilt") {
    const danger = DANGER[signal];
    return {
      one_act: `Alarm: the ${signal} in short-term memory is stored as a danger, V ${values}.`,
      paired: `${danger[0].toUpperCase()}${danger.slice(1)} came after the ${signal}: V ${values}.`,
      radio: `A peer reported ${danger} after the ${signal}: V ${values}.`,
    }[event.mode] ?? `Association with the ${signal}: V ${values}.`;
  }
  if (event.hazard === "storm") {
    return {
      one_act: `Alarm: the dark sky in short-term memory is stored as a danger, V ${values}.`,
      paired: `Lightning came after the dark sky: V ${values}.`,
      radio: `A peer reported lightning after the dark sky: V ${values}.`,
    }[event.mode] ?? `Association with the dark sky: V ${values}.`;
  }
  return {
    one_act: `Alarm: the sign in short-term memory is stored as a danger, V ${values}.`,
    paired: `Meteors came after the sign: V ${values}.`,
    radio: `A peer reported meteors after the sign: V ${values}.`,
  }[event.mode] ?? `Association with the sign: V ${values}.`;
}

function extinctionText(event) {
  const values = association(event);
  if (event.signal === "tremor" || event.signal === "tilt") {
    return `The ${event.signal} came without ${DANGER[event.signal]}: V fades ${values}.`;
  }
  if (event.hazard === "storm") {
    return `The dark sky came without lightning: V fades ${values}.`;
  }
  return `The sign came without meteors: V fades ${values}.`;
}

/**
 * Log lines for the hazard events of one rover after step `afterStep`.
 *
 * @param {object[]} events Events of a snapshot (oldest first).
 * @param {number} roverId Rover shown.
 * @param {number} afterStep Last step already logged.
 * @returns {{step: number, text: string, tone: string}[]}
 */
export function meteorLog(events, roverId, afterStep) {
  const lines = [];
  for (const event of events ?? []) {
    const step = Number(event.step);
    if (!(step > afterStep)) {
      continue;
    }
    const own = event.rover_id === roverId;
    let line = null;
    switch (event.type) {
      case "meteor_warning":
        line = ["The sky turns blue: the sign that may come before a shower.", "warn"];
        break;
      case "meteor_shower_start":
        line = [
          `Meteorites fall within ${plural(Number(event.radius ?? 0), "cell")} of ${cell(event.position)}.`,
          "warn",
        ];
        break;
      case "meteor_shower_end":
        line = ["The shower is over.", "info"];
        break;
      case "meteor_false_alarm_end":
        line = ["The sign has passed and no meteorite fell.", "info"];
        break;
      case "meteor_hit":
        line = own ? [hitText(event), "bad"] : null;
        break;
      case "storm_warning":
        line = ["The sky darkens and turns violet: the sign that may come before a storm.", "warn"];
        break;
      case "storm_start":
        line = [
          `Lightning strikes within ${plural(Number(event.radius ?? 0), "cell")} of ${cell(event.position)}.`,
          "warn",
        ];
        break;
      case "storm_end":
        line = ["The storm is over.", "info"];
        break;
      case "storm_false_alarm_end":
        line = ["The sky has cleared and no lightning came.", "info"];
        break;
      case "lightning_hit":
        line = own ? [lightningText(event), "bad"] : null;
        break;
      case "rockfall_warning":
        line = [`The ground trembles at the foot of a wall near ${cell(event.position)}.`, "warn"];
        break;
      case "rockfall_start":
        line = [`Rocks fall at the foot of the wall near ${cell(event.position)}.`, "warn"];
        break;
      case "rockfall_end":
        line = ["The rocks have stopped falling.", "info"];
        break;
      case "rockfall_false_alarm_end":
        line = ["The tremor has passed and no rocks fell.", "info"];
        break;
      case "rock_hit":
        line = own
          ? [
            Number(event.direct ?? 0) > 0
              ? `Rocks hit the rover: hull −${Math.round(Number(event.damage ?? 0))}.`
              : `Rocks fell next to the rover: hull −${Math.round(Number(event.damage ?? 0))}.`,
            "bad",
          ]
          : null;
        break;
      case "collapse_warning":
        line = [`The edge tilts and cracks near ${cell(event.position)}.`, "warn"];
        break;
      case "collapse_start":
        line = [`The edge breaks off near ${cell(event.position)}.`, "warn"];
        break;
      case "collapse_false_alarm_end":
        line = ["The cracking has stopped and the edge held.", "info"];
        break;
      case "collapse_fall":
        line = own
          ? [`Fell with the breaking edge: hull and wheels −${Math.round(Number(event.damage ?? 0))}.`, "bad"]
          : null;
        break;
      case "destroyed":
        line = own ? [`Rover lost: ${LOSS_TEXT[event.cause] ?? "destroyed"}.`, "bad"] : null;
        break;
      case "shelter_sought":
        line = own ? [`Goes for a shelter: ${event.reason}.`, "ok"] : null;
        break;
      case "away_sought":
        line = own ? [`Gets away from the wall: ${event.reason}.`, "ok"] : null;
        break;
      case "cue_imprint":
        line = own ? [cueText(event), "warn"] : null;
        break;
      case "cue_extinction":
        line = own ? [extinctionText(event), "ok"] : null;
        break;
      default:
        break;
    }
    if (line) {
      lines.push({ step, text: line[0], tone: line[1] });
    }
  }
  return lines;
}

/** Alias with the newer name. */
export const hazardLog = meteorLog;
