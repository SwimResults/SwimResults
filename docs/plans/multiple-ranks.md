# Plan: several ranks per start (age groups and other rankings)

Status: **steps 1–3 done and in production** (start-service#39/#40, import-service#57/#58 on master, swimresults-api v0.11.0) · step 4 done (swimresults-angular v0.6.0) · **step 5**: WebApplication in production (#142, #144, release #143), ManagerApplication#32 on `develop` · **step 6** on `develop` (iosApplication#14, AndroidApplication#9) · step 7 checked, no change needed · open: release the three apps · Created 2026-12-11 · Repos: start-service, swimresults-api, import-service,
swimresults-angular, WebApplication, ManagerApplication, iosApplication, AndroidApplication. Check: Livestreaming
(`src/stream-ui/results.html`, `summary.html`), Homepage, DownloadPage.

## Goals

A start can have **one place per ranking** (age group, open ranking, Juniorenwertung, Masters, state championship
…), not just one `rank`. Imports store all places they know, the results view shows each ranking with the places
from the file, and the apps stop computing places on their own where the file gave them.

- **Lenex**: all `AGEGROUP` rankings (already collected, needs fixes on the server).
- **DSV**: all `WERTUNG`s (`PNERGEBNIS`/`STERGEBNIS` carry the Wertungs-ID; the same swimmer appears once per Wertung).
- **PDF**: unchanged for now (only the single `rank`). Possible later: `rating_separators` already splits the list by
  age-group heading, so the heading could become the ranking name.

## Current state (2026-12-11)

start-service:
- `model.Ranking` (collection `ranking`) = one ranking of one event: `gender`, `min_age`/`max_age` (birth years),
  `ages`, `is_year`, `name`, `lenex_id`, `dsv_id`. Read routes `GET /ranking/meet/:m[/event/:e]`.
- `model.Start.Rank int` (single place) and `model.Start.Ranks []Rank` (`{rank, ranking_id}`), a started but
  unfinished implementation. `ImportStart` merges `ranks` by `ranking_id` (from `rank.ranking._id`).
  `POST /rank/import` exists but has no caller.
- `GET /start/meet/:m/event/:e/results` (`GetStartsByMeetingAndEventAsResults`) groups starts **by birth year
  only** (`athlete_year ∈ ranking.ages`), sorted by the single `rank`; ignores `ranks`, gender and `is_year=false`.

import-service:
- Lenex (`importer/lenex_importer.go`): imports every `AGEGROUP` as ranking, collects every
  `<RANKING place resultid>` with `place > 0` into `ranks[resultid]`, sends them as `start.Ranks` with the
  ranking `_id`; `start.Rank` = best place.
- DSV (`importer/dsv_importer.go`): definition file imports `WERTUNG`s as rankings (`dsv_id` = Wertungs-ID); result
  file sends only `Rank = Platz`, ignoring the Wertungs-ID.
- PDF: only `Rank`.

Apps (Web/Manager `event-view.component.ts`, iOS `EventViewModel`, Android `EventDetailsViewModel`) recompute
places from swim times within each year group. Web/Manager have a TODO about swimmers who are in the years of a
group but not in its ranking.

### Bugs found

1. **Stored ranks are unreadable**: `Rank.RankingId` is `json:"-"`, `Rank.Ranking` is `bson:"-"` → the API returns
   each rank with an empty `ranking` and no id.
2. **Rankings collide**: `GetRankingByImport` falls back to (`min_age`, `max_age`) without gender or name, so a new
   "Juniorenwertung 2006–2009" matches an existing "Jahrgang 2006–2009" and renames it.
3. **Ranks lost on update**: `ImportStart` merges `ranks` into `existing` but doesn't set `changed`, so they're only
   saved if another field changed. (Also: the second `Rank` comparison near the end is dead code.)
4. **DSV overwrites the place**: `2022-12-04-Marienbe-Pr.dsv6`, event 223, Doksanská: place 4 in "2009 und älter",
   place 1 in "Juniorenwertung". Both rows match the same start (athlete meeting ID), the last row wins → `rank = 1`.
5. `/results` lists a start in every group whose years contain the athlete, even if not ranked there; gender ignored.

### Test data

- DSV: `import-service/assets/2022-12-04-Marienbe-Pr.dsv6` (events 223, 225, 226: open + Juniorenwertung).
- Lenex: BGF26 `260419-Magdeburg-Pr.LEF` (CPS-SCHWIMM 5.12, from
  `https://download.swimresults.de/BGF26/import/import-4224467498.LXF`). Events 121/122, 100 m Rücken final, two
  **unnamed** age groups: `agemin=11 agemax=-1` (open, 19/15 ranked) and `agemin=11 agemax=15` (17/12 ranked);
  17 + 12 results have two places. Withdrawn results (`status=WDR`) are listed in the rankings with `place=-1`.
  `RANKING` also has `points`. Add it as fixture to import-service.
- Still missing: rankings that aren't age groups (Masters, state championship, handicap), a mixed event with
  per-gender age groups, a named-agegroup file (EasyWK/Splash), ideally bm2025 `proto_wk002` from the TODO.

## Design

- `Start.Rank` stays: the best place over all rankings (sorting, old clients, PDF imports). start-service sets it
  from `ranks` whenever a start has ranks with a place, so importers don't need to compute it.
- `Start.Ranks[]`: `{rank, ranking_id}`; `rank = 0` means "in this ranking, no place" (DSQ/DNS/WDR, Lenex
  `place=-1`), so the start still appears in that group.
- `ranking_id` is part of the JSON. The `ranking` object is dropped from responses (clients get rankings from
  `/ranking/meet/:m/event/:e`), but still accepted on import to identify the ranking.
- On import a rank identifies its ranking by `ranking_id`, or `ranking._id`, or `ranking.{lenex_id | dsv_id | name}`
  (resolved by start-service via `GetRankingByImport` with the start's meeting and event). Unknown ranking → error.
- `Ranking.ordering`: position in the file (Lenex `AGEGROUP` order, DSV `WERTUNG` order), used for display order.
- Rankings without a name get one derived from years and gender when created (e.g. "Jahrgänge 2011–2015",
  "Jahrgang 2015 und älter", "Offen").
- Ranking matching: `lenex_id` → `dsv_id` → `name` → ages. Name and ages only for a compatible gender (unknown
  matches all) and non-contradicting ids; ages only if the import has no name or the existing ranking has none of
  its own (empty or derived). A rank's ranking is resolved without the ages step.

`GET /start/meet/:m/event/:e/results`, per ranking in `ordering`:
- If any start of the event has a rank for this ranking: the group contains exactly those starts, sorted by that
  place (place 0 / disqualified last); `rank` in the response = the place in this group; group flag `ranked: true`.
- Otherwise (PDF, older data): today's year grouping, filtered by gender; `ranked: false`.

## Steps

1. **start-service** (`feature/multiple-ranks`)
   - `Rank` JSON (`ranking_id`), `Ranking.ordering`, name derivation, matching fix (bug 2), save on rank change and
     dead code (bug 3), rank resolution by lenex/dsv id or name, `rank = 0` members.
   - `/results` grouping as described; `ranked` flag in `dto.EventStartResultRequestDto`.
   - Remove `POST /rank/import` (`start/import` covers it).
   - Tests: ranking matching (collision cases), grouping (pure function over starts + rankings), rank merge.
2. **swimresults-api**: `specs/start.yaml` (`Rank`, `Ranking.ordering`, results DTO, remove `/rank/import`),
   release; `make check`.
3. **import-service** (`feature/multiple-ranks`), bump API:
   - Lenex: send `ordering`; also send `place <= 0` as `rank: 0`; `start.Rank` = best place `> 0`.
   - DSV result: per row `Ranks: [{rank: Platz, ranking: {dsv_id: WertungsID}}]` (plus `ordering` and the WERTUNG
     lines of the result file as rankings, so result files work without a definition import); `Rank` = best place,
     never overwritten by a worse one. Relays the same. Count stats per start, not per row.
   - Tests: DSV Marienbe events 223/225/226 → two ranks per swimmer; Lenex BGF26 events 121/122 → two ranks, WDR as
     `rank: 0`.
   - `docs/imports.md`: rank handling.
4. **swimresults-angular**: models.
5. **WebApplication / ManagerApplication**: event results use server places when `ranked`, else compute from times as
   today (resolves the TODO). Showing all places of one start (e.g. on its tile: "1. Juniorenwertung · 4. 2009 und
   älter") is left for later: it needs the event's rankings next to each start.
6. **iosApplication / AndroidApplication**: same after package bump. Done in iosApplication#14 and AndroidApplication#9
   (swimresults-api 0.11.0): ranked groups as sent by the server, no place for starts disqualified after the import.
7. **Livestreaming**: check `results.html`/`summary.html` use of `rank`. Checked 2026-12-20, no change needed: neither
   reads the server's `rank`; `summary.html` numbers the swimmers of the current heat by time itself.

Production check 2026-12-20: the results of IESC26 (Dec 12–13) come back with `ranked: true` and the imported places.

Data migration: `ranks` need none (they already store `ranking_id`; existing DSV starts get correct ranks on
re-import). **Rankings do:** meetings imported before June 2026 only have `age_group` entries in meeting-service, so
`/results` returns `null` for them (found 2026-12-20: 23 meetings, IESC19 to SESM26). start-service
`migrations/2026-12-age-groups-to-rankings.js` copies them once to `ranking` and turns the year bounds around (old:
`min_age` = oldest birth year, now: youngest); dry run by default. Status: written and tested locally, **not run on
dev or production yet**. The migrated groups are `ranked: false`. ESS23F has neither and needs a re-import.
