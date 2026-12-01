# Plan: meeting settings on the server (start list rules, display profiles)

Status: **planned** · Created 2026-12-01 · Repos: meeting-service, swimresults-api, swimresults-angular,
ManagerApplication. No other consumer reads the new routes.

## Goals

- Start list rules and display profiles of a meeting are stored **on the server**, in addition to the local file and
  the file import/export, so they can be changed on another PC and used by the organisers.
- **Organisers** (managers with the meeting) and admins read and write them; nobody else.
- **Display profiles follow the meeting**: selecting a meeting loads its profile list; there are no PC-only profiles.
  What belongs to the PC stays local: which window runs on which screen (window assignments), the theme.
- **Automatic sync**: when logged in, every save goes to the server; the app loads from the server on meeting
  selection and when a page opens, and polls while it runs. Without a connection the local copy keeps working and is
  uploaded later. If two PCs save at the same time, the operator is warned and decides.

## Current state (2026-12-01)

- Rules: `lineup-rules.json` in `userData` (IPC `lineup-rules:get`/`set`), each rule carries `meeting`.
  Export/import `.srrules`.
- Display: `display-config.json` (IPC `display:get-config`/`set-config`) = `DisplayConfig { profiles (StoredProfile[]),
  defaultProfileId, nameSource, windows (WindowAssignment[]) }`, **one per PC**, independent of the meeting.
  Export/import `.srdisplay` (profiles only).
- meeting-service has no place for app settings. `CanAccessMeeting` (service-core) implements the meeting permission.

## Design

### Server: generic settings documents (meeting-service)

Collection `meeting_settings`, unique index `(meeting, kind)`:

```
MeetingSettings { meeting: string, kind: string, version: int, data: <any JSON object>,
                  updated_at: time, updated_by: string (username from the token) }
```

The server does not interpret `data` (stored as BSON document), so new kinds need no server change. `kind` must match
`^[a-z0-9-]{1,40}$`; `data` is limited to 1 MB.

| Route | Permission | |
|---|---|---|
| `GET /meeting/meet/:meet_id/settings/:kind` | meeting | 404 if none |
| `PUT /meeting/meet/:meet_id/settings/:kind` | meeting | body `{version, data}`; `version` = the version the client last saw (0 = new). Mismatch → **409** with the current document. Success → stored document with `version + 1` |
| `DELETE /meeting/meet/:meet_id/settings/:kind` | meeting | |

Kinds used: `lineup-rules` (`{format, version, rules}` = the `.srrules` envelope) and `display`
(`{format, version, profiles, defaultProfileId, nameSource}`, no windows).

### App: one sync service for both kinds (ManagerApplication)

`MeetingSettingsSync<T>` (generic, pure state functions tested separately):

- Local cache per meeting and kind with `{data, serverVersion, dirty}` (in the existing files: `lineup-rules.json`
  keeps its rules, plus sync state; `display-config.json` gets `meetings: {[meetId]: {profiles, defaultProfileId,
  nameSource, sync}}` next to the PC's `windows`).
- **Load** on meeting selection, page open, and every 60 s while logged in (main window only; other windows get the
  result through the existing `*-changed` broadcasts). Server newer and local not dirty → take it.
- **Save** writes locally first (`dirty`), then PUTs with `serverVersion`. Offline / error → stays dirty, retried on
  the next load tick.
- **Conflict** (409, or the server is newer while local is dirty): notice with "Server-Version laden" or "Meine
  Version behalten" (PUT with the server's version). Nothing is overwritten silently.
- Not logged in / no meeting permission: local only, status shows it.
- Status badge on both pages: "Auf Server gespeichert" · "Wird hochgeladen" · "Nur lokal (offline / nicht
  angemeldet)" · "Konflikt".

### Display profiles per meeting

- The profile list, default profile and name source come from the selected meeting. Presets stay built in.
- **Migration**: today's PC profiles become the profiles of the meeting that is selected first after the update if
  that meeting has none on the server yet (otherwise the server wins; the old list can still be exported). No meeting
  selected → presets plus the last meeting's profiles (cached), so the display keeps working.
- Window assignments stay on the PC; a window whose profile does not exist in the current meeting falls back to the
  meeting's default profile (the assignment keeps its id, so it returns when you switch back).
- Export/import `.srdisplay` stays; import adds the profiles to the current meeting.

### Start list rules

Already per meeting; the server document holds that meeting's rules. Import still re-targets to the current meeting.

## Steps

### Step 1 — meeting-service: settings store
Model, service (versioned upsert, 409), controller with the three routes, `CanAccessMeeting`, unique index, tests.
PR to `develop`.

### Step 2 — swimresults-api
Spec `meeting.yaml` (routes, `MeetingSettings`, `MeetingSettingsWrite`), regenerate clients, `make check`, release.

### Step 3 — swimresults-angular
`MeetingSettingsService` (`get`, `put`, `delete`; 404 → `null`, 409 → typed conflict error with the server document).
Release.

### Step 4 — ManagerApplication: sync service + start list rules
`MeetingSettingsSync`, status badge component, rules on the server, conflict notice. Docs.

### Step 5 — ManagerApplication: display profiles per meeting
Config split (meeting part / PC part), migration, window fallback, sync, status on the Anzeige page. Docs
(`display.md`, `architecture.md`).

### Step 6 — Workspace docs, dev deploy, end-to-end
`docs/architecture.md` (new routes). Two PCs (or the app and a second browser profile) on dev: change a rule and a
profile on one, see it on the other; offline edit + upload; conflict.
