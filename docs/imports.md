# File imports (DSV, Lenex, PDF)

How meeting files become events, age groups, teams, athletes, heats, starts, results and disqualifications.
Read this before changing `server/import-service/importer/`, any `*/import` route in start-, athlete- or
meeting-service, or the import UI in the Manager apps.

Live timing (EasyWK/ALGE, `controller/timing_software_controller.go`) and certificates use the same clients but
are not covered here.

`POST /alge/meet/:meeting` (used by the ManagerApplication): `time` and `STOP` belong to the given `event` and `heat`; without
them (older versions) to the heat that was started last. `age` is how many milliseconds ago it happened, for requests sent
later. Answers: 422 sending it again doesn't help (empty lane, unknown heat, invalid time), 503 a service isn't reachable,
500 anything else.

## The big picture

import-service **owns no meeting data**. It only parses a file and replays it as a long series of HTTP
`…/import` calls against the other services, one entity at a time. Each target service decides on its own
whether the entity already exists (match) or has to be created (insert) — those matching rules are where most
of the complexity and most of the bugs live.

```
Manager app ──POST /import/v1/file──▶ import-service
     ▲                                  │  returns 200 at once, work runs in a goroutine
     └──── SSE /import/v1/stream/:id ◀──┤  progress/log events
                                        │
                                        ├─▶ meeting-service  POST event/import         (events)
                                        ├─▶ athlete-service  POST team/import          (teams + participation)
                                        │                    POST athlete/import       (athletes + participation)
                                        │                    GET  team/meet/:m         (PDF result list only)
                                        └─▶ start-service    POST ranking/import       (age groups)
                                                             POST heat/import
                                                             POST start/import
                                                             POST result/import        (registration/lap/final times)
                                                             POST disqualification/import
                                        start-service ──▶ athlete-service  GET athlete by name+year, team by name
                                                                           (to fill IDs on new starts)
```

All calls carry the service key (`X-Swimresults-Service`); the import routes on start-service are
`PermissionAdmin`, which the service key satisfies. Clients: `server/import-service/importer/clients.go`
(generated `swimresults-api` Go packages; base URLs from `SR_IMPORT_{MEETING,ATHLETE,START}_URL`).
Every `Import*` call returns `(entity, created bool, err)`: **201 = created, 200 = matched/updated**
(disqualification import always answers 200 and is counted as created).

## Entry point: `POST /import/v1/file`

`controller/import_file_controller.go` → `service.ImportFile` (`service/import_file_service.go`).

Request (`model.ImportFileRequest`), JSON **or** multipart:

| Field | Meaning |
|---|---|
| `url` | Where the file is. `http…` → downloaded; otherwise a path on the import-service's disk. (`getFileReader` checks `strings.Contains(file, "http")`.) |
| `text` | Only for `PDF_TXT`: already-extracted PDF text. |
| `file_extension` | `DSV`, `LEF`, `PDF`, `PDF_TXT` — the dispatch key. |
| `file_type` | `DEFINITION`, `START_LIST`, `RESULT_LIST` (ignored for `LEF`). |
| `exclude_events` / `include_events` | Event-number filters, see `IsEventImportable` (exclude wins; non-empty include = whitelist). |
| `meeting` | Meeting `meet_id` (string, e.g. `IESC25`), not an ObjectId. |
| `session_id` | Optional SSE session for progress. |
| `features` | **Lenex only**: `event`, `heat`, `result`, `disqualification` (see below). |

Multipart (`file` field + the same form fields) stores the upload at
`assets/files/<meeting>/import/import-*.<ext>` (the files volume) and sets `url` to that path. If
`file_extension` is empty it is derived from the filename — so an `.lxf` upload yields `LXF`, which the dispatcher
rejects; clients must send `LEF` for `.lxf` too. The multipart form is not in `swimresults-api/specs/import.yaml`
(only JSON is).

Dispatch:

| `file_extension` | `file_type` | Function | Needs import settings? |
|---|---|---|---|
| `DSV` | `DEFINITION` | `importer.ImportDsvDefinitionFile` | no |
| `DSV` | `RESULT_LIST` | `importer.ImportDsvResultFile` | no |
| `LEF` | (any) | `importer.ImportLenexFile` (`.lef`, or `.lxf` zip by url extension) | **yes** (time zone) |
| `PDF` | `START_LIST` / `RESULT_LIST` | `ImportPdfStartListFile` / `ImportPdfResultListFile` | **yes** (parser config) |
| `PDF_TXT` | `START_LIST` / `RESULT_LIST` | `ImportPdfStartList` / `ImportPdfResultList` on `text` | **yes** |

The handler returns **200 as soon as the goroutine is started**. Every later error is only printed to stdout and
sent as an SSE `log` event with level `error`; the HTTP caller never sees it. Only two errors are answered directly:
an unknown extension/type (500) and a **second import for a meeting whose import is still running (409)**. Live timing
isn't affected by that lock.

### Failed rows

A row whose request fails is noted (`stats.Fail`), and the import goes on. At the end the stream gets the number of
failed rows, the first 10 of them as `warning` logs, one `error` log, progress 100, and is closed. After 5 requests without
any answer (service down) the import stops with an error; importing the same file again is safe. If an event can't be
created (e.g. unknown style), Lenex skips all its starts.

### Progress stream (`service/progress_service.go`)

`GET /import/v1/stream/:sessionId` (manager) creates the session; the Manager opens it **before** posting
`/file` (a message sent to an unknown session is dropped). Events are JSON strings in SSE `message` events:
`{"type":"progress","progress":0-100,"message":…}` and `{"type":"log","message","level","timestamp"}`.
The channel is buffered (100) and **drops** messages when full. The session is closed at the end of an import, also after an error. Only Lenex
reports fine-grained progress (20–95 % over athlete entries/results); the others jump 10/15 → 100.

### Import settings (`service/settings_service.go`, Mongo DB `import`, collection `settings`)

One `model.ImportSetting` per meeting (`GET /settings/meet/:meet_id`, upsert via `POST /settings`, admin):
`pdf_start_list_settings`, `pdf_result_list_settings`, `certificate_settings`, `time_zone`. Lenex and both PDF
imports **fail** if the meeting has no settings document. For Lenex an empty `time_zone` means UTC.

### `PDF_TXT` and `/pdf_to_text`

`POST /pdf_to_text` returns the request with `text` filled (plain text via `github.com/ledongthuc/pdf`). The
Manager shows it in a dialog so the organiser can fix it, then posts `/file` with `file_extension: PDF_TXT` and
that `text`. Same parser as `PDF`, just skipping extraction.

## Checking a file first: `POST /import/v1/file/preview`

Same request as `/file`, but the answer says what the import would change; nothing is written and an uploaded file is
deleted right away. The ManagerApplication shows it with "Änderungen prüfen" on `#/import` and then imports the same file
completely or with `include_events`.

- `importer.Preview` runs the normal importers against a copy of the meeting's data (`importer/preview.go`, filled by GET
  requests) and compares the copy with the state before. Changes in an importer are covered automatically.
- **The matching rules are repeated in `importer/preview_match.go`.** Change them together with start-service
  (`GetStartFromImport`, `ImportStart`, `matchRanking`) and athlete-service (`matching.go`), and run
  `TestPreviewMatchesImport` against the local stack (how: see its comment). It compares a preview with the real import.
- It only knows the clubs and swimmers of the meeting, so "new swimmers" means new in this meeting.
- 409 while an import is running, 422 if the file or its settings can't be used, 503 if the current data can't be read.
- The automatic import doesn't use it.

## Format by format

### DSV (DSV6/DSV7, German swimming federation) — `importer/dsv_importer.go`

Parsed by `github.com/konrad2002/dsvparser`.

**Definition file** (`Wettkampfdefinitionsliste`):
1. Every `WERTUNG` → `ranking/import` (ranking). Not filtered by include/exclude. `DsvId` = WertungsID,
   `IsYear = true`, gender `W/M/D|X` → `FEMALE/MALE/MIXED`, `Ordering` = position within the event
   (`importDsvRankings`).
2. Every `WETTKAMPF` passing the filter → `event/import` with `Ordering` = file order, relay distance
   `"<n>x<m>"` when `AnzahlStarter > 1`, style name = Technik letter + Ausübung if not `GL`
   (e.g. `F`, `BBE`), meeting part = Abschnittsnummer.
No heats or starts — DSV definition files don't have them.

**Result file** (`Wettkampfergebnisliste`):
1. Events whose Ausübung isn't `GL` (full stroke) are skipped entirely.
2. Every `WERTUNG` of the remaining, importable events → `ranking/import`, as in the definition file, so result
   files work without a definition import.
3. Every `VEREIN` → `team/import`.
4. Every `PNERGEBNIS` (individual result), skipping
   `GrundDerNichtwertung = AB` (withdrawn) and filtered events. A swimmer has **one row per WERTUNG** of the event
   (e.g. "2009 und älter" and "Juniorenwertung"), each with its own place. The first row per
   (event, Veranstaltungs-ID): `athlete/import` → `start/import` (with `AthleteMeetingId` = Veranstaltungs-ID,
   `Rank`, `Ranks: [{rank: Platz, ranking: {dsv_id: WertungsID}}]`, `Certified`, no heat/lane) → either
   `disqualification/import` (`NA`→`dns`, `AU`→`dnf`, `ZU`→`time`, else `disqualified`; announcement time =
   Unix 0) or `result/import` with type `result_list`. Every further row only sends `start/import` with its rank.
5. Every `PNZWISCHENZEIT` → `result/import` type `lap` on the start found in-memory by
   (AthleteMeetingId, event).
6. Relays: every `STERGEBNIS` → `start/import` (`is_relay`, name `<n>. Mannschaft` from the relay number, team
   by DSV club number or name, `AthleteMeetingId` = relay ID, `Rank`, `Ranks` as above) → disqualification or
   `result_list`; further rows of the same relay only add their rank; every `STZWISCHENZEIT` → `lap`.

### Lenex (`.lef` XML / `.lxf` zip) — `importer/lenex_importer.go`

Parsed with `encoding/xml` into `github.com/konrad2002/lenexparser` elements; only `Meets[0]` is used.
Builds three in-memory maps that later steps rely on: Lenex `heatid` → imported heat, `eventid` → event number,
`resultid` → `[]Rank`.

Order:
1. **Sessions → events** (`event/import` only with feature `event`; style = Lenex stroke code; part =
   session number).
2. **Age groups** of each importable event → `ranking/import` **always** (rank IDs are needed later). Ages
   become birth years via `meet.AgeDate` year: `min_age = year − agemin`, `max_age = year − agemax`,
   `-1`/`0` → `0` (open). `LenexId` = agegroupid, `Ordering` = position in the event. Each
   `<RANKING place resultid>` is collected into `ranks[resultid]` with the returned ranking's `_id` as
   `ranking_id` (`addLenexRanks`); `place=-1` (DSQ, DNS, withdrawn) becomes `rank: 0` (in the ranking, no place).
   **Running events** (`runningLenexEvents`: a heat has entries but no result, and nothing later in the program has a
   time) get no ranks, as faster swimmers may still come; the places arrive with the next import after the event.
   Age groups often have no `name` (CPS-SCHWIMM); start-service derives one from the years.
3. **Heats** of each event → `heat/import` with feature `heat`. `daytime` without date gets the session date in
   the settings time zone. Heats are put into the map even for excluded events (entries need them).
   Heat number `0` is kept only as a marker: every entry/result pointing to it is skipped (EasyWK puts
   withdrawn starts there).
4. **Clubs** sequentially; per club: `team/import`, then its athletes with **5 goroutines**:
   - `athlete/import` (license → `DsvId`, team by ID).
   - Each `ENTRY` → `start/import` (event + heat + lane) and, if it has an entry time, `result/import`
     `registration`. Entries are imported regardless of `features`.
   - Each `RESULT` → `start/import` with `Ranks` from the map (all age-group ranks, ranking IDs set),
     `Rank` = best place among them (omitted if none), `Points`, `Certified`. With feature `result`:
     `registration`, every split as `lap`, swim time as `result_list`. With feature `disqualification`:
     status `DSQ/DNS/DNF/SICK/WDR` → `disqualified/dns/dnf/sick/withdrawn`, reason = comment.
   - A failed entry or result is noted, the others of the athlete are still imported.
   - Then relays, sequentially, through the same entry/result helpers as athletes (`is_relay`, no athlete).
     Nameless EasyWK relays are named `<n>. Mannschaft` (`lenexRelayNames`); a club exporting the same
     (number, gender) twice gets the next free number. Relay positions (swimmers) are not imported.

Feature flags actually checked: `event`, `heat`, `result`, `disqualification`. Teams, athletes, age groups,
entries/starts are imported regardless (`age_group`/`start` in the model comment do nothing).

### Corrected results

Managers can correct results in the SRM (start-service `PUT/DELETE start/meet/:m/start/:id/result`, `POST …/result/move`).
The corrected time keeps type and `lap_meters` of the stored entry, so the next import of the file replaces it. Places
are recalculated only if they followed the times before.

### PDF start / result lists — `importer/pdf_importer.go`

No structure — a string-splitting parser configured per meeting (`model/import_pdf_settings.go`, examples in
the struct comments and in `importer/pdf_importer_test.go`; fixtures in `assets/*.pdf`). It is tuned to EasyWK
PDF output in German (`Wettkampf`, `Lauf`, `Bahn`, `Meldezeit`, `disqualifiziert` …). If the text
extraction of a new PDF differs, adapt the **settings**, not the code, where possible.

Relays: `4x50` → relay distance `4x50`, distance 200; start lists drop EasyWK's `(X)` from
`1. Mannschaft (X)`; result lists hide the relay number of `1. 1. Mannschaft…` from the rank walker
(`protectRelayNumbers`) and key `once_per_event` by relay and team.

Behaviour shared by both: errors on one item are logged and the item skipped (`continue`), apart from
unparsable event numbers/distances in the start list, which abort. `SR_NO_IMPORT` set → **dry run for PDF
only** (counts `Found`, sends nothing); DSV/Lenex ignore it. Events are always imported into meeting part 1.

**Start list** (`ImportPdfStartList`): remove `omit_first` strings → split by `event_separator` → skip by
skip/required strings → event number before `event_number_separator`, distance before `distance_separator`
(`4x50` → relay), gender = first `gender_mapping` match, style = text before it (skip by
`style_name_skip_strings`) → `event/import` → split by `heat_separator` → heat number + estimated time
(`heat_time_*`, Go layout, date-less) → `heat/import` → split by `lane_separator` → regexes for lane number,
year (or `year_open_string`), swim time; name = before year, team = between year and time →
`team/import`, `athlete/import` (not for relays; gender from the event), `start/import` (heat + lane),
`result/import` `registration` (first 8 chars of the time).

**Result list** (`ImportPdfResultList`): fetches the meeting's teams first (to strip team names from DQ
reasons). Per event: `event/import`, then splits by `rating_separators` (age-group headings), takes text after
`result_separator`, cuts at `result_end_cut_strings`, and walks rank prefixes `1.`, `2.` … (ties handled via
`rankCount/rankRepetition`). Collected rows are imported after all events: must match `result_pattern`;
rank, name (minus `athlete_replace_strings`), year, time, team → `start/import` (name+year, no heat/lane,
`Certified`) → `result/import` `result_list` with `LapMeters` = event distance. `once_per_event` imports an
athlete only once per event (the same person appears under several age groups). Then disqualifications:
text after the literal `"disqualifiziert"` (the `disqualification_separator` setting is **not** used), split on
`disqualification_time_pattern`; name/year → `start/import`, reason up to `reason_right_separator`,
announcement time = **today** at the parsed clock time in the server's local zone →
`disqualification/import`. DNS/withdrawn are not parsed (TODO in code: "use DSV7"). Age-group ranks are not
imported.

## Target side: how entities are matched

These rules decide whether re-importing (start list, then results, then a corrected result list…) updates the
same documents or creates duplicates.

### meeting-service `ImportEvent` (`service/event_service.go`)
Match by (meeting, number). If found: **returned unchanged** — re-importing never updates an event. If new:
style looked up by name (`GetStyleByName`; unknown style → error), part = given number, `Ordering` defaults to
the number.

### athlete-service `ImportTeam` / `ImportAthlete`
Rules in `service/matching.go`. Names are compared **as a whole**: name ignoring case, or the simplified alias
(`misc.Aliasify`). Parts of names never match.
- Team (`findTeam`), best match first: same name (even with another DSV ID); same name apart from spelling, "e.V." or
  "z.s.", unless both have different DSV IDs; same DSV ID **and** one name contains the other. The ID alone isn't enough,
  some files use one ID for two clubs. New → created with `first_meeting`; existing → only fills empty `dsv_id`, `state_id`,
  `country` (contact/address from Lenex are only stored on create). Always adds meeting participation.
- Athlete: requires some team (name, DSV ID or ID). Match by `dsv_id` if the year and at least one part of the name fit
  (some files give one ID to several children), else by name + year ("Last, First" is normalised). If a year is missing on
  one side, the team has to be the same and the match unique. Existing → fills empty first/last name, DSV ID, gender, year,
  and moves the athlete to the given team ID. New → team resolved by ID → DSV ID → name. Always adds participation.

### start-service `GetStartFromImport` (`service/start_service.go`) — the key function
Used by `start/import`, `result/import` and `disqualification/import`. Tries in order:

1. `_id` given → that start (error if missing).
2. Requires `meeting` + `event`.
3. `heat_number != 0` → (meeting, event, heat, lane). Start lists always hit this.
4. Relays continue below. Others require `athlete_name` from here on.
5. `athlete_meeting_id != 0` → (meeting, event, athlete_meeting_id). DSV.
6. (meeting, event, year, whole name or alias), preferring the same team. If a year is missing on one side, the team has
   to match and the start has to be the only one (`findStartByAthleteName`). PDF result lists, Lenex results.
7. athlete-service `GetAthleteByNameAndYear` → (meeting, event, athlete ID).

Two athletes with the same name and year in different clubs are still one person in athlete-service.

Relays (`is_relay`) skip steps 4–7: after the heat/lane lookup they are matched by (meeting, event, exact
`athlete_name`, team id — also the id athlete-service resolves for `athlete_team_name` — or team name). That's
why every importer names nameless relays `<n>. Mannschaft` (`importer.relayName`), like EasyWK's PDFs.

`ImportStart`:
- Not found → requires `athlete_team_name`; fills `athlete` (non-relay) via athlete lookup by name+year and
  `athlete_team` via team lookup by name if not given (either not found → error), normalises the name, sets the
  alias, inserts.
- Found → only overwrites with **non-empty** incoming values (rank, meeting ID, name, alias, athlete,
  team, year, lane, heat, style, points; `certified` only false→true), and merges `ranks` by ranking. Nothing is
  ever cleared by an import.

Ranks (both paths, `addOrUpdateRanksInStart`): a rank names its ranking by `ranking_id`, `ranking._id`, or
`ranking.{lenex_id, dsv_id, name}` within the start's meeting and event (unknown → error). `rank: 0` = in the ranking
without a place. A start whose ranks change is saved; afterwards `start.rank` = the best place of all ranks.

`GET /start/meet/:m/event/:e/results` groups per ranking (sorted by `ordering`): if any start has a rank in it,
the group is exactly those starts, sorted by that place, with `rank` = that place and `ranked: true`; otherwise
the starts of the ranking's birth years (`ranked: false`, PDF imports and older data).

`ImportResult` → finds the start (must exist) and upserts into `start.results` keyed by
**(result_type, lap_meters)**, so a re-import replaces the same time. Result types: `registration`,
`result_list`, `lap`, plus live timing's `livetiming_result`, `reaction`.

`ImportDisqualification` → finds the start (must exist), inserts or replaces the disqualification document
referenced by `start.disqualification_id`.

`ImportHeat` (`service/heat_service.go`) → match (meeting, event, number). Existing → only updates
`start_estimation` (if not 00:00), `start_at`, `finished_at`, then notifies live listeners.

`ImportRanking` (`service/ranking_service.go`, `matchRanking`) → within (meeting, event) match by `lenex_id`,
`dsv_id`, then `name`, then (min_age, max_age). Name and years only match a ranking of a compatible gender (unknown
matches all) whose lenex/dsv IDs don't contradict; years only if the import has no name or the existing ranking has
none of its own (empty or derived) — so "Juniorenwertung" and a year ranking of the same years stay apart.
Existing → overwrites name, gender (unless `UNSET`), lenex/dsv IDs, ordering. A ranking without name gets one
derived from its years ("Jahrgänge 2011–2015", "Jahrgang 2015 und älter", "Offene Wertung"). `ages` is
recomputed from the year range: **`min_age` is the youngest (highest) birth year, `max_age` the oldest**;
`0` means open (2100 / 1900).

## Pitfalls and known bugs

- **Failures are silent to the HTTP caller.** Always look at import-service stdout or the SSE log.
- Lenex athlete workers mutate `stats` without synchronisation — counters in the report can be off; the data
  isn't affected.
- Global team/athlete matching by name regex: short or generic team names ("SV") match the wrong team; regex
  metacharacters in names (`(`, `+`) break lookups.
- `ImportHeat` checks `StartEstimation` instead of `StartAt` for the `start_at` midnight guard.
- PDF DQ announcement time uses the import day, not the meeting day.
- `SendComplete` is called right after another "Import completed" pair, so clients see completion twice; the
  session is closed from a goroutine while other senders may still write (possible send on closed channel).
- Adding a route or changing a request field: update `swimresults-api/specs/{import,start,athlete,meeting}.yaml`
  and the Manager apps (`client/ManagerApplication/src/app/content/import/…`,
  `client/iosManagerApplication/SwimResultsManager/Import/…`).

## Testing

- `cd server/import-service && go test ./importer/...` — `IsEventImportable`, PDF text extraction and PDF parsing
  against `assets/*.pdf` (one test fetches an external PDF). With `SR_NO_IMPORT=1` the PDF importers parse
  without calling other services.
- End-to-end: run the dev stack (`dev/docker-compose.yml`), create an import setting for the meeting, open
  `GET http://localhost:8090/import/v1/stream/<id>`, then `POST /import/v1/file` as multipart with
  `file=@server/import-service/assets/2022-12-04-Marienbe-Wk.dsv6`, `file_extension=DSV`,
  `file_type=DEFINITION`, `meeting=<meet_id>`, `session_id=<id>`; then the same with `…-Pr.dsv6` and
  `file_type=RESULT_LIST`. DSV needs no import settings. Fixtures: `*-Wk.*`/`Definitionsdatei.dsv6` are
  definitions, `*-Pr.*`/`Ergebnisdatei.dsv6`/`KKJS_Ergebnis.dsv7` are result lists. Several ranks per start:
  `2022-12-04-Marienbe-Pr.dsv6` (events 223/225/226: open + Juniorenwertung) and the Lenex result list
  `260419-Magdeburg-Pr.LEF` (CPS-SCHWIMM, events 121/122: two unnamed age groups, withdrawn with `place=-1`),
  both used by `importer/rank_import_test.go`.
