---
name: write-report
description: Form of the review report and the check it has to pass. Use at the end of every review.
---

# Write the report

## `outputs/report.md`, for people

1. **Result**: the overall result and its reason, in at most three sentences.
2. **What was reviewed**: files, depth, criteria used, model and date.
3. **Summary of the paper** in your own words, at most 150 words.
4. **Main claims**: for each, a quote, its place, what was *checked by rule*, and *your judgement*.
5. **Major findings**, the most serious first.
6. **Other findings.** Every finding, in both parts, has the heading `### F1 (major): <title>`, with the
   id, severity and title of `report.json`.
7. **The criteria**, point by point.
8. **Not checked**, and why.

## `outputs/report.json`, for programs

```json
{
  "format": "paper-review/0.2",
  "paper": {"title": "...", "sha256": "<of inputs/paper.pdf>"},
  "criteria": "default",
  "depth": "paper only | paper and project | paper, project and evidence",
  "model": "<name of the model that wrote this>",
  "result": "ready | minor revision | major revision | not checkable",
  "summary": "...",
  "findings": [
    {
      "id": "F1",
      "title": "<the problem in at most 12 words>",
      "severity": "fatal | major | minor",
      "basis": "checked by rule | judgement",
      "place": "Results, paragraph 3",
      "quote": "<exact words from the paper>",
      "claim_id": "<only for a registered claim>",
      "problem": "why it matters, and which claim it touches",
      "evidence": ["path, command or DOI that shows it"],
      "suggestion": "a concrete change"
    }
  ],
  "not_checked": ["..."]
}
```

- Severity, by two questions. Ask them in this order and stop at the first yes:
  1. If the finding is right, is a main claim, the title or the abstract no longer true? `fatal`, unless
     a change of wording makes it true again; then `major`.
  2. Can a reader not judge a main claim without the missing information? `major`.
  Otherwise `minor`. For `fatal` and `major`, name in `problem` the claim and the question answered yes.
- Every finding needs a `place` and an exact `quote`. For something that is missing, quote the sentence
  after which it should stand.
- `basis: checked by rule` needs at least one entry in `evidence`.

## Check

Use `check_report.py` in this skill's folder. Run it from the folder that holds `inputs/` and
`outputs/`:

```bash
pdftotext inputs/paper.pdf - | python3 "<this skill's folder>/check_report.py" outputs/report.json inputs/paper.pdf
```

It checks the form, the paper's sha256 and that every quote is in the paper. Quotes from the supplement: add
its text to the input. Correct the report, not the check.
