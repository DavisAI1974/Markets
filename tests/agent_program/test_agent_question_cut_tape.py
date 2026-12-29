"""THE QUESTION ON THE CUT TAPE (Q-7, the leakage gate): the REAL stored rows of a build day written again up to a chosen row
(the cut-tape check's own cuts and its own way of writing them), the question program run over the cut folder, and every
question at or before the cut held, byte for byte (both ways, by sha256; the last one by its text), to the run over the whole
trade day, which `test_agent_question.py` wrote into `$AQ_OUT`. A question that differs is written whole, both versions.

    RESEARCH_DAY=20231003 AQ_OUT=<folder> RT_SCRATCH=<folder> python3 -m pytest tests/agent_program/test_agent_question_cut_tape.py -s
"""
import gzip
import json
import shutil
import time

import pytest

from tools.decider import agent_question as aq
from tools.decider import agent_sample as sample
from tools.decider import stack_trader as st
from .test_agent_question import OUT, STACKS, said
from .test_real_time_cut_tape import CUTS, DAY, TRADE_DAY, cut_folder, cuts  # noqa: F401


@pytest.fixture(scope="module")
def whole():
    with gzip.open(OUT / f"q-{DAY}.jsonl.gz", "rt", encoding="utf8") as f:
        rows = [json.loads(x) for x in f]
    return {p: tuple(shas) for p, *shas in rows}, json.loads((OUT / f"cut-texts-{DAY}.json").read_text())


@pytest.mark.parametrize("k", range(len(CUTS)))
def test_q7_the_cut_tape(k, cuts, whole):
    what = CUTS[k]
    last, _ = cuts[what]
    shas, texts = whole
    began = time.monotonic()
    loaded = st.load_stacks(STACKS)
    folder = cut_folder(k, last)
    try:
        (folder / "out").mkdir()
        got, last_text, beyond = {}, None, 0
        for tick, _, content in sample.Walker(folder / "wall", TRADE_DAY, loaded, folder / "out"):
            if content is None:
                continue
            if tick.position > last:
                beyond += 1
                continue
            written = {layout: aq.write(content, layout)[0] for layout in aq.LAYOUTS}
            got[tick.position] = tuple(aq.sha(written[layout]) for layout in aq.LAYOUTS)
            last_text = dict(position_on_tape=tick.position, **written)
        assert beyond == 0, f"questions after the cut row: {beyond}"
        expect = {p: s for p, s in shas.items() if p <= last}
        different = sorted(p for p in set(got) | set(expect) if got.get(p) != expect.get(p))
        if different or last_text != texts[what]:
            (OUT / f"cut-differs-{DAY}-{k}.json").write_text(json.dumps(dict(places=different, cut_run=last_text, whole_run=texts[what])))
        assert not different, f"(Q-7) {what}: {len(different)} questions differ, first places {different[:5]}"
        assert last_text == texts[what], f"(Q-7) {what}: the last question before the cut differs in its text"
        said(f"(Q-7) cut {what}: rows up to place {last}; {len(got)} questions the same bytes in both ways as the whole day's, "
             f"the last one by its text; {time.monotonic() - began:.1f} s")
    finally:
        shutil.rmtree(folder, ignore_errors=True)
