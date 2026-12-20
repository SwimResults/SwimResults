# Plan: per-start style and start list rules (lineups)

Status: **steps 1–7 done and released** (start-service, WebApplication and ManagerApplication on `master`); step 8: end-to-end run with a real login and a real finish not recorded · Created 2026-12-01 · Repos: start-service, swimresults-api, swimresults-angular,
ManagerApplication, WebApplication. Consumers checked, no change needed: import-service (`ImportStart` keeps existing
fields), user-service, Homepage, Livestreaming, DownloadPage, iOS/Android (they get the field via the generated
clients and can show it later).

## Goals

A customer runs a **points elimination race**: the 8 women and the 8 men with the most World Aquatics points in a
defined list of earlier events qualify (two separate events, one per gender). Each athlete swims **the style of their
best-points event**. They swim 3 heats; after each heat the 2 athletes with the fewest points are out. Lanes stay the
same, eliminated lanes stay empty. The organiser may import the heats via LENEX (all 8 athletes in every heat), or
not import them at all.

We build it from generic parts, without code that only this meeting uses:

1. **A start can have its own style** (core data). Empty = the event's style, so nothing changes for existing data.
   All apps and the display can show it, and points use it.
2. **Heat lineup route** in start-service: set the complete line-up of one heat in one call (create, move, change style,
   delete). Meeting permission, so meeting managers can use it, not only admins.
3. **Start list rules** in the ManagerApplication: a declarative, low-code description of how a heat's line-up is
   built (select, score, cut, lanes, style). The rule only proposes a line-up; the operator checks the preview,
   resolves ties and applies it through the lineup route. Everything else (display, apps) sees ordinary starts.

## Current state (2026-12-01)

- `start-service` `model.Start`: `event`, `heat_number`, `lane`, athlete fields, `points` (from PDF/DSV imports),
  `results[]` (`time` in ns, `result_type`). The style comes only from the event (meeting-service `Event.Style.Name`:
  `FREESTYLE`, `BACKSTROKE`, `BREASTSTROKE`, `BUTTERFLY`, `MEDLEY`).
- Start write routes (`POST /start`, `PUT /start` = full `ReplaceOne`, `DELETE /start/:id`,
  `DELETE /start/meet/:meet_id/event/:event_id`) are **`PermissionAdmin`**, and no app calls them. The import uses
  `POST /start/import` (admin, service key). Heats are separate documents (`heat` collection); a start shows heat data
  only if a heat document exists.
- `@swimresults/angular` `StartService`: read methods only.
- ManagerApplication display: points per lane from `start.points`, else computed from the final time with the
  event's style and gender (`display-points.functions.ts`, `pointsContextOf`). `results.sortKey: 'points'` exists.
  Event page `#/event/:event_number` shows the heats and starts of an event.

## Design

### 1. `Start.style` (start-service)
- New optional field `style` (`json:"style,omitempty"`): a style key like the event style names. Empty = event style.
- Validated on the lineup route: `^[A-Z_]{1,32}$` (no lookup in meeting-service, to avoid a cross-service call; the
  style list is the same everywhere).
- `ImportStart` keeps an existing `style` when it updates a start (it changes single fields), so a re-import does not
  reset it. `PUT /start` replaces the whole document, as before.

### 2. Heat lineup route (start-service)
`PUT /start/meet/:meet_id/event/:event_id/heat/:heat_id/lineup`, `PermissionMeeting`.

```jsonc
// request: the complete desired line-up of the heat
{"starts": [
  {"lane": 3, "athlete": "<ObjectID>", "athlete_name": "…", "athlete_year": 2010,
   "athlete_team": "<ObjectID>", "athlete_team_name": "…", "style": "BACKSTROKE"}
]}
// response 200: the heat's starts after the change
```

- Existing starts of the heat are matched by `athlete` id, else by `athlete_name` + `athlete_year`.
  Matched → `lane` and `style` updated (athlete fields filled only if empty). Not matched → created
  (`meeting`, `event`, `heat_number` from the path). Starts of the heat that are not in the request → deleted
  (with their disqualification, like `RemoveStartById`).
- **Refused (409)**, nothing changed: a start that would be deleted has results other than `registration`.
  **400**: lane < 0, invalid style, entry without athlete id and name, two entries with the same lane or athlete.
- The heat document is created if missing (event, number, meeting), so line-ups for heats that were never imported
  show up in the apps.
- Empty `starts` deletes all starts of the heat (subject to the results check).

### 3. API and library
- `swimresults-api`: `Start.style`, the new route + request schema in `specs/start.yaml`; regenerated clients; release.
- `@swimresults/angular`: `StartImpl.style` (+ `points`, which the display reads today through a cast),
  `StartService.setHeatLineup(meeting, event, heat, starts)`; release.

### 4. ManagerApplication: display and manual style
- Shared points module: the pure points functions move from `display/functions` to `core/points/` (used by the
  display and the rules).
- Display: `DisplayStart.style`; the points context per lane uses the start's style when set. New collapsible table
  column `style` (shown only when a lane in the heat has its own style), short label ("Rü", "Br", "Sm", "Fr", "La").
- Event page: per start a style dropdown ("Wie Wettkampf", Freistil, Rücken, …). Changing it sends the heat's
  current line-up with the new style through `setHeatLineup`.

### 5. ManagerApplication: start list rules (low-code)
A rule belongs to a **target event** of a meeting and describes its heats as **rounds**:

```jsonc
{
  "id": "r-…", "meeting": "XYZ26", "name": "Punkte-Battle weiblich",
  "target": {"event": 40},
  "rounds": [
    { "heat": 1,
      "from":  {"events": [3, 7, 12, 18]},  // qualifying events of the same meeting
      "score": "bestPoints",                // best points per athlete in these events
      "take":  8,
      "lanes": "seeded",                    // fastest in the middle lanes
      "style": "fromBestEvent" },           // style of the event that gave the best points
    { "heat": 2, "from": {"heat": 1}, "score": "points", "drop": 2, "lanes": "keep", "style": "keep" },
    { "heat": 3, "from": {"heat": 2}, "score": "points", "drop": 2, "lanes": "keep", "style": "keep" }
  ]
}
```

Building blocks (each generic, combinable):

| Key | Values | Meaning |
| --- | --- | --- |
| `from` | `{events: number[]}` · `{heat: n}` | athletes with a valid final time in these events of the meeting · athletes of heat `n` of the target event |
| `score` | `bestPoints` · `sumPoints` · `points` · `time` | best / sum of points over the `from` events · points in the `from` heat · final time in the `from` heat (lower is better) |
| `take` / `drop` | number | keep the best `take` · remove the worst `drop` |
| `lanes` | `seeded` · `keep` · `fixed` | seeding order of the pool (best in the middle) · same lane as in the `from` heat · `laneOrder` as given |
| `style` | `event` · `fromBestEvent` · `keep` | no own style · style of the athlete's best-scoring `from` event · as in the `from` heat |

- **Points** per start: `start.points` from the API if set, else computed from the final time (latest
  `result_list`, else `livetiming_result`) with the start's style (`style` or the event style), the event's gender,
  the meeting's course and start date (same table logic as the display). DQ/DNS/DNF and starts without a time have no
  score and are ranked last.
- **Ties at the cut** (equal score at the last place that advances, or the first that drops): the proposal lists the
  tied athletes and how many places they share. The operator must pick who advances before "Übernehmen" is enabled.
  Ties elsewhere don't matter.
- **Engine:** pure functions `proposeLineup(rule, heat, data) → {entries, ties, warnings}` with unit tests; the data
  (events, starts, meeting) is loaded by a thin service.
- **Applying:** preview = diff against the heat's current starts (new / unchanged / moved lane / style changed /
  removed). "Übernehmen" sends the line-up through `setHeatLineup`. With LENEX-imported heats this removes the
  eliminated athletes and keeps everyone else's lane. Without imported heats it creates the starts and the heat.
- **Prompt after a heat:** when a heat of a target event finishes (`TimingStateService.heatFinished`) and the rule has
  a round for a later heat that is built from it, the app shows "Lauf N nach Regel vorbereiten". Nothing is applied
  without the operator. Note: the round needs the finished heat's times in the API (the live timing push).
- **Storage:** `lineup-rules.json` in `userData` through `main.js` (`lineup-rules:get` / `lineup-rules:set`, like the display config),
  with a format/version envelope. Export/import as `.srrules` (JSON).
- **UI:** a "Startlisten-Regel" section on the event page `#/event/:event_number`: a form for the rule (rounds as
  rows), and per heat "Vorschlag berechnen" → preview with tie resolution → "Übernehmen".

### 6. WebApplication
Start lists and results show the start's own style next to the athlete when set (short label + tooltip). Points are
whatever the API delivers (imports), unchanged.

## Implementation steps

Each step: branch from `develop` (or `master` for swimresults-api/-angular), PR, CI green, wait for "continue".

### Step 0 — Plan
This document.

### Step 1 — start-service ✅ (SwimResults/start-service#35, on `develop`)
`Start.style`, lineup route (`service.SetHeatLineup` + controller), heat creation, tests for matching, deletion,
refusals and style validation. Check that `ImportStart` keeps `style`. PR → `develop`.
Done: CI green; `SetHeatLineup` checked against a local MongoDB (create heat 1 from scratch, eliminate 2 of 8 in an
imported heat, refuse to delete a start with a result). `ImportStart` also sets `style` when the import sends one.

### Step 2 — swimresults-api ✅ (SwimResults/swimresults-api#7, released as `v0.7.4`)
Spec (`Start.style`, lineup route, `HeatLineupRequest`/`HeatLineupEntry`), regenerated clients, `make check` against
start-service `develop` (`gh workflow run ci.yml --ref master -f service_ref=develop`), released as `v0.7.4` (additive,
patch). The scheduled drift job for start stays red until start-service `develop` reaches `master`.

### Step 3 — swimresults-angular ✅ (SwimResults/swimresults-angular#4, `v0.3.1`)
`StartImpl.style`, `StartImpl.points`, `styleOr()`, `HeatLineupEntry` + `lineupEntryOf(start, {lane?, style?})`,
`StartService.setHeatLineup`; `@swimresults/api` 0.7.4. Additive, so a patch release.

### Step 4 — ManagerApplication: points module, display, manual style ✅ (SwimResults/ManagerApplication#12, squash-merged to `develop`)
Move points functions to `core/points/`, per-start style in the display (points + `style` column), style dropdown on
the event page. Update `docs/display.md`.
Done: `withStyle()`; `pointsContextOf` no longer needs an event style (events without style score only lanes with
their own); short labels `DISPLAY.STYLE.*` (Delfin, Lagen); demo `&styles=1`; the editor re-reads the heat before
`setHeatLineup`, so starts added meanwhile are kept; own style badge in start lists. Open: check the editor against
real data (step 8).

### Step 5 — ManagerApplication: rule engine ✅ (SwimResults/ManagerApplication#13, on `develop`)
Rule model, validation, `proposeLineup` with unit tests (qualification, elimination, ties, seeding, keep lanes, style
from best event, missing times), storage IPC (`main.js` + service + `docs/architecture.md` channel table).
Done: `src/app/lineup/` (model, `ruleProblems`, `parseRulesFile`, `proposeLineup`, `toLineupEntries`, `diffLineup`),
`LineupRulesService` (IPC `lineup-rules:get`/`set`, `lineup-rules:changed`), `LineupDataService`;
`docs/lineup-rules.md` written now (UI section follows in step 6). Ties also cover athletes without a score at the cut.

### Step 6 — ManagerApplication: rule UI ✅ (SwimResults/ManagerApplication#14, on `develop`)
Event page section, preview/diff, tie resolution, apply, prompt after a finished heat. New doc
`docs/lineup-rules.md`.
Done: panel, editor, proposal (ranking around the cut, tie checkboxes, changes, apply), snack bar prompt
(`?prepare=<heat>`), `.srrules` export/import via download/file input (no IPC). Checked against api-dev data (BMSWS24,
course set client-side only). Open: applying with a real login and the prompt after a real finish (step 8).
Follow-up (ManagerApplication#15): rules and "Lagen je Start" moved off the event page to their own page
`#/lineup/<event>` (sidebar "Startl.", event dropdown); the event page only links there, the prompt opens it.
Follow-up (ManagerApplication#27, 2026-12-09): a round can read a heat of **any event**: `from: {heat, event?}`
(without `event` = the target event, so the format stays version 1). Only a heat of the target event must be an earlier
one; heats of other events are scored with that event's style and gender, and the prompt fires after any source heat.
No service change (the lineup route and the settings store don't look at the rule). Same PR: tables scroll sideways
(`.table-scroll`).

### Step 7 — WebApplication ✅ (SwimResults/WebApplication#141)
Style label in start lists and results.
Done: the tile's style column shows the start's own style; lists without one get a tag below the athlete (own line,
so the time columns stay aligned). `@swimresults/angular` 0.3.1, `@swimresults/api` 0.7.4.

### Step 8 — Docs and rollout
Workspace `docs/architecture.md` (new route, consumers), dev end-to-end run with a test meeting, then prod (merge
`develop` → `master` only when asked).

Prod (2026-12-03): start-service `develop` → `master` merged (start-service#36), image built, swimresults-api drift
check against `master` green. The apps followed: ManagerApplication 1.0.0 (2026-12-09), WebApplication on
`master` by 2026-12-12.

## Decisions
- Two separate events (one per gender); the rule uses the target event's gender for points. A `gender` filter on
  `from` is not needed now.
- Style per athlete = style of the best-points qualifying event (`fromBestEvent`); manual change stays possible.
- Ties at a cut: shown, the operator decides. No automatic tie-break.
- Eliminated athletes: their starts in later heats are **deleted** (by the lineup route).
- No scripting language: the Manager runs with `nodeIntegration`, so scripts would have full system access. The
  declarative blocks cover this format plus skins races, finals from heats by points, swim-offs and multi-event
  finals; an expression option for `score` can come later.
- Rules are stored locally in the Manager (per meeting), not on the server. Moving them to meeting-service later is
  possible without changing the format.

## Known limitations
- A LENEX re-import of a target event after eliminations brings the deleted starts back (the import doesn't know the
  rule). Re-apply the rule's rounds after a re-import.
- Points need the meeting's `course` (as for the display).
