"""The crypto flow cut-off is deleted from odcore.info_dipole (Greg, 2026-11-29, ticket 49).
Reads the module's own code; no market data of any kind, made up or real, is used."""
import inspect
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from odcore import info_dipole


def test_module_holds_no_strong_divergence_constant():
    assert not hasattr(info_dipole, "DIVERGE_STRONG")
    assert "DIVERGE_STRONG" not in inspect.getsource(info_dipole)


def test_divergence_makes_and_returns_no_strong_divergence_key():
    src = inspect.getsource(info_dipole.divergence)
    assert "strong_div" not in src
    assert "strong" not in src.lower()


def test_divergence_still_returns_its_other_keys():
    src = inspect.getsource(info_dipole.divergence)
    for key in ("imb_level", "aligned_flow", "confirms", "opposing", "exhausting",
                "expect", "reversal_conviction"):
        assert f'"{key}"' in src
