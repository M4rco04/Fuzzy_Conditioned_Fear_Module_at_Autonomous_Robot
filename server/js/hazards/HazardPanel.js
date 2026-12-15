/**
 * Hazard panel. Two kinds of hazards:
 *
 *   - the meteor shower happens in the simulation: the buttons start one
 *     (or only its sign in the sky) around the rover selected in the
 *     simulation panel, which reacts as its navigation mode makes it react;
 *   - the dust storm, the ravine edge and the rock avalanche are
 *     demonstrations with a separate rover (HazardDirector.js).
 *
 * The panel shows the three parts of conditioned fear for the rover in view
 * (Bielecki et al. 2017, Bielecki & Bielecki 2025): short-term memory (what
 * it senses now), fear memory (how strongly that is associated with danger)
 * and the response.
 */
import { SCENARIOS } from "./HazardDirector.js";
import { meteorHud, meteorLog } from "../simulation/MeteorReport.js";

const FEAR_MODES = {
  on: { label: "Conditioned fear", hint: "The first accident hurts the rover and teaches it the signs before it; next time it withdraws in time." },
  off: { label: "No fear (control)", hint: "The same accidents, but nothing is learnt: the fourth one destroys the rover." },
};

export class HazardPanel {
  /**
   * @param {import("./HazardDirector.js").HazardDirector} director Demonstrations.
   * @param {import("../simulation/SimulationClient.js").SimulationClient | null} simulation
   *   Live simulation (null in map-only mode).
   */
  constructor(director, simulation = null) {
    this.director = director;
    this.simulation = simulation;
    // What the HUD shows: "demo" or "simulation".
    this.view = null;
    this.snapshot = null;
    this.loggedStep = Infinity;
    this.element = document.createElement("aside");
    this.element.className = "hazard-panel";
    this.element.setAttribute("aria-label", "Hazards and conditioned fear");
    const demos = Object.entries(SCENARIOS)
      .map(([id, scenario]) => `<button type="button" data-scenario="${id}">${scenario.title}</button>`)
      .join("");
    const modes = Object.entries(FEAR_MODES)
      .map(([id, mode]) => `<option value="${id}">${mode.label}</option>`)
      .join("");
    this.element.innerHTML = `
      <header class="hazard-header">
        <span class="simulation-eyebrow">HAZARDS · CONDITIONED FEAR</span>
        <button type="button" class="hazard-collapse" data-action="collapse" aria-label="Collapse panel">–</button>
      </header>
      <div class="hazard-body">
        <section class="hazard-group" data-simulation-group>
          <h3>In the simulation <em data-target></em></h3>
          <div class="hazard-buttons">
            <button type="button" data-action="meteor">Meteor shower</button>
            <button type="button" data-action="false-alarm">Sign only (false alarm)</button>
          </div>
          <p class="hazard-note" data-simulation-note></p>
        </section>
        <section class="hazard-group">
          <h3>Demonstrations <em>separate rover, display only</em></h3>
          <div class="hazard-buttons">${demos}</div>
          <div class="hazard-row">
            <label class="hazard-mode">Rover
              <select data-mode aria-label="Demonstration rover">${modes}</select>
            </label>
            <button type="button" data-action="ravine">Carve ravine</button>
            <button type="button" data-action="stop">Stop</button>
            <button type="button" data-action="reset">Reset</button>
          </div>
          <p class="hazard-note" data-mode-hint></p>
        </section>
        <section class="hazard-hud" data-hud hidden>
          <strong data-title></strong>
          <p class="hazard-summary" data-summary></p>
          <div class="hazard-fear-rows">
            <div class="hazard-fear-row" data-row="memory">
              <span>Short-term memory</span><em data-memory></em>
            </div>
            <div class="hazard-fear-row" data-row="fear">
              <span>Fear memory</span>
              <i class="hazard-track"><b data-fear-bar></b><u data-fear-threshold></u></i>
              <em data-fear-text></em>
            </div>
            <div class="hazard-fear-row" data-row="response">
              <span>Response</span><em data-response></em>
            </div>
            <div class="hazard-fear-row" data-row="hull">
              <span>Hull</span>
              <i class="hazard-track"><b data-hull-bar></b></i>
              <em data-hull-text></em>
            </div>
          </div>
          <p class="hazard-outcome" data-outcome></p>
        </section>
        <div class="hazard-counters" data-counters></div>
        <ol class="hazard-log" data-log></ol>
      </div>
    `;
    document.body.appendChild(this.element);

    this.element.querySelectorAll("[data-scenario]").forEach((button) => {
      button.addEventListener("click", () => {
        this.view = "demo";
        director.play(button.dataset.scenario);
      });
    });
    const select = this.element.querySelector("[data-mode]");
    select.addEventListener("change", () => director.fear.setEnabled(select.value === "on"));
    this.element.querySelector('[data-action="ravine"]').addEventListener("click", () => director.toggleRavine());
    this.element.querySelector('[data-action="stop"]').addEventListener("click", () => director.stop());
    this.element.querySelector('[data-action="reset"]').addEventListener("click", () => {
      director.resetAll();
      this.element.querySelector("[data-log]").innerHTML = "";
    });
    this.element.querySelector('[data-action="meteor"]').addEventListener("click", () => this._startSkyEvent(false));
    this.element.querySelector('[data-action="false-alarm"]').addEventListener("click", () => this._startSkyEvent(true));
    this.element.querySelector('[data-action="collapse"]').addEventListener("click", (event) => {
      const collapsed = this.element.classList.toggle("collapsed");
      event.currentTarget.textContent = collapsed ? "+" : "–";
    });

    director.onChange((event) => {
      if (event.type === "hud") {
        if (this.view === "demo") {
          this._renderHud(event.hud.scenario ? event.hud : null);
        }
        this._renderButtons();
      } else if (event.type === "log") {
        this._appendLog(event.text, event.tone, `${event.time.toFixed(1)}s`);
      }
    });
    director.fear.onChange(() => this._renderCounters());
    if (simulation) {
      simulation.onSnapshot((snapshot) => this._onSnapshot(snapshot));
    } else {
      this.element.querySelector("[data-simulation-group]").hidden = true;
    }
    this._renderCounters();
    this._renderButtons();
  }

  // ------------------------------------------------------------------
  // Meteor shower in the simulation
  // ------------------------------------------------------------------
  async _startSkyEvent(falseAlarm) {
    const simulation = this.simulation;
    const roverId = simulation?.selectedId;
    if (roverId == null) {
      return;
    }
    // The demonstration rover leaves the stage; the camera follows the
    // simulated rover the shower falls around.
    this.director.stop();
    this.view = "simulation";
    simulation.focus(roverId);
    const step = this.snapshot?.step ?? 0;
    this.loggedStep = step;
    this._appendLog(
      falseAlarm ? `Sign only, around rover R${roverId}.` : `Meteor shower around rover R${roverId}.`,
      "title",
      `s${step}`,
    );
    const error = await simulation.triggerMeteor(
      falseAlarm ? "/api/simulation/false-alarm" : "/api/simulation/meteor",
      roverId,
    );
    if (error) {
      this._appendLog(`Not started: ${error}`, "bad", `s${step}`);
      return;
    }
    simulation.play();
  }

  _onSnapshot(snapshot) {
    if (this.snapshot && snapshot.step < this.snapshot.step) {
      // The simulation was reset.
      this.loggedStep = snapshot.step;
    }
    this.snapshot = snapshot;
    this._renderButtons();
    const env = snapshot.environment ?? {};
    const demoRunning = this.view === "demo" && this.director.scenario;
    if (env.enabled && env.phase !== "idle" && this.view !== "simulation" && !demoRunning) {
      // A shower that started by itself (random or scheduled trigger).
      this.view = "simulation";
      this.loggedStep = Math.min(this.loggedStep, snapshot.step - 1);
    }
    if (this.view !== "simulation") {
      return;
    }
    const roverId = this.simulation.selectedId;
    this._renderHud(meteorHud(snapshot, roverId));
    for (const line of meteorLog(snapshot.events, roverId, this.loggedStep)) {
      this._appendLog(line.text, line.tone, `s${line.step}`);
    }
    this.loggedStep = Math.max(this.loggedStep, snapshot.step);
  }

  _renderButtons() {
    if (!this.simulation) {
      return;
    }
    const snapshot = this.snapshot;
    const env = snapshot?.environment ?? {};
    const roverId = this.simulation.selectedId;
    let reason = "";
    if (!snapshot) {
      reason = "Waiting for the simulation…";
    } else if (!env.enabled) {
      reason = "Meteor showers are off: the server was started with --no-meteors.";
    } else if (!snapshot.running) {
      reason = "The mission is over: press Reset in the simulation panel.";
    } else if (env.phase !== "idle") {
      reason = `A sky event is under way (${env.phase}).`;
    }
    for (const action of ["meteor", "false-alarm"]) {
      const button = this.element.querySelector(`[data-action="${action}"]`);
      button.disabled = Boolean(reason) || roverId == null;
      button.title = reason;
    }
    this.element.querySelector("[data-target]").textContent = roverId == null ? "" : `around rover R${roverId}`;
    const impact = env.impact_radius ?? 2;
    this.element.querySelector("[data-simulation-note]").textContent = reason
      || `A hit on the rover's cell destroys it; fragments reach ${impact} cells around the impact. `
      + "A shelter (safe ground next to rocks or a steep wall) takes most of a hit.";
  }

  // ------------------------------------------------------------------
  // Rendering
  // ------------------------------------------------------------------
  _renderCounters() {
    const fear = this.director.fear;
    this.element.querySelector("[data-mode]").value = fear.enabled ? "on" : "off";
    this.element.querySelector("[data-mode-hint]").textContent = FEAR_MODES[fear.enabled ? "on" : "off"].hint;
    const container = this.element.querySelector("[data-counters]");
    const chips = Object.values(SCENARIOS).map((scenario) => {
      const value = fear.fearOf(scenario.hazard);
      return `<span class="hazard-counter" data-acts="${fear.recognises(scenario.hazard) ? 1 : 0}" title="Fear of the signs before: ${scenario.pattern}">
          <b>${scenario.hazard}</b><em>fear ${value.toFixed(2)}</em>
        </span>`;
    });
    chips.push(`<span class="hazard-counter"><b>demo hull</b><em>${Math.round(fear.hull)}%</em></span>`);
    container.innerHTML = chips.join("");
  }

  /**
   * @param {object|null} hud {title, summary, memory, fear, response, hull, outcome}
   */
  _renderHud(hud) {
    const section = this.element.querySelector("[data-hud]");
    if (!hud) {
      section.hidden = true;
      return;
    }
    section.hidden = false;
    section.dataset.source = hud.source ?? "";
    section.querySelector("[data-title]").textContent = hud.title ?? "";
    section.querySelector("[data-summary]").textContent = hud.summary ?? "";
    const memory = section.querySelector('[data-row="memory"]');
    memory.classList.toggle("active", Boolean(hud.memory?.active));
    section.querySelector("[data-memory]").textContent = hud.memory?.text ?? "—";

    const fear = hud.fear ?? { value: 0, threshold: 0.5, text: "—" };
    const fearBar = section.querySelector("[data-fear-bar]");
    fearBar.style.width = `${Math.max(0, Math.min(1, fear.value)) * 100}%`;
    fearBar.dataset.acts = fear.value >= fear.threshold ? "1" : "0";
    section.querySelector("[data-fear-threshold]").style.left = `${fear.threshold * 100}%`;
    section.querySelector("[data-fear-text]").textContent = fear.text ?? fear.value.toFixed(2);

    const response = section.querySelector('[data-row="response"]');
    response.dataset.tone = hud.response?.tone ?? "info";
    section.querySelector("[data-response]").textContent = hud.response?.text ?? "—";

    const hull = Math.max(0, Math.min(100, Number(hud.hull ?? 100)));
    const hullBar = section.querySelector("[data-hull-bar]");
    hullBar.style.width = `${hull}%`;
    hullBar.dataset.level = hull > 50 ? "ok" : hull > 25 ? "warn" : "bad";
    const hits = hud.hits ? ` · hits ${hud.hits}` : "";
    section.querySelector("[data-hull-text]").textContent = `${hull.toFixed(0)}%${hits}`;

    const outcome = section.querySelector("[data-outcome]");
    outcome.textContent = hud.outcome?.text ?? "";
    outcome.dataset.outcome = hud.outcome?.tone ?? "";
  }

  _appendLog(text, tone, label) {
    const list = this.element.querySelector("[data-log]");
    const item = document.createElement("li");
    item.dataset.tone = tone;
    item.innerHTML = "<time></time><span></span>";
    item.querySelector("time").textContent = label;
    item.querySelector("span").textContent = text;
    list.prepend(item);
    while (list.children.length > 60) {
      list.lastChild.remove();
    }
  }
}
