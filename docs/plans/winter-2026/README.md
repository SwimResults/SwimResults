# Plan: winter 2026 improvements

Status: **phase 1 done**, T1 list proposed, X1 done for the services, X2 to X12, U1 and U2 done, U3 ready for release (open for the owner: iosManagerApplication#5 (contains #4), service-core#4, swimresults-angular#11), U4 to U7 done, U8 prepared (the owner runs it: infrastructure#4, #5, keycloak#1), F1 to F5 done, F6 done in the services (apps wait for swimresults-api#16), F7 done, R1 prepared: the owner releases, see [release.md](release.md) · Created 2026-12-20 · Repos: all

Goal: over the Christmas holidays, update old versions, fix known issues, improve security, and build new features and
quality-of-life improvements. Analysis comes first, then the owner decides what gets built.

## Starting a task

Every task below is one fresh agent session, started in the workspace root with:

> Read docs/plans/winter-2026/README.md and do task **A2**.

## Rules for every session

- Read [AGENTS.md](../../../AGENTS.md) and this file first, then the `AGENTS.md` of the repo you change, if it has one.
- Do only the task you were given. Put anything else you notice into the findings, don't fix it on the side.
- **This repo is public.** Security problems go only into `infrastructure/docs/security-findings.md` (private repo).
  Don't describe an unfixed vulnerability here, in a public PR, an issue or a commit message.
- Only one session at a time may change a given repo. Analysis tasks change no code and can run in parallel.
- **Existing meetings must stay accessible exactly as they are**: same links, same data, same results. Every change to a
  model, route or ranking is checked against old meetings (owner, 2026-12-25).
- **All import logic must keep working as intended** (DSV, Lenex, PDF, live timing). Before changing it, cover the current
  behaviour with tests on real files. The current behaviour can contain bugs: list those, don't preserve them silently.
- Merge your own PRs into `develop` once CI is green, providers before consumers (owner, 2026-12-25). In repos where
  `master` is production (infrastructure, DownloadPage, Livestreaming), the owner merges.
- Java, Android and Xcode code is not built or run locally, only in CI. The owner tests the apps on devices.
- Test on dev only, with the login in `dev/test-login.env` (gitignored; manager account, meeting `CLD26T`, dev only).
- Work on a feature branch with a PR into `develop` (`master` for swimresults-api, swimresults-angular, service-core,
  infrastructure, DownloadPage and Livestreaming; `main` for iosManagerApplication). Merging to production, deploying
  and changes on the server are the owner's decision.
- Commit as the owner's git identity, without AI attribution.
- At the end, update the task's status in this file, commit it, and tell the owner what is left for them.

## Order

Dates are a suggestion. They slip without harm, the order matters more.

| Phase | When | Tasks | Result |
|---|---|---|---|
| 0 Clean start | Dec 20–22 | S0, B1, B2, **I1 (owner)** | urgent fixes live, no half-finished work, ideas written down |
| 1 Analysis | Dec 22–27 | A1–A9 | one findings file per area, no code changes |
| 2 Decide | Dec 28 | T1 | ranked backlog, chosen by the owner |
| 3 Updates | Dec 28 – Jan 2 | U1–U8 | supported versions everywhere |
| 4 Fixes and features | Jan 2–8 | X…, F… (defined in T1) | the chosen backlog items |
| 5 Release | Jan 9–10 | R1 | production and app releases, docs current |

Updates come before features, so features are built once, on the new versions. If time runs out, phase 4 shrinks;
phase 5 doesn't.

## Tasks

Status: `open` · `in progress` · `review` · `done`

### Phase 0: clean start

| Task | Status | What to do | Done when |
|---|---|---|---|
| **S0** Urgent security fixes | done | The section "Do first" in `infrastructure/docs/security-findings.md`. PRs: start-service#43, Homepage#88, import-service#59, swimresults-api#12. Released and deployed 2026-12-20. The remaining owner steps are in the private file. | Fixed on `master` and deployed by the owner |
| **B1** Finish open work | done | See "Left over from earlier plans" below. Resolve and merge ManagerApplication#32, do steps 6 and 7 of [multiple-ranks](../multiple-ranks.md), check what is really deployed and correct the status lines of the older plans. Put all local checkouts back on their default working branch, stop tracking `.DS_Store` and `xcuserdata`, and list stale branches for the owner to delete. All PRs merged 2026-12-20. Branches to delete: [B1-stale-branches](findings/B1-stale-branches.md). | No open PR of ours, `scripts/ws.sh status` clean, plan status lines true |
| **B2** Green CI | done | swimresults-api: the daily run fails on many days; on Dec 19 the download of the openapi-generator jar failed (cache or retry it). iosApplication: the last runs on `develop` and `master` fail because no simulator matches the configured destination. Fixed in swimresults-api#13 and iosApplication#15, both green. Besides the download, three daily runs had failed because GitHub had no macOS runner free. Both merged 2026-12-20. Daily runs of swimresults-api green from Dec 20 to 24. iosApplication `master` turns green with its next release. | Both pipelines green, swimresults-api for 3 days in a row |
| **I1** Feature ideas | done | Collected from the owner's Notion on 2026-12-25 into `infrastructure/docs/ideas.md` (private). More ideas can go there or into [ideas.md](ideas.md). | List is in before phase 1, additions possible until T1 |

### Phase 1: analysis (no code changes)

Each task writes `findings/<task>.md` in the format below. Look at correctness, error handling, performance, missing
tests, dead code, outdated dependencies and usability. Also read `infrastructure/docs/ideas.md` (private) and [ideas.md](ideas.md) and note what the code means for
each idea that touches the area (what exists already, what is in the way, rough size).

| Task | Status | Area | Look especially at |
|---|---|---|---|
| **T0** Todo check | done | all | Which open Notion todos are still valid: [T0-todo-check](findings/T0-todo-check.md) |
| **A1** | done | service-core, Keycloak, infrastructure: security and operations | Goes through every open item in the private findings file and checks whether it still applies. Backup and restore, monitoring, image versions. **Results go to the private repo only.** |
| **A2** | done | start-service ([findings](findings/A2.md)) | Largest service. Database indexes (only meeting-service creates any in code), live status load during a meeting, heat and ranking logic, API client still at v0.3.0 |
| **A3** | done | import-service ([findings](findings/A3.md)) | Robustness against broken files, PDF importer, relays, live timing, OpenAI use. Compare with [imports.md](../../imports.md) |
| **A4** | done | meeting-, athlete-, user-, admin-service ([findings](findings/A4.md)) | athlete- and user-service have almost no tests, push delivery, duplicate athletes, whether admin-service is needed at all |
| **A5** | done | WebApplication, swimresults-angular ([findings](findings/A5.md)) | Load time, accessibility, mobile use, specs that test nothing, the old `feature/ssr` branch |
| **A6** | done | ManagerApplication ([findings](findings/A6.md)) | Electron setup, behaviour without network during a meeting, the 1,500-line `main.js` |
| **A7** | done | iosApplication, iosManagerApplication ([findings](findings/A7.md)) | Managers can't use the manager app (token lacks the `events` claim, see [meeting-management](../meeting-management.md#side-findings-not-part-of-this-plan)), no tests or CI in the manager app |
| **A8** | done | AndroidApplication ([findings](findings/A8.md)) | Feature gaps compared with iOS, error handling, missing Gradle wrapper scripts and CI |
| **A9** | done | Homepage, DownloadPage, Livestreaming, StatusPage, OfflinePage ([findings](findings/A9.md)) | Hand-written API models, whether the status page shows anything real |

Findings format, most important first:

```markdown
| ID | Finding | Where | Type | Impact | Effort | Suggestion |
|---|---|---|---|---|---|---|
| A2-1 | One sentence: what goes wrong, and when | file:line | bug / performance / test / cleanup / UX | high / medium / low | S / M / L | One sentence |
```

Effort: S = part of a session, M = one session, L = needs its own plan. Mark anything not confirmed in the code as
"unconfirmed".

### Phase 2: decide

| Task | Status | What to do | Done when |
|---|---|---|---|
| **T1** Triage, together with the owner | review | Merge all findings, the private security findings, the leftovers below and the ideas into one ranked list. Remove duplicates, propose an order, and go through it with the owner: do now, later, or never. Ask about unclear ideas. Then write the chosen items into phase 4 as tasks (X = fix, F = feature), each with repos, goal, dependencies and "done when". Every L item gets its own plan in `docs/plans/`. | Owner has agreed to the phase 4 list |

### Phase 3: updates

Each task: first the newest patch versions, merge, then the major version as a separate PR. Read the migration guides
and check the current versions when you start.

| Task | Status | What to do | Depends on |
|---|---|---|---|
| **U1** Safety net | done | CI for service-core, AndroidApplication, Homepage, DownloadPage and Livestreaming (iosManagerApplication: build with its #4, tests are left for U7). Dependabot alerts and grouped updates in all repos. Update the GitHub Actions (checkout v3, setup-go v3, setup-node v3 are in use). | B2 |
| **U2** Go | done | service-core first, then all services: Go 1.24 → current, Gin, Mongo driver, service-core v0.10.0, swimresults-api clients. Decided: stay on Mongo driver 1.17 (still gets fixes, no finding needs v2, and v2 would change over 100 files); Lenex parser stays on 0.2.2. service-core#4 has the same updates; tag v0.11.0 after merging it, then update the services. | U1 |
| **U3** swimresults-angular | in review | Angular 20 → the newest major that all dependencies support, then release. Also remove the log lines (`BaseService.log`, `getLapTimes`) and pass on the HTTP status of errors (left over from X8). All in swimresults-angular#11: merge it and tag v0.7.0. It works with Angular 20 to 22 (chosen target: 22), but is still built with 20; raise the build after U4 and U5. Until 0.7.0 is on npm, U4 and U5 can use 0.6.0 with an npm override. | U1 |
| **U4** WebApplication | done | Same Angular version, ngx-translate (v14), angular-oauth2-oidc, test setup. Done with WebApplication#150. Left: switch to `@swimresults/angular` 0.7.0 and remove its `overrides` once it is on npm. | U3 |
| **U5** ManagerApplication | done | Same Angular version, Electron 35 → current, electron-forge. Test with real or replayed timing data. Changes to the Electron security model are a separate task from T1. Done with ManagerApplication#44: Angular 22, Electron 45, electron-forge 8. Needs macOS 13 or newer: say so on the download page at the release. Left: switch to `@swimresults/angular` 0.7.0 and remove its `overrides`; try it on Windows and macOS. | U3, A6 |
| **U6** AndroidApplication | done | Libraries, swimresults-api v0.6.0 → current. Done with AndroidApplication#13. The Android Gradle plugin stays at 9.4 and `targetSdk` at 36. Left for a real phone: login, push, buying PLUS, live notification. | U1, B1 |
| **U7** iOS apps | done | Swift packages, deployment targets, Swift 6 mode if A7 recommends it. Done with iosApplication#18 and iosManagerApplication#5 (open for the owner, contains #4 and the first tests). iOS 16.4 stays the minimum, no Swift 6 mode (A7). Left for a device: login. | B1, A7 |
| **U8** Server software | prepared | Keycloak, databases and the other images; details in the private repo. Prepared on dev by an agent, run on production **by the owner**, after a backup that was restored once as a test. Prepared and tried locally: keycloak#1, backup scripts and instructions in the private repo. After R1, because the released apps can log users out while the login server is away. | A1 |

### Phase 4: fixes and features

Ranked by T1 on 2026-12-25 from the findings, the todos and the ideas. The owner can reorder or drop anything. Tasks that
wait for an answer say so. Everything not listed is "later". Private security items are only named as X1.

**Do now**, in this order. X1 to X4 come before the version updates, because they fix wrong data and outages.

| Task | Status | Repos | Goal | Findings | Done when |
|---|---|---|---|---|---|
| **X1** Private findings | in progress | service-core, several services | See the suggested order in the private findings. Services done and merged into `develop`; proxy PR waits for the owner; the app parts come with X9 to X12 | private | Fixed on `develop`, items ticked off |
| **X2** Import never ends the service or mixes data | done | import-service | One import at a time per meeting, errors reported, places of half-finished events left out | A3-1 to A3-6, A3-9, A3-13, A3-15 | Tests with whole DSV and Lenex files and failing requests are green |
| **X3** Right swimmer, right club | done | start-, athlete-service | Compare whole names, keep special characters, accept a missing birth year. A4-3 **waits for the owner** | A2-1, A2-5, A2-6, A2-13, A4-1, A4-2, A4-12, A4-17 | The reproduced cases are tests and pass; importing an old meeting again on dev changes nothing |
| **X4** Fast start-service | done | start-, athlete-service | Indexes, honest counting, fewer queries per page | A2-2 to A2-4, A2-10, A4-13 | Same answers as before for old meetings, measured before and after |
| **X5** Notifications work | done | user-service | Settings are saved and read fresh, no crash if Apple can't be reached | A4-4 to A4-11 | Tests green; the owner checks one real push |
| **X6** Live timing without lost times | done | ManagerApplication, import-service | Send event and heat with every time, in order, keep unsent times and send them again. Own plan first, no real timing data exists | A6-1 to A6-6, A6-13 | Simulated outage: no time lost, none in the wrong heat |
| **X7** Heat times | done | start-service | Change the planned start, delay after a date change, pause text | A7-1, A2-7, A2-8 | Tests green |
| **X8** Web: errors and load | done | WebApplication | Message and retry instead of endless loading, fewer requests in the live view, small fixes | A5-1, A5-2, A5-5 to A5-12 | Checked on dev on desktop and phone size |
| **X9** iOS: login and errors | done | iosApplication, iosManagerApplication | Stay logged in without network, show errors. Public app merged into `develop`; iosManagerApplication#4 (also adds a CI build) goes to `main`, so the owner merges it. Device test by the owner | A7-3 to A7-6 | CI green, the owner tests on a device |
| **X10** Android: live notification | done | AndroidApplication | No crash after 6 hours, correct texts. Also CI, AGENTS.md, and staying logged in without network. Device test by the owner | A8-1, A8-3, A8-5, A8-7 | CI green (after U1), the owner tests on a device |
| **X11** Overlays and homepage | done | Livestreaming, Homepage, DownloadPage | Overlays survive missing times; smaller images, no invented numbers, 404 page | A9-1 to A9-3, A9-6, A9-7, A9-9 | Checked locally |
| **X12** SRM: robustness | done | ManagerApplication | Port in use, safe settings file, no sleep during a meeting | A6-7 to A6-10 | Tests green, the owner tries it once |

**Features**, after the updates, as far as time allows:

| Task | Status | Repos | Goal | Effort |
|---|---|---|---|---|
| **F1** Event list in the web app | done | WebApplication | Jump to the current event, show the date, show when a start time isn't set. WebApplication#151. Found: times of meetings until spring 2024 are shown 53 minutes late, fixed in swimresults-angular#11 | S |
| **F2** Year switch for a meeting series | done | WebApplication, then iOS and Android | Open the same meeting of another year. WebApplication#152 (year in the title), iosApplication#19, AndroidApplication#14 (section on the meeting page). Left: try the apps on a device | M per app |
| **F3** Android: all reasons | done | AndroidApplication | "Abgemeldet" and "aufgegeben" as on iOS | S |
| **F4** SRM: correct results | done | ManagerApplication, start-service | Change a result, move it to another swimmer | M |
| **F5** Import with a report first | done | import-service, ManagerApplication | Show all changes, then choose. Plan: [import-report.md](import-report.md). Result: import-service#68, ManagerApplication#46; unreadable PDF rows (A3-11) are listed too; spec in the draft swimresults-api#16, for R1 | L |
| **F6** More push messages | services done, apps waiting | user-, start-service, apps | "Own start soon" already existed (15 minutes before, own athlete and favourites). New: a message for a new result, no reminder for withdrawn starts, a new reminder if a heat moves by an hour or more (user-service#28, start-service#56). **Nobody gets result messages yet:** the iOS and Android app need the switch "Ergebnisse" (`settings.results`), and its field comes with the next swimresults-api release (spec in the draft swimresults-api#16). After that: the switch in both apps, device test by the owner | M |
| **F7** SRM page on the homepage | done | Homepage | Homepage#93: screenshots of the whole window with an invented meeting, shown large, shorter text. Uses the current SRM design; new pictures if the design changes. **Release it after the SRM**, the import picture shows the new check | M |

**Later:** offline mode (A8-6), standalone Omega support, claiming an athlete account, team rankings, opening the start from a
push message (A7-9), import results in the iOS manager app (A7-7), splitting `main.js` (A6-12), unused images (A9-8), all
remaining low findings.

**Waiting for the owner:** same name and year in another club (A4-3), Google Analytics and fonts, removing admin-service
(A4-15) and StatusPage (A9-5), who translates (A5-8), what is missing in the SRM design. The default until then: change
nothing.

### Phase 5: release

| Task | Status | What to do | Done when |
|---|---|---|---|
| **R1** Release | prepared | Full run on dev with a test meeting: create, import, live timing, all apps. Then prepare the `develop` → `master` PRs, providers first. Update `docs/architecture.md`, `docs/repos.md` and the private findings. Prepare the store releases. In swimresults-api: finish the draft #16, generate all clients, raise `tools/go.mod` to Go 1.27 (else the check can't read the services). **Prepared 2026-12-26:** checklist in [release.md](release.md), full run passed locally (`dev/full-run.py`), release PRs open as drafts, swimresults-api#16 complete. | Owner has merged, deployed and submitted the apps |

## Left over from earlier plans

- [multiple-ranks](../multiple-ranks.md): all steps merged; ManagerApplication, iOS and Android get it with their next
  release.
- [live-status](../live-status.md): in production. Some manual checks have no recorded result.
- [meeting-management](../meeting-management.md): released, but no meeting was created on production with it yet.
- [start-lineups](../start-lineups.md): released. End-to-end run with a real login and a real finish not recorded.
- [file-management](../file-management.md): iOS and Android don't show custom file names; object storage for files.
- [architecture.md](../../architecture.md#known-contract-drift-to-be-fixed-via-shared-specs): only admins can edit heat
  times, because the permission check for managers always fails.
- Started in code but unfinished: following teams (user-service), offline cache in the Android app.
- Homepage: the new SRM page (Homepage#87) goes live with the S0 release, but the owner isn't happy with it yet. Rework it;
  the screenshots are bad and the text still sounds synthetic (owner, 2026-12-25).

## Answers from the owner (2026-12-25)

- The next meeting that uses SwimResults live is a long time away, so production releases aren't blocked for now.
- No recorded timing data exists. U5 needs a simulated source.
- Database backups are made by hand with `cp`. A1 checks whether such a copy can be restored.
- Not answered, so the defaults apply: end around Jan 10; analysis tasks run one after another.
