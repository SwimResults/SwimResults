# Repository cheat sheet

All repos: `github.com/SwimResults/<name>`, default branch `master`, `develop` deploys to the dev environment
(exception: `iosManagerApplication` uses `main` only).
Paths are relative to the workspace root.

## Backend (`server/`, Go 1.27, Gin, MongoDB)

Common to all services:

- Build: `CGO_ENABLED=0 go build -o . ./...` · Test: `go test ./...`
- Run locally: `docker compose -f dev/docker-compose.yml up --build <svc>` (or set the `SR_<SVC>_*` env vars and `go run .`)
- Full run of a meeting day (import, live timing, corrections, access) against the local stack or dev: `dev/full-run.py`
- CI: `.github/workflows/go.yml` — build, test, push `ghcr.io/swimresults/<repo>:<branch|tag>` (push and PR on master/develop)
- The prod `Dockerfile` copies a binary that CI builds; it doesn't compile.
- Layout: `controller/` (routes) · `service/` (logic + Mongo) · `model/` (entities) · `dto/` (requests) · `client/` (exported Go client for other services)

| Repo | Purpose | Exported client | Calls | Tests |
|---|---|---|---|---|
| `server/service-core` | shared lib: `security` (auth middleware, permissions), `client` (HTTP), `misc` | – | – | go.yml (vet, tests) |
| `server/meeting-service` | meetings, events, files (+ organiser uploads, stored by the DownloadPage: `SR_MEETING_DOWNLOAD_URL`), incidents, styles, locations, Manager settings per meeting | `MeetingClient`, `EventClient`, `AgeGroupClient` | – | unit tests (access, management, settings); settings store test with `SR_TEST_MONGO_URI` |
| `server/athlete-service` | athletes, teams, certificates | `AthleteClient`, `TeamClient` | – | none (commented out) |
| `server/start-service` | starts, heats, results, rankings, registrations, livestream, live status (+ Live Activity broadcasts); heat notifications | `StartClient`, `HeatClient`, `DisqualificationClient`, `RankingClient` | athlete, meeting, user | 3 unit tests |
| `server/user-service` | users, follows, dashboards, reports, devices; APNs/FCM push | `NotificationClient` | meeting, athlete | none |
| `server/import-service` | DSV/Lenex/PDF import, EasyWK/ALGE live timing, certificates, SSE progress | – | meeting, athlete, start, OpenAI | ~17, fixtures in `assets/` |
| `server/admin-service` | template only (Example CRUD) | – | – | none |

Extra env vars: import-service `SR_IMPORT_OPENAI_KEY`, `SR_NO_IMPORT`, `config/live_meeting.json`;
user-service `SR_APNS_URL`, `config/apns/*`, `config/fcm/private_key.json`.

All repos with a workflow have a `.github/dependabot.yml`: one grouped update pull request per month (iOS: per quarter),
without new major versions of libraries. GitHub reads the file from the default branch, so it works once it is released.

## Clients (`client/`)

| Repo | Stack | Build / run / test | Models & API client | Auth | CI |
|---|---|---|---|---|---|
| `client/WebApplication` | Angular 22, Material, ngx-translate | `npm start` · `npm run build:master\|build:develop` · `npm run test:test` · `npm run lint` | `src/app/core/model/**`, `src/app/core/service/api/**` (hand-written); base URLs in `src/environments/` | angular-oauth2-oidc PKCE | node.js.yml → ghcr image (nginx) |
| `client/iosApplication` | SwiftUI, iOS 16.4+, AppAuth, WidgetKit/ActivityKit; public app | `xcodebuild -scheme SwimResults -project SwimResults.xcodeproj -destination 'platform=iOS Simulator,name=…' test` | generated `swimresults-api` Swift clients; typealiases in `SwimResults/Code/Features/**/Models`, clients in `Code/Utilities/ApiActions.swift` | AppAuth PKCE (`ios-pkce-client`, `swimresults://`), Keychain | ios.yml (build + test) |
| `client/iosManagerApplication` | SwiftUI, iOS 26+, AppAuth; organizer tool (imports, heat times, deleting heats/starts, event visibility) | `xcodebuild -scheme SwimResultsManager -project SwimResultsManager.xcodeproj -destination 'platform=iOS Simulator,name=…' test` | generated `swimresults-api` Swift clients; `SwimResultsManager/<Feature>/{Models,Services}`, `Core/Networking/ApiEnvironment.swift` | AppAuth PKCE (`ios-pkce-client`, own scheme `de.logilutions.swimresultsmanager://`), Keychain | ios.yml (build only; comes with iosManagerApplication#4) |
| `client/AndroidApplication` | Kotlin, Compose, Retrofit/Gson, AppAuth, FCM | Android Studio · `./gradlew testDebugUnitTest assembleDebug` | generated `de.swimresults:swimresults-api` (Maven); typealiases in `app/src/main/java/de/swimresults/swimresults/data/model`, clients in `data/network/{NetworkModule,SwimResultsApis}.kt` | AppAuth PKCE | android.yml (build + test) |
| `client/ManagerApplication` | Electron 45 + Angular 22; desktop tool for ALGE/OMEGA/manual live timing, imports and the configurable live display (projector/LED wall, see its `docs/display.md`) | `npm run build` then `npm start` · `npm run make-win32` | `@swimresults/angular` services and models; app-only code in `src/app/core/{model,service}` | angular-oauth2-oidc PKCE (`swimresults-pkce-client`) | build.yml → Windows release on `v*` tags |
| `client/Homepage` | PHP 8.5 / Apache, MySQL | `docker compose up` (port 4300) | `src/php/helper/client_*.php` (assoc arrays) | none | main.yml (checks the built image) → ghcr image |
| `client/DownloadPage` | PHP 8.5 / Apache; serves the files volume, stores organiser uploads (`_internal/files.php`) | `docker build .` | inline in `src/index.php` | none | main.yml → ghcr image |
| `client/Livestreaming` | static HTML/jQuery (OBS overlays) | open `src/stream-ui/index.html` | `src/stream-ui/js/{api,models}.js` | none | GitHub Pages; test.yml |

## Other org repos (not cloned here)

`keycloak` (Keycloak image with themes + Apple IdP provider), `StatusPage`, `StreamInterface` (C#), `OfflinePage`,
`joomla-modules`, `example-service`, `.github` (org profile). Archived: `example-service-java`, `status-page`.
`HelperApplication` is superseded by `ManagerApplication`.
