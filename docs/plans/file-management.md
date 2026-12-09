# Plan: file management and uploads in the ManagerApplication

Status: **merged, awaiting deploy and end-to-end test on dev** (2026-12-09). Repos: meeting-service, swimresults-api, swimresults-angular,
ManagerApplication, DownloadPage, infrastructure (private), this workspace repo. Working agreement, commands and
pitfalls as in [meeting-settings.md](meeting-settings.md#for-a-fresh-session-read-this-first).

## Goal

Organisers manage their meeting's file list (announcement, start list, results, LENEX files, own documents) in the
ManagerApplication instead of asking an admin: add, edit, reorder and delete entries, and **upload the files
themselves**. The DownloadPage keeps serving every file, and the apps keep working unchanged.

## How files worked before

- A `file` record in meeting-service (`StorageFile`) is one entry of a meeting's file list. It points at
  - a `path` on the download server: `https://download.swimresults.de<path>` → DownloadPage → `file_mount<path>`, the
    shared files volume (`/home/konrad/data/swimresults/files/`), or
  - an external `url` (the apps prefer `url` over `path`).
- `name` is a translation key in the apps (`MEETING_INFO`, `START_LIST`, `RESULTS_LIST`, …), `in_file_list` puts it
  in the list (iOS and Android only check this), `hidden` hides it in the WebApplication only, `existing = false`
  shows it greyed out ("announced"), `ordering` sorts, `downloads` is counted by the DownloadPage
  (`POST file/increment` with the path).
- Bytes reached the volume only via SFTP (club accounts) and import-service; records were created by hand (admins).
  The `POST|PUT|DELETE /file` routes have permission `manager` for **any** meeting and no client used them.

## Design

### Where uploads go: meeting-service writes into the files volume

meeting-service owns the records, so it also takes the bytes: the volume is mounted into it
(`SR_MEETING_FILES_DIR=/app/assets/files`, same host directory as import-service and the DownloadPage), and an
upload writes

```
<files>/<meet_id>/uploads/<file id>/<sanitized name>      → path "/<meet_id>/uploads/<id>/<name>"
```

- **Why not import-service** (it already has the volume): uploading would then be two calls to two services with
  no shared transaction, and deleting a record couldn't remove its file. meeting-service can update the record and
  the file together and check the meeting.
- **Why not object storage (S3/MinIO)**: the DownloadPage, SFTP and import-service all work on the volume; one more
  storage system for a few hundred files per year isn't worth it.
- **One directory per record**: names stay readable (the browser shows them), never collide, and the service only
  ever deletes inside directories it created; SFTP and import files are never touched.
- **Names** are reduced to `[A-Za-z0-9._-]` (umlauts transliterated): iOS builds `URL(string:)` from the path
  without encoding and would crash on spaces.
- Files are written to a temp file, `chmod 0644` (Apache runs as www-data), renamed, and the record is updated; the
  previous upload is removed only after the database update succeeded.
- No volume configured → upload answers `503`, everything else works (local dev, other environments).

### API (meeting-service, permission `meeting`)

| Route | |
|---|---|
| `GET /file/meet/:meet_id` | all files of the meeting, also unlisted ones |
| `POST /file/meet/:meet_id` | create a record; id, meeting, `downloads` set by the service |
| `PUT /file/meet/:meet_id/:id` | editable fields via `$set` (the download counter can't be overwritten) |
| `DELETE /file/meet/:meet_id/:id` | record + its upload directory |
| `POST /file/meet/:meet_id/:id/upload` | multipart `file` ≤ 50 MB (gateway limit) → `path`, `extension`, `existing = true`, `url` cleared |

- New paths instead of re-permissioning `POST|PUT /file`: `meeting` permission needs the meeting id in the path
  (service-core reads `meet_id`), and every route checks that the record belongs to that meeting, so a manager of
  meeting A can't edit B's files by id. The old routes stay as they were (see open points).
- Two calls for a new uploaded file (create, then upload) on purpose: a record without a file is the existing
  "announced" state. Organisers can announce the results before the meet and upload them with one click from the
  list during the meet; a failed upload leaves a consistent announced entry.
- `IncrementDownloads` now uses `$inc` (before: read, increment, replace the whole document, racing with edits).

### Security

Organisers are trusted with their meeting, but uploads must not turn `download.swimresults.de` into a host for
pages or scripts:

- **Allowlist** of extensions (documents, DSV/LENEX, zip, images); HTML content is rejected whatever the extension
  (`http.DetectContentType`). No html, svg, php, js.
- **DownloadPage**: `file_mount` is no longer reachable directly through Apache (before: directory listing, PHP
  execution, bypassing the counter; see the private security findings), and HTML/SVG/XML/script content is sent as
  `attachment` with `nosniff`, so even SFTP files can't render as a page. LENEX (`.lef`, XML) therefore downloads
  instead of showing the browser's XML view.
- Record fields are validated: `url` http(s) only (no `javascript:` links in the WebApplication), `path` without
  `..`, name 1–120 characters.
- The ManagerApplication opens file links in the system browser (`shell.openExternal`), never in an app window with
  Node access.

### DownloadPage and apps

- DownloadPage: no change needed to serve uploads (the path is just another file in the volume; the counter matches
  by path). Verified locally: upload → path → `POST file/increment` with that path counts.
- WebApplication: shows custom names as written, uploads like any other file.
- **iOS and Android show custom names badly**: iOS looks up `FILES.FILE_NAMES.<name>` and shows the raw key,
  Android shows "Datei". The Manager explains that custom names are shown as written in the web app. Fix in the apps
  (fall back to `name` for unknown keys) as a follow-up.

### ManagerApplication

Page `#/files` ("Dateien", next to "Veranst.", managers and admins): table in app order with up/down, name, source
(uploaded / file on the download server / external link / no file yet), state badges (available, announced, not in
the list, web-hidden), downloads; per row open, upload/replace, edit, delete (second click confirms). Editor:
name from the known keys or an own name, source, file (button or drag and drop, type and size checked before
sending, progress), path or URL, file type, available, in the list, and "hide in web" in expert mode only (iOS and
Android ignore `hidden`). Logic in `content/files/files.functions.ts` (tested).

## Steps

| # | Repo | Change | PR |
|---|---|---|---|
| 1 | meeting-service | routes, storage, tests (unit + local MongoDB + signed JWTs: other meeting's manager 403) | meeting-service#40 |
| 2 | swimresults-api | spec + regenerated packages; release v0.9.0 | swimresults-api#9 |
| 3 | swimresults-angular | `FileService` management methods; release v0.5.0 | swimresults-angular#6 |
| 4 | ManagerApplication | page; bump `@swimresults/angular` to 0.5.0 after step 3 is released | ManagerApplication#28 (draft) |
| 5 | DownloadPage | Apache deny on `file_mount`, attachment for active types | DownloadPage#2 |
| 6 | infrastructure | volume + `SR_MEETING_FILES_DIR` for meeting_service (dev and prod) | infrastructure#1 |

Done 2026-12-09: all merged (services and apps on `develop`, DownloadPage and infrastructure on `master`);
`@swimresults/api` 0.9.0 and `@swimresults/angular` 0.5.0 released; ManagerApplication uses 0.5.0. Next: the owner
deploys DownloadPage (prod) and the dev microservices stack (volume + `SR_MEETING_FILES_DIR`), then test step 4 on
api-dev.

Rollout: 5 before 1 reaches production (the hardening must be live before organisers can upload). 1 and 6 together
on dev, then test 4 with `npm run electron-build-test` against api-dev. Not verified locally: the DownloadPage change
(no PHP/Docker on the dev machine); check on dev that `https://download…/<meet>/<file>` still downloads, that
`/file_mount/…` answers 403, and that a `.lef` downloads.

## Open points

- The old `POST|PUT /file`, `DELETE /file/:id` still allow any manager to change any meeting's files. No client uses
  them; remove them or switch them to `admin` once the Manager is released.
- dev and prod mount the **same** host files directory (as import-service already does): dev uploads land next to
  production files. Directories are per record id, so nothing collides, but deleting on dev only removes dev uploads.
- service-core's `meeting` permission reads the whole request body into memory to look for a meeting id, so an
  upload is buffered once (≤ 50 MB, gateway limit). Acceptable for a few organisers; a streaming check would need a
  service-core change.
- Orphans: a record deleted directly in MongoDB leaves its upload directory behind.
- iOS/Android fallback for custom names (see above).
