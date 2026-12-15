"""With meteors and conditioned fear off (default) the simulation behaves
exactly as the recorded baseline: the extension changes nothing until it is
switched on. When the baseline was recorded: ``tests/baseline.py``."""

from __future__ import annotations

import json

from tests.baseline import BASELINE_PATH, baseline_runs


def test_disabled_matches_baseline():
    expected = json.loads(BASELINE_PATH.read_text(encoding="utf-8"))
    actual = baseline_runs()
    assert set(actual) == set(expected)
    for key, metrics in expected.items():
        # New metric keys may be added; every recorded one must be identical.
        got = {name: actual[key].get(name) for name in metrics}
        assert got == metrics, key
