/**
 * Panel for launching hazard scenarios and watching the rover's reaction
 * pass through the information-metabolism levels (logical / emotional /
 * biological) of Bielecki (2014).
 */
import { AUTOMATIZATION_THRESHOLD, CONTROL_MODES } from "./ReflexController.js";
import { SCENARIOS } from "./HazardDirector.js";

const LEVEL_ROWS = [
  { key: "logical", label: "Logical", hint: "cognitive module" },
  { key: "emotional", label: "Emotional", hint: "fear / stress" },
  { key: "biological", label: "Biological", hint: "reflexive module" },
];

/** Which IM levels take part in a reaction of a given level. */
const LEVEL_PATHS = {
  cognitive: ["logical", "emotional", "biological"],
  partial: ["logical", "emotional", "biological"],
  conditioned: ["biological"],
  unconditioned: ["biological"],
};

export class HazardPanel {
  /**
   * @param {import("./HazardDirector.js").HazardDirector} director
   */
  constructor(director) {
    this.director = director;
    this.element = document.createElement("aside");
    this.element.className = "hazard-panel";
    this.element.setAttribute("aria-label", "Hazard scenarios");
    const buttons = Object.entries(SCENARIOS)
      .map(([id, scenario]) => `<button type="button" data-scenario="${id}">${scenario.title}</button>`)
      .join("");
    const modes = Object.entries(CONTROL_MODES)
      .map(([id, mode]) => `<option value="${id}">${mode.label}</option>`)
      .join("");
    this.element.innerHTML = `
      <header class="hazard-header">
        <span class="simulation-eyebrow">HAZARD SCENARIOS · REFLEX MODEL</span>
        <button type="button" class="hazard-collapse" data-action="collapse" aria-label="Collapse panel">–</button>
      </header>
      <div class="hazard-body">
        <div class="hazard-buttons">${buttons}</div>
        <div class="hazard-row">
          <label class="hazard-mode">Control
            <select data-mode aria-label="Rover control mode">${modes}</select>
          </label>
          <button type="button" data-action="ravine">Carve ravine</button>
          <button type="button" data-action="stop">Stop</button>
          <button type="button" data-action="reset">Reset</button>
        </div>
        <p class="hazard-mode-hint" data-mode-hint></p>
        <section class="hazard-hud" data-hud hidden>
          <strong data-title></strong>
          <p class="hazard-summary" data-summary></p>
          <p class="hazard-stimulus" data-stimulus></p>
          <div class="hazard-levels">
            ${LEVEL_ROWS.map((row) => `
              <div class="hazard-level" data-level="${row.key}">
                <span>${row.label}</span><em>${row.hint}</em>
              </div>`).join("")}
          </div>
          <div class="hazard-timing">
            <span class="hazard-timing-label">reaction</span>
            <i class="hazard-track"><b data-latency></b><u data-window></u></i>
            <em data-timing-text></em>
          </div>
          <p class="hazard-outcome" data-outcome></p>
        </section>
        <div class="hazard-counters" data-counters></div>
        <ol class="hazard-log" data-log></ol>
      </div>
    `;
    document.body.appendChild(this.element);

    this.element.querySelectorAll("[data-scenario]").forEach((button) => {
      button.addEventListener("click", () => director.play(button.dataset.scenario));
    });
    const select = this.element.querySelector("[data-mode]");
    select.addEventListener("change", () => director.reflex.setMode(select.value));
    this.element.querySelector('[data-action="ravine"]').addEventListener("click", () => director.toggleRavine());
    this.element.querySelector('[data-action="stop"]').addEventListener("click", () => director.stop());
    this.element.querySelector('[data-action="reset"]').addEventListener("click", () => {
      director.resetAll();
      this.element.querySelector("[data-log]").innerHTML = "";
    });
    this.element.querySelector('[data-action="collapse"]').addEventListener("click", (event) => {
      const collapsed = this.element.classList.toggle("collapsed");
      event.currentTarget.textContent = collapsed ? "+" : "–";
    });

    director.onChange((event) => {
      if (event.type === "hud") {
        this._renderHud(event.hud);
      } else if (event.type === "log") {
        this._appendLog(event);
      }
    });
    director.reflex.onChange(() => this._renderCounters());
    this._renderCounters();
    this._renderMode();
  }

  _renderMode() {
    const mode = this.director.reflex.mode;
    this.element.querySelector("[data-mode-hint]").textContent = CONTROL_MODES[mode].description;
  }

  _renderCounters() {
    this._renderMode();
    const reflex = this.director.reflex;
    const container = this.element.querySelector("[data-counters]");
    container.innerHTML = Object.values(SCENARIOS)
      .map((scenario) => {
        const count = reflex.count(scenario.hazard);
        const level = reflex.peek(scenario.hazard);
        const filled = Math.min(count, AUTOMATIZATION_THRESHOLD);
        const pips = Array.from({ length: AUTOMATIZATION_THRESHOLD }, (_, index) => `<i class="${index < filled ? "on" : ""}"></i>`).join("");
        return `<span class="hazard-counter" title="Next reaction: ${level.label}">
          <b>${scenario.hazard}</b><span class="hazard-pips">${pips}</span><em data-level="${level.key}">${level.key}</em>
        </span>`;
      })
      .join("");
  }

  _renderHud(hud) {
    const section = this.element.querySelector("[data-hud]");
    this.element.querySelector('[data-action="ravine"]').textContent = this.director.ravine.active ? "Fill ravine" : "Carve ravine";
    if (!hud.scenario) {
      section.hidden = true;
      return;
    }
    section.hidden = false;
    section.querySelector("[data-title]").textContent = hud.title ?? "";
    section.querySelector("[data-summary]").textContent = hud.summary ?? "";
    section.querySelector("[data-stimulus]").textContent = hud.stimulus
      ? `Stimulus: ${hud.stimulus}`
      : `Next reaction: ${hud.nextLevel ?? "—"}`;

    const active = new Set(hud.level ? LEVEL_PATHS[hud.level] : []);
    const emotionalWeight = Math.min(1, (hud.stress ?? 0) / 100);
    section.querySelectorAll("[data-level]").forEach((row) => {
      const key = row.dataset.level;
      row.classList.toggle("active", active.has(key) && hud.phase !== "done");
      row.classList.toggle("used", active.has(key) && hud.phase === "done");
      if (key === "emotional") {
        row.style.setProperty("--stress", emotionalWeight.toFixed(2));
      }
    });

    const latencyBar = section.querySelector("[data-latency]");
    const windowMark = section.querySelector("[data-window]");
    const text = section.querySelector("[data-timing-text]");
    if (hud.latency != null && hud.window != null) {
      const scale = Math.max(hud.latency, hud.window) * 1.15;
      latencyBar.style.width = `${(hud.latency / scale) * 100}%`;
      latencyBar.dataset.ok = hud.latency < hud.window ? "1" : "0";
      windowMark.style.left = `${(hud.window / scale) * 100}%`;
      windowMark.hidden = false;
      text.textContent = `${hud.latency.toFixed(2)} s / ${hud.window.toFixed(2)} s`;
    } else {
      latencyBar.style.width = "0%";
      windowMark.hidden = true;
      text.textContent = "—";
    }
    const outcome = section.querySelector("[data-outcome]");
    outcome.textContent = hud.outcomeText && hud.phase === "done" ? hud.outcomeText : "";
    outcome.dataset.outcome = hud.outcome ?? "";
  }

  _appendLog({ text, tone, time }) {
    const list = this.element.querySelector("[data-log]");
    const item = document.createElement("li");
    item.dataset.tone = tone;
    item.innerHTML = `<time>${time.toFixed(1)}s</time><span></span>`;
    item.querySelector("span").textContent = text;
    list.prepend(item);
    while (list.children.length > 40) {
      list.lastChild.remove();
    }
  }
}
