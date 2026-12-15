import test from "node:test";
import assert from "node:assert/strict";
import { meteorHud, meteorLog } from "../MeteorReport.js";

function snapshot({ phase = "idle", rover = {}, env = {} } = {}) {
  return {
    environment: { enabled: true, phase, response_threshold: 0.5, ...env },
    rovers: [{
      rover_id: 1,
      hull_condition: 100,
      meteor_hits: 0,
      cue_association: 0,
      cue_fear: 0,
      sees_shower: false,
      sky_response: "conditioned",
      shelter_state: null,
      shelter_target: null,
      loss_cause: null,
      mission_status: "active",
      ...rover,
    }],
  };
}

test("no view without meteor showers or without the rover", () => {
  assert.equal(meteorHud({ environment: { enabled: false }, rovers: [] }, 1), null);
  assert.equal(meteorHud(snapshot(), 7), null);
});

test("before conditioning the sign means nothing and the rover drives on", () => {
  const hud = meteorHud(snapshot({ phase: "warning" }), 1);
  assert.equal(hud.memory.active, true);
  assert.match(hud.memory.text, /sign/);
  assert.match(hud.response.text, /means nothing yet/);
  assert.equal(hud.fear.value, 0);
  assert.equal(hud.fear.threshold, 0.5);
});

test("a half-learnt sign slows the rover down before the meteors", () => {
  const hud = meteorHud(snapshot({ phase: "warning", env: { slowdown_threshold: 0.25 }, rover: { cue_fear: 0.3 } }), 1);
  assert.match(hud.response.text, /fear 0\.30 below 0\.50: slows down, keeps to known ground/);
  assert.equal(hud.response.tone, "warn");
  // Below the slow-down level the rover drives on, and the text names that level.
  const calm = meteorHud(snapshot({ phase: "warning", env: { slowdown_threshold: 0.25 }, rover: { cue_fear: 0.2 } }), 1);
  assert.match(calm.response.text, /fear 0\.20 below 0\.25: drives on/);
  // An older snapshot without the slow-down level uses the default 0.25.
  const older = meteorHud(snapshot({ phase: "warning", rover: { cue_fear: 0.25 } }), 1);
  assert.match(older.response.text, /slows down/);
});

test("a learnt sign sends the rover to a shelter before the meteors", () => {
  const hud = meteorHud(snapshot({
    phase: "warning",
    rover: { cue_association: 0.8, cue_fear: 0.8, shelter_state: "seeking", shelter_target: [4, 6] },
  }), 1);
  assert.match(hud.response.text, /shelter at \(4, 6\)/);
  assert.equal(hud.response.tone, "ok");
  assert.match(hud.fear.text, /0\.80 \(acts from 0\.50\)/);
});

test("with no shelter in reach the rover drives on", () => {
  const hud = meteorHud(snapshot({ phase: "shower", rover: { sees_shower: true, shelter_state: "no_shelter" } }), 1);
  assert.match(hud.memory.text, /within reach/);
  assert.match(hud.response.text, /drives on and looks for one/);
});

test("rovers without conditioning say what they react to", () => {
  const plain = meteorHud(snapshot({ phase: "shower", rover: { sky_response: "none" } }), 1);
  assert.match(plain.response.text, /does not react/);
  assert.match(plain.fear.text, /not learnt/);
  const innate = meteorHud(snapshot({ phase: "warning", rover: { sky_response: "innate" } }), 1);
  assert.match(innate.response.text, /until meteors fall/);
});

test("a rover destroyed by a meteorite is reported as lost", () => {
  const hud = meteorHud(snapshot({
    phase: "shower",
    rover: { hull_condition: 0, loss_cause: "meteor", mission_status: "destroyed" },
  }), 1);
  assert.equal(hud.outcome.tone, "bad");
  assert.match(hud.outcome.text, /meteorite/);
});

test("the log tells the sky events and only this rover's hits and learning", () => {
  const events = [
    { type: "meteor_warning", step: 40, event_id: 2 },
    { type: "meteor_shower_start", step: 43, position: [10, 12], radius: 8 },
    { type: "meteor_impact", step: 44, position: [11, 12] },
    { type: "meteor_hit", step: 44, rover_id: 1, damage: 35, distance: 1, sheltered: false },
    { type: "meteor_hit", step: 44, rover_id: 2, damage: 100, distance: 0, sheltered: false },
    { type: "cue_imprint", step: 44, rover_id: 1, mode: "one_act", V_before: 0, V_after: 1 },
    { type: "meteor_hit", step: 45, rover_id: 1, damage: 20, distance: 0, sheltered: true },
    { type: "destroyed", step: 45, rover_id: 2, cause: "meteor" },
    { type: "cue_extinction", step: 90, rover_id: 1, V_before: 1, V_after: 0.8 },
  ];
  const lines = meteorLog(events, 1, 39);
  const texts = lines.map((line) => line.text);
  assert.equal(lines.length, 6);
  assert.match(texts[0], /sky turns blue/);
  assert.match(texts[1], /within 8 cells of \(10, 12\)/);
  assert.match(texts[2], /1 cell away: hull −35/);
  assert.match(texts[3], /Alarm: .* V 0\.00 → 1\.00/);
  assert.match(texts[4], /Direct hit on the shelter.*−20/);
  assert.match(texts[5], /fades 1\.00 → 0\.80/);
  assert.ok(!texts.some((text) => /lost/.test(text)), "another rover's loss is not in this log");
  // Steps already logged are not repeated.
  assert.equal(meteorLog(events, 1, 45).length, 1);
});
