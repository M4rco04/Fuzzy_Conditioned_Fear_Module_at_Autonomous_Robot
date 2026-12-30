/**
 * Rover telemetry tooltip, visually consistent with Robert's terrain tooltip.
 */

function escape(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;");
}

const SHELTER_TEXT = {
  seeking: "driving to shelter",
  in_shelter: "in shelter",
  no_shelter: "no shelter known nearby: drives on",
};

function shelterText(data) {
  const text = SHELTER_TEXT[data.shelter_state] ?? (data.sheltering ? "sheltering" : "");
  if (!text) {
    return "";
  }
  const target = data.shelter_state === "seeking" && Array.isArray(data.shelter_target)
    ? ` (${data.shelter_target[0]}, ${data.shelter_target[1]})`
    : "";
  return ` · ${text}${target}`;
}

const AWAY_TEXT = {
  seeking: "getting away from a steep wall",
  away: "holding clear of the walls",
};

// Conditioned fear of the ground signals (shown once the rover has met one).
function groundText(data) {
  const trials = Number(data.ground_paired_trials ?? 0) + Number(data.ground_unpaired_trials ?? 0);
  const tremor = Number(data.tremor_association ?? 0);
  const tilt = Number(data.tilt_association ?? 0);
  if (trials === 0 && tremor === 0 && tilt === 0 && !data.away_state) {
    return "";
  }
  const away = AWAY_TEXT[data.away_state] ?? "";
  const target = data.away_state === "seeking" && Array.isArray(data.away_target)
    ? ` (${data.away_target[0]}, ${data.away_target[1]})`
    : "";
  return `<span>Ground signals: tremor ${tremor.toFixed(2)} · tilt ${tilt.toFixed(2)} · paired ${escape(data.ground_paired_trials ?? 0)} · unpaired ${escape(data.ground_unpaired_trials ?? 0)}${away ? ` · ${away}${target}` : ""}</span>`;
}

export class RoverTooltip {
  constructor(parent) {
    this.element = document.createElement("aside");
    this.element.className = "terrain-tooltip rover-tooltip";
    this.element.setAttribute("role", "tooltip");
    parent.appendChild(this.element);
    this.hide();
  }

  show(data, x, y) {
    if (!data) {
      this.hide();
      return;
    }
    const target = data.target ? `(${data.target[0]}, ${data.target[1]})` : "exploration";
    const battery = Number(data.battery ?? 0).toFixed(1);
    const stress = Number(data.stress_level ?? 0).toFixed(1);
    const wheel = Number(data.wheel_condition ?? 0).toFixed(1);
    const hull = Number(data.hull_condition ?? 0).toFixed(1);
    // Conditioned fear of the sky sign (shown once the rover has met it).
    const sky =
      Number(data.paired_trials ?? 0) + Number(data.unpaired_trials ?? 0) > 0 || Number(data.cue_association ?? 0) > 0 || Boolean(data.shelter_state)
        ? `<span>Sky-signal association: ${Number(data.cue_association ?? 0).toFixed(2)} · paired ${escape(data.paired_trials)} · unpaired ${escape(data.unpaired_trials)}${Number(data.cue_imprints ?? 0) > 0 ? ` · imprinted ${escape(data.cue_imprints)}` : ""}${Number(data.cue_radio ?? 0) > 0 ? ` · by radio ${escape(data.cue_radio)}` : ""}${shelterText(data)}</span>`
        : "";
    this.element.innerHTML = `
      <strong>R${escape(data.rover_id)} · ${escape(data.mission_status)}</strong>
      <span>Terrain: ${escape(data.current_terrain)} · target: ${escape(target)}</span>
      <span>Battery ${battery}% · stress ${stress}/100</span>
      <span>Wheels ${wheel}% · hull ${hull}%</span>
      <span>LIDAR ${escape(data.lidar_range)} · RGB ${escape(data.vision_range)}</span>
      <span>Own fears ${escape(data.fear_records)} · received ${escape(data.fear_events_received)}</span>
      ${sky}
      ${groundText(data)}
      <span class="rover-action">${escape(data.action_reason)}</span>
    `;
    this.element.style.left = `${x + 16}px`;
    this.element.style.top = `${y + 16}px`;
    this.element.classList.add("terrain-tooltip-visible");
  }

  hide() {
    this.element.classList.remove("terrain-tooltip-visible");
  }
}
