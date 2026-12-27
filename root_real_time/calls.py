"""THE CALLS, one for each hump, in two parts: at the call's tick its old stretch, its standings and the count of flips;
at its origin whether its level broke in its own event, and so why no way out is read. The statements of
`root.swing_fitting.the_calls`, `standings` and `counted`, forward, in exact fractions."""
from bisect import bisect_left, bisect_right, insort
from fractions import Fraction

from .errors import RealTimeRootError
from .names import A_TRADE, FIGURES, FORMS, LEAVING, MEAN, NO_LOW, NO_START, NOT_SEEN, TURN_LINES

NAMES = tuple(TURN_LINES)                              # line20, line60
KEY_ROOM = 10 ** 9                                     # a call's key: the line's number times this, plus the hump's
SHORT = tuple(short for short, _ in FIGURES)           # the four figures' names
WEIGHTED = None
# the forms of the count that are made: for each line (the form's name, the standing it reads, its tenth)
# (line20's mean at 0.9 is made inside: the count member of a line20 call's line at its origin reads it)
MADE = dict(line20=((f"{MEAN}_weighted", MEAN, WEIGHTED), ("print_steps_weighted", "print_steps", WEIGHTED),
                    ("print_steps_at_0_3", "print_steps", 3), (f"{MEAN}_at_0_9", MEAN, 9)),
            line60=((f"{MEAN}_at_0_9", MEAN, 9), ("fall_into_the_low_at_0_8", "fall_into_the_low", 8)))
HANDED_COUNTS = dict(line20=(), line60=tuple(form for form, _, _ in MADE["line60"]))     # on the rows of stack-calls
HANDED_STANDINGS = ("prints", "contracts", "print_steps", "fall_into_the_low", MEAN)
if any(form not in FORMS for rules in MADE.values() for form, _, _ in rules):
    raise RealTimeRootError("a form of the count that is made is not one of the stored program's forms")


def _float(value):
    return None if value is None else float(value)


class Calls:
    def __init__(self):
        self.by_line = {name: [] for name in NAMES}    # every call that has a tick, in the order of its hump
        self._flips_held = {name: {short: [] for short in SHORT} for name in NAMES}
        self._count = {name: {form: Fraction(0) for form, _, _ in MADE[name]} for name in NAMES}
        self._first_flip = {name: None for name in NAMES}

    def make(self, hump: dict, prints, position: int, received: int, value) -> dict:
        """PART (a), at the call's tick: `hump` as the line holds it, `value` the line's value standing at the tick."""
        name, sd, number = hump["line"], hump["side"], hump["hump"]
        if number >= KEY_ROOM:
            raise RealTimeRootError(f"{name}: hump {number} reaches the room of a call's key")
        level, figures = prints.old_stretch(sd, hump["first"], hump["print"], hump["leaving"])
        standing = {}
        for short in SHORT:
            held, v = self._flips_held[name][short], figures[short]
            standing[short] = None if v is None or not held else Fraction(bisect_left(held, v) + bisect_right(held, v),
                                                                          2 * len(held))
        four = [standing[short] for short in SHORT]
        standing[MEAN] = None if any(v is None for v in four) else sum(four) / 4
        if hump["flip"]:
            for short in SHORT:
                if figures[short] is not None:
                    insort(self._flips_held[name][short], figures[short])
            self._first_flip[name] = self._first_flip[name] or sd
            for form, of, tenth in MADE[name]:
                v = standing[of]
                if v is None:
                    continue
                if tenth is WEIGHTED:
                    self._count[name][form] += sd * v
                elif v >= Fraction(tenth, 10):
                    self._count[name][form] += sd
        call = dict(key=NAMES.index(name) * KEY_ROOM + number, line=name, hump=number, sd=sd, flip=hump["flip"],
                    tick=position, tick_received=received, leaving=hump["leaving"], level=level, seen=None if value is None else (sd * value) > 0, figures=figures,
                    standing=standing, broke=False,
                    counts=dict(self._count[name]) if self._first_flip[name] is not None else None,
                    no_way_out_read=None, origin_position=None, origin_received=None)
        call["seen"] = bool(call["seen"])
        self.by_line[name].append(call)
        return call

    def last(self, name: str):
        """The last call of a line made so far: at an origin, the last whose tick is at or before it (None: none)."""
        calls = self.by_line[name]
        return calls[-1] if calls else None

    @staticmethod
    def a_print(call: dict, steps: int) -> None:
        """A print of the call's own exchange event, at its tick or after: whether it broke the level."""
        if call["level"] is not None and call["sd"] * steps < call["level"]:
            call["broke"] = True

    @staticmethod
    def why(call: dict) -> str:
        """PART (b), at the call's origin: empty where the ways out are read, else why not."""
        if call["level"] is None:
            return NO_LOW
        if not call["seen"]:
            return NOT_SEEN
        return NO_START if call["broke"] else ""

    @staticmethod
    def apart(call: dict) -> tuple:
        """(`apart`, `apart_free`) of a call, at its origin."""
        why = call["no_way_out_read"]
        return why != "", not (call["seen"] and why in ("", NO_LOW, NO_START))

    @staticmethod
    def handed(call: dict) -> dict:
        """The row of `stack-calls`, given back at the call's tick."""
        row = dict(call_line=call["key"], hump=call["hump"], line=call["line"],
                   began_by=LEAVING if call["leaving"] else A_TRADE, way=call["sd"], is_a_flip=call["flip"],
                   seen_at_its_tick=call["seen"], tick_received_ns=call["tick_received"], tick_position_on_tape=call["tick"])
        row.update({f"standing__{s}": _float(call["standing"][s]) for s in HANDED_STANDINGS})
        row.update({f"flips_buying_less_selling_{form}": None if call["counts"] is None else float(call["counts"][form])
                    for form in HANDED_COUNTS[call["line"]]})
        return row
