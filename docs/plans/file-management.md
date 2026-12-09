# Plan: file management and uploads in the ManagerApplication

Status: **reworked: uploads stored by the DownloadPage; merged and released, waiting for deploy** (2026-12-09). Repos: meeting-service, swimresults-api, swimresults-angular,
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

### Where uploads go: the DownloadPage stores them, meeting-service stays stateless

First version (merged, never deployed): meeting-service mounted the files volume and wrote uploads itself. Reverted
after review: it tied the most central service (all apps, start- and user-service depend on it) to the host with the
files directory, and the microservice stacks have no placement constraints, so on a second host Swarm could have
started it where the directory is empty, with no error.

Now the **DownloadPage** is the file store. It already has the volume, is pinned to the data node
(`node.labels.data_main==1`) and serves the files. meeting-service checks permission, type, size, name and content,
then sends the bytes over the internal network:

```
Manager ──multipart──▶ meeting-service ──PUT _internal/files.php?path=…  (service key)──▶ DownloadPage
                        (checks, record)                                                  └▶ file_mount/uploads/<meet_id>/<file id>/<name>
apps ──https://download.swimresults.de/uploads/<meet_id>/<file id>/<name>──▶ DownloadPage (counter → meeting-service)
```

- `PUT /_internal/files.php?path=/uploads/<meet>/<id>/<name>` (body = file, `Content-Length`, ≤ 50 MB, allowlist,
  name without leading dot) and `DELETE ?dir=/uploads/<meet>/<id>&keep=<name>`; key from `SR_UPLOAD_KEYS` (prod and
  dev service key). Writes only inside `file_mount/uploads/`.
- **Top-level `uploads/`** instead of `<meet>/uploads/`: the Go services write the volume as root, Apache runs as
  www-data. The container's start script makes only `file_mount/uploads` writable for www-data; meeting folders
  created by import-service stay untouched.
- One directory per record keeps names readable and unique; replacing or deleting never touches SFTP or import
  files. Names are reduced to `[A-Za-z0-9._-]` (iOS builds `URL(string:)` from the path without encoding).
- meeting-service: `SR_MEETING_DOWNLOAD_URL` + `SR_SERVICE_KEY`; without them upload answers 503, an unreachable
  DownloadPage 502 (record unchanged). Behind a `FileStore` interface, so object storage (S3) can replace the
  DownloadPage store later without touching routes or apps.
- **Dev:** there is only a production DownloadPage, and dev and prod already share the files directory. The prod
  DownloadPage joins `sr_development_services` and accepts the dev key, so the dev meeting-service stores uploads
  there too. Dev uploads are downloadable but not counted (the DownloadPage reports downloads to prod
  meeting-service).
- **Why not object storage now:** import-service, the DownloadPage and SFTP all work on the volume; moving them is a
  separate plan. This design keeps the volume in the services that already had it.

### API (meeting-service, permission `meeting`)

| Route | |
|---|---|
| `GET /file/meet/:meet_id` | all files of the meeting, also unlisted ones |
| `POST /file/meet/:meet_id` | create a record; id, meeting, `downloads` set by the service |
| `PUT /file/meet/:meet_id/:id` | editable fields via `$set` (the download counter can't be overwritten) |
| `DELETE /file/meet/:meet_id/:id` | record + its upload directory |
| `POST /file/meet/:meet_id/:id/upload` | multipart `file` ≤ 50 MB (gateway limit) → `path`, `extension`, `existing = true`, `url` cleared |

- The old `POST|PUT /file` and `DELETE /file/:id` (any manager, any meeting, no client used them) are **removed**
  (API v0.10.0, breaking for generated clients). One controller and one service file for files.
- New paths instead of re-permissioning `POST|PUT /file`: `meeting` permission needs the meeting id in the path
  (service-core reads `meet_id`), and every route checks that the record belongs to that meeting, so a manager of
  meeting A can't edit B's files by id.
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

First round (merged 2026-12-09, not deployed): meeting-service#40, swimresults-api#9 (v0.9.0),
swimresults-angular#6 (v0.5.0), ManagerApplication#28, DownloadPage#2, infrastructure#1.

Second round (DownloadPage as file store, cleanup; merged 2026-12-09, not deployed): DownloadPage#3,
meeting-service#41, swimresults-api#10 (v0.10.0), ManagerApplication#29, infrastructure#2.

| # | Repo | Change | Branch |
|---|---|---|---|
| 1 | DownloadPage | `_internal/files.php`, start script for `file_mount/uploads` | feature/internal-file-store → master |
| 2 | meeting-service | `FileStore` → DownloadPage, no volume; one file controller; old write routes removed | feature/file-store-download-page → develop |
| 3 | swimresults-api | old operations removed, upload path, 502; release v0.10.0 | feature/file-cleanup → master |
| 4 | ManagerApplication | upload path layout, 502 message (library unchanged) | feature/file-upload-paths → develop |
| 5 | infrastructure | meeting-service without volume, `SR_MEETING_DOWNLOAD_URL`; DownloadPage `SR_UPLOAD_KEYS`, dev network | feature/uploads-via-download-page → master |
| 6 | workspace | dev stack: DownloadPage service, Go image fix; docs | master |

Verified locally (Docker): the DownloadPage image (PHP lint; store endpoint: key, path, type, length checks; files
0644 www-data; prune), the DownloadPage#2 hardening (PDF inline, HTML-as-PDF and `.lef` as attachment, `/file_mount/`
403, PHP in the volume never runs), meeting-service + MongoDB + DownloadPage container end to end (upload, replace,
download counted, delete, other meeting's manager 403, DownloadPage down → 502), and the dev compose stack with
service-name addressing. Not verified: Swarm DNS `sr_web_productive_download` across stacks and the dev network
attachment; check after deploying.

Rollout: deploy the DownloadPage (prod web stack, with `SR_DEV_SERVICE_KEY` in its `.env` if the dev key differs)
before or together with meeting-service; the upload route answers 502 until the DownloadPage store is reachable.

## Open points

- dev and prod share the files directory; dev uploads are stored by the prod DownloadPage (see above).
- service-core's `meeting` permission reads the whole request body into memory to look for a meeting id, so an
  upload is buffered once (≤ 50 MB, gateway limit), then streamed to the DownloadPage. A streaming check would need
  a service-core change.
- Orphans: a record deleted directly in MongoDB leaves its upload directory behind.
- iOS/Android fallback for custom names.
- Object storage (S3) for all files, so no service depends on a host directory: separate plan; `FileStore` is the
  seam in meeting-service.
