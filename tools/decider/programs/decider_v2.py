"""decider_v2: a written decider that reads the data at the signal's own tick. One function, `decide(packet)`.

Pure: standard library only, no file, no clock, no store (a program is run in a fresh interpreter with no Markets
code on its path, so the first decider's three conditions that need no state are carried here, read the same way).
It never raises. Every skip names its ground, one of seven conditions below, each with what it rests on written
directly above it. The hold and the exit are not decided here. Nothing here was scored, nothing was tried.

NO CRYPTO NUMBER IS A THRESHOLD HERE (Greg, 2026-11-23, Markets CLAUDE.md: "The crypto work gives the FORMULAS and
nothing else"). Neither the research's figure for a strong divergence nor its reversal share is carried. Each
condition below reads a SIGN or a DIRECTION OF MOVE. No number is invented.
"""

import json
import math
import re

# TAKE OR SKIP WHEN THE PACKET GIVES NO GROUND (Greg, 2026-11-29, asked "skip or take when a packet gives no ground":
# "If we don't have a good signal we should skip", then "Do what is best"; the main session's choice on those words).
# ONE RULE: the rule's own signal is the ground to take; the decider skips when something in the packet speaks against
# the signal, and says what; it SKIPS when the packet does not hold what it needs to read at the signal's tick (no signal
# line, no state at the tick): it cannot read, so it does not trade; with the state there and nothing against, the
# signal stands and the answer is take. So the "no ground" case is two named things, not one constant:
CANNOT_READ_ACTION = "skip"
STANDS_ACTION = "take"

# tools/kgraph/ingest_decisions.py line 63 ties a take to a claim by exactly these words: they must not change.
TAKE_WHY = "no ground in the packet to skip; the rule's own signal stands"
SKIP_WHY_CANNOT_READ = "the packet does not hold what is needed to read at the signal's tick; the rule's own signal is not taken"

# Rules whose SIDE text puts the trade WITH the move the quote just made (so the price drift's sign is the trade's own).
# v1's list (CL01 "BUY for the best offer up", CL03 the same, CL06 "BUY when both stepped up", CL13 "BUY when a buyer
# paid up", CL15 "the ORIGINAL direction", CL16 "with the step") and CL10, whose own SIDE line reads "BUY for a run up. SELL
# for a run down. (With the price.)" (platform rules/CL10.json at 28d4dbb). CL05, CL07, CL08 read the lines themselves
# and are left out as in v1.
WITH_THE_MOVE = ("CL01", "CL03", "CL06", "CL13", "CL15", "CL16", "CL10")
# CONDITION 7 does not read CL10: its own trigger is "the dipole line stands on the OTHER side" of the run, so a skip on the
# 60-second line against the trade would skip nearly all of it, which is what the first decider's challenge raised.
NOT_READ_ON_THE_DIPOLE = ("CL10",)

DIPOLE_WIDTH_S = "60"              # the identity of the dipole line (Markets CLAUDE.md: the DIPOLE line is the last 60 seconds)
EXHAUSTION_WIDTH_S = "20"          # the identity of the line (Markets CLAUDE.md: the EXHAUSTION line is the last 20 seconds)

_FIELD = re.compile(r"(?:^|; )(\w+)=")


def _fields(text):
    """The `name=value` pairs of a packet line (after its first ' | ')."""
    body = text.split(" | ", 1)[1] if " | " in text else text
    marks = list(_FIELD.finditer(body))
    out = {}
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(body)
        out[m.group(1)] = body[m.end():end].strip()
    return out


def _json(s):
    try:
        return json.loads(s) if s else None
    except ValueError:
        return None


def _int(s):
    try:
        return int(s)
    except (TypeError, ValueError):
        return None


def _num(s):
    """A finite number from a line's text; None for 'empty', 'null', a word or a non-finite value."""
    try:
        v = float(s)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _order(line):
    return (line.get("known_at_ns") or 0, line.get("sequence") or 0)


def _cannot_read(missing, ids):
    """The packet does not hold what is needed to read at the signal's tick: skip, saying exactly what was missing."""
    return {"action": CANNOT_READ_ACTION, "why": f"{SKIP_WHY_CANNOT_READ} ({missing})", "rests_on": list(dict.fromkeys(i for i in ids if i))}


def _via(*fields):
    """What a `why` says when a value was read from a field of the packet and not from a line: the field, by name. (`rests_on` takes
    only ids of lines that are in the packet, tools/decider/serve.py, so a field is named here and not there.)"""
    fields = [f for f in fields if f]
    return f" (read from the packet's own {' and '.join(fields)}, there being no such state line)" if fields else ""


def _stands(ids):
    """The state is there and no condition speaks against the signal: the rule's own signal stands."""
    return {"action": STANDS_ACTION, "why": TAKE_WHY, "rests_on": list(dict.fromkeys(i for i in ids if i))}


def _skip(why, ids):
    return {"action": "skip", "why": why, "rests_on": list(dict.fromkeys(i for i in ids if i))}


def decide(packet):
    try:
        return _decide(packet)
    except Exception as e:  # a packet this reader cannot read: it cannot read, so it skips, with the reason said
        return _cannot_read(f"the packet could not be read: {type(e).__name__}", [])


def _decide(packet):
    lines = [l for l in packet.get("lines", []) if isinstance(l, dict) and l.get("text") and l.get("source")]
    sig = next((l for l in lines if l.get("section") == "signal"), None)
    if sig is None:
        return _cannot_read("the packet holds no signal line", [])
    f = _fields(sig["text"])
    side = f.get("side")
    sig_id = sig["source"]
    rule = f.get("rule") or packet.get("rule")
    rows = [(l, _fields(l["text"])) for l in lines if l.get("row_kind") in ("signal", "paper order", "fill")]

    # CONDITIONS 1 to 3 are decider_v1's three conditions that read no number of a crypto market, carried as v1 reads
    # them (its page and its ten claims give their grounds; here they are not new claims but the same code).
    # CONDITION 1 (v1 1), a standing warning against adding on this side. Rests on CX13 "Suspend additions to the
    # upward position" and CX14 for the downward; applying it to any rule's opening signal is an INFERENCE.
    for ln, g in rows:
        if g.get("action") == "suspend additions" and g.get("side") == side and g.get("trade_id"):
            same = [l for l, h in rows if h.get("trade_id") == g["trade_id"]]
            if max(same, key=_order) is ln:
                return _skip(f"[suspended-additions] {g.get('rule')} suspended additions on the {side} side and "
                             "has not released or ended that warning.", [sig_id, ln["source"]])

    # CONDITION 2 (v1 2), a second opening of the same run of the quote by the same rule. Rests on CL16 "The same run
    # of the quote never opens a second trade".
    cond = _json(f.get("conditions"))
    if isinstance(cond, dict) and cond.get("run") is not None and cond.get("quote") is not None:
        for ln, g in rows:
            if ln.get("section") == "same_rule" and g.get("action") == "open" and g.get("rule") == rule:
                c2 = _json(g.get("conditions"))
                if isinstance(c2, dict) and c2.get("run") == cond["run"] and c2.get("quote") == cond["quote"]:
                    return _skip(f"[same-run] {rule} already opened a trade on run {cond['run']} of the "
                                 f"{cond['quote']}, and its text opens again only at the next run.",
                                 [sig_id, ln["source"]])

    # CONDITION 3 (v1 3), a quote that is crossed or locked at the signal. Rests on CL06 "Not while the best offer is
    # at or below the best bid"; using it for every rule is an INFERENCE.
    bid, ask = _int(f.get("bid")), _int(f.get("ask"))
    if bid is not None and ask is not None and ask <= bid:
        return _skip(f"[crossed-quote] the best offer {ask} is at or below the best bid {bid} at the signal.", [sig_id])

    # The data at the signal's own tick (ticket 38). With no `state:` line there is nothing of it to read: the answer
    # is the cannot-read skip (Greg, 2026-11-29), and v1's divergence skip (which carries a crypto figure) is not carried.
    by_id = {l["source"]: l for l in lines}
    if not any(i.startswith("state:") for i in by_id) and not packet.get("state"):
        return _cannot_read("the packet holds no state at the signal's tick",
                            [sig_id] + [l["source"] for l in lines if l.get("section") == "rule"][:1])

    # THE STATE'S OWN TIME IS THE SIGNAL'S TICK. A state line carries its time as `known_at_ns` (the state's own
    # `known_at_tape_ns`, tools/kgraph/signal_packet.py `state_lines`), and the packet's `state` carries it as `known_at_tape_ns`;
    # the signal line carries its tick as `known_at_ns`. A state whose time is not that tick is not the state at the tick: the
    # rule is that a decider skips when the packet does not hold what it needs to read AT THE SIGNAL'S TICK.
    tick = sig.get("known_at_ns")
    state_ids = [i for i in by_id if i.startswith("state:")]
    times = [(i, by_id[i].get("known_at_ns")) for i in state_ids]
    if isinstance(packet.get("state"), dict):
        times.append((None, packet["state"].get("known_at_tape_ns")))
    wrong = [(i, t) for i, t in times if type(t) is not int or t != tick]
    if type(tick) is not int or not times or wrong:
        what = ("the signal line holds no tick" if type(tick) is not int else
                "the state holds no time" if not times else
                "the state's time " + ", ".join(f"{t} ({i or 'the packet state'})" for i, t in wrong) + f" is not the signal's tick {tick}")
        return _cannot_read(what, [sig_id] + [i for i, _ in wrong if i])

    # A signal that names no buy or sell side cannot be read against a line's sign: the cannot-read skip, not a take.
    if side not in ("buy", "sell"):
        return _cannot_read(f"the signal line holds no buy or sell side (side={side})", [sig_id])

    read = [sig_id]
    sgn = 1 if side == "buy" else -1
    eligible = rule in WITH_THE_MOVE

    # The 20-second line at this tick: from its line, else from the packet's structure.
    now, now_id, now_field = _exhaustion_now(packet, by_id)
    if now_id:
        read.append(now_id)
    before, before_id = _exhaustion_before(packet, by_id, tick)
    if before_id:
        read.append(before_id)

    # CONDITION 4 (new), DIVERGENCE AT THE SIGNAL'S OWN TICK, by sign. Rests on Markets CLAUDE.md "Dipole research
    # (standing)": "DIVERGENCE -- aligned_flow = imb_level x sign(price_drift)", and "markets are follow-the-leader
    # (a trend = a flow) until the leader exhausts -> new leader, usually opposite". The rule's SIDE puts the drift's
    # sign on the trade's side for the rules in WITH_THE_MOVE. The research's number for "strong" is a crypto
    # measurement and is not carried: any aligned flow below zero is a divergence here. INFERENCES: that the line now
    # at the tick (the 20-second exhaustion line) is the flow the formula means, and that "any negative" stands for
    # "strong".
    if eligible and now is not None:
        aligned = now * sgn
        if aligned < 0:
            return _skip(f"[divergence-at-tick] {rule} goes {side} with the move while the 20-second line at this tick "
                         f"({now}) is on the other side (aligned flow {aligned:.4g}){_via(now_field)}.", [sig_id, now_id])

    # CONDITION 5 (new), THE LEADER WEAKENING. Rests on the same bullet: "EXHAUSTION -- the dipole COLLAPSING toward
    # 0.5 (leader weakening; the MOVE toward balance, NOT the discrete crossing, which is a coin flip)". A trade made
    # with the move, on the line's own side, while that line has moved toward balance since its earlier read (the
    # read just before this tick's trade) and has not crossed. INFERENCES: that "toward 0.5" on the research's scale
    # is "toward 0" on ours, and that the line just before this tick's trade is the earlier read.
    if eligible and now is not None and before is not None:
        a, b = now * sgn, before * sgn
        if b > 0 and 0 <= a < b:
            return _skip(f"[leader-weakening] {rule} goes {side} with the move on the 20-second line's own side, and "
                         f"that line moved toward balance from {before} to {now} since its earlier read{_via(now_field)}.",
                         [sig_id, now_id, before_id])

    # CONDITION 7 (new), THE 60-SECOND DIPOLE LINE STANDS AGAINST THE TRADE, by sign. Rests on CL11's text: "runs with the
    # dipole against them took a second step somewhat less often" (its figure of cells is not carried), and on CX01 and
    # CX02, whose entries need the dipole line on the trade's own side ("Both stay positive", "Both stay negative").
    # A buy with the 60-second line below zero, a sell with it above zero. INFERENCES: that the sentence about a run's
    # first step carries to the entry of these six rules, and that the line at the tick is the dipole line those texts
    # name. CL10, which enters by design while the dipole is on the other side, is in WITH_THE_MOVE but not read here.
    dip, dip_id, dip_field = _dipole_now(packet, by_id)
    if dip_id:
        read.append(dip_id)
    if eligible and rule not in NOT_READ_ON_THE_DIPOLE and dip is not None and dip * sgn < 0:
        return _skip(f"[dipole-against] {rule} goes {side} with the move while the 60-second dipole line at this tick "
                     f"({dip}) stands on the other side{_via(dip_field)}.", [sig_id, dip_id])

    # CONDITION 6 (new), THE BOOK LEANS AGAINST THE TRADE, by sign. Rests on Markets CLAUDE.md "The merged signal
    # architecture": "book imbalance + flow + exhaustion = direction + magnitude". The first level of each side is
    # read: a BUY with more size resting at the offer than at the bid, a SELL with more at the bid than at the offer.
    # INFERENCES: that the imbalance the sentence names is the first level's size of one side against the other, and
    # that its direction is a ground to set aside a trade the other way.
    if eligible:
        bsz, bid_id, bid_field = _book_size(packet, by_id, "bid")
        asz, ask_id, ask_field = _book_size(packet, by_id, "ask")
        if bid_id:
            read.append(bid_id)
        if ask_id:
            read.append(ask_id)
        if bsz is not None and asz is not None:
            against = asz > bsz if side == "buy" else bsz > asz
            if against:
                return _skip(f"[book-against] {rule} goes {side} while the first level holds {bsz} at the bid and "
                             f"{asz} at the offer, which leans against it{_via(bid_field, ask_field)}.", [sig_id, bid_id, ask_id])

    rule_line = next((l["source"] for l in lines if l.get("section") == "rule"), None)
    return _stands(read + ([rule_line] if rule_line else []))


def _exhaustion_now(packet, by_id):
    ln = by_id.get("state:exhaustion")
    if ln is not None:
        g = _fields(ln["text"])
        return (_num(g.get("value")) if g.get("width_s") == EXHAUSTION_WIDTH_S else None), "state:exhaustion", None
    fl = (packet.get("flow_lines") or {}).get("exhaustion")
    if isinstance(fl, dict) and str(fl.get("width_s")) == EXHAUSTION_WIDTH_S and isinstance(fl.get("value"), (int, float)) \
            and not isinstance(fl.get("value"), bool) and math.isfinite(fl["value"]):
        return float(fl["value"]), None, "flow_lines.exhaustion"
    return None, None, None


def _dipole_now(packet, by_id):
    ln = by_id.get("state:dipole")
    if ln is not None:
        g = _fields(ln["text"])
        return (_num(g.get("value")) if g.get("width_s") == DIPOLE_WIDTH_S else None), "state:dipole", None
    fl = (packet.get("flow_lines") or {}).get("dipole")
    if isinstance(fl, dict) and str(fl.get("width_s")) == DIPOLE_WIDTH_S and isinstance(fl.get("value"), (int, float)) \
            and not isinstance(fl.get("value"), bool) and math.isfinite(fl["value"]):
        return float(fl["value"]), None, "flow_lines.dipole"
    return None, None, None


def _exhaustion_before(packet, by_id, tick):
    """The value of `exhaustion_before` and the line it came from; (None, None), as when there is no earlier read at all, unless the
    read is of the 20-second line (every width the packet gives for the exhaustion flow says 20 seconds, and it gives at least one)
    and its time (the `state:before` line's own `known_at_ns`) is a time and not later than the signal's tick."""
    ln = by_id.get("state:before")
    if ln is None:
        return None, None
    t = ln.get("known_at_ns")
    if type(t) is not int or type(tick) is not int or t > tick:
        return None, None
    widths = []
    el = by_id.get("state:exhaustion")
    if el is not None:
        widths.append(_fields(el["text"]).get("width_s") == EXHAUSTION_WIDTH_S)
    fl = packet.get("flow_lines")
    fl = fl.get("exhaustion") if isinstance(fl, dict) else None
    if isinstance(fl, dict):
        widths.append(str(fl.get("width_s")) == EXHAUSTION_WIDTH_S)
    st = packet.get("state")
    si = ((st.get("inputs") or {}).get("strategy_inputs") or {}).get("exhaustion") if isinstance(st, dict) and isinstance(st.get("inputs"), dict) else None
    if isinstance(si, dict) and "width" in si:
        w = si["width"]
        widths.append(type(w) is int and w == int(EXHAUSTION_WIDTH_S) * int("1000000000"))
    if not widths or not all(widths):
        return None, None
    return _num(_fields(ln["text"]).get("exhaustion_before")), "state:before"


def _book_size(packet, by_id, side):
    sid = f"state:book:{side}:1"
    ln = by_id.get(sid)
    if ln is not None:
        return _num(_fields(ln["text"]).get("size")), sid, None
    book = (packet.get("state") or {}).get("book") if isinstance(packet.get("state"), dict) else None
    lv = book.get(side) if isinstance(book, dict) else None
    if isinstance(lv, list) and lv and isinstance(lv[0], dict):
        s = lv[0].get("size")
        if isinstance(s, (int, float)) and not isinstance(s, bool):
            return float(s), None, f"state.book.{side}[0].size"
    return None, None, None
