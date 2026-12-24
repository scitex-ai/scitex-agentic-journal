---
name: criteria-default
description: General criteria for judging a scientific paper. Use when the environment variable REVIEW_CRITERIA is "default" or not set, or when no skill exists for the journal.
---

# Default criteria

Give each a score from 1 to 5 and one sentence that names the findings behind it. Do not average them.

Write `n/a` instead of a score only when the criterion cannot apply to this paper, and give the reason.
Example: a demonstration or a tutorial that claims nothing new has `n/a` for the novelty part, but
previous work it builds on must still be named. A criterion that you could not check is not `n/a`: list
it under "Not checked". `n/a` does not count in the rule for the overall result.
Without a literature search, score novelty and previous work only on what the paper itself shows, say so
in the sentence, and list the rest under "Not checked".

| criterion | 1 | 3 | 5 |
|---|---|---|---|
| Support: evidence for the claims | a main claim is not supported | main claims supported, some others open | every claim you checked is supported |
| Soundness: design and statistics | no valid comparison | valid, but small or without intervals | controlled, planned, with intervals |
| Correctness of values | a main value contradicts its source | small differences in rounding or units | no difference found in your checks |
| Limits | a major weakness is not mentioned | listed | listed and measured or tested |
| Reproducibility | cannot be repeated from what is given | possible with the authors' help | repeated, or everything needed is there |
| Novelty and previous work | close work is missing | compared, partly unclear | exact difference shown, references found |
| Clarity | the contribution is unclear | clear with effort | clear at first reading |

## Overall result, by rule

- **not checkable**: the material needed to judge a main claim is missing.
- **major revision**: Support, Soundness or Correctness is 1, or there is a `fatal` finding.
- **minor revision**: any criterion is 3 or lower.
- **ready**: none of the above.

Use the first that applies.
