# Recovery after a stopped journal write

Each row names a durable output. For **file**, the writer creates a temporary,
flushes it, publishes by rename (or an exclusive link for intake), then tidies.
Before publication the old file or no file remains beside an empty or partial
temporary. After publication the new file is complete. A link may leave a second
name until cleanup. For **copy**, an empty folder, some bytes, a checked tree or
the renamed tree can remain. Retry uses the same inputs. Preserve unexpected
content and ask the administrator to compare it with the original before retrying.

| Save | Before lock | Under lock, in order | If interrupted, retry |
| --- | --- | --- | --- |
| seal | folder | read manifest, hash files, file | ignore only seal scratch and hash again |
| snapshot | validate and derive ID | revalidate, copy, verify, rename | resume matching prefixes, preserve other entries |
| intake | same ID | verify snapshot, file | finish missing receipt or reuse it |
| history | check inputs under work lock | recheck intake and bundle, choose unused name, file | keep completed runs, append another evaluation |
| admission | same run | save history then latest file | repeat evaluation if latest trails history |
| preprint | preview version | check version, intake, admission and files, file | return same version |
| gate | hash inputs | verify assets and destination, file | repeat with same ID or key |
| upload-copy | fingerprint | check existing record, copy, verify, rename | resume matching snapshot |
| upload-gate | fingerprint | verify saved assets, file | reuse snapshot and gate |
| demo-gate | example folder | check example flags, read inputs, file | rebuild labeled files only |
| demo-decision | same example | gate then demo decision file | repeat demo load |
| demo-id | same example | decision then example ID file | repeat demo load |
| reviewers | validate report | check intake, preprint and identity, file | reuse pseudonym |
| report | same report | check review ID and ledger, file | reuse report |
| findings | same report | reconcile history, file | restore missing entries once |
| review | serialize | check gate and review generation, file | retry live review, inspect existing stub |
| decision | pin the previous decision when reading the review | recheck that version, gate, files and review, file | reuse identical result or reload before deciding again |
| identifier | supplied local ID | check decision and ID generation, file | retry with same ID |
| handoff | submission ID | reload accepted records, check envelope, file | repeat local publication |
| stub | placeholder | check absence, link complete review | inspect the existing review, never replace it |
| audit | event | read current log, append by file replacement | inspect last event before repeating a call |
| tickets | destination | read ticket list, file | check existing export before replacing |
| inputs-task | input paths and task path | publish inputs first, then task | after rename, reuse only a complete, matching tree |
| task | reading | check task destination, file | retain an identical task, refuse a different one |
| round | paths | read report and verdicts, file | repeat with current inputs |
| skills | destination | check all names and contents, file per guide | retry the same install for matching files |
| skills-between | ordered list | hold the directory lock across all guides | keep matching guides and finish missing ones |
| inputs | paths | read supplied material, copy, rename | complete matching folder or choose a fresh name |
| reviewer-export | options | read packaged files, copy, rename | complete matching folder or choose a fresh name |

The table covers local persistent journal data and user exports. Each audit event is
a call, each admission is a run, and an unkeyed CLI submission requests a fresh ID.
Keep the ID or key for a retry of the same record. Scratch work (request decoding,
checkouts, isolated executor files, process logs) is not a journal record. No
external service or full machine power failure is simulated by the process tests.
