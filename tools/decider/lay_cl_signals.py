"""THE CL RULES WORKED FROM THEIR FILES, LAID BESIDE A KEPT JOURNAL, SIGNAL BY SIGNAL (ticket 50, run 464, P5d).

Drives the platform's Engine (messages only: no session, no paper execution, no order, fill or trade) over the stored rows of a
trade day from place 0, with `paper_platform/cl_rules_from_files.py` standing in for the reference CL code, and lays the engine's
CL `open` and `close` events inside the stretch beside the `signal` rows of a kept journal (events.jsonl.gz of a run): for each
signal its rule, action, place, received time, side, reason, trigger (identity) and conditions. Every signal of either side gets its
own line in `cl-signals-laid-<day>.jsonl` with `match`: both | only_journal | only_file_driven | differ (and what differs); nothing
is dropped or counted away. The receipt holds counts by rule and kind, no rate.

  python3 -m tools.decider.lay_cl_signals --rows <stored files of the trade day> --platform <platform> --trade-day 2023-10-02 \\
      --from-ns 1696199400000000000 --to-ns 1696201200000000000 --journal <run>/events.jsonl.gz --out <folder> [--first N]

THE WHOLE-STRETCH RUN IS THE MAIN SESSION'S, on Greg's go. `--first N` lays only the first N rows of the stretch.
"""

import argparse
import datetime as dt
import gzip
import json
from pathlib import Path

from tools.decider import feed_rows as fr
from tools.decider import row_feed as rf

KEYS = ("rule", "action", "position", "received", "side", "reason", "trigger", "conditions")


class _FileDriven:
    """Stands where engine.cl and engine.unsided_print_rules stand, both worked from the rule files."""

    def __init__(self, file_rules):
        self.f = file_rules
        self.unsided_print_rules = self                     # the engine asks the second one `at(t)` and `close(idea)`

    hump = property(lambda s: s.f.hump, lambda s, v: setattr(s.f, "hump", v))

    def at(self, a, b=None):
        return self.f.at(a, b) if b is not None else self.f.unsided_at(a)

    def close(self, idea, m=None, t=None):
        return self.f.close(idea, m, t)


class _Unsided:
    def __init__(self, f):
        self.f = f

    def at(self, t):
        return self.f.unsided_at(t)

    def close(self, idea):
        return self.f.close(idea, None, None)


def _norm(x):
    return json.loads(json.dumps(x, default=str))


def lay(rows, platform, trade_day, from_ns, to_ns, journal, out, first=None):
    fr.refuse_the_test_day(trade_day)
    fr.load_engine(platform)
    from paper_platform.cl_rules_from_files import FileRules
    from paper_platform.engine import Engine
    from paper_platform.rulebook import catalogue
    bound = fr.end_of_first(rows, trade_day, from_ns, to_ns, first) if first else to_ns
    eng = Engine(trade_day, "lay-cl-signals", catalogue())
    f = FileRules(catalogue())
    eng.cl = _FileDriven(f)
    eng.unsided_print_rules = _Unsided(f)
    plan = "ngx3-12be6ea6e40347def5f574b1c2f36093bba99200-giveback20.json"
    feed = rf.RowFeed(rows, trade_day, platform, rf.instrument_id_of(Path(platform) / "paper_platform" / "execution_plans" / plan), to_ns=bound)
    mine = []
    for _, message in feed.pairs():
        for ev in eng.tick(message):
            # an idea opened in the warm-up (before from_ns) is not in a run that starts at from_ns: its close is left out here too
            if (ev["rule"].startswith("CL") and ev["action"] in ("open", "close") and from_ns <= ev["received"] < bound
                    and (ev["action"] == "open" or ev["entry"]["received"] >= from_ns)):
                mine.append({k: _norm(ev.get(k)) for k in KEYS})
    theirs = []
    with gzip.open(journal, "rt") as fh:
        for line in fh:
            r = json.loads(line)
            if r["kind"] == "signal" and r["rule"].startswith("CL") and r["action"] in ("open", "close") and from_ns <= r["received"] < bound:
                theirs.append({k: _norm(r.get(k)) for k in KEYS})
    key = lambda s: (s["rule"], s["action"], s["position"], s["received"], s["side"])
    pool = {}
    for s in theirs:
        pool.setdefault(key(s), []).append(s)
    lines, counts = [], {}
    for s in mine:
        other = (pool.get(key(s)) or [None]).pop(0) if pool.get(key(s)) else None
        if other is None:
            match, why = "only_file_driven", []
        else:
            why = [k for k in KEYS if s[k] != other[k]]
            match = "differ" if why else "both"
        lines.append(dict(match=match, differs_in=why, file_driven=s, journal=other))
    for rest in pool.values():
        lines += [dict(match="only_journal", differs_in=[], file_driven=None, journal=s) for s in rest]
    for ln in lines:
        s = ln["file_driven"] or ln["journal"]
        k = f"{s['rule']} {s['action']} {ln['match']}"
        counts[k] = counts.get(k, 0) + 1
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    day = f"{trade_day:%Y%m%d}"
    (out / f"cl-signals-laid-{day}.jsonl").write_text("".join(json.dumps(l) + "\n" for l in lines))
    receipt = dict(trade_day=trade_day.isoformat(), from_ns=from_ns, to_ns=bound, rows_first=first, journal=str(journal),
                   file_driven_signals=len(mine), journal_signals=len(theirs), lines=len(lines), counts=dict(sorted(counts.items())),
                   made_by="tools/decider/lay_cl_signals.py: the Engine driven by messages alone, no order, fill or trade")
    (out / f"cl-signals-laid-receipt-{day}.json").write_text(json.dumps(receipt, indent=1))
    return receipt


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    for a in ("--rows", "--platform", "--journal", "--out"):
        ap.add_argument(a, required=True)
    ap.add_argument("--trade-day", required=True)
    ap.add_argument("--from-ns", type=int, required=True)
    ap.add_argument("--to-ns", type=int, required=True)
    ap.add_argument("--first", type=int, default=None)
    a = ap.parse_args(argv)
    r = lay(a.rows, a.platform, dt.date.fromisoformat(a.trade_day), a.from_ns, a.to_ns, a.journal, a.out, a.first)
    print(json.dumps({k: r[k] for k in ("file_driven_signals", "journal_signals", "lines", "counts")}, indent=1))


if __name__ == "__main__":
    main()
