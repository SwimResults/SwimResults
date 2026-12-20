# B1: stale branches

State 2026-12-20. Branches of open pull requests are not listed. Nothing has been deleted.

## Fully merged, safe to delete

```sh
git -C server/meeting-service push origin --delete feature/file-management feature/file-store-download-page feature/meeting-course feature/meeting-iteration feature/meeting-management
git -C server/start-service push origin --delete feature/live-status feature/live-status-broadcast feature/multiple-ranks feature/swimresults-api-clients fix/rank-ranking-compat fix/relay-import
git -C server/user-service push origin --delete feature/swimresults-api-clients
git -C server/import-service push origin --delete chore/swimresults-api-v0.6.0 feature/lenex-import feature/live-data feature/multiple-ranks feature/swimresults-api-clients fix/relay-import
git -C client/WebApplication push origin --delete feature/live-first-heat feature/live-status feature/multiple-ranks feature/speaker-view feature/start-style feature/swimresults-angular feature/swimresults-api-types fix/live-bar-warning-icon fix/ranked-disqualified fix/speaker-view-review translation update/ng-18
git -C client/iosApplication push origin --delete feature/account feature/ios-16 feature/live-first-heat feature/live-status feature/swimresults-api fix/live-bar-warning-icon
git -C client/iosManagerApplication push origin --delete feature/swimresults-api fix/own-login-redirect
git -C client/AndroidApplication push origin --delete feature/athlete-highlighting feature/live-lap-times feature/live-status feature/meeting-files feature/meeting-selection feature/swimresults-api
git -C client/ManagerApplication push origin --delete docs/readme feature/file-management feature/file-upload-paths feature/live-table-start-list-names fix/display-result-stale-names fix/omega-clear-timing-names release/1.0.0 release/1.0.2
git -C client/Homepage push origin --delete feature/ios-short-link feature/srm-page fix/gravatar-api-change konrad2002-patch-1 konrad2002-patch-2 konrad2002-patch-3 translation
git -C client/DownloadPage push origin --delete feature/safe-uploads
git -C swimresults-api push origin --delete ci/drift-service-ref docs/current-next-superseded feature/file-cleanup feature/file-management feature/live-status feature/meeting-iteration feature/multiple-ranks
git -C swimresults-angular push origin --delete feature/file-management feature/live-status feature/multiple-ranks
```

Local copies: `git branch -d <branch>` deletes only merged ones.

## Not merged, look before deleting

| Repo | Branch | Last commit |
|---|---|---|
| server/user-service | `feature/roles` | 2024-04-17: keycloak user request |
| client/WebApplication | `feature/ssr` | 2025-06-20: fix gradient color assignment |
| client/iosApplication | `feature/background-colour` | 2024-11-22: add meeting background to background |
| client/iosApplication | `feature/split-view` | 2024-11-19: use split view |
