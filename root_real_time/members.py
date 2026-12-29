"""THE TEN MEMBERS AND EVERY FORM OF THE COUNT AS A MEMBER, read at an origin and handed as words: the statements of
`root.swing_fitting.the_starts`, `the_calls` and `_look_ahead_at`, `root.fitting_counts.calls_table` and
`root.swing_trades`, forward. A member a table does not hold is said by the stored program's word for that. Each is given
as its words (handed); the values of the ten are kept inside too."""
from sys import intern

from .names import EMPTY, FORMS, MEAN, NOT_HERE, SIGN_WORDS, STANDS, TURN_LINES, WITH

DIPOLE_WITH = "dipole_with_at_the_origin"
LOW_STEPS = "line60_last_call_low_steps_from_the_bail_level"
# the families of the count, each over every form (`root.swing_fitting.FORMS`)
AGAINST = "origin_{}_flips_with_less_against_{}"                    # a start: the count of one line, at the origin
CALL_OWN = "flips_buying_less_selling_{}"                           # a call: its line's count, at the call
CALL_TURNED = "count_with_less_against_{}"                          # a call: the same, the call's way counted up
CALL_AT_ORIGIN = "count_at_the_origin_with_less_against_{}"         # a call: its line's count at the origin, its way up
COUNTS_OF_STARTS = tuple(AGAINST.format(line, form) for line in TURN_LINES for form in FORMS)
COUNTS_OF_CALLS = tuple(family.format(form) for family in (CALL_OWN, CALL_TURNED, CALL_AT_ORIGIN) for form in FORMS)
# the starts' four counts at the origin: (line, form)
START_COUNTS = (("line20", f"{MEAN}_weighted"), ("line20", "print_steps_weighted"), ("line20", "print_steps_at_0_3"),
                ("line60", f"{MEAN}_at_0_9"))
CALL_FORM = f"{MEAN}_at_0_9"
CALL_COUNT = CALL_AT_ORIGIN.format(CALL_FORM)
LINE20 = "origin_line20"
AT_THE_QUOTE, THREE_LEVELS = "origin_size_at_the_best_quote", "origin_size_of_the_best_3_levels"
STARTS_ONLY = (DIPOLE_WITH, LOW_STEPS) + tuple(AGAINST.format(line, form) for line, form in START_COUNTS)
CALLS_ONLY = (CALL_COUNT,)
BOTH = (LINE20, AT_THE_QUOTE, THREE_LEVELS)
TEN = STARTS_ONLY + CALLS_ONLY + BOTH
OF_THE_FORMS = tuple(m for m in COUNTS_OF_STARTS + COUNTS_OF_CALLS if m not in TEN)     # the members of the forms beside the ten


def side(value, sd: int) -> int:
    """Which side of zero a line's value stands on, the trade's way counted up (0: at zero, or nothing traded)."""
    return 0 if value is None else sd * ((value > 0) - (value < 0))


def _sign(value) -> str:
    if value is None:
        return EMPTY
    return SIGN_WORDS[0] if value > 0 else SIGN_WORDS[2] if value < 0 else SIGN_WORDS[1]


def _both(sd: int, e20, readings: tuple) -> dict:
    return {LINE20: STANDS[side(e20, sd)], AT_THE_QUOTE: WITH[sd * readings[0]], THREE_LEVELS: WITH[sd * readings[1]]}


def _of_the_forms(words: dict, values: dict, family: str, counts, turn: int) -> None:
    """One family over every form: the count of that form in `counts` times `turn` (`counts` None: the count is not
    there), its word by its sign (a fraction's sign is its numerator's). The values of the members among the ten are kept."""
    for form in FORMS:
        name = intern(family.format(form))             # one string for a column's name, however many lines hold it
        words[name] = _sign(None if counts is None else turn * counts[form].numerator)
        if name in TEN:
            values[name] = None if counts is None else turn * counts[form]


def of_a_start(start: dict, calls, e20, d60, readings: tuple) -> tuple:
    """(words, values) of the ten and of every form's members on a start's line at its origin."""
    sd = start["sd"]
    values = {DIPOLE_WITH: side(d60, sd) == 1}
    words = {DIPOLE_WITH: "true" if values[DIPOLE_WITH] else "false"}
    last = calls.last("line60")
    values[LOW_STEPS] = (None if last is None or last["level"] is None
                         else sd * last["sd"] * last["level"] - start["level"])
    words[LOW_STEPS] = _sign(values[LOW_STEPS])
    for line in TURN_LINES:
        last = calls.last(line)
        _of_the_forms(words, values, AGAINST.format(line, "{}"), None if last is None else last["counts"], sd)
    words.update(_both(sd, e20, readings))
    words.update(dict.fromkeys(COUNTS_OF_CALLS, NOT_HERE))
    return words, values


def of_a_call(call: dict, calls, e20, readings: tuple) -> tuple:
    """(words, values) of the ten and of every form's members on a call's line at its origin; its `no_way_out_read` is set."""
    sd, last = call["sd"], calls.last(call["line"])
    read = call["no_way_out_read"] == ""
    words, values = {}, {}
    _of_the_forms(words, values, CALL_OWN, call["counts"], 1)
    _of_the_forms(words, values, CALL_TURNED, call["counts"], sd)
    _of_the_forms(words, values, CALL_AT_ORIGIN, last["counts"] if read else None, sd)
    words.update(_both(sd, e20, readings))
    words.update(dict.fromkeys(STARTS_ONLY + COUNTS_OF_STARTS, NOT_HERE))
    return words, values
