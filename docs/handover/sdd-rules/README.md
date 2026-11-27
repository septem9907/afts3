# SDD rules files (M3 to M7 lessons; reuse them for the next milestone)

These files were `docs/handover/m6-sdd-rules/` until the close of M7 (renamed `sdd-rules/`). Copy these files into the new milestone's workspace and dispatch subagents with their paths.

1. **Workspace.** `<WS>` in the rules stands for the plan's git-ignored workspace
   (a git-ignored folder in the repository, one per plan), created with the subagent-driven-development skill's `sdd-workspace` script. Replace
   `<WS>` with its absolute path when you copy the files. M6's own workspace was deleted at close; M7's is git-ignored and may be deleted too.
2. **`<WS>/context.md`** is the binding context for every subagent: the plan's measured facts, Global Constraints (recipe table, bug-log
   decisions) and Review Focus. Extract it from the plan, for example
   `awk '/^## What the originals do/{f=1} /^### Task 1:/{f=0} f' docs/plan/plan-mN-<topic>.md > <WS>/context.md`.
3. **Task briefs:** the skill's `task-brief` script (one per `### Task N`); a combined heading such as `### Tasks 6–7` needs its own
   extraction, and is otherwise appended to the previous task's brief.
4. **Review packages:** `review-package.sh <WS>/review-<name>.diff BASE HEAD` (leaves out fixtures, notebooks and data).
5. **Milestone additions:** replace the last section of `book-rules.md` ("Milestone additions", a template) with the new milestone's APIs, recipes and bug-log entries.

| File | For |
|---|---|
| `implementer-rules.md` | code tasks |
| `reviewer-rules.md` | code reviews |
| `book-rules.md` | notebook writers |
| `book-reviewer-rules.md` | notebook reviews |
