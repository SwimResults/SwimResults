# Release of the winter 2026 plan

Step R1 of the [plan](README.md). Everything is prepared as PRs; merging, deploying and app stores are the owner's
part. Do the steps in this order: what others depend on comes first. Steps on the server are described in the private
`infrastructure` repo.

## 1. Try it on dev

- [ ] Update the services on the dev server to the current `develop` (`all_services_update.sh dev`). On 2026-12-26 it
      still ran older versions: correcting results, checking an import and messages about results were missing.
- [ ] The test meeting needs an import setting (made by an admin, `time_zone` = `Europe/Berlin`), else Lenex and PDF
      imports fail.
- [ ] `dev/full-run.py` against dev: it imports an invented start list, sends live times, checks a result list before
      importing it, corrects results and tries what a manager must not do. Locally, with all services on `develop`, it
      passes (2026-12-26). The head of the file says how to run it.
- [ ] SRM dev build on Windows and Mac: login, correct a result, check an import; with real ALGE and OMEGA hardware:
      a heat, network off and on, a second screen.
- [ ] Web app on dev in Safari and on an iPhone, admin pages with an admin account.
- [ ] Read the text of the new SRM page on the dev homepage.

## 2. Services

- [ ] Make a backup of the databases first.
- [ ] Check that every organiser and result service is in the Keycloak group of their meetings.
- [ ] Merge (merge commit, not squash), wait for CI, then `update_services.sh <service> prod`, in this order:
      meeting-service#47, athlete-service#23, user-service#29, start-service#57, import-service#69.
- [ ] Look at an old and a current meeting in the web app and one app: start lists, results, live.

No new settings are needed. athlete- and start-service create indexes when they start for the first time. The released
apps and SRM 1.0.2 keep working with the new services. To go back to the version before:
`docker service rollback <service>`.

## 3. API package

- [ ] swimresults-api#16: run its checks again (now compared with `master`), merge, tag `v0.12.0`.
- [ ] Then an agent can add the switch "Ergebnisse" to the iOS and Android app. Until that is released, nobody gets
      messages about results.

## 4. Web app and SRM

- [ ] WebApplication#153: merge, `update_app.sh prod`.
- [ ] ManagerApplication: set the date in the release notes, merge the PR "Release 1.1.0" into `develop`, then a PR
      `develop` → `master`. CI publishes v1.1.0.
- [ ] Say on the download page that the SRM needs macOS 13 or newer.
- [ ] Homepage#94 last: its new SRM page shows features of SRM 1.1.0.

## 5. Apps

- [ ] iOS and Android wait for the switch from step 3, then test on devices: login, update over the old version,
      another year of a meeting, withdrawn start; Android also push, PLUS and the live notification.
- [ ] iosManagerApplication#5 after a test on a device.
- [ ] One real push message to an iPhone and an Android phone.

## Can wait, any order

- [ ] service-core#4, tag `v0.11.0`; swimresults-angular#11, tag `v0.7.0`. An agent then updates the services, the web
      app and the SRM.
- [ ] The server software (U8), after this release. See the private repo.
