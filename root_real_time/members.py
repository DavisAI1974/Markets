"""THE TEN MEMBERS, read at an origin and handed as words: the statements of `root.swing_fitting.the_starts` and
`_look_ahead_at`, `root.fitting_counts.calls_table` and `root.swing_trades`, forward. A member a table does not hold is
said by the stored program's word for that. Each is given as its words (handed) and its values (kept inside)."""
from .names import EMPTY, MEAN, NOT_HERE, SIGN_WORDS, STANDS, WITH

DIPOLE_WITH = "dipole_with_at_the_origin"
LOW_STEPS = "line60_last_call_low_steps_from_the_bail_level"
AGAINST = "origin_{}_flips_with_less_against_{}"
# the starts' four counts at the origin: (line, form)
START_COUNTS = (("line20", f"{MEAN}_weighted"), ("line20", "print_steps_weighted"), ("line20", "print_steps_at_0_3"),
                ("line60", f"{MEAN}_at_0_9"))
CALL_FORM = f"{MEAN}_at_0_9"
CALL_COUNT = f"count_at_the_origin_with_less_against_{CALL_FORM}"
LINE20 = "origin_line20"
AT_THE_QUOTE, THREE_LEVELS = "origin_size_at_the_best_quote", "origin_size_of_the_best_3_levels"
STARTS_ONLY = (DIPOLE_WITH, LOW_STEPS) + tuple(AGAINST.format(line, form) for line, form in START_COUNTS)
CALLS_ONLY = (CALL_COUNT,)
BOTH = (LINE20, AT_THE_QUOTE, THREE_LEVELS)
TEN = STARTS_ONLY + CALLS_ONLY + BOTH


def side(value, sd: int) -> int:
    """Which side of zero a line's value stands on, the trade's way counted up (0: at zero, or nothing traded)."""
    return 0 if value is None else sd * ((value > 0) - (value < 0))


def _sign(value) -> str:
    if value is None:
        return EMPTY
    return SIGN_WORDS[0] if value > 0 else SIGN_WORDS[2] if value < 0 else SIGN_WORDS[1]


def _both(sd: int, e20, readings: tuple) -> dict:
    return {LINE20: STANDS[side(e20, sd)], AT_THE_QUOTE: WITH[sd * readings[0]], THREE_LEVELS: WITH[sd * readings[1]]}


def of_a_start(start: dict, calls, e20, d60, readings: tuple) -> tuple:
    """(words, values) of the ten on a start's line at its origin."""
    sd = start["sd"]
    values = {DIPOLE_WITH: side(d60, sd) == 1}
    words = {DIPOLE_WITH: "true" if values[DIPOLE_WITH] else "false"}
    last = calls.last("line60")
    values[LOW_STEPS] = (None if last is None or last["level"] is None
                         else sd * last["sd"] * last["level"] - start["level"])
    words[LOW_STEPS] = _sign(values[LOW_STEPS])
    for line, form in START_COUNTS:
        name, last = AGAINST.format(line, form), calls.last(line)
        values[name] = None if last is None or last["counts"] is None else sd * last["counts"][form]
        words[name] = _sign(values[name])
    words.update(_both(sd, e20, readings))
    words.update({name: NOT_HERE for name in CALLS_ONLY})
    return words, values


def of_a_call(call: dict, calls, e20, readings: tuple) -> tuple:
    """(words, values) of the ten on a call's line at its origin; its `no_way_out_read` is set."""
    sd, last = call["sd"], calls.last(call["line"])
    read = call["no_way_out_read"] == ""
    values = {CALL_COUNT: sd * last["counts"][CALL_FORM] if read and last["counts"] is not None else None}
    words = {CALL_COUNT: _sign(values[CALL_COUNT])}
    words.update(_both(sd, e20, readings))
    words.update({name: NOT_HERE for name in STARTS_ONLY})
    return words, values
