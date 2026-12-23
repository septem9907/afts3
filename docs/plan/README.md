# Plans

One folder per intent. Current work and next steps are in the [handover](../handover/HANDOVER.md).

| Folder | Intent | Plan | Status on 2026-12-24 |
|---|---|---|---|
| [`afts3-v3.0/`](afts3-v3.0/) | [Port Carver's example code into a package and a book](../intent/intent-afts3.md) | [`plan-afts3.md`](afts3-v3.0/plan-afts3.md) is the roadmap; `plan-m0` to `plan-m7` are its milestones | Complete (2026-11-27) |
| [`pysystemtrade-integration/`](pysystemtrade-integration/) | [Connect AFTS3 to pysystemtrade, up to paper trading](../intent/intent-pysystemtrade-integration.md) | [`plan-pysystemtrade-integration.md`](pysystemtrade-integration/plan-pysystemtrade-integration.md), Stages A to C (M8 to M10) | Stages A and B complete. Stage C: agent work complete, the rest parked until the IB account is ready |
| [`afts3-enhancement/`](afts3-enhancement/) | The owner's request of 2026-12-20 (no intent document): reliability, speed, growth, upkeep | [`plan-20261220.md`](afts3-enhancement/plan-20261220.md), Tasks 1 to 20 | Tasks 1 to 11 and 14 done, Task 13 in part. Tasks 12 and 13 can go on; 15 to 18 wait for the first IB runs; 19 and 20 need an intent |

The plans are kept as they were executed. In the closed ones, "HANDOVER" with a section number (such as §5 or §9) means
the old handover: `git show 0d0f587:docs/handover/HANDOVER.md`. Its numbered rulings are in
[`docs/rulings.md`](../rulings.md). File names such as `book/09_1_running_afts3.py` are the notebooks' old `.py` copies,
which are gone since 2026-12-24.

A new plan goes into the folder of its intent. A new intent gets a folder of its own.
