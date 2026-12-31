---
description: |
  [TOPIC] Demo records and mounted archive
  [DETAILS] Interpret the shared MNIST example honestly and diagnose the mounted archive without confusing header context with stored submission scope.
tags: [scitex-agentic-journal-demo-and-mounted-archive]
---

# Demo records and mounted archive

## Identify a demo record

Use the [public Python lookup](03_python-api.md) to inspect an existing
local archive without loading or replacing the demo.

```python
from scitex_agentic_journal import get_submission

record = get_submission("example-project-mnist")
if not record["found"]:
    print("No record in this archive.")
elif record["example"]:
    print("Demo only. No editorial decision was made.")
else:
    print("Record exists without a demo label. Check its source.")
```

Check `found` first because a missing record has no `example` field.
The saved demo has `example=True` and `placeholder=False`. It shows
`verdict="accept"` even though `has_review=False`. Neither the verdict
nor the displayed identifier proves that a paper was reviewed or published.

## Mounted app and demo loader

The mounted app uses the canonical SDK header and project picker. Its Django
`AppConfig` must have a source-certifiable SDK base and literal app name/label;
from 0.1.0a3 it uses the required SDK directly rather than a conditional Django
fallback. A host's plugin discovery may refuse an unprovable registered owner,
so diagnose the actual source/installed version before treating a missing tile
as a navigation problem.

`_django/_examples.py:load_example_project` reads the shared example's real
Journal `bundle.yaml`, then **constructs** a Gate-1-shaped record, demo accept
decision and reserved `doi:10.5555/example-project-mnist`. It does not execute
ORCID validation, repository validation, Clew verification, review or a DOI
provider. The records carry `example: true` and explicit demo notes; the fixed
submission ID is `example-project-mnist`. Loading again replaces that fixed
demo record. Preserve any unexpected existing content instead of treating its
name as proof it is disposable.

When you call `load_example_project(bundle_dir=...)` in Python, the loader
checks only that directory. Omit `bundle_dir` to search in this order:

1. The folder in `SCITEX_AGENTIC_JOURNAL_EXAMPLE_BUNDLE`, if set.
2. `~/proj/example-project-mnist` under the service account's home.
3. The container mount at `/example-project-mnist`.
4. The shared example under the fleet home.

The first existing directory wins. If its `bundle.yaml` is missing or
invalid, correct that directory or select another one explicitly.
The loader does not continue searching after a manifest error.

A LivePaper render bundle
(directory with PDF and claims) differs from the Journal submission manifest.
Do not substitute one format for the other just because they share a project
name. Placeholder ORCID and registered/demo claims are not scientific evidence.

Mounted `app_page` reads the authenticated user's archive through the generic
host user-home provider; standalone mode retains the explicit journal-home
setting. The app is user-scoped, so its project picker does not filter the
archive or change the host's selected project. See
[30_django-and-hub.md](30_django-and-hub.md) for resolution and fail-closed errors.
A LivePaper port provider or translator does not prove the Journal portal embeds
that viewer.

For GUI verification, use the actual mounted page and installed leaf version,
inspect the SDK header/picker, and distinguish existing user submissions from
labeled demo fixtures. Keep example and UI evidence separate from real gate,
review, claim-verification or publication receipts.
