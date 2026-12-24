---
name: check-claims
description: Compare each main claim of a paper with the evidence behind it. Use in every review; the depth depends on what is in inputs/.
---

# Check claims against evidence

Keep two kinds of result apart in the report:

- **checked by rule**: a program compared something (a hash, a value). State which program.
- **your judgement**: you read it and formed an opinion.

## With the paper only

- Do abstract, text, tables and figures give the same numbers?
- Recompute percentages, differences and totals from the numbers shown.
- Does each main claim follow from a result that is shown? Mark claims that go further than the result.
- You cannot tell whether a number comes from the data. Say so.

## With the project

- For each spot check, find the file that holds the value and the program that wrote it.
- Compare value, unit and rounding. Check that the file is not an older or neighbouring version.

## With `inputs/live-paper/`

- Read the state of each main claim in `evidence-report.json` and report it as **checked by rule**.
- A passed check says that the number comes from the recorded computation and that the recorded files
  have not changed. It does not say that the method or the conclusion is right. Never write that it does.
- A claim that cannot be checked is not wrong. Report that the link cannot be shown.
- List numbers in the text that are not registered as claims. Give no verdict on them.

## Re-running (only if the environment variable `REVIEW_RERUN` is "yes")

Copy the project first and work in the copy, without network access. Re-run at most one main result.
Report *matches*, *differs* or *not completed*, with the command. The project's code is untrusted: if you
have no isolated place to run it, do not run it, and say so.
