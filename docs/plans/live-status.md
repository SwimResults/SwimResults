# Plan: server-side live status (live bar, live screen, Live Activity)

Status: **done: backend in production** (checked 2026-12-20), iOS app 1.4.0 with it in the App Store since 2026-11-29; a few manual checks not recorded, see below · Created 2026-11-28 · Repos: swimresults-api, start-service, import-service, swimresults-angular,
WebApplication, iosApplication, AndroidApplication (user-service only verified, no change expected)

## Goals

1. **One live status for all apps.** The server decides what the live bar shows: the current heat, or a status message
   ("Der Wettkampf beginnt um 10:30", "Pause. Es geht weiter um 14:00", "Ende der Veranstaltung …"). The server sends a
   status **type plus parameters**. Each client translates and formats it. An organiser/admin can also set a **manual
   text** that replaces or adds to it. The rules are taken from the WebApplication live bar, with its bugs fixed.
   Live Activities (iOS) and the live notification (Android) show the same messages.
2. **Freshness of live data.** Whenever the timing system sends anything (EasyWK, ALGE, including pings), the server
   records the time. The live screens show when the data was last fetched. While heats are running and no timing data has arrived for a
   while, they show "Keine Live-Daten seit 4 Min." to make clear the gap is on the timing/organiser side. Not shown
   while a status message (break, before start, end) is active. **Freshness never changes the status:** the live
   bar keeps showing the current heat and only adds a warning sign; breaks and the end are decided by heat times
   alone.
3. **Live warnings.** `meeting.warnings` is shown on the live screens and updates within ~30 s. The live bar shows a
   warning icon when there are warnings.

The live screens keep the normal live timing table and show the message (e.g. break) as a banner above it.

## Current state (2026-11-28)

### WebApplication — reference logic
`src/app/shared/layout/live-bar/live-bar.component.ts`
- Shown when the meeting state is `RUNNING`, `BREAK` or `PAUSE` (`app.component.html`).
- Polls `GET start/heat/meet/:m/current_next` every 15 s, then `heat/meet/:m/event/:e/info` (heat count) and the event.
- `updateStatusText()` (German hard-coded strings):
  - no current heat, next heat exists → "Der Wettkampf beginnt um {next.start_delay_estimation}"
  - current heat finished more than 1 min ago:
    - no next heat → "Ende der Veranstaltung. Kommt gut nach Hause!"
    - next heat planned on the same day (`start_estimation`):
      gap `next.start_delay_estimation − current.finished_at` > 60 min → "Pause. Es geht weiter um {time} Uhr",
      otherwise no text
    - next heat on another day: if today is the current heat's planned day → "Bis Morgen. Erster Start um {time} Uhr",
      else "Der Wettkampf beginnt um {time}"
  - otherwise no text → show event, heat x/y, times.
- Known bugs: compares only the day of month (`getDate()`), so heats a month apart look like the same day. "Bis Morgen" is used even when
  the next day isn't tomorrow. Strings are not translated. Time formatting has no zero-padding for hours. Debug `console.log`s.
- Warnings: `meeting.warnings` only in the header (`shared/layout/header`), loaded once with the meeting.
- Live page: `content/live/components/livetiming`, polls current starts; no status or freshness info.

### start-service — heats
- `GetCurrentHeat` (`service/heat_service.go`): latest heat by `start_at` desc, then `finished_at` desc.
- `GetCurrentAndNextHeat`: next = first heat with `start_estimation > current.start_estimation`.
- `start_delay_estimation` is filled on read: `start_at` if set, else estimation + delay of the meeting.
- Live Activity push: only `SetHeatStartToNowByNumber` (`POST heat/meet/:m/event/:e/heat/:h/start`, used by
  import-service on EasyWK `newrace`/`ready` and ALGE `START`) calls `notification.BroadcastHeatStart` →
  user-service `POST notification/broadcast/meeting/:m` → APNs channel broadcast with content-state
  `{"status": {"event", "heat", "over", "delay"}}`. A heat **finish** (`ImportHeat`) does not broadcast, and nothing
  broadcasts time-based changes (break begins one minute after the last finish).
- Already has a generated meeting-service client (`service/clients.go`, events only) and a user-service client.

### import-service — timing input
`controller/timing_software_controller.go`, `service/timing_software_service.go`
- EasyWK: `POST /easywk/livework.php`, `GET|ANY /easywk/get|any/livework.php`, `/easywk/v2/livework.php`,
  `/easywk/v3` → `EasyWkLivetimingRequest(V2)`; actions `ping, clearsum, init, disq, text` (ignored), `newrace, ready`
  (heat start), `time` (result), `raceresult` (heat finish).
- ALGE: `POST /alge` (password) and `POST /alge/meet/:meeting` (auth, used by ManagerApplication) →
  `AlgeLivetimingRequest`; actions `PING, START, time, STOP`.
- All paths resolve the meeting id before the action `switch`. That's the single place to record "data received".
- Only one live meeting at a time for password-based requests (`importer.CurrentMeeting`).

### user-service — broadcast
`service/broadcast_service.go`: forwards the content-state JSON string as is to APNs (`/4/broadcasts/apps/…`,
`apns-push-type: liveactivity`). Reads the channel from the cached meeting (`data.push_notification_channel`).
No change needed as long as the content stays valid JSON below the APNs limit (4 KB).

### iosApplication
- Live bar: `Features/Live/Views/LiveBarView.swift` (+ `LiveBarViewModel`), shown by `MainView` while
  `currentMeeting.meeting.state == "RUNNING"`. `MainView` polls `heat/meet/:m/current` every 15 s and the meeting
  every 120 s.
- Live screen: `Features/Live/Views/LiveView.swift`, `LiveViewModel` (polls current starts every 5 s).
- Live Activity: `Utilities/LiveActivity/LiveActivityAttributes.swift` (`ContentState.status{event, heat, over}`),
  started by hand from the live screen with `pushType: .channel(meeting.data.pushNotificationChannel)` (iOS 18+).
  In-app updates are commented out (`LiveActivityManager.updateLiveActivity`). Views: `SwimResultsWidgetExtension/
  MeetingLiveActivityView.swift`, `MeetingWidgetLiveActivity.swift` (Dynamic Island).
- **Compatibility:** installed app versions decode the broadcast with `Codable`. New fields must be additive, and
  `status.event/heat/over` must stay. New `ContentState` fields must be optional so old-format pushes still decode.
- Warnings are not shown anywhere.

### AndroidApplication
- `data/live/LiveHeatManager.kt`: polls current starts every 15 s while the meeting is `RUNNING`, plus event and
  `event_list` (heat count). Feeds `ui/live/LiveBarView`/`LiveBarUiViewModel`, `ui/live/LiveSheetView(Model)` (live
  screen) and `ui/live/LiveUpdateService.kt` (foreground service notification; Android 16 Live Update, else
  RemoteViews). No server push for live data.
- Translations by key: `TranslationService.translate("COMMON.X.Y")` → string resource `common_x_y`
  (`res/values-de`, `values-en`).
- Warnings are not shown anywhere.

### Not affected
Livestreaming (`start/meet/:m/current`, `heat/meet/:m/current`) and Homepage keep their endpoints. Existing routes
stay unchanged.

## Design

### Ownership
**start-service owns live status**, because it has the heats and is already called by import-service and calls
user-service for broadcasts. New MongoDB collection `live` in the `start` database, one document per meeting:

```
{ meeting, last_data_at, last_data_source, message: { text, mode, updated_at, updated_by } }
```

`meeting.warnings` and `meeting.state` stay in meeting-service. start-service reads the meeting through its
generated meeting client with a 30 s cache. That gives warnings "live" within ~30 s without clients refetching the meeting.

The services run as single replicas (infrastructure stacks), so in-memory state with Mongo persistence is fine.

### API (start-service, spec `swimresults-api/specs/start.yaml`)

| Route | Permission | Purpose |
|---|---|---|
| `GET /live/meet/{meet_id}` | public | live status for bar, screen, notification |
| `POST /live/meet/{meet_id}/data` | meeting (service key passes) | import-service: timing data received `{source}` |
| `PUT /live/meet/{meet_id}/message` | meeting | set manual message `{text, mode}` |
| `DELETE /live/meet/{meet_id}/message` | meeting | clear manual message |

`LiveStatus` response (all times RFC 3339):

```jsonc
{
  "meeting": "IESC26",
  "meeting_state": "RUNNING",
  "server_time": "…",              // clients compute ages against this, not the device clock
  "time_zone": "Europe/Berlin",    // format all times in this zone
  "type": "HEAT",                  // HEAT | BEFORE_START | BREAK | DAY_END | END | NONE
  "starts_at": "…",                // next start for BEFORE_START, BREAK, DAY_END (optional)
  "message": { "text": "…", "mode": "REPLACE" },   // manual, optional; mode REPLACE | INFO
  "current": Heat, "next": Heat,   // as in current_next (nullable)
  "event": Event,                  // event of the current heat (nullable) → saves the clients' event call
  "heat_count": 4,                 // heats of that event → saves the info call
  "warnings": ["…"],               // meeting.warnings
  "last_data_at": "…",             // last timing data (nullable = never)
  "data_delayed": false            // server-computed, see below
}
```

**Client display rule** (same on all platforms):
1. `message.mode == REPLACE` → bar shows the manual text.
2. else `type != HEAT/NONE` → bar shows the translated status, using `starts_at`.
3. else → event, heat `current.number/heat_count`, times (as today). If `data_delayed`, the bar adds a warning sign
   (e.g. `exclamationmark.triangle` / clock-with-slash) next to the heat; it still shows the heat.
4. `message.mode == INFO` → extra line/banner on the live screen (bar shows it only where there's room).
5. `warnings` not empty → warning icon on the bar; warning card(s) on the live screen.
6. `data_delayed` → warning line on the live screen (the timing table stays): "Keine neuen Live-Daten seit {n} Min. Die Daten kommen direkt von der
   Zeitnahme der Veranstaltung." Always show a small "Aktualisiert {time}" (last successful fetch).

Translation keys (web/Android key style, iOS xcstrings): `LIVE.STATUS.BEFORE_START` "Der Wettkampf beginnt um {time}"
(with a weekday when it isn't today), `LIVE.STATUS.BREAK` "Pause. Es geht weiter um {time}", `LIVE.STATUS.DAY_END`
"Bis morgen. Erster Start um {time}" (other weekday: "Bis {weekday}. …"), `LIVE.STATUS.END` "Ende der Veranstaltung.
Kommt gut nach Hause!", `LIVE.DATA_DELAYED`, `LIVE.UPDATED_AT`, `LIVE.WARNINGS`.

### Status computation (port of the web logic, in start-service)
Inputs: `now`, meeting, current and next heat (existing queries). All day comparisons are **calendar dates in
Europe/Berlin**, not day of month.

```
if no current:
    next exists → BEFORE_START(starts_at = next.start_delay_estimation)
    else        → NONE
elif current.finished_at set and now − finished_at > 1 min:
    no next → END
    elif sameDay(current.start_estimation, next.start_estimation):
        next.start_delay_estimation − current.finished_at > 30 min → BREAK(starts_at)
        else → HEAT
    elif sameDay(now, current.start_estimation) → DAY_END(starts_at)
    else → BEFORE_START(starts_at)
else → HEAT
```

Only heat times decide the type: planned (`start_estimation`), estimated with delay (`start_delay_estimation`) and
actual (`start_at`, `finished_at`). Neither the meeting state nor the timing data freshness changes it. A break is
"the last heat is finished and the next heat is estimated to start more than 30 min after that finish", as in the web
app today (web uses 60 min; the new value is 30 min).

Constants (one place, documented): finish grace 1 min, break gap 30 min, data-delay threshold 3 min.

`data_delayed = type == HEAT && meeting.state == RUNNING && meeting.data.has_livetiming && last_data_at != nil &&
server_time − last_data_at > 3 min`. If no data was ever received, nothing is claimed.

Fixed web bugs: day-of-month comparison, "morgen" for non-adjacent days (clients choose wording from `starts_at`),
missing translations, hour padding, debug logging.

### Recording "data received"
import-service calls `POST start/live/meet/:m/data {source}` for **every** timing request, including pings, right
after the meeting id is resolved (EasyWK v1/v2/v3, ALGE both routes). The call runs in a goroutine so timing responses
aren't slowed. It's throttled to one call per meeting per 10 s in import-service. start-service updates memory at once and persists to
Mongo at most every 10 s. Heat start/finish from other paths (manual heat start, `POST heat/:id/time`) also update
`last_data_at`.

### Pushing changes (iOS Live Activity)
start-service gets a small **live ticker** (every 20 s, plus right after heat start/finish/import and message
changes). It runs for meetings whose state is `RUNNING`, `BREAK` or `PAUSE`, from a cached meeting list refreshed
every 60 s. It computes the status and broadcasts through user-service **only when the broadcast-relevant part changed** (type, starts_at,
message, event, heat, has_warnings). This replaces the direct `BroadcastHeatStart` call. Payload stays backward compatible:

```jsonc
{ "status": { "event": 5, "heat": 3, "over": false, "delay": 120 },          // unchanged; over = type == END
  "live":   { "type": "BREAK", "starts_at": "…", "message": "…", "message_mode": "REPLACE", "warnings": 1 } }
```

The message is truncated to 200 characters to stay below the 4 KB APNs limit. Meetings without a push channel are skipped.

## Implementation steps

Each step is one PR in one repo (provider first, then consumers, per AGENTS.md). PRs target `develop` (in all repos
here, Android included; swimresults-api and swimresults-angular use `master`). Each step ends with its tests and a short manual check.

### Step 0 — Prepare
- All open PRs are merged into `develop` before implementation starts (user, 2026-11-28). Then check out and pull
  `develop` in every repo touched here, and confirm each is clean.
- Done 2026-11-28: start-, import-, user-, meeting-service, WebApplication, iosApplication, AndroidApplication on
  `develop`; swimresults-api, swimresults-angular, service-core on `master`; all even with origin. Android: the
  Gradle 9.6 / AGP upgrade (`045ce9c`, local only) was cherry-picked onto `develop` as `243b454`.
- Android build note: the repo has no `gradlew`; build with Gradle 9.6.0 and JDK 21 (JBR). The local, gitignored
  `app/google-services.json` must contain the package `de.swimresults.swimresults` (an old local copy with
  `de.logilutions.swimresults` makes `processDebugGoogleServices` fail).
- Confirm the decisions at the end of this file.

### Step 1 — swimresults-api: spec and clients
- `specs/start.yaml`: the four routes and schemas `LiveStatus`, `LiveMessage`, `LiveDataRequest`,
  `LiveMessageRequest`; `x-permission` as in the table.
- `make generate && make test && make lint`; `make check` passes once step 2 exists (do 1 and 2 together locally,
  merge 1 first).
- Release `v0.6.0` (Go, Swift, Kotlin, npm).

### Step 2 — start-service: live status
- `model/live.go`, `dto/live_status.go`, `service/live_service.go` (computation as a pure function
  `ComputeLiveStatus(now, meeting, current, next, live)`), `service/live_store.go` (collection `live`, memory + throttled
  persistence), `controller/live_controller.go`.
- Meeting cache in `service/clients.go` (meeting by meet id, 30 s; event, 60 s; heats, 3 s). The running meetings
  list (60 s) moves to step 3, where the ticker uses it.
- `go.mod`: no bump needed; the meeting fields used are already in swimresults-api v0.3.0, and start-service
  serves its own DTOs.
- Unit tests (table-driven, fixed `now`): every branch above, including across midnight, across months (regression
  for the day-of-month bug), break gap just below/above 30 min, `data_delayed` cases (never changes `type`), message
  modes.
- Manual check: local stack (`dev/docker-compose.yml`), `curl localhost:8090/start/v1/live/meet/<m>`.

### Step 3 — start-service: broadcasts
- `notification`: `MeetingBroadcastData` gets `Live`; `BroadcastLiveStatus(meeting, status)`.
- `service/live_ticker.go`: ticker and change detection (last broadcast per meeting in memory); hooks in
  `SetHeatStartToNowByNumber`, `ImportHeat` (finish), `UpdateHeatTimes`, message PUT/DELETE.
- Tests: change detection (no broadcast when nothing changed), payload keeps `status`, message truncation.
- Manual check: user-service broadcast logs on dev with a test meeting; installed (old) iOS app still updates.

### Step 4 — import-service: record data
- Call `POST live/meet/:m/data` (generated start client, v0.6.0) from both request functions after meeting resolution;
  goroutine plus 10 s throttle per meeting; `source` = `easywk` / `easywk-v2` / `alge`.
- Tests: throttle; pings call it; no call when the meeting is unresolved.

### Step 5 — swimresults-angular
- `LiveService.getLiveStatus(meeting)`, `setMessage`, `clearMessage`; `LiveStatusImpl` with time helpers in Berlin zone.
- Release a new version.

### Step 6 — WebApplication
- Live bar: use `getLiveStatus` (drop the client logic and the extra event/info calls), translated status, warning
  icon, delayed-data sign next to the heat, show for `RUNNING|BREAK|PAUSE` as now.
- Live page (`livetiming`): status/message banner above the table, warning cards, "Aktualisiert …" and delayed line;
  polls live status with the existing interval.
- Admin (`content/admin`, meeting permission): small "Live-Bar" tool to set/clear the manual message (mode
  REPLACE/INFO). Optional: edit `meeting.warnings` there via `PUT meeting/meeting`.
- i18n: new `LIVE.*` keys in de, en (cs, ua, ru fall back or get translated).
- Header warnings stay; they can use the live warnings while the bar is active.

### Step 7 — iosApplication
- Bump SwimResultsStartAPI; `LiveStatusModel` typealias + helpers; `getLiveStatus` action.
- `MainView`: poll `live/meet/:m` every 15 s instead of `heat/.../current`; show the bar for `RUNNING|BREAK|PAUSE`
  (decision 1). `LiveBarView`: text mode, warning icon (warnings), delayed-data sign next to the heat, no extra
  event/info calls.
- `LiveView`: banner, warnings, "Aktualisiert …", delayed line.
- Live Activity: `ContentState` gets optional `live` (`type`, `startsAt`, `message`, `messageMode`, `warnings`); lock
  screen and Dynamic Island show the message when `type != HEAT` or `messageMode == REPLACE`. Fill it when starting
  the activity. Decode test with the old payload and the new one.
- Strings in `Localizable.xcstrings` (de + en).

### Step 8 — AndroidApplication
- Bump the Kotlin client; `LiveHeatManager` polls `live/meet/:m` once instead of starts + event + event_list for the
  bar (keep the starts call for the live sheet). Expose `liveStatus` as `StateFlow`.
- `LiveBarView`: text mode, warning icon, delayed-data sign next to the heat. `LiveSheetView`: banner, warnings,
  updated/delayed line.
- `LiveUpdateService`: notification shows the message instead of event/heat when applicable (Android 16 Live Update
  and legacy layout).
- `res/values-de|en/strings.xml`: `live_status_*` keys.

### Step 9 — Docs and cleanup
- `docs/architecture.md`: who-calls-whom (import → start `live/…/data`, apps → `live/meet/:m`), data table (`live`).
- Mark `heat/meet/:m/current_next` as superseded for live bars (keep for other consumers).
- Update this plan's status.

## Outcome (2026-11-28)

PRs: swimresults-api #1 (v0.6.0), #2 · start-service #32, #33, release #34 (`master`) · import-service #52, #53 ·
swimresults-angular #1 (v0.2.0) · WebApplication #137, #138, #139 · iosApplication #9, #10, #11 · AndroidApplication #2.

Changes from the design above:
- start-service needed no swimresults-api bump (it serves its own DTOs; meetingapi v0.3.0 has the needed fields). The
  running meetings list moved to step 3.
- start-service `develop` was released to `master` (#34) so the swimresults-api drift check and the v0.6.0 release
  could pass. import-service is only on `develop`.
- `LiveStatus.event` is a copy of meeting-service `Event` in the start spec; the apps convert it to their meeting
  `Event` model.
- iOS Live Activity: `live.starts_at` is a string and `live` is decoded leniently (ActivityKit decodes push payloads
  with a default `JSONDecoder`).
- Before the first start (`start/meet/:m/current` answers 404), all three apps show the meeting's first heat by
  `start_estimation` (`next` of the live status, or of `current_next`), and the Live Activity / live notification can
  be started.
- Android: `243b454` (Gradle 9.6 / AGP) went to `develop` with #2.

Open:
- ~~Deploy start-service and import-service~~: done, `live/meet/…` answers on dev and prod (checked 2026-12-20).
- Manual checks, no result recorded: user-service broadcast logs on dev with a test meeting; an installed (old) iOS app
  still updates; the live bar, live page and admin "Live-Bar" tool in the browser; iOS simulator and Android device.
- App releases: iOS 1.4.0 released 2026-11-29. Android: store release not checked.

## Rollout order
swimresults-api release → start-service (steps 2–3, deploy dev, then prod) → import-service → web → iOS and Android
releases. Old app versions keep working: existing routes are unchanged and the broadcast keeps `status`.

## Decisions (defaults chosen; change before starting)
1. **Live bar for `BREAK`/`PAUSE` meeting states** on iOS and Android too, like the web app (visibility only; the
   content still comes from heat times). Default: yes.
2. **Thresholds** (confirmed 2026-11-28): break gap **30 min** (last finish → next estimated start), finish grace
   1 min, data-delay threshold 3 min. Data freshness only adds a warning sign/line; it never replaces the heat or
   triggers a status message. The meeting state (`BREAK`/`PAUSE`) doesn't change the status type either.
3. **Manual message storage** in start-service (`live` collection), not in the meeting document. Reason: no full
   meeting PUT needed, no `updated_at` churn, one endpoint for clients.
4. **Manual message editing** only in the WebApplication admin area for now (not ManagerApplication / iOS manager
   app).
5. **Warnings** stay in `meeting.warnings` (meeting-service); shown on live screens, icon on the bar, not on the Live
   Activity (only a count in the payload for a later icon).
6. Incidents (`meeting-service` incidents such as warm-up) are **not** used for status messages in this round.
