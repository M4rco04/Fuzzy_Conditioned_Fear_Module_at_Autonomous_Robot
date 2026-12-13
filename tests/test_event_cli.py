"""Meteor / conditioning flags: only the flags given override the base config."""

import argparse

from config.cli import add_event_arguments, event_config_overrides
from config.config import ConditionedFearConfig, MeteorConfig, SimulationConfig


def _parse(*argv):
    parser = argparse.ArgumentParser()
    add_event_arguments(parser)
    return parser.parse_args(list(argv))


def test_no_flags_keep_the_defaults_off():
    out = event_config_overrides(_parse())
    assert out["meteor"] == MeteorConfig() and not out["meteor"].enabled
    assert out["conditioned_fear"] == ConditionedFearConfig()


def test_meteors_turn_conditioning_on_unless_told_otherwise():
    assert event_config_overrides(_parse("--meteors"))["conditioned_fear"].enabled
    assert not event_config_overrides(_parse("--meteors", "--no-conditioned-fear"))["conditioned_fear"].enabled


def test_flags_override_a_config_file_and_keep_the_rest(tmp_path):
    base = SimulationConfig(
        meteor=MeteorConfig(enabled=True, trigger="scheduled", schedule=(10,), warning_steps=7),
        conditioned_fear=ConditionedFearConfig(enabled=True, extinction_rate=0.4),
    )
    path = tmp_path / "config.json"
    base.save(path)
    out = event_config_overrides(_parse("--meteors", "--meteor-intensity", "2"), SimulationConfig.load(path))
    assert out["meteor"].warning_steps == 7 and out["meteor"].schedule == (10,)
    assert out["meteor"].intensity == 2.0
    assert out["conditioned_fear"].extinction_rate == 0.4


def test_simulate_keeps_the_config_file_settings(tmp_path, monkeypatch):
    from root import run

    base = SimulationConfig(
        meteor=MeteorConfig(enabled=True, trigger="scheduled", schedule=(3,), warning_steps=5),
        conditioned_fear=ConditionedFearConfig(enabled=True, learning_rate=0.6),
    )
    path = tmp_path / "config.json"
    base.save(path)
    seen = {}

    class Stop(Exception):
        pass

    def fake_session(config):
        seen["config"] = config
        raise Stop

    monkeypatch.setattr(run, "SimulationSession", fake_session)
    try:
        run.main(["--config", str(path), "--meteor-intensity", "1.5"])
    except Stop:
        pass
    config = seen["config"]
    assert config.meteor.warning_steps == 5 and config.meteor.schedule == (3,)
    assert config.meteor.intensity == 1.5 and config.conditioned_fear.learning_rate == 0.6
