# Chapter map

This file relates the refactored `afts3` package back to Robert Carver's original
"Advanced Futures Trading Strategies" example scripts in `legacy/afts_original/`.

For every original script that has been ported there is a `## <file>.py` section holding a
table with the header `| original | new | change | notes |`:

- `original`: a top-level function, class or constant in the original script.
- `new`: dotted path of the new location (e.g. `afts3.risk.vol.ewma_vol`), or `—` for `dropped`.
- `change`: one of `same`, `renamed`, `merged`, `generalised`, `split`, `replaced`, `replaced-by-config`, `dropped`.
  `dropped` requires an explanation in `notes`.
- `notes`: anything worth knowing, e.g. a bug-log ID.

A final `## Not yet ported` section lists scripts without a section yet. Every `*.py` file in
`legacy/afts_original/` appears exactly once (either as a section or in that list). The
`tests/traceability` tests enforce this, check that each section covers all top-level symbols
of its script, and that every `new` path imports.

## Not yet ported

- chapter1.py
- chapter10.py
- chapter11.py
- chapter12.py
- chapter13.py
- chapter14.py
- chapter15.py
- chapter16.py
- chapter17.py
- chapter18.py
- chapter19.py
- chapter2.py
- chapter20.py
- chapter21.py
- chapter22.py
- chapter23.py
- chapter24.py
- chapter25.py
- chapter25_with_costs_and_buffering.py
- chapter25objects_and_functions.py
- chapter26.py
- chapter27.py
- chapter28.py
- chapter29.py
- chapter3.py
- chapter30.py
- chapter4.py
- chapter4_handcrafting.py
- chapter4_static_instrument_selection.py
- chapter5.py
- chapter6.py
- chapter7.py
- chapter8.py
- chapter9.py
- correlation_estimate.py
- tactic4.py
