/**
 * Reaction model of the rover, after Bielecki (2014) "A Model of Human
 * Activity Automatization as a Basis of Artificial Intelligence Systems",
 * IEEE TAMD 6(3) (IEEE_odruch-1.pdf).
 *
 * Three levels of information metabolism are distinguished:
 *   - logical (cognitive module: inference on a knowledge base -> slow),
 *   - emotional (fear / stress, modulates and can delay the reaction),
 *   - biological (reflexes -> fast, hardware-close).
 *
 * The monitoring module counts how often the cognitive module is activated
 * for a given hazard. A frequently used reaction is trained into a
 * reflexive module (conditioned reflex, "automatization"). Until training
 * is complete the cognitive module still drives the reaction (partial
 * automatization). An unconditioned reflex is imprinted by the designer
 * beforehand. After a reflex fires, the alarming stimulus reconnects the
 * cognitive module as a control unit; if the reflex turns out inadequate,
 * the reflexive module is re-trained.
 *
 * Latencies are in animation seconds; they are illustrative, chosen so the
 * three levels give different outcomes inside each scenario's time window.
 */

export const CONTROL_MODES = {
  adaptive: {
    label: "Adaptive (automatization)",
    description: "Cognitive at first; after repeated activations the reaction is trained into a conditioned reflex.",
  },
  cognitive: {
    label: "Cognitive only",
    description: "Every reaction goes through inference on the knowledge base (the delayed troop of the paper).",
  },
  reflex: {
    label: "Unconditioned reflex",
    description: "Reaction imprinted by the designer before the mission (no learning).",
  },
};

export const LEVELS = {
  cognitive: { key: "cognitive", label: "Cognitive module (logical level)", latency: 1.35 },
  partial: { key: "partial", label: "Partial automatization (logical start, automatic run)", latency: 0.7 },
  conditioned: { key: "conditioned", label: "Conditioned reflex (automatized)", latency: 0.16 },
  unconditioned: { key: "unconditioned", label: "Unconditioned reflex (designer-imprinted)", latency: 0.12 },
};

/** Activations of the cognitive module needed to start / finish automatization. */
export const AUTOMATIZATION_THRESHOLD = 3;

export class ReflexController {
  constructor() {
    this.mode = "adaptive";
    this.activations = new Map();
    this.listeners = new Set();
  }

  setMode(mode) {
    if (CONTROL_MODES[mode]) {
      this.mode = mode;
      this._emit();
    }
  }

  onChange(listener) {
    this.listeners.add(listener);
  }

  _emit() {
    for (const listener of this.listeners) {
      listener(this);
    }
  }

  count(hazard) {
    return this.activations.get(hazard) ?? 0;
  }

  /**
   * The level that will handle the next activation of a hazard.
   *
   * @param {string} hazard Hazard identifier.
   */
  peek(hazard) {
    if (this.mode === "cognitive") {
      return LEVELS.cognitive;
    }
    if (this.mode === "reflex") {
      return LEVELS.unconditioned;
    }
    const count = this.count(hazard);
    if (count === 0) {
      return LEVELS.cognitive;
    }
    if (count < AUTOMATIZATION_THRESHOLD) {
      return LEVELS.partial;
    }
    return LEVELS.conditioned;
  }

  /**
   * Registers one hazard stimulus and returns the reaction.
   *
   * @param {string} hazard Hazard identifier.
   * @param {number} window Seconds between stimulus and the damaging event.
   * @returns {{level: object, latency: number, success: boolean, activation: number, window: number}}
   */
  react(hazard, window) {
    const level = this.peek(hazard);
    const jitter = 1 + (Math.random() - 0.5) * 0.08;
    const latency = level.latency * jitter;
    if (this.mode === "adaptive") {
      this.activations.set(hazard, this.count(hazard) + 1);
    }
    const reaction = {
      hazard,
      level,
      latency,
      window,
      success: latency < window,
      activation: this.count(hazard),
    };
    this._emit();
    return reaction;
  }

  /**
   * Called when a reflex reaction was inadequate: the cognitive module is
   * reconnected and the reflexive module goes back to training.
   */
  reportFailure(hazard) {
    if (this.mode !== "adaptive") {
      return;
    }
    const count = this.count(hazard);
    if (count > AUTOMATIZATION_THRESHOLD) {
      this.activations.set(hazard, AUTOMATIZATION_THRESHOLD - 1);
      this._emit();
    }
  }

  reset() {
    this.activations.clear();
    this._emit();
  }
}
