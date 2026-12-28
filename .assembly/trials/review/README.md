# Trial: Haiku reviews issues without coding them (28 Dec 2026)

This folder lives only on the branch of the audit thread. Nothing here goes to main.

**Question.** Does Haiku, asked only to review, name the faults that make an issue impossible, before the issue is tried?

**Input.** 39 questions, each exactly what the coder would receive, built with the line's own code:
- 28 issues that the morning run of 28 Dec (52251706944) asked for the first time, on the product as it stood before that run (commit 1fc4b96, line version 8efd4fb).
- 11 issues that a helper of the audit read closely (file names start with `X-`), on the product as it stood before the first Haiku run.
PORT-009 is left out: its question is over 100,000 tokens, where the price is five times higher.

**Request.** `frame.md` around the question, model claude-haiku-5-5, effort medium, one request for each question, through the line's own `claude.js`.

**Scoring, fixed before the run.**
- Hit: the verdict is CANNOT and one listed fault is the fault that the morning run later showed for that issue. Seven issues have such a fault: ACCESS-003, CLEAN-003, DOCS-010, EXPL-001, KPI-007, FACTS-022 (the coder answered "cannot be done") and TOPIC-001 (a document text was missing).
- False alarm: the verdict is CANNOT for one of the 16 issues that passed in the morning run.
- Go on if there are at least 5 hits of 7 and at most 3 false alarms of 16. Stop otherwise.
- The 5 issues that were still failing and the 11 extra issues are reported, not scored.

**Money.** At most $0.50. The script stops asking at $0.38, so that three requests on the way cannot pass $0.50. The amount goes to the lifecycle thread, which adds it to the line's count.

**Start.** The workflow `trial review` runs when the file `GO` changes on this branch. `smoke` asks one issue, `all` asks all, any other word asks nothing.
