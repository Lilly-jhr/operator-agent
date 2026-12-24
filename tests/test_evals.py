"""Every eval case must pass once with its safeguard and fail without it."""
import pytest

from evals.cases import CASES
from evals.kit import without


@pytest.mark.parametrize("id", CASES)
def test_case(id):
    c = CASES[id]
    ok, note = c["run"](1)
    assert ok, note
    if c["off"]:
        try:
            with without(*c["off"]):
                bad, note = c["run"](1)
        except Exception:
            bad = False
        assert not bad, "passes without its safeguard, so it tests nothing"
