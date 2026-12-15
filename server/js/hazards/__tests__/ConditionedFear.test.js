import test from "node:test";
import assert from "node:assert/strict";
import { ConditionedFear, EXTINCTION_RATE, RESPONSE_LEVEL } from "../ConditionedFear.js";

test("the first accident hurts, raises the alarm and is remembered", () => {
  const fear = new ConditionedFear();
  assert.equal(fear.recognises("storm"), false);

  const result = fear.hurt("storm", 30);

  assert.equal(result.hull, 70);
  assert.equal(result.stress, 120);
  assert.equal(result.alarm, true);
  assert.equal(result.learnt, true);
  assert.equal(fear.fearOf("storm"), 1);
  assert.equal(fear.recognises("storm"), true);
  // Only the pattern met before the accident is feared.
  assert.equal(fear.recognises("edge"), false);
});

test("a slight loss raises no alarm and stores nothing", () => {
  const fear = new ConditionedFear();
  const result = fear.hurt("storm", 10);
  assert.equal(result.alarm, false);
  assert.equal(result.learnt, false);
  assert.equal(fear.fearOf("storm"), 0);
});

test("a weak alarm stores at least the response level", () => {
  const fear = new ConditionedFear();
  fear.hurt("edge", 14); // stress 56, just above the alarm
  assert.ok(fear.fearOf("edge") >= RESPONSE_LEVEL);
  assert.ok(fear.fearOf("edge") < 0.6);
});

test("without conditioned fear the same accidents destroy the rover", () => {
  const fear = new ConditionedFear();
  fear.setEnabled(false);
  for (let run = 0; run < 3; run += 1) {
    assert.equal(fear.hurt("storm", 30).learnt, false);
    assert.equal(fear.recognises("storm"), false);
  }
  const last = fear.hurt("storm", 30);
  assert.equal(last.destroyed, true);
  assert.equal(last.hull, 0);
});

test("a destroyed rover remembers nothing", () => {
  const fear = new ConditionedFear();
  const result = fear.hurt("rockfall", 100);
  assert.equal(result.destroyed, true);
  assert.equal(result.learnt, false);
  assert.equal(fear.fearOf("rockfall"), 0);
});

test("a pattern that comes back without an accident fades", () => {
  const fear = new ConditionedFear();
  fear.hurt("storm", 30);
  fear.harmless("storm");
  assert.ok(Math.abs(fear.fearOf("storm") - (1 - EXTINCTION_RATE)) < 1e-9);
  fear.harmless("storm");
  fear.harmless("storm");
  fear.harmless("storm");
  assert.equal(fear.recognises("storm"), false);
  fear.harmless("edge"); // never met: nothing to fade
  assert.equal(fear.fearOf("edge"), 0);
});

test("a reset brings a new rover and tells the panel", () => {
  const fear = new ConditionedFear();
  let changes = 0;
  fear.onChange(() => { changes += 1; });
  fear.hurt("storm", 30);
  fear.reset();
  assert.equal(fear.hull, 100);
  assert.equal(fear.fearOf("storm"), 0);
  assert.equal(changes, 2);
});
