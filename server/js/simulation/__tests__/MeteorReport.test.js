import test from "node:test";
import assert from "node:assert/strict";
import { currentHazard, meteorHud, meteorLog } from "../MeteorReport.js";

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

test("meteors without a learnt sign cause stress, not flight", () => {
  const hud = meteorHud(snapshot({ phase: "shower", env: { active: true }, rover: { hazard_response: "conditioned", sees_shower: true } }), 1);
  assert.match(hud.response.text, /stress only/);
});

test("rovers without conditioning say what they react to", () => {
  const plain = meteorHud(snapshot({ phase: "shower", env: { active: true }, rover: { sky_response: "none" } }), 1);
  assert.match(plain.response.text, /does not react/);
  assert.match(plain.fear.text, /not learnt/);
  const unconditioned = meteorHud(snapshot({ phase: "warning", rover: { hazard_response: "unconditioned" } }), 1);
  assert.match(unconditioned.response.text, /until meteors fall/);
  assert.match(unconditioned.summary, /unconditioned fear: flees to the rocks/);
  // Snapshots written before the rename call it "innate".
  const older = meteorHud(snapshot({ phase: "warning", rover: { sky_response: "innate" } }), 1);
  assert.match(older.response.text, /until meteors fall/);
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

function hazards(states) {
  const off = { enabled: false, phase: "idle", event_id: 0 };
  return {
    storm: { ...off, ...(states.storm ?? {}) },
    rockfall: { ...off, ...(states.rockfall ?? {}) },
    collapse: { ...off, ...(states.collapse ?? {}) },
  };
}

test("the panel tells about the hazard under way, else the last one", () => {
  const env = {
    enabled: true,
    phase: "cooldown",
    event_id: 3,
    hazards: hazards({
      storm: { enabled: true, phase: "idle", event_id: 4 },
      rockfall: { enabled: true, phase: "warning", cs_active: true, event_id: 5 },
    }),
  };
  assert.equal(currentHazard(env), "rockfall");
  env.hazards.rockfall = { enabled: true, phase: "cooldown", event_id: 5 };
  assert.equal(currentHazard(env), "rockfall");
  env.hazards.storm = { enabled: true, phase: "active", active: true, event_id: 4 };
  assert.equal(currentHazard(env), "storm");
  assert.equal(currentHazard({ enabled: true, phase: "idle" }), "meteor");
});

test("in a storm the dark sky and the lightning are told apart", () => {
  const env = { hazards_enabled: true, hazards: hazards({ storm: { enabled: true, phase: "warning", cs_active: true, event_id: 1 } }) };
  const warned = meteorHud(snapshot({ env, rover: { hazard_response: "unconditioned" } }), 1);
  assert.equal(warned.hazard, "storm");
  assert.match(warned.title, /^Storm/);
  assert.match(warned.memory.text, /dark and violet/);
  assert.match(warned.response.text, /until lightning strikes/);
  env.hazards.storm = { enabled: true, phase: "active", active: true, event_id: 1 };
  const struck = meteorHud(snapshot({
    env,
    rover: { hazard_response: "unconditioned", sees_storm: true, shelter_state: "seeking", shelter_target: [2, 3], lightning_hits: 1 },
  }), 1);
  assert.match(struck.memory.text, /lightning within reach/);
  assert.match(struck.response.text, /shelter at \(2, 3\)/);
  assert.equal(struck.hits, 1);
});

test("a learnt tremor takes the rover away from the wall", () => {
  const env = { hazards_enabled: true, hazards: hazards({ rockfall: { enabled: true, phase: "warning", cs_active: true, event_id: 2 } }) };
  const naive = meteorHud(snapshot({ env, rover: { feels_tremor: true, tremor_association: 0 } }), 1);
  assert.match(naive.title, /^Rock avalanche/);
  assert.match(naive.memory.text, /trembling/);
  assert.match(naive.response.text, /tremor means nothing yet/);
  assert.match(naive.summary, /once the tremor or the tilt is learnt/);
  const learnt = meteorHud(snapshot({
    env,
    rover: { feels_tremor: true, tremor_association: 0.73, away_state: "seeking", away_target: [5, 5] },
  }), 1);
  assert.equal(learnt.fear.value, 0.73);
  assert.match(learnt.response.text, /away from the wall to \(5, 5\)/);
});

test("an edge collapse: the tilt, the fall and the loss", () => {
  const env = { hazards_enabled: true, hazards: hazards({ collapse: { enabled: true, phase: "active", active: true, event_id: 1 } }) };
  const hud = meteorHud(snapshot({
    env,
    rover: {
      feels_collapse: true,
      hazard_response: "unconditioned",
      collapse_falls: 1,
      loss_cause: "collapse",
      mission_status: "overturned",
    },
  }), 1);
  assert.match(hud.memory.text, /breaking off/);
  assert.match(hud.outcome.text, /collapsing edge/);
  assert.equal(hud.hits, 1);
});

test("the log tells the storms, the rocks, the edges and the ground signals", () => {
  const events = [
    { type: "storm_warning", step: 10 },
    { type: "storm_start", step: 13, position: [4, 4], radius: 6 },
    { type: "lightning_hit", step: 13, rover_id: 1, hull: 35, battery: 15, direct: 1, sheltered: false },
    { type: "cue_imprint", step: 13, rover_id: 1, mode: "one_act", signal: "sky sign", hazard: "storm", V_before: 0, V_after: 1 },
    { type: "rockfall_warning", step: 30, position: [7, 5] },
    { type: "away_sought", step: 30, rover_id: 1, reason: "ground trembling: getting away from the wall" },
    { type: "rock_hit", step: 32, rover_id: 1, damage: 8, direct: 0 },
    { type: "cue_imprint", step: 35, rover_id: 1, mode: "paired", signal: "tremor", V_before: 0.35, V_after: 0.58 },
    { type: "collapse_fall", step: 50, rover_id: 1, damage: 50 },
    { type: "cue_extinction", step: 60, rover_id: 1, signal: "tilt", V_before: 0.9, V_after: 0.72 },
    { type: "destroyed", step: 61, rover_id: 1, cause: "lightning" },
  ];
  const texts = meteorLog(events, 1, 0).map((line) => line.text);
  assert.equal(texts.length, 11);
  assert.match(texts[0], /violet/);
  assert.match(texts[1], /within 6 cells of \(4, 4\)/);
  assert.match(texts[2], /struck the rover: hull −35, battery −15/);
  assert.match(texts[3], /dark sky in short-term memory/);
  assert.match(texts[4], /trembles .* \(7, 5\)/);
  assert.match(texts[5], /Gets away from the wall/);
  assert.match(texts[6], /fell next to the rover: hull −8/);
  assert.match(texts[7], /Rocks came after the tremor: V 0\.35 → 0\.58/);
  assert.match(texts[8], /breaking edge.*−50/);
  assert.match(texts[9], /tilt came without the edge breaking off: V fades 0\.90 → 0\.72/);
  assert.match(texts[10], /destroyed by lightning/);
});
