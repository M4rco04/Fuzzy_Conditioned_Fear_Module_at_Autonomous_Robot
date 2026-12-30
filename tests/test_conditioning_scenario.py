"""Scenario: acquisition, response, extinction and reacquisition of the
conditioned fear of the sky sign in a running mission."""

from __future__ import annotations

from tests.test_conditioned_fear_behavior import place, run, shelter_events, world

ACQUISITION = (5, 20, 35)
EXTINCTION = (50, 62, 74, 86, 98, 110)
REACQUISITION = (125,)


# Shelters scattered over the map (the default test world has one group of
# boulders; goals at the map edges would leave the rover out of reach).
SCATTERED = {
    (7, 4): "Boulders",
    (7, 5): "Boulders",
    (2, 9): "Boulders",
    (12, 2): "Boulders",
    (13, 9): "Boulders",
    (2, 1): "Boulders",
    (10, 7): "Boulders",
}


def scenario(mode="emotional", conditioned=True, seed=11, boulders=SCATTERED, **meteor):
    model = world(
        mode,
        showers=ACQUISITION + REACQUISITION,
        false_alarms=EXTINCTION,
        conditioned=conditioned,
        seed=seed,
        boulders=boulders,
        **meteor,
    )
    rover = place(model, mode=mode)
    return model, rover


def association_at(model, rover, step):
    run(model, step - model.step_count)
    return rover.cue_association()


def test_full_conditioning_scenario():
    model, rover = scenario()

    # Before any shower the sign is neutral: no fear, no reaction.
    assert association_at(model, rover, 4) == 0.0

    # Acquisition: three paired showers, each strengthens the association.
    v = association_at(model, rover, 49)
    acquisition = [t for t in rover.cue_trials if t["type"] in ("paired", "one_act")]
    assert len(acquisition) == 3
    assert [t["V_after"] for t in acquisition] == sorted(t["V_after"] for t in acquisition)
    assert v >= 0.5

    # Response: the first false alarm alone sends the rover to a shelter
    # during the warning, before any meteor falls.
    run(model, 3)
    first = shelter_events(model, rover, EXTINCTION[0], EXTINCTION[0] + 2)
    assert first, "a conditioned sign alone must trigger the shelter reaction"
    impacts = [e for e in model.environment.history if e["type"] == "meteor_impact"]
    assert all(e["step"] < EXTINCTION[0] for e in impacts)

    # Extinction: every warning without a shower weakens the association.
    v_end = association_at(model, rover, 122)
    unpaired = [t for t in rover.cue_trials if t["type"] == "unpaired"]
    assert len(unpaired) == len(EXTINCTION)
    assert all(t["V_after"] < t["V_before"] for t in unpaired)
    assert v_end < 0.5
    # Once below the threshold the sign no longer sends the rover away.
    late = [
        start
        for start in EXTINCTION
        if shelter_events(model, rover, start, start + 2)
    ]
    assert late[0] == EXTINCTION[0]
    assert EXTINCTION[-1] not in late

    # Reacquisition: one more paired shower strengthens it again.
    v_again = association_at(model, rover, 135)
    assert rover.cue_trials[-1]["type"] in ("paired", "one_act")
    assert v_again > v_end


# Few shelters, so the way to one takes several steps.
SPARSE = {(7, 4): "Boulders", (7, 5): "Boulders", (2, 10): "Boulders", (13, 1): "Boulders"}


def test_conditioning_reduces_shower_damage():
    """Conditioned fear pays: compared with a rover without conditioning,
    which never flees, the conditioned rover is in its shelter when the shower
    starts.

    Five announced showers (warning 6, shower 8 steps), light damage; the sum
    over 20 maps, since single runs depend on where the rover is."""

    meteor = {"intensity": 4.0, "direct_hull_damage": 4.0, "splash_hull_damage": 1.5,
              "warning_steps": 6, "duration_steps": 8, "cooldown_steps": 4}
    showers = (5, 25, 45, 65, 85)
    totals = {True: 0.0, False: 0.0}
    better = 0
    for seed in range(11, 31):
        damage = {}
        for conditioned in (True, False):
            model = world("emotional", showers=showers, conditioned=conditioned, seed=seed,
                          boulders=SPARSE, **meteor)
            rover = place(model)
            run(model, showers[-1] + 16)
            assert not rover.is_destroyed
            if not conditioned:
                assert rover.shelter_steps == 0  # no conditioned fear, no flight
            damage[conditioned] = rover.damage_during_shower
            totals[conditioned] += rover.damage_during_shower
        better += damage[True] < damage[False]
    assert totals[True] < 0.85 * totals[False]
    assert better >= 10


def test_the_fuzzy_rover_never_shelters_on_the_sign_alone():
    """The fuzzy rules know nothing of the sign: the conditioned rover
    shelters at the false alarms until its fear is extinguished, the fuzzy
    rover, which has no fear module, at none of them and not even while
    meteors fall."""

    emotional_model, emotional = scenario()
    fuzzy_model, fuzzy = scenario("fuzzy")
    run(emotional_model, 122)
    run(fuzzy_model, 122)
    assert emotional.false_alarm_shelter_steps > 0
    assert fuzzy.false_alarm_shelter_steps == 0
    assert fuzzy.shelter_steps == 0
    assert fuzzy.cue_association() == 0.0
