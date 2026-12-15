/**
 * What a meteor shower of the simulation does to one rover, told in the
 * hazard panel: its conditioned fear of the sky sign (short-term memory,
 * fear memory, response) and a log of the sky events that concern it.
 *
 * Everything comes from the snapshots of the Python simulation
 * (src/environment/events.py, src/agents/rover.py); these are pure functions,
 * tested without a browser (__tests__/MeteorReport.test.js).
 */

/** Used when a snapshot does not say (ConditionedFearConfig.response_threshold). */
export const DEFAULT_RESPONSE_THRESHOLD = 0.5;
/** Used when a snapshot does not say (ConditionedFearConfig.slowdown_threshold). */
export const DEFAULT_SLOWDOWN_THRESHOLD = 0.25;

const LOSS_TEXT = {
  meteor: "destroyed by a meteorite",
  hull: "hull broken",
  wheels: "wheels worn out",
  battery: "battery empty",
  overturned: "overturned",
};

const SKY_RESPONSE_TEXT = {
  none: "does not react to the sky",
  innate: "shelters only while meteors fall (sign not learnt)",
  conditioned: "conditioned fear: the sign alone sends it to a shelter once learnt",
  rule: "fixed rule: every sign sends it to a shelter",
};

function plural(count, word) {
  return `${count} ${word}${count === 1 ? "" : "s"}`;
}

function cell(position) {
  return Array.isArray(position) ? `(${position[0]}, ${position[1]})` : "";
}

/**
 * Panel view of one rover during meteor showers, or null when showers are off
 * or the rover is not in the snapshot.
 *
 * @param {object} snapshot Simulation snapshot (src/simulation/session.py).
 * @param {number} roverId Rover shown.
 */
export function meteorHud(snapshot, roverId) {
  const env = snapshot?.environment ?? {};
  const rover = (snapshot?.rovers ?? []).find((item) => item.rover_id === roverId);
  if (!env.enabled || !rover) {
    return null;
  }
  const threshold = Number(env.response_threshold ?? DEFAULT_RESPONSE_THRESHOLD);
  const association = Number(rover.cue_association ?? 0);
  const lost = Boolean(rover.loss_cause) || rover.mission_status === "destroyed";
  return {
    source: "simulation",
    title: `Meteor shower · rover R${rover.rover_id}`,
    summary: SKY_RESPONSE_TEXT[rover.sky_response] ?? "",
    memory: shortTermMemory(env, rover),
    fear: {
      value: association,
      threshold,
      text: rover.sky_response === "conditioned"
        ? `${association.toFixed(2)} (acts from ${threshold.toFixed(2)})`
        : "not learnt by this rover",
    },
    response: response(env, rover, threshold),
    hull: Number(rover.hull_condition ?? 0),
    hits: Number(rover.meteor_hits ?? 0),
    outcome: lost
      ? { text: `Rover lost: ${LOSS_TEXT[rover.loss_cause] ?? rover.mission_status}.`, tone: "bad" }
      : null,
  };
}

function shortTermMemory(env, rover) {
  if (env.phase === "warning") {
    return { text: "sky: bluish flashes, the sign before a shower", active: true };
  }
  if (env.phase === "shower") {
    return rover.sees_shower
      ? { text: "sky: meteors falling within reach", active: true }
      : { text: "sky: meteors falling elsewhere on the map", active: false };
  }
  return { text: "sky: as usual", active: false };
}

function response(env, rover, threshold) {
  if (rover.loss_cause || rover.mission_status === "destroyed") {
    return { text: "none: the rover is lost", tone: "bad" };
  }
  if (rover.shelter_state === "seeking") {
    return { text: `drives to the shelter at ${cell(rover.shelter_target)}`, tone: "ok" };
  }
  if (rover.shelter_state === "in_shelter") {
    return { text: "waits in a shelter: the rocks take most of a hit", tone: "ok" };
  }
  if (rover.shelter_state === "no_shelter") {
    return { text: "no shelter known nearby: drives on and looks for one", tone: "warn" };
  }
  if (env.phase === "warning" && rover.sky_response === "conditioned") {
    const fear = Number(rover.cue_fear ?? 0);
    const slowdown = Number(env.slowdown_threshold ?? DEFAULT_SLOWDOWN_THRESHOLD);
    if (fear >= slowdown) {
      return { text: `fear ${fear.toFixed(2)} below ${threshold.toFixed(2)}: slows down, keeps to known ground`, tone: "warn" };
    }
    return fear > 0
      ? { text: `fear ${fear.toFixed(2)} below ${slowdown.toFixed(2)}: drives on`, tone: "info" }
      : { text: "the sign means nothing yet: drives on", tone: "info" };
  }
  if (env.phase === "warning" && rover.sky_response === "innate") {
    return { text: "the sign is not learnt: drives on until meteors fall", tone: "info" };
  }
  if (rover.sky_response === "none" && (env.phase === "warning" || env.phase === "shower")) {
    return { text: "drives on: this rover does not react to the sky", tone: "warn" };
  }
  return { text: "carries on with its mission", tone: "info" };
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

function association(event) {
  return `${Number(event.V_before ?? 0).toFixed(2)} → ${Number(event.V_after ?? 0).toFixed(2)}`;
}

/**
 * Log lines for the sky events of one rover after step `afterStep`.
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
      case "destroyed":
        line = own ? [`Rover lost: ${LOSS_TEXT[event.cause] ?? "destroyed"}.`, "bad"] : null;
        break;
      case "shelter_sought":
        line = own ? [`Goes for a shelter: ${event.reason}.`, "ok"] : null;
        break;
      case "cue_imprint":
        if (own) {
          const text = {
            one_act: `Alarm: the sign in short-term memory is stored as a danger, V ${association(event)}.`,
            paired: `Meteors came after the sign: V ${association(event)}.`,
            radio: `A peer reported meteors after the sign: V ${association(event)}.`,
          }[event.mode] ?? `Association with the sign: V ${association(event)}.`;
          line = [text, "warn"];
        }
        break;
      case "cue_extinction":
        line = own ? [`The sign came without meteors: V fades ${association(event)}.`, "ok"] : null;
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
