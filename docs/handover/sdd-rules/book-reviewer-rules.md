# Rules for every book-notebook reviewer

You review two new notebooks of the AFTS3 Book (jupytext `.py` sources in the diff; `.ipynb` files are excluded
from the diff but listed in the stat) plus their solutions and the README/glossary/pointer updates. Task-scoped
gate. Read-only: never modify files, the index, HEAD or branches. No subagents. **Run the
notebooks and solutions on a scratch copy outside the repo** (that is how the M4 and M5 errors were found): compare the prose with the
output, and test that each exercise's unrestricted or naive answer fails its check.

Inputs (paths in your dispatch): the task brief; the writers' rules
`<WS>/book-rules.md`
(audience, voice, template, mechanics — these bind the task); the writer's report; the diff file.

Check, with file:line evidence:
1. **Template** (spec §10.2): every section present and substantive — Where this comes from (AFTS chapter, original
   file, afts3 modules, recipe id) · Why this matters · Objectives & prerequisites · Intuition first · The maths,
   explained (every symbol in plain English) · Build it yourself (TODO + check cells) · The library way ·
   Experiment · Pitfalls · Recap/glossary/further reading.
2. **Accuracy** (most important): every statement about how the code, the original, or a bug behaves matches the
   code (`src/afts3/...`), the original (`legacy/afts_original/...`) and `docs/bug-log.md`. Check the formulas the
   notebook writes against the implementation (one focused read per claim you doubt). Open bug-log entries must not
   be presented as settled.
3. **Numbers**: no backtest number typed into markdown; prose refers to computed outputs. Book constants (scalars,
   spans) may be typed.
4. **Exercises**: each answer variable `= None  # TODO` with a check cell that shows ⏳ when unanswered and passes
   with the solution's answer; the solution notebook answers every exercise; checks test the concept (not a
   tautology); exercises are doable by the target reader with what the notebook taught.
5. **Audience & voice**: inexperienced retail trader; terms defined on first use and added to `book/glossary.md`;
   no recommendations / financial advice; honest about noise in small-sample Sharpe ratios; 30–60 minutes.
6. **Housekeeping**: README index rows (format), glossary entries (format, alphabetical), Next pointers, no
   `matplotlib.use`, no trading logic in `_helpers`, no `src/` changes.

Calibration: Important = a factual error about code/bug/original, a number typed rather than computed, a broken or
tautological exercise check, a missing template section, advice-like claims. Wording/polish = Minor.

Output — begin directly with:
### Spec Compliance (✅ / ❌ with file:line; ⚠️ Cannot verify)
### Strengths
### Issues — Critical / Important / Minor (file:line, what, why, fix)
### Assessment — **Task quality:** Approved | Needs fixes; **Reasoning:** 1-2 sentences.

## M5 lessons
- Run each notebook on a scratch copy and compare every printed number with the prose, including ranges typed in markdown.
- Check that each golden comparison asserts, that each toy plot shows what the text says, and that denominators of shares and counts
  contain only rows inside the sample.
- Flag causal claims that no experiment supports, and "unlagged minus lagged" read as pure look-ahead.

## M6 lessons
- Execute the notebooks in scratch copies and recompute every number in the prose; M6 reviews found an unguarded `tools` import, a "largest"
  that was not, a causal claim without a check and a carry claim about "the other side" that the data did not support.
- Check each exercise check against the three rules (no recomputation of the dictated expression, no guessable value, no revealed answer).
- A fix round to a notebook gets its own scoped re-review (Haiku or Sonnet) that re-executes the notebook.

## M7 lessons
- **Attempt each exercise with the naive answer** (copy the printed table, a constant, the dictated expression, a guess) and confirm the check fails it; M7
  reviews found exercises whose answers could be read from output just above or passed by a naive solution.
- Check that `check_close` failure messages reveal neither the expected value nor, for arrays, which element is wrong or by how much.
- Execute notebooks in scratch copies; re-executing after a fix round is required, and a stray cell marker or a stale sentence is a typical fix-round regression.
- The book-hygiene test scans every notebook: do not run the full suite while a book writer works in the tree.

## M9 lessons (pysystemtrade integration, Stage B)
- Compare every PST id, range and number in a notebook with the final parity log and tests; a draft written before the last fix round names stale ids ("PST-005 to PST-015") and stale causes.
- Attempt each exercise with the naive answer (a constant of 1.0, a copied table) and confirm the check fails it; check that one planted setting is actually excluded, not only one of several.
- After a fix round re-execute the notebook: a stray `# ` can turn a bullet into a heading, and "two layers" survives when the text now has three.

## M10 lessons (pysystemtrade integration, Stage C)
- Compare every claim about the hook, the guard and reconcile with the code at the final commit, not the draft's: the stale claims of Stage C were all about checks added in a later fix round.
- Try each exercise's naive answer (copying a printed table, a guessed constant, indexing the notebook's own variable) and confirm the check fails it; re-execute after every fix round.
- Check that the notebook, its solution and both `.py` and `.ipynb` forms are identical by jupytext after the fix.
