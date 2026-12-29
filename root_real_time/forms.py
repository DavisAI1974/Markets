"""EVERY FORM OF THE COUNT OF FLIPS, each its own running count on its own line, carried forward call by call: the
statements of `root.swing_fitting.counted` (679 and 686 to 699), in exact fractions. A form is every flip, or one of the
five standings at a tenth (the flips so far with it at or above) or weighted (its sum, empty counted 0). A call reads its
own standings, which read earlier flips only, so every form is known at the call's tick."""
from fractions import Fraction

from .errors import RealTimeRootError
from .names import FIGURES, FORMS, MEAN

STANDING_NAMES = (*(short for short, _ in FIGURES), MEAN)
WEIGHTED = None                                        # in place of a tenth


def _rule(form: str) -> tuple:
    """(the form, the standing it reads (None: every flip), its tenth as a fraction (None: weighted or every flip))."""
    if form.endswith("_weighted"):
        return form, form[:-len("_weighted")], WEIGHTED
    if "_at_0_" in form:
        of, tenth = form.rsplit("_at_0_", 1)
        return form, of, Fraction(int(tenth), 10)
    return form, None, None


RULES = tuple(_rule(form) for form in FORMS)
if sum(of is None for _, of, _ in RULES) != 1 or any(of is not None and of not in STANDING_NAMES for _, of, _ in RULES):
    raise RealTimeRootError("a form of the count is not every flip and reads none of the five standings")
COUNT_COLUMNS = tuple(f"flips_buying_less_selling_{form}" for form in FORMS)     # the columns of `stack-calls`


def none_counted() -> dict:
    return {form: Fraction(0) for form in FORMS}


def a_flip(count: dict, standing: dict, sd: int) -> None:
    """One flip to the side `sd`, with its own standings, into the counts of its line."""
    for form, of, tenth in RULES:
        if of is None:
            count[form] += sd
        elif standing[of] is None:
            continue
        elif tenth is WEIGHTED:
            count[form] += sd * standing[of]
        elif standing[of] >= tenth:
            count[form] += sd


def columns(counts) -> dict:
    """The columns of a call's row; `counts` None (before the line's first flip): every one empty."""
    return {column: None if counts is None else float(counts[form]) for form, column in zip(FORMS, COUNT_COLUMNS)}
