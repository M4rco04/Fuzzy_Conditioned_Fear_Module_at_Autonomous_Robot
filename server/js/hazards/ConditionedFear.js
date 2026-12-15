/**
 * Conditioned fear of the demonstration rover (dust storm, ravine edge, rock
 * avalanche), after Bielecki et al. (2017) and Bielecki & Bielecki (2025):
 *
 *   - short-term memory holds what the sensors read before an accident;
 *   - the inner detectors turn the damage into stress, and stress of the
 *     alarm level stores the readings held in short-term memory as a danger
 *     pattern, the stronger the bigger the stress was;
 *   - when the pattern comes back, the fear comes back with it, and from the
 *     response level on the rover withdraws before the accident happens;
 *   - a pattern that comes back without an accident fades (extinction).
 *
 * The same numbers as the simulated rover (config/config.py); the Python test
 * tests/test_viewer_modules.py compares them. The meteor shower does not use
 * this module: there the simulated rover reacts itself (src/agents/rover.py).
 */

/** Stress per point of hull lost in one step (HomeostatConfig.w_hull_damage). */
export const STRESS_PER_HULL_POINT = 4;
/** Stress at which the alarm stores a pattern (HomeostatConfig.s_crit). */
export const ALARM_STRESS = 55;
/** Stress that makes a fear of 1 (HomeostatConfig.fear_full_stress). */
export const FULL_FEAR_STRESS = 110;
/** Weakest fear an alarm stores (HomeostatConfig.acute_min_intensity). */
export const MIN_IMPRINT = 0.5;
/** Fear from which the rover withdraws (ConditionedFearConfig.response_threshold). */
export const RESPONSE_LEVEL = 0.5;
/** Part of the fear lost per harmless pattern (ConditionedFearConfig.extinction_rate). */
export const EXTINCTION_RATE = 0.2;

export class ConditionedFear {
  constructor() {
    /** False: the control rover. It feels the same damage and learns nothing. */
    this.enabled = true;
    this.hull = 100;
    this.memory = new Map();
    this.listeners = new Set();
  }

  onChange(listener) {
    this.listeners.add(listener);
  }

  _emit() {
    for (const listener of this.listeners) {
      listener(this);
    }
  }

  setEnabled(enabled) {
    this.enabled = Boolean(enabled);
    this._emit();
  }

  /** Fear (0..1) that the pattern of a hazard raises now. */
  fearOf(hazard) {
    return this.enabled ? this.memory.get(hazard) ?? 0 : 0;
  }

  /** The pattern is feared enough for the rover to withdraw. */
  recognises(hazard) {
    return this.fearOf(hazard) >= RESPONSE_LEVEL;
  }

  /**
   * An accident: the hull loses `damage`, and an alarm stores the pattern.
   *
   * @param {string} hazard Hazard whose pattern is in short-term memory.
   * @param {number} damage Hull points lost.
   * @returns {{hull: number, stress: number, alarm: boolean, learnt: boolean, fear: number, destroyed: boolean}}
   */
  hurt(hazard, damage) {
    const lost = Math.min(this.hull, damage);
    this.hull -= lost;
    const stress = STRESS_PER_HULL_POINT * lost;
    const alarm = stress >= ALARM_STRESS;
    const destroyed = this.hull <= 0;
    // A destroyed rover keeps no memory: the first accident has to be survived.
    const learnt = alarm && this.enabled && !destroyed;
    if (learnt) {
      const imprint = Math.max(MIN_IMPRINT, Math.min(1, stress / FULL_FEAR_STRESS));
      this.memory.set(hazard, Math.min(1, this.fearOf(hazard) + imprint));
    }
    this._emit();
    return { hull: this.hull, stress, alarm, learnt, fear: this.fearOf(hazard), destroyed };
  }

  /** The pattern came back and no accident followed. */
  harmless(hazard) {
    if (this.memory.has(hazard)) {
      this.memory.set(hazard, this.memory.get(hazard) * (1 - EXTINCTION_RATE));
      this._emit();
    }
  }

  /** A new rover: a whole hull and an empty memory. */
  reset() {
    this.hull = 100;
    this.memory.clear();
    this._emit();
  }
}
