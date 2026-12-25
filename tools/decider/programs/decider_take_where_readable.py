"""decider_take_where_readable: THE PROGRAM THAT DOES NOT SKIP (ticket 50, wiring build plan D2 as amended by his words of 2026-12-25).

A start is TAKEN wherever its packet can be read at its tick, for EVERY rule; the only skip is decider_v2's own cannot-read skip (no signal
line, no state at the signal's tick, a state whose time is not the signal's tick, no buy or sell side). The second decider's seven
conditions skip nothing here: the run program's driver READS AND JOURNALS each of them beside the start as the piece of the options
register it is (tools/decider/closing_options.py, `second_decider_ground_1..3` and `o3a..o3d`, in decide()'s order). The direction of the
order is the rule's own signal's (the platform places the order on the signal's own side; this program names no side).

decider_v2 stays as it is, byte for byte, and stays the run program's default. Pure: no file, no clock, no store. PROVISIONAL AND GROSS."""

from tools.decider import closing_options as co
from tools.decider.programs import decider_v2

NAME = "decider_take_where_readable"
TAKE_WHY = "the packet can be read at the signal's tick; this program skips nothing that can be read: the rule's own signal is taken"
READS_THE_CONDITIONS = True          # the driver journals the seven conditions beside every start asked of this program


def decide(packet):
    """decider_v2's own cannot-read test, asked on the signal line without its quote, conditions and rule and on the state lines alone, so
    that none of its grounds can be reached: a skip there is a cannot-read skip; anything else is a take."""
    lines = [l for l in packet.get("lines", []) if isinstance(l, dict) and l.get("text") and l.get("source")]
    sig = next((l for l in lines if l.get("section") == "signal"), None)
    bare = []
    if sig is not None:
        bare.append(dict(sig, text=co._edit_fields(sig["text"], drop=("bid", "ask", "conditions", "rule"))))
    bare += [l for l in lines if l.get("row_kind") == "state"]
    got = decider_v2.decide(dict(lines=bare, state=packet.get("state")))
    if got["action"] == "skip" and got["why"].startswith(decider_v2.SKIP_WHY_CANNOT_READ):
        return got
    ids = [l["source"] for l in ([sig] if sig else []) + [l for l in lines if l.get("row_kind") == "state"]]
    return dict(action="take", why=TAKE_WHY, rests_on=list(dict.fromkeys(ids)))


# ------------------------------------------------------------------------------------------------------- the claim, as data
# Written before any outcome of this program is seen (none exists: it has never been run). The main session registers it with the graph's
# own tool (`python3 -m tools.kgraph.defend register --claim-file`), the code commit and sha256 filled in there; NOT registered by the builder.
DECISIONS = "tasks/family-research-20261022/research-union-current/root-redesign-20261116/ROOT_GAMEPLAN_DECISIONS.md"
CLAIM = dict(
    claim_key="ticket50:decider:take_where_readable",
    hypothesis="A decider that takes every start whose packet can be read at its tick sends each start to paper, so that each start's own result is seen.",
    exact_claim="The program decider_take_where_readable answers take for every signal whose packet holds the signal line with a buy or sell side and the state at the signal's tick, "
                "and the cannot-read skip otherwise; the seven conditions of decider_v2 are read and journaled beside each start and skip nothing.",
    scope="the natural gas tape, trade days 2023-10-02, 2023-10-03 and 2023-10-17; paper only, on Greg's go; gross; PROVISIONAL",
    mechanism="the second decider's seven conditions have not been tested as skips; a paper test that skips on them cannot tell what the starts they would have skipped did",
    alternatives=["the orders' results are set by the exit and not by the start, so that taking every start tells nothing of the conditions",
                  "the paper venue's own order handling changes what a start's result is, whatever the decider answers"],
    falsifiers=[dict(observation="a start whose packet holds the signal line with a side and the state at its tick is answered anything but take",
                     record="the decision journal's answer rows of a paper run on Greg's go, and tests/agent_program/test_wiring_job_d.py"),
                dict(observation="a condition of the seven changes the program's answer",
                     record="tests/agent_program/test_wiring_job_d.py")],
    artifact_repo="Markets", artifact_path="tools/decider/programs/decider_take_where_readable.py",
    code_commit="0" * 40, artifact_sha256="0" * 64,
    data_manifest_hashes={"none": "no stored data file is read by the claim itself"},
    outcome_visibility=dict(outcome_seen=False, what="no paper outcome of this program has been seen; none exists"),
    inference=False,
    rests_on=[dict(kind="cited", repo="markets-data", path=DECISIONS, line_start=11615, line_end=11615,
                   quote="And we test every possibility. Nothing is observed.", said_by="Greg")],
    proposer="builder run 1019",
)
