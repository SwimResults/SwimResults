# F5: import with a report first

Before a file is imported, the ManagerApplication shows what the import would change. The user then imports everything or
only some events.

## Decisions

- **Same importers, no writes.** `POST /import/v1/file/preview` takes the same request as `POST /file`, but runs the importer
  against a stand-in for the meeting-, athlete- and start-service. It is filled with the current data of the meeting (GET
  routes only), applies every request to that copy and compares the copy with the start at the end. So all formats are
  covered, and a change in an importer shows up in the report.
- **The matching rules exist twice** (start-, athlete-service and `importer/preview_match.go`). The alternative, a dry run in
  every service, doesn't work for a first import: starts need the ids of swimmers that don't exist yet. A test compares
  the report with a real import into a local stack.
- **Choosing means events.** The normal import then runs with `include_events`. No second way to write data. Single rows can
  be corrected afterwards (F4).
- The report is the direct answer of the request, nothing is stored. An uploaded file is deleted right away.
- The automatic import (watched files) stays without a report, nobody is there to confirm it.

## The report

Per event: new or known, new rankings, new and moved heats, new starts, changed starts with old and new value, number of
unchanged starts, starts that aren't in the file (an import never deletes them). A start that would go to **another
swimmer** is marked. In general: clubs and swimmers that are new in the meeting, rows that would fail.

## Steps

1. import-service: clients per import instead of global ones, preview, route, tests
2. ManagerApplication: "check changes" on the import page, report, choice of events
3. Spec and docs (spec with R1, like F4)

All steps are done (2026-12-26). The spec is part of the draft swimresults-api#16.
