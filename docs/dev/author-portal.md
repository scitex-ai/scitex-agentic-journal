# Author portal contract

The leaf owns the author guidance, templates, request handlers and filesystem
records. Its in-app header is "SciTeX Agentic Journal"; the launcher and browser
tab retain the short "Agentic Journal" label. Content cards and notices have
square corners; controls and badges retain their own styles. It uses the SDK
header, scope picker and content tabs. The host supplies
authentication, CSRF and a generic `SCITEX_USER_HOME_PROVIDER` callable; the leaf
has no Hub-model dependency or retired `scitex_ui` runtime dependency.

The original guidance covers research criteria, manuscript/evidence preparation,
data access, declarations, intake, review/revision and publication. Its navigation
was informed by [Nature For Authors](https://www.nature.com/nature/for-authors)
and [initial submission](https://www.nature.com/nature/for-authors/initial-submission),
with data-access prompts informed by [PLOS data availability](https://journals.plos.org/plosone/s/data-availability)
and a staged workflow informed by [eLife submission guidance](https://elifesciences.org/about/submit-your-research).
This is original SciTeX guidance, not those publishers' policies, eligibility,
fees, service guarantees or branding.

## Submit text files in your browser

Open **Submit** for a project that uses `bundle.yaml`. If you followed the
[README instructions for `submission.json`](../../README.md#prepare-your-submission),
keep using those commands. They save a different kind of submission.

1. Select **Choose bundle.yaml** or paste the YAML into the text area.
   Check the text before submitting. A line number next to an ORCID or
   repository warning takes you to the entry to correct. These hints check
   common formats locally. They cannot confirm that a record exists.
2. Under **Add text files (optional)**, select all the extra files together.
   Choosing again replaces your previous selection. **Clear selected files**
   removes that selection and leaves the YAML in place.
3. Check the names and sizes. Use UTF-8 text, up to 256 KiB for each file
   including the YAML, up to 50 extra files and 2 MiB combined. If a file
   exceeds a limit, shorten it and select the files again. If you only
   shorten the pasted YAML, the browser recalculates the total as you edit.
4. The chooser uses file names without folder paths. For a file that must
   keep its path, use **Advanced options for files in subfolders** and enter
   a JSON object such as `{"notes/readme.txt": "Example text"}`. These entries
   count toward the same limits. Include each file only once.
5. Confirm your selection and press **Check and submit**. Only this step sends
   the files to the journal. It checks ORCID, the repository and the Clew
   project. If the checks pass, it saves your files and the results in your
   archive. Keep the submission ID.

If the connection drops, open **Your submissions** in a new tab and look for
the saved record before trying again. Submission does not start a review or
publish the work.

## Implemented boundaries

- The portal defaults to For authors. The remaining sections are Prepare,
  Submit, Your submissions, Review & revision, and Publication.
- The app is user-scoped. A view does not remember a project or change the host's
  global profile. SDK >=0.3.17 receives the explicit request-local
  `view_scope="user"` picker declaration: a stale global project does not
  become the Journal's selected scope. All projects represents this user's
  archive; individual project options remain disabled by its user-only
  capabilities. Mounted records live below the authenticated host user's home,
  in `.scitex/agentic-journal`. CLI/standalone mode retains its existing explicit
  journal-home override and process-home default.
- A configured provider is authoritative. Missing/invalid/denied mounted storage
  fails closed (503), anonymous mounted requests fail 403, and no shared-home
  fallback or directory creation occurs during discovery.
- Review and decision views read actual persisted records. Missing records return
  404; the portal does not manufacture passing checks. Local deterministic and
  synthetic example records are identified as such.
- Web intake accepts YAML and UTF-8 text only, at most 2 MiB total. The explicit
  action contacts ORCID/Git and invokes Clew. It does not run a reviewer, revise
  a manuscript, mint a DOI or publish a paper. Binary bundles remain a CLI path.
- Passing web intake snapshots assets durably, verifies both copies, rebases all
  recorded paths, and atomically writes Gate-1. Content-derived IDs plus a
  process lock make retries immutable while preserving later assessments.
  Corrupt or changed stored assets cause a conflict, not an overwrite.
- For contract submissions (`aj-` plus 16 lowercase hex digits), archive
  and detail reads require a readable `intake.json` with the same submission
  ID. This check leaves incomplete files in place and does not validate the
  archived bundle. Legacy submissions retain their existing lookup rules.
- Interrupted persistence may retain an orphan snapshot. There is no automatic
  snapshot cleanup. Revision and publishing remain separately configured CLI /
  operator workflows, not buttons that pretend to complete them.

Source: `_django/_request_home.py`, `_django/_uploads.py`, `_django/views.py`,
`_django/handlers.py`, `_django/_leaf.py` and `_submit/_persist.py`.

## Verification

The temporary-filesystem tests cover authenticated user separation, anonymous
and provider failures, path traversal and aliases, original record reads,
intake cleanup, immutable retries, asset corruption and actual process locking.
Network tests are opt-in and are not required to render or verify this portal.
No real submissions, paid reviews or identifier registrations are used for UI
verification.
