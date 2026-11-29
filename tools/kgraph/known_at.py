"""Ticket 38, part B: WHERE EACH GROUP OF COLUMNS OF EACH STORED LAYER GOES, as data (markets-data commit 4f228270, file
tasks/family-research-20261022/research-union-current/paper-trading-20261123/tickets-44-20261124/KNOWN_AT_TABLE_38_20261129.json: its
`entries` as they stand after its `changes`). Every column of every stored layer is in exactly one entry; a column no entry names, or
two entries naming one column, is an error that names the layer and the column. An entry is only added to: a changed entry is a new
entry in the source file with its date and the run that showed it, and a new commit of this module.

Kinds (the six the file uses):
  tick        the row's own tick: its received time first, its tape position breaking a tie, at or before the signal's own tick.
              `time` is the column that holds the received time, or None with `via_rows`: the received time is read from the stored
              rows at the row's `pos` position.
  known       by the row's known time and known position (`time`, `pos`), at or before the signal's own tick.
  moment      by the row's moment and position (`time`, `pos`), at or before the signal's own tick.
  end         by a named end time (`time`; a tuple of two names = the later of the two), the position `pos` breaking a tie when the
              row has one; with `strict` the row is placed only when its instant is strictly before the signal's nanosecond. A row
              with no such time goes to the afterwards layer.
  afterwards  kept, joined to every decision, out of the packet a decider reads at the instant.
  out         the crypto and ng program's own trades: out of the packet and out of the afterwards layer.
"""

SOURCE_COMMIT = "4f228270ed92834381e661da1dfe3e3eeba1c5ef"
SOURCE_FILE = ("tasks/family-research-20261022/research-union-current/paper-trading-20261123/tickets-44-20261124/"
               "KNOWN_AT_TABLE_38_20261129.json")
KINDS = ("tick", "known", "moment", "end", "afterwards", "out")
IN_PACKET = ("tick", "known", "moment", "end")

ENTRIES = (
    dict(layer='rows', columns='ALL', kind='tick', time='received_time_ns', pos='position_on_tape', strict=False, via_rows=False, note='',
         shown_by="root/rows.py:56, :66, :74, :81; root/DECLARED_CONSTANTS.md:177-190 and root/outside.py:111 (an outside figure is the latest known at or before the row's received time); root/pin.py:146-161 (the three x06 expiry columns are known from the open of the row's trade day). Sections D and E were read by name only (reviewer run 203, item 2): the reviewer of the change reads them"),
    dict(layer='calc-book_totals', columns='ALL', kind='tick', time=None, pos='position_on_tape', strict=False, via_rows=True, note='',
         shown_by='scout run 207, ../scout-20261124/SCOUT_RUN_207_TICKET_38_PER_TICK_LAYERS.md (each writer quoted): no per-tick column is filled at a later tick'),
    dict(layer='calc-chain_peaks', columns='ALL', kind='tick', time=None, pos='position_on_tape', strict=False, via_rows=True, note='',
         shown_by='scout run 207, ../scout-20261124/SCOUT_RUN_207_TICKET_38_PER_TICK_LAYERS.md (each writer quoted): no per-tick column is filled at a later tick'),
    dict(layer='calc-flow_peak', columns='ALL', kind='tick', time=None, pos='position_on_tape', strict=False, via_rows=True, note='',
         shown_by='scout run 207, ../scout-20261124/SCOUT_RUN_207_TICKET_38_PER_TICK_LAYERS.md (each writer quoted): no per-tick column is filled at a later tick'),
    dict(layer='calc-leg_peaks', columns='ALL', kind='tick', time=None, pos='position_on_tape', strict=False, via_rows=True, note='',
         shown_by='scout run 207, ../scout-20261124/SCOUT_RUN_207_TICKET_38_PER_TICK_LAYERS.md (each writer quoted): no per-tick column is filled at a later tick'),
    dict(layer='calc-move_steps', columns='ALL', kind='tick', time=None, pos='position_on_tape', strict=False, via_rows=True, note='',
         shown_by='scout run 207, ../scout-20261124/SCOUT_RUN_207_TICKET_38_PER_TICK_LAYERS.md (each writer quoted): no per-tick column is filled at a later tick'),
    dict(layer='calc-open_stories', columns='ALL', kind='tick', time=None, pos='position_on_tape', strict=False, via_rows=True, note='',
         shown_by='scout run 207, ../scout-20261124/SCOUT_RUN_207_TICKET_38_PER_TICK_LAYERS.md (each writer quoted): no per-tick column is filled at a later tick'),
    dict(layer='calc-outside_changes', columns='ALL', kind='tick', time=None, pos='position_on_tape', strict=False, via_rows=True, note='',
         shown_by='scout run 207, ../scout-20261124/SCOUT_RUN_207_TICKET_38_PER_TICK_LAYERS.md (each writer quoted): no per-tick column is filled at a later tick'),
    dict(layer='calc-peak_links', columns='ALL', kind='tick', time=None, pos='position_on_tape', strict=False, via_rows=True, note='',
         shown_by='scout run 207, ../scout-20261124/SCOUT_RUN_207_TICKET_38_PER_TICK_LAYERS.md (each writer quoted): no per-tick column is filled at a later tick'),
    dict(layer='calc-peak_story', columns='ALL', kind='tick', time=None, pos='position_on_tape', strict=False, via_rows=True, note='',
         shown_by='scout run 207, ../scout-20261124/SCOUT_RUN_207_TICKET_38_PER_TICK_LAYERS.md (each writer quoted): no per-tick column is filled at a later tick'),
    dict(layer='calc-quote_peaks', columns='ALL', kind='tick', time=None, pos='position_on_tape', strict=False, via_rows=True, note='',
         shown_by='scout run 207, ../scout-20261124/SCOUT_RUN_207_TICKET_38_PER_TICK_LAYERS.md (each writer quoted): no per-tick column is filled at a later tick'),
    dict(layer='calc-quote_runs', columns='ALL', kind='tick', time=None, pos='position_on_tape', strict=False, via_rows=True, note='',
         shown_by='scout run 207, ../scout-20261124/SCOUT_RUN_207_TICKET_38_PER_TICK_LAYERS.md (each writer quoted): no per-tick column is filled at a later tick'),
    dict(layer='calc-refills', columns='ALL', kind='tick', time=None, pos='position_on_tape', strict=False, via_rows=True, note='',
         shown_by='scout run 207, ../scout-20261124/SCOUT_RUN_207_TICKET_38_PER_TICK_LAYERS.md (each writer quoted): no per-tick column is filled at a later tick'),
    dict(layer='calc-resting', columns='ALL', kind='tick', time=None, pos='position_on_tape', strict=False, via_rows=True, note='',
         shown_by='scout run 207, ../scout-20261124/SCOUT_RUN_207_TICKET_38_PER_TICK_LAYERS.md (each writer quoted): no per-tick column is filled at a later tick'),
    dict(layer='calc-sweeps', columns='ALL', kind='tick', time=None, pos='position_on_tape', strict=False, via_rows=True, note='',
         shown_by='scout run 207, ../scout-20261124/SCOUT_RUN_207_TICKET_38_PER_TICK_LAYERS.md (each writer quoted): no per-tick column is filled at a later tick'),
    dict(layer='calc-together', columns='ALL', kind='tick', time=None, pos='position_on_tape', strict=False, via_rows=True, note='',
         shown_by='scout run 207, ../scout-20261124/SCOUT_RUN_207_TICKET_38_PER_TICK_LAYERS.md (each writer quoted): no per-tick column is filled at a later tick'),
    dict(layer='calc-turn_peaks', columns='ALL', kind='tick', time=None, pos='position_on_tape', strict=False, via_rows=True, note='',
         shown_by='scout run 207, ../scout-20261124/SCOUT_RUN_207_TICKET_38_PER_TICK_LAYERS.md (each writer quoted): no per-tick column is filled at a later tick'),
    dict(layer='calc-research_columns', columns={'except_prefixes': ('leg__', 'bid_run__', 'ask_run__', 'hump__', 'hump_between_ticks__')}, kind='tick', time=None, pos='position_on_tape', strict=False, via_rows=True, note='',
         shown_by='root/research_columns.py:104-114 with root/research_threads.py:157-169 (the last read at or before the tick, the tape position breaking a tie)'),
    dict(layer='calc-research_columns', columns={'prefixes': ('leg__', 'bid_run__', 'ask_run__', 'hump__', 'hump_between_ticks__')}, kind='afterwards', time=None, pos=None, strict=False, via_rows=False, note='',
         shown_by='root/research_columns.py:135-174: how a move or a hump ENDED is written on the tick where it BEGAN (reviewer run 203)'),
    dict(layer='dipole-peaks', columns={'names': ('position_on_tape', 'dipole_peak_facts_known')}, kind='tick', time=None, pos='position_on_tape', strict=False, via_rows=True, note='',
         shown_by='scout run 207, ../scout-20261124/SCOUT_RUN_207_TICKET_38_PER_TICK_LAYERS.md (each writer quoted): no per-tick column is filled at a later tick, item 17'),
    dict(layer='dipole-peaks', columns={'names': ('native_dipoles_known_plus', 'native_dipoles_known_minus', 'native_dipoles_known_no_polarity')}, kind='afterwards', time=None, pos=None, strict=False, via_rows=False, note='',
         shown_by='root/dipole_peaks.py:165-185, :223-233: the counts are keyed by a polarity taken from the final value of a shared record, which Native may have written only on its closing line. NOT CHECKED ON THE DATA; they move to the packet if the data shows the recognized line already carries the polarity (his question on the sheet)'),
    dict(layer='dipole-peaks-facts', columns={'except_names': ('native_polarity', 'native_magnitude', 'native_terminal_phase', 'native_stage_count', 'dipoles_known_plus', 'dipoles_known_minus', 'dipoles_known_no_polarity')}, kind='known', time='known_received_time_ns', pos='known_position', strict=False, via_rows=False, note='',
         shown_by='scout run 208, ../scout-20261124/SCOUT_RUN_208_TICKET_38_FACTS_AND_OTHER_TABLES.md, section A item 16 (line() at root/dipole_peaks.py:198-215)'),
    dict(layer='dipole-peaks-facts', columns={'names': ('native_polarity', 'native_magnitude', 'native_terminal_phase', 'native_stage_count', 'dipoles_known_plus', 'dipoles_known_minus', 'dipoles_known_no_polarity')}, kind='afterwards', time=None, pos=None, strict=False, via_rows=False, note='',
         shown_by="root/dipole_peaks.py:170-181, :204, :211-212, :223-233 (the same shared record; the phase and stage count come only from Native's closing line)"),
    dict(layer='calc-chain_peaks-facts', columns='ALL', kind='known', time='known_received_time_ns', pos='known_position', strict=False, via_rows=False, note='',
         shown_by='scout run 208, ../scout-20261124/SCOUT_RUN_208_TICKET_38_FACTS_AND_OTHER_TABLES.md, section A item 1: ROW WRITTEN AT ITS KNOWN TICK'),
    dict(layer='calc-chain_peaks-before', columns='ALL', kind='known', time='known_received_time_ns', pos='known_position', strict=False, via_rows=False, note='',
         shown_by='scout run 208, ../scout-20261124/SCOUT_RUN_208_TICKET_38_FACTS_AND_OTHER_TABLES.md, section A item 2: ROW WRITTEN AT ITS KNOWN TICK'),
    dict(layer='calc-leg_peaks-facts', columns='ALL', kind='known', time='known_received_time_ns', pos='known_position', strict=False, via_rows=False, note='',
         shown_by='scout run 208, ../scout-20261124/SCOUT_RUN_208_TICKET_38_FACTS_AND_OTHER_TABLES.md, section A item 3: ROW WRITTEN AT ITS KNOWN TICK'),
    dict(layer='calc-move_steps-facts', columns='ALL', kind='known', time='known_received_time_ns', pos='known_position', strict=False, via_rows=False, note='',
         shown_by='scout run 208, ../scout-20261124/SCOUT_RUN_208_TICKET_38_FACTS_AND_OTHER_TABLES.md, section A item 4: ROW WRITTEN AT ITS KNOWN TICK'),
    dict(layer='calc-outside_changes-facts', columns='ALL', kind='known', time='known_received_time_ns', pos='known_position', strict=False, via_rows=False, note='',
         shown_by='scout run 208, ../scout-20261124/SCOUT_RUN_208_TICKET_38_FACTS_AND_OTHER_TABLES.md, section A item 5: ROW WRITTEN AT ITS KNOWN TICK'),
    dict(layer='calc-peak_links-facts', columns='ALL', kind='known', time='known_received_time_ns', pos='known_position', strict=False, via_rows=False, note='',
         shown_by='scout run 208, ../scout-20261124/SCOUT_RUN_208_TICKET_38_FACTS_AND_OTHER_TABLES.md, section A item 6: ROW WRITTEN AT ITS KNOWN TICK'),
    dict(layer='calc-peak_story-facts', columns='ALL', kind='known', time='known_received_time_ns', pos='known_position', strict=False, via_rows=False, note='',
         shown_by='scout run 208, ../scout-20261124/SCOUT_RUN_208_TICKET_38_FACTS_AND_OTHER_TABLES.md, section A item 7: ROW WRITTEN AT ITS KNOWN TICK'),
    dict(layer='calc-quote_peaks-facts', columns='ALL', kind='known', time='known_received_time_ns', pos='known_position', strict=False, via_rows=False, note='',
         shown_by='scout run 208, ../scout-20261124/SCOUT_RUN_208_TICKET_38_FACTS_AND_OTHER_TABLES.md, section A item 8: ROW WRITTEN AT ITS KNOWN TICK'),
    dict(layer='calc-quote_runs-facts', columns='ALL', kind='known', time='known_received_time_ns', pos='known_position', strict=False, via_rows=False, note='',
         shown_by='scout run 208, ../scout-20261124/SCOUT_RUN_208_TICKET_38_FACTS_AND_OTHER_TABLES.md, section A item 9: ROW WRITTEN AT ITS KNOWN TICK'),
    dict(layer='calc-refills-facts', columns='ALL', kind='known', time='known_received_time_ns', pos='known_position', strict=False, via_rows=False, note='',
         shown_by='scout run 208, ../scout-20261124/SCOUT_RUN_208_TICKET_38_FACTS_AND_OTHER_TABLES.md, section A item 10: ROW WRITTEN AT ITS KNOWN TICK'),
    dict(layer='calc-resting-ahead', columns='ALL', kind='known', time='known_received_time_ns', pos='known_position', strict=False, via_rows=False, note='',
         shown_by='scout run 208, ../scout-20261124/SCOUT_RUN_208_TICKET_38_FACTS_AND_OTHER_TABLES.md, section A item 11: ROW WRITTEN AT ITS KNOWN TICK'),
    dict(layer='calc-resting-facts', columns='ALL', kind='known', time='known_received_time_ns', pos='known_position', strict=False, via_rows=False, note='',
         shown_by='scout run 208, ../scout-20261124/SCOUT_RUN_208_TICKET_38_FACTS_AND_OTHER_TABLES.md, section A item 12: ROW WRITTEN AT ITS KNOWN TICK'),
    dict(layer='calc-sweeps-facts', columns='ALL', kind='known', time='known_received_time_ns', pos='known_position', strict=False, via_rows=False, note='',
         shown_by='scout run 208, ../scout-20261124/SCOUT_RUN_208_TICKET_38_FACTS_AND_OTHER_TABLES.md, section A item 13: ROW WRITTEN AT ITS KNOWN TICK'),
    dict(layer='calc-together-facts', columns='ALL', kind='known', time='known_received_time_ns', pos='known_position', strict=False, via_rows=False, note='',
         shown_by='scout run 208, ../scout-20261124/SCOUT_RUN_208_TICKET_38_FACTS_AND_OTHER_TABLES.md, section A item 14: ROW WRITTEN AT ITS KNOWN TICK'),
    dict(layer='calc-turn_peaks-facts', columns='ALL', kind='known', time='known_received_time_ns', pos='known_position', strict=False, via_rows=False, note='',
         shown_by='scout run 208, ../scout-20261124/SCOUT_RUN_208_TICKET_38_FACTS_AND_OTHER_TABLES.md, section A item 15: ROW WRITTEN AT ITS KNOWN TICK'),
    dict(layer='calc-chain_peaks-open-at-the-end', columns='ALL', kind='afterwards', time=None, pos=None, strict=False, via_rows=False, note='',
         shown_by='scout run 208, ../scout-20261124/SCOUT_RUN_208_TICKET_38_FACTS_AND_OTHER_TABLES.md, section B: written after the last tick from what is still open'),
    dict(layer='calc-leg_peaks-open-at-the-end', columns='ALL', kind='afterwards', time=None, pos=None, strict=False, via_rows=False, note='',
         shown_by='scout run 208, ../scout-20261124/SCOUT_RUN_208_TICKET_38_FACTS_AND_OTHER_TABLES.md, section B: written after the last tick from what is still open'),
    dict(layer='calc-peak_links-open-at-the-end', columns='ALL', kind='afterwards', time=None, pos=None, strict=False, via_rows=False, note='',
         shown_by='scout run 208, ../scout-20261124/SCOUT_RUN_208_TICKET_38_FACTS_AND_OTHER_TABLES.md, section B: written after the last tick from what is still open'),
    dict(layer='calc-peak_story-open-at-the-end', columns='ALL', kind='afterwards', time=None, pos=None, strict=False, via_rows=False, note='',
         shown_by='scout run 208, ../scout-20261124/SCOUT_RUN_208_TICKET_38_FACTS_AND_OTHER_TABLES.md, section B: written after the last tick from what is still open'),
    dict(layer='calc-quote_runs-open-at-the-end', columns='ALL', kind='afterwards', time=None, pos=None, strict=False, via_rows=False, note='',
         shown_by='scout run 208, ../scout-20261124/SCOUT_RUN_208_TICKET_38_FACTS_AND_OTHER_TABLES.md, section B: written after the last tick from what is still open'),
    dict(layer='calc-sweeps-open-at-the-end', columns='ALL', kind='afterwards', time=None, pos=None, strict=False, via_rows=False, note='',
         shown_by='scout run 208, ../scout-20261124/SCOUT_RUN_208_TICKET_38_FACTS_AND_OTHER_TABLES.md, section B: written after the last tick from what is still open'),
    dict(layer='calc-together-open-at-the-end', columns='ALL', kind='afterwards', time=None, pos=None, strict=False, via_rows=False, note='',
         shown_by='scout run 208, ../scout-20261124/SCOUT_RUN_208_TICKET_38_FACTS_AND_OTHER_TABLES.md, section B: written after the last tick from what is still open'),
    dict(layer='calc-turn_peaks-open-at-the-end', columns='ALL', kind='afterwards', time=None, pos=None, strict=False, via_rows=False, note='',
         shown_by='scout run 208, ../scout-20261124/SCOUT_RUN_208_TICKET_38_FACTS_AND_OTHER_TABLES.md, section B: written after the last tick from what is still open'),
    dict(layer='crypto-ng-tick-lean-60s', columns='ALL', kind='moment', time='moment_received_ns', pos='position_on_tape', strict=False, via_rows=False, note='',
         shown_by='crypto_ng/tick.py:77-122 (scout run 208, ../scout-20261124/SCOUT_RUN_208_TICKET_38_FACTS_AND_OTHER_TABLES.md, section C)'),
    dict(layer='crypto-ng-tick-line-20s', columns='ALL', kind='moment', time='moment_received_ns', pos='position_on_tape', strict=False, via_rows=False, note='',
         shown_by='crypto_ng/tick.py:77-122 (scout run 208, ../scout-20261124/SCOUT_RUN_208_TICKET_38_FACTS_AND_OTHER_TABLES.md, section C)'),
    dict(layer='info-measure', columns='ALL', kind='moment', time='moment_received_ns', pos='position_on_tape', strict=False, via_rows=False, note='',
         shown_by='root/info_measure.py:130-190 (scout run 208, ../scout-20261124/SCOUT_RUN_208_TICKET_38_FACTS_AND_OTHER_TABLES.md, section C)'),
    dict(layer='crypto-ng-tick-humps', columns='ALL', kind='end', time='ended_received_ns', pos=None, strict=True, via_rows=False, note='',
         shown_by='scout run 236, ../scout-20261124/SCOUT_RUN_236_TICKET_38_UNREAD_LAYERS.md, item 1: root/crypto_ng_tick.py:283-300; ended is the first read on the other side; no column is later than it'),
    dict(layer='research-humps', columns={'except_prefixes': ('next_',)}, kind='end', time='ended_received_ns', pos=None, strict=True, via_rows=False, note='',
         shown_by='scout run 236, ../scout-20261124/SCOUT_RUN_236_TICKET_38_UNREAD_LAYERS.md, item 2: root/research_threads.py:318-331, :84, :215'),
    dict(layer='research-humps', columns={'prefixes': ('next_',)}, kind='afterwards', time=None, pos=None, strict=False, via_rows=False, note='',
         shown_by="scout run 236, ../scout-20261124/SCOUT_RUN_236_TICKET_38_UNREAD_LAYERS.md, item 2: root/research_threads.py:289, :333-347: no upper bound, a next_ value can come from after the hump's end"),
    dict(layer='research-moves', columns='ALL', kind='end', time='end_received_ns', pos='end_position', strict=False, via_rows=False, note='',
         shown_by='scout run 236, ../scout-20261124/SCOUT_RUN_236_TICKET_38_UNREAD_LAYERS.md, item 3: root/research_threads.py:229-230, :262-264: end_position and end_received_ns are the known_position and known_received_time_ns of the ENDED line of calc-move_steps-facts. The reviewer of the change checks that every level_ column is from a line at or before that tick (:273-279)'),
    dict(layer='crypto-ng-tick-turns', columns={'except_names': ('what_became_of_it', 'program_trade')}, kind='end', time='marked_received_ns', pos=None, strict=True, via_rows=False, note='',
         shown_by="scout run 236, ../scout-20261124/SCOUT_RUN_236_TICKET_38_UNREAD_LAYERS.md, item 4: crypto_ng/tick.py:146-155: the furthest read is strictly before the mark read. Whether a turn mark (made with the program's turn amount) is a strategy input stays his"),
    dict(layer='crypto-ng-tick-turns', columns={'names': ('what_became_of_it',)}, kind='afterwards', time=None, pos=None, strict=False, via_rows=False, note='',
         shown_by='root/crypto_ng_tick.py:439 with crypto_ng/tick.py:187-223: set from what came later'),
    dict(layer='crypto-ng-tick-turns', columns={'names': ('program_trade',)}, kind='out', time=None, pos=None, strict=False, via_rows=False, note='',
         shown_by='root/crypto_ng_tick.py:434, :439'),
    dict(layer='crypto-ng-tick-program-trades', columns='ALL', kind='out', time=None, pos=None, strict=False, via_rows=False, note='',
         shown_by='root/crypto_ng_tick.py:447-458'),
    dict(layer='crypto-ng-tick-tape-trades', columns={'names': ('position_on_tape', 'received_time_ns', 'side', 'size', 'price', 'read_20s', 'flow_20s_before', 'flow_20s_at')}, kind='tick', time='received_time_ns', pos='position_on_tape', strict=False, via_rows=False, note='',
         shown_by='root/crypto_ng_tick.py:476-486'),
    dict(layer='crypto-ng-tick-tape-trades', columns={'names': ('program_trade_under_way', 'starts_program_trade', 'ends_program_trade')}, kind='out', time=None, pos=None, strict=False, via_rows=False, note='',
         shown_by='root/crypto_ng_tick.py:463-474, :490'),
    dict(layer='trade-renders-index', columns='ALL', kind='out', time=None, pos=None, strict=False, via_rows=False, note='',
         shown_by='scout run 236, ../scout-20261124/SCOUT_RUN_236_TICKET_38_UNREAD_LAYERS.md, item 10: root/trade_renders.py:359-366: one picture for every trade of the program'),
    dict(layer='leg-renders-index', columns={'except_names': ('render', 'picture_first_ns', 'picture_last_ns')}, kind='end', time='ended_known_received_ns', pos='ended_known_position', strict=False, via_rows=False, note='',
         shown_by='scout run 236, ../scout-20261124/SCOUT_RUN_236_TICKET_38_UNREAD_LAYERS.md, item 6: root/leg_renders.py:145-151, :313-314'),
    dict(layer='leg-renders-index', columns={'names': ('render', 'picture_first_ns', 'picture_last_ns')}, kind='afterwards', time=None, pos=None, strict=False, via_rows=False, note='',
         shown_by="scout run 236, ../scout-20261124/SCOUT_RUN_236_TICKET_38_UNREAD_LAYERS.md, item 6: root/leg_renders.py:165-169: the picture runs to the next leg's last trade or the end of the stored day"),
    dict(layer='vendor-restatements', columns='ALL', kind='end', time='received_time_ns', pos=None, strict=True, via_rows=False, note='',
         shown_by="scout run 236, ../scout-20261124/SCOUT_RUN_236_TICKET_38_UNREAD_LAYERS.md, item 7: root/store.py:149-154: received_time_ns is the restating record's own receive time; reviewer run 286, F2: our_book_has_this_order_the_same is set at root/rows.py:225-228 and root/book.py:198-209 from the book carried to the previous file's last tick, before any tick of the new file, and written at root/store.py:149-154: it joins the strict entry"),
    dict(layer='book-pictures', columns='ALL', kind='tick', time=None, pos='picture_position', strict=False, via_rows=True, note='',
         shown_by="scout run 236, ../scout-20261124/SCOUT_RUN_236_TICKET_38_UNREAD_LAYERS.md, item 8: root/store.py:84-100, :129, :134: a picture is the book at the tick picture_position; took_place_received_time_ns is each order's own placement time, at or before it"),
    dict(layer='research-trace-first-steps', columns='ALL', kind='end', time='first_step_received_ns', pos='first_step_position', strict=True, via_rows=False, note='',
         shown_by='scout run 236, ../scout-20261124/SCOUT_RUN_236_TICKET_38_UNREAD_LAYERS.md, item 9: root/research_trace.py:160, :176-177; strict: the by-time read stands on the last trade of its nanosecond (docstring :8-11, :162-177), so the row is placed only strictly before the nanosecond of the signal (reviewer run 286, F1)'),
    dict(layer='peak-lives', columns='ALL', kind='end', time=('known_received_time_ns', 'end_received_time_ns'), pos=None, strict=True, via_rows=False, note='the later of the two',
         shown_by='scout run 236, ../scout-20261124/SCOUT_RUN_236_TICKET_38_UNREAD_LAYERS.md, item 11: markets-data desktop-peak-lives-on-clock-20261117/lives.py:30-54, :66 (written by a Desktop program, not by root/): for a 20-second peak the end is later than the known time, for a no-window peak earlier'),
    dict(layer='native-episodes', columns='ALL', kind='end', time='emitted_at_recv_ns', pos=None, strict=True, via_rows=False, note='',
         shown_by='scout run 236, ../scout-20261124/SCOUT_RUN_236_TICKET_38_UNREAD_LAYERS.md, item 12: root/dipole_peaks.py:169-185: emitted_at_recv_ns is the instant a line was written'),
    dict(layer='dipoles-pinned', columns='ALL', kind='afterwards', time=None, pos=None, strict=False, via_rows=False, note='',
         shown_by="root/dipole_renders.py:81-94, :112-136: Native's fields are from the LAST Native line that carries them; the writer at about :300-340 is not read"),
    dict(layer='trade-legs-6pm-to-8pm-legs', columns='ALL', kind='afterwards', time=None, pos=None, strict=False, via_rows=False, note='',
         shown_by='the sheet, its last section'),
    dict(layer='trade-legs-6pm-to-8pm-stretches', columns='ALL', kind='afterwards', time=None, pos=None, strict=False, via_rows=False, note='',
         shown_by='the sheet, its last section'),
    dict(layer='trade-legs-6pm-to-8pm-trades', columns={'except_names': ('stretch_ordinal_from_6pm', 'overlapping_leg_ordinals_from_6pm')}, kind='known', time='available_ns', pos='event_end_position', strict=False, via_rows=False, note='',
         shown_by='reviewer run 286, F2: root/trade_legs.py:101-103, :173-175: a trade is known at the end of its exchange event, at the receive time and position of the first tick that carries the end-of-event flag (available_ns, event_end_position)'),
    dict(layer='trade-legs-6pm-to-8pm-trades', columns={'names': ('stretch_ordinal_from_6pm', 'overlapping_leg_ordinals_from_6pm')}, kind='afterwards', time=None, pos=None, strict=False, via_rows=False, note='',
         shown_by='reviewer run 286, F2: root/trade_legs.py:119-120, :173-175: these two come from the rule functions price_stretches and print_legs run over the whole trade day'),
)

# The sections of the stored rows' 408 columns as the daily sheet names them (ROOT_short_stretch_20231002_0900.xlsx, sheet
# COLUMNS, column Section), copied from markets-data commit 4f228270.
ROW_SECTIONS = {
    'A. The native tape': ('exchange_time_ns', 'received_time_ns', 'action', 'side', 'price', 'size', 'order_number', 'flags', 'ends_exchange_event', 'sequence_number', 'channel', 'publisher', 'contract_number', 'send_delay_ns', 'record_type', 'record_length'),
    'B. Our labels': ('row_label', 'trade_day', 'position_on_tape', 'raw_file', 'raw_file_fingerprint', 'contract', 'in_settlement_window', 'exchange_event'),
    'C. What this tick did': ('what_happened', 'order_size_before', 'order_size_after', 'orders_ahead_before', 'size_ahead_before', 'life_step', 'first_entered_position', 'previous_step_position', 'entered_before_written_record', 'first_entered_exchange_time_ns', 'first_entered_received_time_ns', 'took_place_exchange_time_ns', 'took_place_received_time_ns', 'rested_exchange_ns', 'rested_received_ns', 'rested_is_at_least', 'levels_from_best', 'left_price', 'left_line_size_before', 'left_line_size_after', 'left_line_orders_before', 'left_line_orders_after', 'irregular'),
    'D. The book at this tick': ('best_bid', 'best_ask', 'gap', 'bid_total_size', 'bid_orders', 'bid_levels', 'ask_total_size', 'ask_orders', 'ask_levels', 'best_bid_size', 'best_bid_orders', 'best_bid_front_size', 'best_bid_front_first_entered_exchange_time_ns', 'best_bid_front_first_entered_received_time_ns', 'best_bid_front_took_place_exchange_time_ns', 'best_bid_front_took_place_received_time_ns', 'best_bid_front_is_at_least', 'best_ask_size', 'best_ask_orders', 'best_ask_front_size', 'best_ask_front_first_entered_exchange_time_ns', 'best_ask_front_first_entered_received_time_ns', 'best_ask_front_took_place_exchange_time_ns', 'best_ask_front_took_place_received_time_ns', 'best_ask_front_is_at_least', 'touched_price', 'touched_line', 'touched_line_size_before', 'touched_line_size_after', 'touched_line_orders_before', 'touched_line_orders_after'),
    'E. Change-of-state marks': ('best_bid_moved_from', 'best_bid_moved_to', 'best_ask_moved_from', 'best_ask_moved_to', 'level_appeared', 'level_emptied', 'front_of_line_changed'),
    'G. The 13 outside data points': ('x01_nymex_known_from_ns', 'x01_nymex_report_date', 'x01_nymex_funds_long', 'x01_nymex_funds_short', 'x01_nymex_funds_net', 'x03_nymex_net_change_on_week', 'x08_ice_known_from_ns', 'x08_ice_report_date', 'x08_ice_funds_long', 'x08_ice_funds_short', 'x08_ice_funds_net', 'x05_x07_grid_known_from_ns', 'x05_x07_grid_hour_utc', 'x05_us48_wind_mwh', 'x07_us48_gas_mwh', 'x07_gas_burn_estimate_bcfd', 'x10_weighted_known_from_ns', 'x10_gw_temp_f', 'x10_gw_heating_degrees_f', 'x10_gw_cooling_degrees_f', 'x10_gw_wind_knots', 'x10_gw_precip_in', 'x10_cities_present', 'x10_weight_covered', 'x10_cities_missing', 'x10_oldest_temperature_reading', 'x11_storage_known_from_ns', 'x11_storage_week_ending', 'x11_storage_level_first_print_bcf', 'x11_storage_change_bcf', 'x12_estimate_known_from_ns', 'x12_estimate_week_ending', 'x12_street_estimate_bcf', 'x12_actual_change_bcf', 'x12_surprise_bcf', 'x12_estimate_missing_reason', 'x13_curve_settled_known_from_ns', 'x13_curve_settled_front_symbol', 'x13_curve_settled_next_symbol', 'x13_curve_settled_front', 'x13_curve_settled_next', 'x13_curve_settled_far', 'x13_curve_settled_far_rank', 'x13_curve_settled_slope_to_next', 'x13_curve_settled_slope_to_far', 'x13_curve_settled_curvature', 'x13_curve_settled_front_minus_next', 'x13_curve_settled_regime', 'x13_curve_settled_months_priced', 'x13_curve_traded_known_from_ns', 'x13_curve_traded_front_symbol', 'x13_curve_traded_next_symbol', 'x13_curve_traded_front', 'x13_curve_traded_next', 'x13_curve_traded_far', 'x13_curve_traded_far_rank', 'x13_curve_traded_slope_to_next', 'x13_curve_traded_slope_to_far', 'x13_curve_traded_curvature', 'x13_curve_traded_front_minus_next', 'x13_curve_traded_regime', 'x13_curve_traded_months_priced', 'x10_temp_nyc_known_from_ns', 'x10_temp_f_nyc', 'x10_wind_knots_nyc', 'x10_precip_in_nyc', 'x10_temp_bos_known_from_ns', 'x10_temp_f_bos', 'x10_wind_knots_bos', 'x10_precip_in_bos', 'x10_temp_phl_known_from_ns', 'x10_temp_f_phl', 'x10_wind_knots_phl', 'x10_precip_in_phl', 'x10_temp_dca_known_from_ns', 'x10_temp_f_dca', 'x10_wind_knots_dca', 'x10_precip_in_dca', 'x10_temp_ord_known_from_ns', 'x10_temp_f_ord', 'x10_wind_knots_ord', 'x10_precip_in_ord', 'x10_temp_dtw_known_from_ns', 'x10_temp_f_dtw', 'x10_wind_knots_dtw', 'x10_precip_in_dtw', 'x10_temp_msp_known_from_ns', 'x10_temp_f_msp', 'x10_wind_knots_msp', 'x10_precip_in_msp', 'x10_temp_stl_known_from_ns', 'x10_temp_f_stl', 'x10_wind_knots_stl', 'x10_precip_in_stl', 'x10_temp_iah_known_from_ns', 'x10_temp_f_iah', 'x10_wind_knots_iah', 'x10_precip_in_iah', 'x10_temp_dfw_known_from_ns', 'x10_temp_f_dfw', 'x10_wind_knots_dfw', 'x10_precip_in_dfw', 'x10_temp_atl_known_from_ns', 'x10_temp_f_atl', 'x10_wind_knots_atl', 'x10_precip_in_atl', 'x10_temp_den_known_from_ns', 'x10_temp_f_den', 'x10_wind_knots_den', 'x10_precip_in_den', 'x10_temp_phx_known_from_ns', 'x10_temp_f_phx', 'x10_wind_knots_phx', 'x10_precip_in_phx', 'x10_temp_lax_known_from_ns', 'x10_temp_f_lax', 'x10_wind_knots_lax', 'x10_precip_in_lax', 'x10_temp_sfo_known_from_ns', 'x10_temp_f_sfo', 'x10_wind_knots_sfo', 'x10_precip_in_sfo', 'x10_temp_sea_known_from_ns', 'x10_temp_f_sea', 'x10_wind_knots_sea', 'x10_precip_in_sea', 'x10_temp_aus_known_from_ns', 'x10_temp_f_aus', 'x10_wind_knots_aus', 'x10_precip_in_aus', 'x10_temp_sat_known_from_ns', 'x10_temp_f_sat', 'x10_wind_knots_sat', 'x10_precip_in_sat', 'x02_gfs_known_from_ns', 'x02_gfs_run_utc', 'x02_gfs_hour_1_utc', 'x02_gfs_hour_1_gw_temp_f', 'x02_gfs_hour_2_utc', 'x02_gfs_hour_2_gw_temp_f', 'x02_gfs_hour_3_utc', 'x02_gfs_hour_3_gw_temp_f', 'x02_gfs_hour_4_utc', 'x02_gfs_hour_4_gw_temp_f', 'x02_gfs_hour_5_utc', 'x02_gfs_hour_5_gw_temp_f', 'x02_gfs_hour_6_utc', 'x02_gfs_hour_6_gw_temp_f', 'x02_gfs_hour_7_utc', 'x02_gfs_hour_7_gw_temp_f', 'x02_gfs_hour_8_utc', 'x02_gfs_hour_8_gw_temp_f', 'x02_gfs_hour_9_utc', 'x02_gfs_hour_9_gw_temp_f', 'x02_gfs_hour_10_utc', 'x02_gfs_hour_10_gw_temp_f', 'x02_gfs_hour_11_utc', 'x02_gfs_hour_11_gw_temp_f', 'x02_gfs_hour_12_utc', 'x02_gfs_hour_12_gw_temp_f', 'x02_gfs_hour_13_utc', 'x02_gfs_hour_13_gw_temp_f', 'x02_gfs_hour_14_utc', 'x02_gfs_hour_14_gw_temp_f', 'x02_gfs_hour_15_utc', 'x02_gfs_hour_15_gw_temp_f', 'x02_gfs_hour_16_utc', 'x02_gfs_hour_16_gw_temp_f', 'x02_gfs_hour_17_utc', 'x02_gfs_hour_17_gw_temp_f', 'x02_gfs_hour_18_utc', 'x02_gfs_hour_18_gw_temp_f', 'x02_gfs_hour_19_utc', 'x02_gfs_hour_19_gw_temp_f', 'x02_gfs_hour_20_utc', 'x02_gfs_hour_20_gw_temp_f', 'x02_gfs_hour_21_utc', 'x02_gfs_hour_21_gw_temp_f', 'x02_nam_known_from_ns', 'x02_nam_run_utc', 'x02_nam_hour_1_utc', 'x02_nam_hour_1_gw_temp_f', 'x02_nam_hour_2_utc', 'x02_nam_hour_2_gw_temp_f', 'x02_nam_hour_3_utc', 'x02_nam_hour_3_gw_temp_f', 'x02_nam_hour_4_utc', 'x02_nam_hour_4_gw_temp_f', 'x02_nam_hour_5_utc', 'x02_nam_hour_5_gw_temp_f', 'x02_nam_hour_6_utc', 'x02_nam_hour_6_gw_temp_f', 'x02_nam_hour_7_utc', 'x02_nam_hour_7_gw_temp_f', 'x02_nam_hour_8_utc', 'x02_nam_hour_8_gw_temp_f', 'x02_nam_hour_9_utc', 'x02_nam_hour_9_gw_temp_f', 'x02_nam_hour_10_utc', 'x02_nam_hour_10_gw_temp_f', 'x02_nam_hour_11_utc', 'x02_nam_hour_11_gw_temp_f', 'x02_nam_hour_12_utc', 'x02_nam_hour_12_gw_temp_f', 'x02_nam_hour_13_utc', 'x02_nam_hour_13_gw_temp_f', 'x02_nam_hour_14_utc', 'x02_nam_hour_14_gw_temp_f', 'x02_nam_hour_15_utc', 'x02_nam_hour_15_gw_temp_f', 'x02_nam_hour_16_utc', 'x02_nam_hour_16_gw_temp_f', 'x02_nam_hour_17_utc', 'x02_nam_hour_17_gw_temp_f', 'x02_nam_hour_18_utc', 'x02_nam_hour_18_gw_temp_f', 'x02_nam_hour_19_utc', 'x02_nam_hour_19_gw_temp_f', 'x02_nam_hour_20_utc', 'x02_nam_hour_20_gw_temp_f', 'x02_nam_hour_21_utc', 'x02_nam_hour_21_gw_temp_f', 'x02_mex_known_from_ns', 'x02_mex_run_utc', 'x02_mex_hour_1_utc', 'x02_mex_hour_1_gw_temp_f', 'x02_mex_hour_2_utc', 'x02_mex_hour_2_gw_temp_f', 'x02_mex_hour_3_utc', 'x02_mex_hour_3_gw_temp_f', 'x02_mex_hour_4_utc', 'x02_mex_hour_4_gw_temp_f', 'x02_mex_hour_5_utc', 'x02_mex_hour_5_gw_temp_f', 'x02_mex_hour_6_utc', 'x02_mex_hour_6_gw_temp_f', 'x02_mex_hour_7_utc', 'x02_mex_hour_7_gw_temp_f', 'x02_mex_hour_8_utc', 'x02_mex_hour_8_gw_temp_f', 'x02_mex_hour_9_utc', 'x02_mex_hour_9_gw_temp_f', 'x02_mex_hour_10_utc', 'x02_mex_hour_10_gw_temp_f', 'x02_mex_hour_11_utc', 'x02_mex_hour_11_gw_temp_f', 'x02_mex_hour_12_utc', 'x02_mex_hour_12_gw_temp_f', 'x02_mex_hour_13_utc', 'x02_mex_hour_13_gw_temp_f', 'x02_mex_hour_14_utc', 'x02_mex_hour_14_gw_temp_f', 'x02_mex_hour_15_utc', 'x02_mex_hour_15_gw_temp_f', 'x09_known_from_ns', 'x09_run_utc', 'x09_hour_1_utc', 'x09_hour_1_gfs_minus_nam_f', 'x09_hour_1_cities', 'x09_hour_2_utc', 'x09_hour_2_gfs_minus_nam_f', 'x09_hour_2_cities', 'x09_hour_3_utc', 'x09_hour_3_gfs_minus_nam_f', 'x09_hour_3_cities', 'x09_hour_4_utc', 'x09_hour_4_gfs_minus_nam_f', 'x09_hour_4_cities', 'x09_hour_5_utc', 'x09_hour_5_gfs_minus_nam_f', 'x09_hour_5_cities', 'x09_hour_6_utc', 'x09_hour_6_gfs_minus_nam_f', 'x09_hour_6_cities', 'x09_hour_7_utc', 'x09_hour_7_gfs_minus_nam_f', 'x09_hour_7_cities', 'x09_hour_8_utc', 'x09_hour_8_gfs_minus_nam_f', 'x09_hour_8_cities', 'x09_hour_9_utc', 'x09_hour_9_gfs_minus_nam_f', 'x09_hour_9_cities', 'x09_hour_10_utc', 'x09_hour_10_gfs_minus_nam_f', 'x09_hour_10_cities', 'x09_hour_11_utc', 'x09_hour_11_gfs_minus_nam_f', 'x09_hour_11_cities', 'x09_hour_12_utc', 'x09_hour_12_gfs_minus_nam_f', 'x09_hour_12_cities', 'x09_hour_13_utc', 'x09_hour_13_gfs_minus_nam_f', 'x09_hour_13_cities', 'x09_hour_14_utc', 'x09_hour_14_gfs_minus_nam_f', 'x09_hour_14_cities', 'x09_hour_15_utc', 'x09_hour_15_gfs_minus_nam_f', 'x09_hour_15_cities', 'x09_hour_16_utc', 'x09_hour_16_gfs_minus_nam_f', 'x09_hour_16_cities', 'x09_hour_17_utc', 'x09_hour_17_gfs_minus_nam_f', 'x09_hour_17_cities', 'x09_hour_18_utc', 'x09_hour_18_gfs_minus_nam_f', 'x09_hour_18_cities', 'x09_hour_19_utc', 'x09_hour_19_gfs_minus_nam_f', 'x09_hour_19_cities', 'x09_hour_20_utc', 'x09_hour_20_gfs_minus_nam_f', 'x09_hour_20_cities', 'x09_hour_21_utc', 'x09_hour_21_gfs_minus_nam_f', 'x09_hour_21_cities', 'x06_known_from_ns', 'x06_sessions_since_front_expiry', 'x06_last_expired_symbol', 'x06_last_expiry_date'),
}


class KnownAtError(ValueError):
    """A column no entry names, or one named by two entries; the message names the layer and the column."""


def layers() -> tuple:
    seen = []
    for e in ENTRIES:
        if e["layer"] not in seen:
            seen.append(e["layer"])
    return tuple(seen)


def entries_of(layer: str) -> tuple:
    return tuple(e for e in ENTRIES if e["layer"] == layer)


def names(entry, column: str) -> bool:
    """True when the entry's selector names the column."""
    sel = entry["columns"]
    if sel == "ALL":
        return True
    if "names" in sel and column in sel["names"]:
        return True
    if "prefixes" in sel and column.startswith(tuple(sel["prefixes"])):
        return True
    if "except_names" in sel or "except_prefixes" in sel:
        return column not in sel.get("except_names", ()) and not column.startswith(tuple(sel.get("except_prefixes", ())) or ("\0",))
    return False


def resolve(layer: str, columns) -> dict:
    """{column: entry} for a layer and its real column names (from the stored footer). A column no entry names, or two
    entries naming one column, raises KnownAtError naming the layer and the column; so does a layer with no entry."""
    es = entries_of(layer)
    if not es:
        raise KnownAtError(f"{layer}: no entry names this layer")
    out = {}
    for c in columns:
        hit = [e for e in es if names(e, c)]
        if not hit:
            raise KnownAtError(f"{layer}.{c}: no entry names this column")
        if len(hit) > 1:
            raise KnownAtError(f"{layer}.{c}: named by {len(hit)} entries ({', '.join(h['kind'] for h in hit)})")
        out[c] = hit[0]
    return out


def split(layer: str, columns) -> dict:
    """{kind: [columns]} of a layer's columns, in the layer's own order, every kind present (an empty list when none)."""
    by = {k: [] for k in KINDS}
    for c, e in resolve(layer, columns).items():
        by[e["kind"]].append(c)
    return by


def placing_entry(layer: str):
    """The one entry of a layer that places its rows in the packet (kind tick, known, moment or end), or None."""
    es = [e for e in entries_of(layer) if e["kind"] in IN_PACKET]
    if len(es) > 1:
        raise KnownAtError(f"{layer}: {len(es)} entries place rows in the packet; the placing of a row is one")
    return es[0] if es else None


def row_section_of(column: str):
    """The sheet's section of a stored-rows column ('A. The native tape' ...), or None."""
    for sec, cols in ROW_SECTIONS.items():
        if column in cols:
            return sec
    return None
