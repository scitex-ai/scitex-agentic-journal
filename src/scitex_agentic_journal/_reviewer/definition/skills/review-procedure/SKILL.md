---
name: review-procedure
description: The order of work for reviewing a paper. Use at the start of every review.
---

# Review procedure

1. **Inventory.** List what is in `inputs/`. Decide the depth and write it in the report:
   *paper only*, *paper and project*, or *paper, project and evidence*.
2. **Read the whole paper**, supplement included. Note its question, its main claims (usually 3 to 6)
   and where each is stated. Quote them.
3. **Choose the spot checks now**: up to three values from the main claims, before you look at any
   evidence state. This keeps the choice independent of the result.
4. **Check claims against evidence**: skill `check-claims`.
5. **Check statistics and experiments**: skill `check-statistics`.
6. **Check previous work.** Look up every reference that supports a main claim or a statement of
   novelty. Search for close work that is missing. Never cite something you did not find.
   Search with general words for the topic and the method. Never put sentences, results or names from
   the paper into a query: the paper may be unpublished. If a page cannot be opened, say that you know
   the work only from the search result, and do not judge its content.
   **Without a search tool** (the normal case for an unpublished paper): do not try another way to
   reach the web, and do not judge from memory whether a cited work exists, what it shows, or whether
   close work is missing. Check only what the paper itself shows: a main claim or a statement of
   novelty without a reference, a reference that is incomplete, a citation without an entry. Write
   under "Not checked": "Existence and content of the cited works, and missing earlier work: no
   literature search in this run."
7. **Check the limits.** Which weaknesses does the paper state, and which main weakness is missing?
8. **Revision only.** For each major finding in `inputs/previous-review.json`: resolved, partly
   resolved or not addressed, and where.
9. **Judge** by the chosen `criteria-*` skill, then use `write-report`.

## What not to report

- Matters of taste in style or notation.
- Experiments outside the question the paper asks.
- Something the paper explains elsewhere. Search before you write the finding.
- A limitation the paper already states, unless it changes a main claim.

A short list of findings that matter is better than a long one. Stay under 25.
