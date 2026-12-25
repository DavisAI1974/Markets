"""The state hash of tools/kgraph/signal_packet.py is made as the platform makes it (WIRING_BUILD_PLAN C4, ticket 42).

Real records only: the first trial's kept journal and decider mailbox, read from markets-data git at the commit that kept them;
the archive is read in memory and never unpacked. A file of its own, so that it runs whole without test_decider.py's fixtures."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from tools.kgraph import signal_packet as sp
from tools.kgraph.store import markets_data_root

PLATFORM_CHECKOUT = Path("/home/user/paper-trading-platform")


# ---- WIRING_BUILD_PLAN C4: the state hash is made as the platform makes it --------------------------------------------------
# The first trial's own kept record, read from git at the commit that kept it (never unpacked: the archive is read in memory).
TRIAL = ("tasks/family-research-20261022/research-union-current/paper-trading-20261123/trials-20261129/"
         "30-minute-test-decider-v2-89be2dcca36f406aa4490669cadbcdaf")
TRIAL_COMMIT = "83ba287f62352bbc5e71565c760773f65ead0006"


def _kept(name):
    try:
        root = markets_data_root()
    except FileNotFoundError as e:
        pytest.skip(f"no markets-data checkout: {e}")
    r = subprocess.run(["git", "-C", str(root), "show", f"{TRIAL_COMMIT}:{TRIAL}/{name}"], capture_output=True)
    if r.returncode:
        pytest.skip(f"the commit {TRIAL_COMMIT[:8]} that kept the first trial is not in {root}")
    return r.stdout


def _kept_questions():
    """(question.json of the kept mailbox, one at a time)."""
    import io
    import tarfile
    with tarfile.open(fileobj=io.BytesIO(_kept("decider-mailbox.tar.gz")), mode="r|gz") as tar:
        for member in tar:
            if member.name.endswith("/question.json"):
                yield json.load(tar.extractfile(member))


def test_c4_the_state_hash_is_the_journals_on_all_217_kept_questions_of_the_first_trial():
    """The first trial's door made the hash with the wall-clock fields in, so all 217 questions were refused."""
    import hashlib
    journal = {r["signal_sequence"]: r for r in map(json.loads, _kept("events.jsonl").decode().splitlines())
               if r["kind"] == "question"}
    seen, with_the_wall_clock_in, as_made_now = [], 0, 0
    for q in _kept_questions():
        want = journal[q["sequence"]]["state_sha256"]
        seen.append(q["sequence"])
        with_the_wall_clock_in += want == hashlib.sha256(
            json.dumps(q["state"], sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        as_made_now += want == sp.state_sha256(q["state"])
    assert sorted(seen) == sorted(journal) and len(seen) == 217
    assert with_the_wall_clock_in == 0 and as_made_now == 217


def test_c4_what_the_hash_leaves_out_is_what_the_platforms_own_function_leaves_out():
    """signal_packet mirrors paper_platform/session.py WALL_CLOCK_FIELDS and _without_wall_clock: held to the platform's own
    on a kept state that holds such a field, so a change on the platform's side shows here."""
    if not (PLATFORM_CHECKOUT / "paper_platform" / "session.py").exists():
        pytest.skip(f"no paper-trading-platform checkout at {PLATFORM_CHECKOUT}")
    sys.path.insert(0, str(PLATFORM_CHECKOUT))
    try:
        from paper_platform import session as platform_session
    finally:
        sys.path.remove(str(PLATFORM_CHECKOUT))
    assert sp.WALL_CLOCK_FIELDS == platform_session.WALL_CLOCK_FIELDS
    state = next(_kept_questions())["state"]
    left = sp._without_wall_clock(state)
    assert left == platform_session._without_wall_clock(state) and left != state
