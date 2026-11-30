"""WHAT EACH OF THE 32 RULES SAYS AT A TICK, AS COLUMNS (ticket 50, run 464, P5e).

Tick by tick over a trade day's daily files in the feed's own order (`row_feed.RowFeed.pairs()`: the stored rows of the daily
files, each made into the platform's message), for each of the 32 rules:
  armed   : buy, sell, buy+sell or none, at this tick (a CL rule: its arming fact is so here; a CX rule: its confirmation holds
            at this print; a manager: its action is called for a standing idea)
  fires   : buy, sell, buy+sell or none (a CL rule: confirmed at the end of its exchange event, or at the fact for CL16 and CL17;
            a CX rule: opened, which the engine does not do while the same rule's idea stands)
  closes  : True where the rule's close condition holds at this tick for an idea of its own that stands (see below)
and, beside them, each ARMING FACT of paper_platform/cl_facts.py that is so at the tick (`fact__<name>`).

THE IDEAS THAT STAND are the table's own and notional: each fire starts one; it ends at its first close. The table makes NO order,
fill, trade or decision, calls nothing of the paper execution and reads nothing that is known only afterwards: every value is
worked out from the tick and what came before it (the CL rules are worked from their rule files, paper_platform/cl_rules_from_files.py;
the CX rules by paper_platform/rulebook.py exactly as the engine calls it). Where the engine defers a close during the settlement
window or does not let a print with no side close an idea, this table does the second and not the first (named in the receipt).

The table is written as `calc-rules_say-<day>-partNNN.parquet`, one file for each part of the daily rows, lined up by position.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path

from tools.decider import feed_rows as fr
from tools.decider import row_feed as rf

LAYER = "calc-rules_say"
SIDES = ("buy", "sell")


def _sides(found):
    found = {s for s in found}
    return "+".join(s for s in SIDES if s in found) or "none"


class RulesSay:
    """`.tick(message)` -> the tick's line (a dict) for a message the platform marks in session, else None (the seat rows)."""

    def __init__(self, trade_day, platform_dir):
        fr.load_engine(platform_dir)
        from databento_dbn import F_MAYBE_BAD_BOOK
        from paper_platform.cl_facts import FACTS, expire_hump
        from paper_platform.cl_rules_from_files import FileRules
        from paper_platform.inputs import StrategyInputs
        from paper_platform import rulebook
        self._bad_book, self._expire_hump, self._rb = F_MAYBE_BAD_BOOK, expire_hump, rulebook
        self.rules = rulebook.catalogue()
        self.names = sorted(self.rules)
        assert len(self.names) == 32, len(self.names)
        self.cx = [r for r in self.rules.values() if r["family"] == "CX"]
        self.entry_cx = [r for r in self.cx if r["role"] != "manager"]
        self.managers = [r for r in self.cx if r["role"] == "manager"]
        self.fact_names = sorted(FACTS)
        self.inputs = StrategyInputs(trade_day)
        self.reader = FileRules(self.rules)
        self.last = self.p = None
        self.unmonitored = {}    # ideas whose observation the engine interrupted: they still hold their rule's place
        self.ideas = {}          # (rule, identity) -> the notional idea, as the engine's open ideas
        self.mgr = {}            # idea key -> {manager id: state}, as the engine's `managers`
        self.hump_ends = []

    @staticmethod
    def columns(rules, fact_names):
        cols = ["position_on_tape", "received_time_ns"]
        for r in sorted(rules):
            cols += [f"{r}__armed", f"{r}__fires", f"{r}__closes"]
        return cols + [f"fact__{n}" for n in fact_names]

    # ------------------------------------------------------------------------------------------------ one message
    def tick(self, message):
        if self.last is not None and message["period"] != "vendor snapshot":
            raw = message["raw"]
            sided = message["in_session"] and raw["action"] == "T" and raw["side"] in ("A", "B")
            self.hump_ends += self._expire_hump(self.inputs, self.reader.facts, raw["ts_recv"] - 1 if sided else raw["ts_recv"])
        if not message["in_session"]:
            return None
        t = self.inputs.at(message)
        self.last = t
        armed = {r: set() for r in self.names}
        fires = {r: set() for r in self.names}
        closes = {r: False for r in self.names}
        so = set()
        # --- the CL rules, worked from their files
        signals = self.reader.at(message, t)
        for f in self.reader.last_facts:
            so.add(f["fact"])
            for rid in self.reader.arming.get(f["fact"], ()):
                armed[rid].add(self.reader._signal(rid, f)["side"])
        print_signals = self.reader.unsided_at(t)
        for f in self.reader.last_unsided_facts:
            so.add(f["fact"])
        for s in print_signals:
            armed[s["rule"]].add(s["side"])
        if t["trade"] and t["aggressor"] is None:
            signals = []
        # --- ideas that stand: their closes (the engine's order: close first, then the new ones open)
        interrupted = t["settlement"] or bool(message["raw"]["flags"] & self._bad_book)
        for key, idea in list(self.ideas.items()):
            rule = self.rules[idea["rule"]]
            close = None
            if rule["family"] == "CL":
                if rule.get("reads_unsided_prints") and t["trade"] and (t["bid"] is None or t["ask"] is None):
                    self.unmonitored[key] = self.ideas.pop(key)       # the engine: "not scored", observation interrupted
                    continue
                close = self.reader.close(idea, message, t)
                if t["trade"] and t["aggressor"] is None and not rule.get("reads_unsided_prints"):
                    close = None
                for expiry, start in self.hump_ends:
                    if idea["rule"] in ("CL07", "CL08") and idea["conditions"].get("hump") == start:
                        close = close or "exhaustion hump ended as prints left its span"
            elif interrupted:
                self.unmonitored[key] = self.ideas.pop(key)
                self.mgr.pop(key, None)
                continue
            else:
                close, missing = self._rb.management(rule, idea["side"], idea["p"], idea["q"], t)
                if missing:
                    self.unmonitored[key] = self.ideas.pop(key)
                    self.mgr.pop(key, None)
                    continue
            if not interrupted:
                self._manage(key, idea, t, armed, fires, closes)
            if close:
                closes[idea["rule"]] = True
                del self.ideas[key]
                self.mgr.pop(key, None)
        self.hump_ends = []
        for s in signals + print_signals:
            if s["rule"] in self.rules:
                fires[s["rule"]].add(s["side"])
                self.ideas[(s["rule"], s["identity"], t["position"])] = dict(s, opened_at=t["position"], closed=False, p=None, q=t)
        # --- the CX rules, as the engine calls them
        if interrupted:
            self.p = None
        elif t["trade"]:
            if self.p:
                standing = {i["rule"] for i in list(self.ideas.values()) + list(self.unmonitored.values())}
                for rule in self.entry_cx:
                    side, missing = self._rb.confirmation(rule, self.p, t)
                    if side:
                        armed[rule["id"]].add(side)
                        if rule["id"] not in standing:
                            fires[rule["id"]].add(side)
                            self.ideas[(rule["id"], self.p["position"], t["position"])] = dict(
                                rule=rule["id"], side=side, identity=self.p["position"], opened_at=t["position"], closed=False, p=self.p, q=t)
            self.p = t
        line = dict(position_on_tape=t["position"], received_time_ns=t["received"])
        for r in self.names:
            line[f"{r}__armed"], line[f"{r}__fires"], line[f"{r}__closes"] = _sides(armed[r]), _sides(fires[r]), closes[r]
        for n in self.fact_names:
            line[f"fact__{n}"] = n in so
        return line

    def _manage(self, key, idea, t, armed, fires, closes):
        """The engine's `manage`, without its events: the managers of this idea's side, each on its own state."""
        active = self.mgr.setdefault(key, {})
        for rule in self.managers:
            if rule["direction"] != idea["side"]:
                continue
            name = rule["id"]
            state = active.get(name)
            if state is not None and "reset_at" in state:
                if self.p is None or self.p["position"] <= state["reset_at"]:
                    continue
                del active[name]
                state = None
            if state is not None:
                if state["finished"]:
                    continue
                action, missing = self._rb.management(rule, idea["side"], state["p"], state["q"], t)
                if action == "exit":
                    state["finished"] = True
                    closes[name] = True
                elif action == "release warning" or missing:
                    active[name] = dict(reset_at=t["position"])
            elif self.p and t["trade"]:
                action, missing = self._rb.manager_action(rule, idea, self.p, t)
                if action:
                    active[name] = dict(p=self.p, q=t, finished=action == "exit")
                    armed[name].add(idea["side"])
                    fires[name].add(idea["side"])


# ---------------------------------------------------------------------------------------------------- the table
def _part_bounds(rows_folder, trade_day):
    import pyarrow.parquet as pq
    from root import tape
    out = []
    for path in tape.stored_row_files(rows_folder, trade_day):
        pos = pq.read_table(path, columns=[fr.POSITION]).column(0).to_numpy()
        out.append((path.stem.rsplit("-", 1)[-1], int(pos.min()), int(pos.max())))
    return out


def write_table(rows_folder, trade_day, platform_dir, instrument_id, out_dir, to_ns=None):
    """Write calc-rules_say-<day>-partNNN.parquet (one for each part of the daily rows) and the receipt. No order, fill or trade is made."""
    import pyarrow as pa
    import pyarrow.parquet as pq
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    day = f"{trade_day:%Y%m%d}"
    bounds = _part_bounds(rows_folder, trade_day)
    feed = rf.RowFeed(rows_folder, trade_day, platform_dir, instrument_id, to_ns=to_ns)
    say = RulesSay(trade_day, platform_dir)
    cols = say.columns(say.names, say.fact_names)
    files, counts, buf, current = [], {}, {c: [] for c in cols}, None

    def flush():
        nonlocal buf
        if current is None or not buf["position_on_tape"]:
            return
        path = out_dir / f"{LAYER}-{day}-{current}.parquet"
        pq.write_table(pa.table(buf), path)
        files.append(dict(name=path.name, rows=len(buf["position_on_tape"]), bytes=path.stat().st_size,
                          sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
        buf = {c: [] for c in cols}

    ticks = 0
    for row, message in feed.pairs():
        line = say.tick(message)
        if line is None:
            continue
        ticks += 1
        part = next(name for name, lo, hi in bounds if lo <= line["position_on_tape"] <= hi)
        if part != current:
            flush()
            current = part
        for c in cols:
            buf[c].append(line[c])
        for r in say.names:
            for k in ("armed", "fires"):
                counts[f"{r}__{k}"] = counts.get(f"{r}__{k}", 0) + (line[f"{r}__{k}"] != "none")
            counts[f"{r}__closes"] = counts.get(f"{r}__closes", 0) + bool(line[f"{r}__closes"])
    flush()
    receipt = dict(layer=LAYER, trade_day=trade_day.isoformat(), ticks=ticks, files=files, columns=len(cols),
                   counts_of_ticks_by_rule_and_column=counts,
                   made_by="tools/decider/rules_say.py; no order, fill, trade or decision; nothing known only afterwards; no column begins `after.`",
                   closes_note="a notional idea of each fire (CX13 and CX14's release warning ends their idea, as the engine ends it, and is counted as a close); a print with no side closes no CL idea (as the engine); a close during the settlement window is NOT deferred here (the engine defers it)",
                   cl_rules_from="paper_platform/cl_rules_from_files.py and the rule files' own keys; CX rules by paper_platform/rulebook.py")
    (out_dir / f"CALC-rules_say-{day}.json").write_text(json.dumps(receipt, indent=1))
    return receipt


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("trade_day", help="YYYY-MM-DD")
    ap.add_argument("--rows", required=True)
    ap.add_argument("--platform", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--plan", default="ngx3-12be6ea6e40347def5f574b1c2f36093bba99200-giveback20.json")
    ap.add_argument("--to-ns", type=int, default=None)
    a = ap.parse_args(argv)
    day = dt.date.fromisoformat(a.trade_day)
    iid = rf.instrument_id_of(Path(a.platform) / "paper_platform" / "execution_plans" / a.plan)
    r = write_table(a.rows, day, a.platform, iid, a.out, a.to_ns)
    print(json.dumps({k: r[k] for k in ("trade_day", "ticks", "columns", "files")}, indent=1))


if __name__ == "__main__":
    main()
