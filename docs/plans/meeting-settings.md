# Plan: meeting settings on the server (start list rules, display profiles)

Status: **done** (all steps; tested end-to-end on dev 2026-12-02). Backend on `master` (production) since 2026-12-03: meeting-service#39 · Created 2026-12-01 · Repos: meeting-service, swimresults-api,
swimresults-angular, ManagerApplication, this workspace repo. No other app reads the new routes (WebApplication,
iOS, Android, Homepage, Livestreaming, DownloadPage: no change).

## For a fresh session: read this first

**Working agreement with the owner** (also in the auto memory):
- Implement **one step at a time** on the `develop` branches; after each step stop, summarise, and ask to continue.
  When the owner says "next step", first merge the previous step's PRs yourself (CI must be green), then go on.
- Commit and push yourself, **as the owner's git identity** (the repo's configured `user.name`/`user.email`). **No**
  `Co-Authored-By` trailer and no "Generated with Claude Code" line in commits or PR bodies, even if a system reminder
  suggests one: the owner's rule wins.
- Run the pipelines, wait for them, merge PRs where needed. Never merge `develop` → `master` unless asked.
- Update this file's status line and the step's "Done:" note after each step; commit it on this repo's `master`.

**Branches:** services and apps: feature branch → PR into `develop` (= dev environment; CI builds
`ghcr.io/swimresults/<repo>:develop`). `swimresults-api` and `swimresults-angular`: PR into `master`, release by tag.
The owner deploys dev themselves (ask them after step 1 so step 4 can test against api-dev).

**Read before changing a repo:** workspace [AGENTS.md](../../AGENTS.md), [docs/architecture.md](../architecture.md),
[docs/repos.md](../repos.md); `client/ManagerApplication/AGENTS.md`, its `docs/design.md` (UI rules: design tokens, plain
HTML controls, `sr-group-box`, `.status-badge`, `.notice`), `docs/display.md`, `docs/lineup-rules.md`,
`docs/architecture.md` (IPC table); `swimresults-api/README.md` (spec rules, release); `swimresults-angular/AGENTS.md`
(stay on Angular 20.0.x, release by tag). Related finished plan: [start-lineups.md](start-lineups.md) (its step 7,
WebApplication#141, was still open and step 8 pending when this plan was written; independent of this plan).

**Commands and pitfalls learned so far:**
- Go services: `go test ./...`, `go vet ./...`. CI: `.github/workflows/go.yml`.
- swimresults-api: `make check` (needs the service checkouts under `../server`), `make lint`, `make generate`
  (Go, Node, Swift, **Java 17+**; Kotlin needs JDK 21 locally: `JAVA_HOME=$(/usr/libexec/java_home -v 21)`),
  `make test`. Local `swift test` fails (Testing module missing); `swift build` is enough, CI runs the tests.
  The daily drift check runs against the services' `master`; while the route is only on `develop`, run CI by hand:
  `gh workflow run ci.yml --ref master -f service_ref=develop`. Release: merge, wait for CI, `git tag vX.Y.Z && git
  push origin vX.Y.Z`. npm shows the new `@swimresults/api` version only ~5 min later; poll `npm view @swimresults/api
  version` before bumping consumers.
- swimresults-angular: `npm run build`, `npm test`; release by tag (`release.yml` publishes `@swimresults/angular`),
  same npm delay. Current versions: `@swimresults/api` 0.8.0, `@swimresults/angular` 0.4.0.
- ManagerApplication: `npm run test:ci` (Karma, headless), `npx ng build --configuration development`.
  For screenshots: `npx ng serve --port 4298 --configuration test` (**test** config = api-dev; the default
  development config points at localhost and every API call fails), then drive headless Chrome over CDP
  (`--remote-debugging-port`, `Runtime.evaluate`, `Page.captureScreenshot`, light and dark via
  `Emulation.setEmulatedMedia`). Without a login, set the meeting in the page:
  `ng.getComponent(el).<currentMeetingService>.setCurrentMeeting(meeting)` with the meeting JSON from
  `https://api-dev.swimresults.de/meeting/v1/meeting/meet/BMSWS24`. Port 4299 may be taken by the owner's own process;
  leave it alone. Real end-to-end: `npm run electron-build-test` (api-dev + auth.swimresults.de), log in via
  "Anmelden".
- Never commit files you did not create (the owner keeps untracked files in some repos, e.g. PDFs in `docs/`); stage
  paths explicitly, not `git add -A`, when untracked files you don't own are present.

## Goals

- Start list rules and display profiles of a meeting are stored **on the server**, in addition to the local file and
  the existing file import/export (`.srrules`, `.srdisplay`), so they can be changed on another PC and used by the
  organisers.
- **Organisers** (managers with the meeting) and admins read and write them; nobody else.
- **Display profiles follow the meeting** (owner's decision): selecting a meeting loads that meeting's profile list,
  default profile and name source; there are no PC-only profiles. What belongs to the PC stays local: which window runs
  on which screen (window assignments) and the theme.
- **Automatic sync** (owner's decision): when logged in, every save goes to the server; the app loads from the server
  on meeting selection, when a page opens, and polls while it runs. Without a connection or login the local copy
  keeps working and is uploaded later. If two PCs save concurrently, the operator is warned and decides; nothing is
  overwritten silently.

## Current state (2026-12-01)

### Server
- meeting-service (`server/meeting-service`, Gin + MongoDB): one file per area in `controller/` (route registration
  in `<area>Controller()`, called from `controller.Run()` in `controller.go`) and `service/` (collection set up in
  `<area>Service(database)`, called from `service.Init()` in `service.go`). Protected routes are registered with
  `security.Route(router, "PUT", "/path/:meet_id", security.PermissionMeeting, handler)`; the middleware reads the
  meeting id from `:meet_id`. Errors are answered as `gin.H{"message": ...}` (see `respondManagementError`).
- service-core `security`: `CanAccessMeeting(claims, meetID)`, `OptionalClaims(c)`, `GetKeycloakClaims(c)`;
  `KeycloakClaims` has `Subject` (user id), realm roles and `Events` (meeting ids of a manager). No username claim is
  parsed; store `Subject` as `updated_by` (or extend the claims struct with `preferred_username` in service-core,
  tag it, bump meeting-service; only if cheap).

### ManagerApplication
- Rules: `src/app/lineup/service/lineup-rules.service.ts` (`LineupRulesService`: `rules` observable, `rulesValue`,
  `load()`, `saveRule()`, `deleteRule()`, `whenLoaded()`), stored as one envelope `{format: 'swimresults-lineup-rules',
  version: 1, rules: LineupRule[]}` for **all** meetings (each rule has `meeting`), in `lineup-rules.json` via IPC
  `lineup-rules:get` / `lineup-rules:set` (`main.js` ~line 1049; checks the envelope, writes atomically, broadcasts
  `lineup-rules:changed` to the other windows). Browser fallback: `localStorage.lineupRules`. Validation:
  `parseRulesFile` in `lineup/functions/lineup-rule.functions.ts`.
- Display: `src/app/display/service/display-config.service.ts` (`DisplayConfigService`: `config` observable,
  `configValue`, `load()`, `save(config)`, profile helpers, `exportProfiles`, `importFromFile`, `importText`).
  `DisplayConfig` (`display/model/display-profile.ts`) = `{format: 'swimresults-display', version, profiles:
  StoredProfile[], defaultProfileId, nameSource, windows: WindowAssignment[]}`, **one per PC**, in
  `display-config.json` via IPC `display:get-config` / `display:set-config` (`main.js` ~line 1009, broadcasts
  `display:config-changed`). Validation and migration: `validateDisplayConfig`, `migrateDisplayConfig` in
  `display/functions/display-config.functions.ts`. Display windows are separate renderer windows that only render and
  re-read the config on `display:config-changed`.
- Profiles can reference **local image files** (`Fill` image, logos, sponsor images: absolute paths or `file://`).
  `main.js` `embedLocalImages()` already turns them into data URLs (≤ 2 MB each) for `display:export`.
- Current meeting: `core/service/current-meeting.service.ts` (`currentMeeting` observable, `currentMeetingValue`,
  persisted as `localStorage.currentMeeting`). Login state: `core/service/auth.service.ts` (`isAuthenticated`,
  `roles`/`rolesValue`).
- API layer: `@swimresults/angular` services (e.g. `projects/angular/src/lib/api/meeting/meeting.service.ts`) built on
  `ApiService.get/put/post` with the configured base URLs; the app configures them with `SWIMRESULTS_API_CONFIG` in
  `app.config.ts` (`swimResultsApiConfigFactory`); the `JwtInterceptor` there adds the token.
- Pages: rules on `#/lineup/<event>` (`lineup/ui/lineup-view.component`, `lineup-panel.component`); display settings on
  `#/display-setup` (`display/settings/display-settings.component`).

## Design

### Server: generic settings documents (meeting-service)

Collection `meeting_settings`, unique index on `(meeting, kind)` (create at startup in the service init, ignore
"already exists").

```go
type MeetingSettings struct {
    Identifier primitive.ObjectID `json:"_id" bson:"_id,omitempty"`
    Meeting    string             `json:"meeting" bson:"meeting"`
    Kind       string             `json:"kind" bson:"kind"`
    Version    int                `json:"version" bson:"version"`
    Data       json.RawMessage    `json:"data" bson:"-"`       // API: any JSON object
    DataJson   string             `json:"-" bson:"data"`        // stored as string: opaque, no BSON key rules
    UpdatedAt  time.Time          `json:"updated_at" bson:"updated_at"`
    UpdatedBy  string             `json:"updated_by" bson:"updated_by"`
}
```

The server never interprets `data`, so new kinds need no server change. Validation: `kind` matches
`^[a-z0-9-]{1,40}$`; `data` must be a JSON **object**; at most **8 MB** (display profiles may embed images; Mongo's
document limit is 16 MB).

| Route | Permission | Behaviour |
|---|---|---|
| `GET /meeting/meet/:meet_id/settings` | meeting | list `[{kind, version, updated_at, updated_by}]` **without** `data` (cheap poll) |
| `GET /meeting/meet/:meet_id/settings/:kind` | meeting | full document; 404 if none |
| `PUT /meeting/meet/:meet_id/settings/:kind` | meeting | body `{version, data}`: `version` = the version the client last saw (0 = new). Success → 200 with the stored document, `version` = old + 1. Mismatch (or 0 but exists) → **409** with `{message, current: <document>}` |
| `DELETE /meeting/meet/:meet_id/settings/:kind` | meeting | 204; 404 if none |

PUT implementation: `version == 0` → `InsertOne` (duplicate key → 409); else `FindOneAndUpdate` with filter
`{meeting, kind, version}`, `$set {data, updated_at, updated_by}`, `$inc {version: 1}`, return after; no match →
load current → 409 (404 if none exists). Keep the version logic in a small pure function where possible and test it;
controller tests for validation (bad kind, non-object data, too large) like `meeting_access_test.go`.

Kinds used by the Manager:
- `lineup-rules`: `{format: 'swimresults-lineup-rules', version: 1, rules: LineupRule[]}` (only that meeting's rules).
- `display`: `{format: 'swimresults-display', version: <n>, profiles: StoredProfile[], defaultProfileId, nameSource}`
  (no `windows`; local image paths embedded as data URLs before upload).

### Shared library (`@swimresults/angular`)

`MeetingSettingsService` in `api/meeting/`: `list(meetId)`, `get(meetId, kind)` (404 → `null`),
`put(meetId, kind, version, data)` (409 → error of a typed class `MeetingSettingsConflict` carrying `current`),
`delete(meetId, kind)`. Model `MeetingSettings<T = unknown>`, `MeetingSettingsInfo`. Export from `public-api.ts`.
Unit tests with `HttpTestingController` like `start.service.spec.ts`.

### App: one generic sync engine (ManagerApplication, `src/app/core/settings-sync/`)

- Pure functions (tested): a state per meeting + kind `{serverVersion: number, dirty: boolean, lastSyncedAt?,
  conflict?: {server: MeetingSettings}}` and `decide(local, serverInfo)` → `upload | download | conflict | nothing`:
  - server version > `serverVersion` and not dirty → download;
  - dirty and server version == `serverVersion` → upload;
  - dirty and server version > `serverVersion` → conflict;
  - no server document: dirty or local data present → upload (version 0).
- `MeetingSettingsSyncService` (main window only; display windows never talk to the API): a registry of "syncable
  kinds" (`{kind, getLocal(meetId), applyServer(meetId, data, version), markSynced(meetId, version)}`) implemented by
  the rules and display services. Triggers: meeting change, login, page open (`syncNow()`), every 60 s
  (`list()` first, full `get` only for changed kinds), and right after each local save. Not logged in, or the
  account lacks access (401/403) → status "Nur lokal", no retries until login/meeting change.
- Status per kind as an observable: `synced | uploading | local-only | offline | conflict`.
  UI: a small `sr-sync-status` component (`.status-badge` + tooltip with time and `updated_by`) and, on conflict, a
  `.notice warning` with "Server-Version laden" / "Meine Version behalten" (= PUT with the server's version).
  i18n keys in `de.json` and `en.json`.

### Start list rules on the server

- The local envelope keeps all meetings' rules; add `sync: {[meetId]: {serverVersion, dirty}}` (make sure
  `parseRulesFile`/`main.js` keep the field; bump nothing else).
- Upload: the rules whose `meeting` is the current meeting. Download: replace that meeting's rules locally, keep the
  others.
- `.srrules` import/export unchanged (import still re-targets to the current meeting, then syncs).

### Display profiles per meeting

- New local file shape (`DisplayConfig` version + 1, migration in `migrateDisplayConfig`):
  `{format, version, meetings: {[meetId]: {profiles, defaultProfileId, nameSource}}, sync: {[meetId]: …},
  currentMeeting?: string, unassigned?: {profiles, defaultProfileId, nameSource}, windows}`.
- **Keep the rest of the app unchanged**: `DisplayConfigService.configValue` stays the *effective* `DisplayConfig`
  (the current meeting's profiles/default/nameSource + the PC's windows), so the renderer, settings page and windows
  don't change. Saves write back into `meetings[currentMeeting]`.
- Display windows don't know the meeting from the API: the main window writes `currentMeeting` into the file on
  meeting change; windows resolve the effective config from the file (`display:config-changed` already re-reads).
- **Migration**: v-old profiles go to `unassigned`. The first meeting selected afterwards that has neither local nor
  server profiles gets them (then `unassigned` is cleared). If the server already has profiles for that meeting, the
  server wins and `unassigned` stays available via export ("Alte Profile exportieren" hint on the Anzeige page, until
  used once). No meeting selected → effective config = last `currentMeeting`'s profiles, else presets only.
- Window assignments stay on the PC. A window whose `profileId` is not in the current meeting renders the meeting's
  default profile (keep the assignment's id, so it comes back when switching back).
- Upload embeds local images (reuse `embedLocalImages` via a new IPC `display:embed-images`, or move it into a shared
  helper; add the channel to `docs/architecture.md`). Images > 2 MB stay paths and are reported in the status tooltip.
- `.srdisplay` export/import stays; import adds the profiles to the current meeting, then syncs.

## Steps

### Step 1 — meeting-service: settings store
Model, service (`meeting_settings`, index, versioned upsert), controller with the four routes + validation, tests,
`go vet`. PR → `develop`, CI green, merge on "next step". Ask the owner to deploy meeting-service `develop` to dev.

Done: meeting-service#38, merged into `develop`. As designed, plus: `version`
is required in the PUT body (missing → 400), oversized data → **413**, `updated_by` = token subject or `service` for
service-key calls, data stored compacted. List of an unknown meeting = `[]`. `go vet` reports the repo-wide unkeyed
`bson.E` style (pre-existing); `go vet -composites=false ./...` is clean. Store test against real MongoDB:
`SR_TEST_MONGO_URI=mongodb://localhost:27017 go test ./service/` (local `mongod` works; `--fork` is not supported on
macOS, start it in the background instead).

### Step 2 — swimresults-api
`specs/meeting.yaml`: the four routes (security as the other meeting routes), schemas `MeetingSettings`,
`MeetingSettingsInfo`, `MeetingSettingsWrite`, `MeetingSettingsConflict`; `make lint`, `make check`, `make generate`,
`make test`. PR → `master`, CI by hand with `service_ref=develop`, merge, tag (next minor/patch after 0.7.4).

Done: swimresults-api#8, merged, tagged **v0.8.0** (npm, Maven, GitHub release published). Also added schema
`AuthError` (`{error}` from the service-core middleware) as 401/403 on the four routes; tag `meeting-settings`
(Kotlin `MeetingSettingsApi`). The `data` field is `{[key: string]: unknown}` in TS, `map[string]interface{}` in Go.
Pitfalls: PR checks show `drift (meeting)` red until meeting-service `master` has the routes (expected), and
`drift (start)` was already red (lineup route only on start-service `develop`); dispatch CI with `--ref <branch>` to
check the PR branch, `--ref master` after merging (the release needs a green CI run on the tagged commit). Merging a
PR with red checks needs the owner's explicit OK.

### Step 3 — swimresults-angular
`MeetingSettingsService` + models + tests, bump `@swimresults/api` if models are re-used. PR → `master`, merge, tag
(0.4.0: new service). Wait for npm.

Done: swimresults-angular#5, merged, tagged **v0.4.0**. `MeetingSettingsService` uses `HttpClient` directly,
not `ApiService`, because `ApiService` rethrows only the body and drops the status; errors other than 404 (get →
`null`, delete → `false`) and 409 (put → `MeetingSettingsConflict` with `current`) stay `HttpErrorResponse`, so the
sync can tell offline (status 0) from not allowed (401/403). `@swimresults/api` 0.8.0.

### Step 4 — ManagerApplication: sync engine + start list rules
Bump `@swimresults/angular`. `core/settings-sync/` (pure decide functions + tests, service, status component),
rules registered as first kind, status and conflict notice on the Startlisten page, i18n, docs
(`docs/lineup-rules.md` storage section, `docs/architecture.md`). Screenshot check (light/dark). PR → `develop`.

Done: ManagerApplication#16, merged into `develop`. As designed, with:
status `syncing` instead of `uploading` (also covers downloads) and an extra `error` status; `SyncableKind` has
`getLocal` → `{data, hasData, state}`, `sameAsLocal` (equal data is never a conflict, also after a 409),
`localChanges` and `markSynced(meetId, version, uploaded)` (stays dirty if the data changed during the upload). Sync
runs are serialised (a trigger during a run causes one more run). The tooltip shows "with your account / another
account" (compares `updated_by` with the token `sub`), not the user id. New global tooltip class
`sr-multiline-tooltip` (`src/material.scss`).
Screenshots: the `test` configuration is an optimized build (no `ng` global), and `--optimization=false` fails the
budgets. What works: temporarily copy `environment.test.ts` over `environment.ts`, `ng serve --configuration
development`, restore afterwards. Set states via `ng.getComponent(app-root).settingsSync.subject('<kind>').next(...)`
after replacing `run` with a no-op (otherwise the real sync overwrites them); ng serve may live-reload the page, so
re-grab the handle. api-dev had **no settings routes** yet on 2026-12-01 (owner deploys meeting-service `develop`).

### Step 5 — ManagerApplication: display profiles per meeting
Config shape + migration (tests for every migration case), effective config, window fallback, image embedding for
upload, display kind registered, status/conflict/old-profiles hint on the Anzeige page, `main.js` envelope check
updated, docs (`docs/display.md`, `docs/architecture.md`). Screenshot check. PR → `develop`.

Done: ManagerApplication#17, merged into `develop`. Deviation:
the **file** got version 2 (`DISPLAY_STORE_VERSION`, `display-store.functions.ts`), while profile sets (exports,
server data, the effective `DisplayConfig`) stay version 1, so old `.srdisplay` files import unchanged and
`migrateDisplayConfig` is untouched. Old profiles (`unassigned`) are shown for any meeting without own profiles; they
become a meeting's own on upload (server had none) or on a change of the profile set (not on window changes). For the
sync they count as `{serverVersion: 0, dirty: false}`, so a server document wins without a conflict prompt.
`SyncableKind.prepareUpload` (optional) added for the image embedding (`display:embed-images`). Checked in the
browser app with a seeded version 1 file (see the PR); not yet in Electron (image embedding of a real file) or
against the server (api-dev still had no settings routes on 2026-12-02).

### Step 6 — Workspace docs, end-to-end on dev
Workspace `docs/architecture.md` (new routes + consumer). With the owner, on dev (`npm run electron-build-test`, two
PCs or two user-data dirs): change a rule and a profile on one, see it on the other within a minute; edit offline,
reconnect, upload; provoke a conflict and resolve both ways; manager without the meeting gets "Nur lokal". Update
this plan's status.

Done so far (2026-12-02): workspace docs (`docs/architecture.md`: routes, consumer, `meeting_settings`; `docs/repos.md`).
meeting-service `develop` deployed to dev by the owner (routes answer 401 without a token; Electron windows run with
`webSecurity: false`, so the gateway's `access-control-allow-origin: 0` for `Origin: null` doesn't matter).
End-to-end with two instances on one Mac (`npx electron . --user-data-dir=<dir>` per "PC"; Electron honours it, so each
has its own files and login; don't use the default dir while the owner's own instance runs): **rules and display
profiles synced between both, confirmed by the owner** (meeting IESC26; both local files identical, rules v1,
display v19 — every edit on the Anzeige page is its own version). Still open: offline edit + reconnect, conflict both
ways, manager without the meeting ("Nur lokal"), a profile with a local image.
**Later the same day the owner tested those too: all work.** Follow-up from the test: the Anzeige page and the display
control now open with the last used profile per meeting on this PC (ManagerApplication#18).
