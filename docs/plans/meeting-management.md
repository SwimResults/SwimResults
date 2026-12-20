# Plan: create and manage meetings in the ManagerApplication

Status: **steps 1–5 done and released** (meeting-service on `master` since 2026-12-09, ManagerApplication 1.0.0); creating and approving works on dev; **open: create a meeting on prod once** (needs `SR_KEYCLOAK_*` in the prod env) · Created 2026-11-30 · Repos: service-core, swimresults-api, meeting-service, swimresults-angular,
ManagerApplication, infrastructure (env only). Consumers checked, no change expected: WebApplication, Homepage,
iosApplication, AndroidApplication, Livestreaming, start-service, user-service.

## Goals

1. **Managers create meetings** in the ManagerApplication. Every meeting belongs to a series (pick an existing one or
   create one). A new iteration can be created **from a previous meeting** of the series: its meeting data is copied
   (no events, age groups, files or incidents).
2. **The creator gets the meeting permission automatically.** The meeting-service creates the Keycloak group
   `/manager/events/<MEET_ID>` and adds the creator, so the `events` claim of their next token contains the meeting.
3. **Approval by an admin.** A new meeting is `PENDING` and invisible to the public. An admin approves (or rejects) it
   in the ManagerApplication. Only approved meetings show up in the apps.
4. Managers only: users without the `manager` (or `admin`) realm role can't create meetings.

## Current state (2026-11-30)

### Keycloak (realm `swimresults`, Keycloak 22.0.1)
- Realm roles: `admin`, `manager`, `speaker`, `private`, plus defaults. No user has `manager` directly: managers are
  members of the group **`/manager`**, which grants the realm roles `manager` and `private`.
- Per-meeting access: groups **`/manager/events/<MEET_ID>`** (17 today, e.g. `IESC25`, `BGF26`), each with the attribute
  `meeting: [<MEET_ID>]`. Subgroups inherit the parent's roles, so members of a meeting group are managers too.
- The `events` claim comes from the client scope **`manager`**: mapper `events`, type *Group Membership*,
  `full.path=false`, multivalued, access + ID token. The claim therefore contains the **group names** of the user's
  direct memberships (the `meeting` attribute is not read). **The group name must equal `meet_id`.**
- Client scope `manager` is a default scope of `swimresults-pkce-client` (Web, ManagerApplication). It is **not**
  assigned to `ios-pkce-client` or `android-pkce-client` (see Side findings).
- Service client **`meeting-service-admin`** (confidential, service account only) exists, with `realm-management` roles
  `manage-users`, `view-users`, `query-groups`, `query-users`, `view-realm`. Verified 2026-11-30 (token + group/user
  reads). Credentials are kept locally in `dev/keycloak.env` (gitignored), not in any repo.

### meeting-service
- `model.Meeting`: `meet_id` (string, e.g. `IESC25`), `series_id` (optional), `iteration`, `state`
  (`HIDDEN`, `ANNOUNCED`, …), `unpublished`, location, organizer, course, data, layout, …
- `POST /meeting`, `PUT /meeting` (full `ReplaceOne` by `_id`), `DELETE /meeting/:id`: permission `manager`, so **any
  manager can change or delete any meeting**. `meeting_series` POST/PUT/DELETE: also `manager`.
- `GET /meeting…` is public and returns everything. Hiding happens only in clients: `unpublished` or state `HIDDEN`
  (WebApplication meeting list, Homepage, iOS, Android).
- No app calls the meeting or series write routes today (meetings are created by hand), so changing their
  permissions breaks no consumer.

### service-core/security
- `PermissionMeeting` reads the meeting id from the path (`meet_id`, `meetid`, `meeting`), query or body and checks
  `claims.HasEvent(id)`. Public GETs skip token parsing. `ValidateAuthorizationHeader` is exported; the service-key
  check (`isServiceRequest`) is not.

## Design

### Ownership
- **meeting-service** owns the meeting lifecycle including the Keycloak group. Meeting, group and membership are created
  in one request with rollback in one place.
- **service-core/keycloak**: a small, generic Keycloak admin client (client-credentials token with caching, group
  lookup/create/delete, add user to group). Reusable by any service, but **only meeting-service gets the
  credentials** (`SR_KEYCLOAK_{URL,REALM,CLIENT_ID,CLIENT_SECRET}`). Missing config → creation routes answer
  503, everything else keeps working (matches the "no defaults" convention).

### Data model (meeting)
New fields:

| Field | Type | Notes |
|---|---|---|
| `approval` | `PENDING` \| `APPROVED` \| `REJECTED` | empty/missing = `APPROVED`, so existing meetings need **no migration** |
| `approval_note` | string | admin's reason on rejection, shown to the creator |
| `approved_by`, `approved_at` | string (Keycloak sub), time | set on approve/reject |
| `created_by` | string (Keycloak sub) | set by the server from the token |

`series_id` becomes **required** for new meetings (existing ones untouched). `meet_id` is validated:
`^[A-Z0-9]{3,12}$`, unique (unique index on `meet_id`), immutable after creation.

`approval` is independent of `state`/`unpublished`: those stay the organiser's own visibility controls after approval.

### Visibility
- Public lists (`GET /meeting`, `/meeting/between/…`, search) return **approved meetings only**, also for admins and
  service-key callers, so no app list ever shows pending meetings (the WebApplication sends tokens on GETs).
- `GET /meeting/manage` (permission `manager`): all meetings the caller may manage, any approval. Admin: all.
  Manager: meetings whose `meet_id` is in the `events` claim. Used by the ManagerApplication.
- `GET /meeting/:id`, `/meeting/meet/:meet_id`: a non-approved meeting is returned only to admins, its managers and
  service-key callers; otherwise 404.
- Events, files, incidents of pending meetings are not filtered (they aren't reachable without the meeting).

### API changes (spec `swimresults-api/specs/meeting.yaml`)

| Route | Permission | Behaviour |
|---|---|---|
| `POST /meeting` | manager | Create. Server sets `approval=PENDING`, `created_by`, iteration (series max + 1 if empty). Then Keycloak (below). |
| `POST /meeting/iteration/:id` | manager | Body `{meet_id, date_start, date_end}`. Copies the source meeting document only (must be visible to the caller): series, location, organizer, course, subtitles, tags, data, layout; `iteration+1`; state `ANNOUNCED`; `warnings` empty. No events, age groups, files or incidents. Then like `POST /meeting`. |
| `PUT /meeting` | meeting | `meet_id` in body must match the stored meeting of that `_id`. `approval*`, `created_by`, `meet_id` are kept from the stored document. |
| `DELETE /meeting/:id` | manager + handler check | Admin always. Its managers only while `PENDING`/`REJECTED`. Deletes the Keycloak group if the service created it (group attribute `sr_created_by`). |
| `PUT /meeting/approval/:id` | admin | Body `{approval: APPROVED\|REJECTED, note}`. |
| `GET /meeting/manage` | manager | See Visibility. |
| `POST /meeting_series` | manager | Unchanged. |
| `PUT\|DELETE /meeting_series/:id` | admin | Was `manager`; a manager could rename another organiser's series. |

### Creation flow (meeting-service)
1. Validate (`meet_id` format, series exists, `meet_id` free in Mongo).
2. Keycloak: find `/manager/events`; if a child named `<MEET_ID>` **already exists → 409** (a leftover group may have
   other members; an admin can clean it up). Create the child group with attributes `meeting=[MEET_ID]`,
   `sr_created_by=[sub]`. Add the creator (`sub`) to it.
3. Insert the meeting. On failure: delete the group (best effort, logged).
4. Response contains the meeting; the client then **refreshes its token** so the `events` claim includes the new
   meeting (access tokens otherwise keep the old claim until they expire).

Rejection keeps meeting and group so the creator can fix and resubmit (`PUT` of a `REJECTED` meeting by its manager
sets it back to `PENDING`).

### service-core additions
- `keycloak` package: `NewAdminClient(cfg)`, `GroupByPath`, `CreateChildGroup(parentID, name, attrs)`,
  `DeleteGroup`, `AddUserToGroup(userID, groupID)`. Token cached until shortly before expiry. Unit tests against an
  `httptest` server.
- `security`: `IsServiceRequest(c)` (exported), `OptionalClaims(c)` (validates the header when present, for public
  GETs), `CanAccessMeeting(claims, meetID)`.

### ManagerApplication
- New menu entry **Meetings** (`/meetings`): list from `GET /meeting/manage` with approval badge
  (pending / approved / rejected + note).
- **New meeting** dialog/page: choose series (or create one), then either "empty" or "from previous iteration"
  (select a meeting of the series → prefilled form). Fields: meet_id (suggested from series short
  name + year), dates, location, organizer, course, subtitles, state.
- **Edit meeting**: the same form for existing meetings the user manages.
- **Approvals** (admin only, hidden otherwise): pending meetings with approve / reject (note).
- After creating: token refresh, then select the new meeting.
- Follows `docs/design.md` and `docs/feature-development.md`; strings in `de.json` and `en.json`.

## Implementation steps

### Step 0 — Prepare
- [x] Keycloak service client `meeting-service-admin` with the roles above (done 2026-11-30).
- [x] infrastructure: `SR_KEYCLOAK_*` in the meeting-service env of dev (done 2026-11-30).
- [ ] the same for prod; secret via the existing secret mechanism, never in git.

### Step 1 — service-core ✅ (SwimResults/service-core#1, `v0.10.0`)
`keycloak` package and `security` helpers with tests. Read-only check against auth.swimresults.de passed.

### Step 2 — swimresults-api ✅ (SwimResults/swimresults-api#4, released as `v0.7.2`)
Spec: new fields, routes, permissions; regenerated clients. The meeting drift job stays red until step 3 reaches
meeting-service `master`, which blocked the release of `v0.7.0`/`v0.7.1` (both tag `cc4ed43`, never on npm/Maven).
swimresults-api#5 added a manual CI run against `develop` (`gh workflow run ci.yml --ref master -f service_ref=develop`);
`v0.7.2` was released after it.

### Step 3 — meeting-service ✅ (SwimResults/meeting-service#35, on `develop`, deployed to dev)
Bump service-core; model fields, unique index, visibility filters, creation/iteration/approval/delete flows,
permission changes, Keycloak config. Tests for visibility and the creation rollback. `make check` in
swimresults-api passes against the branch (60 operations). Local end-to-end run (MongoDB, fake Keycloak,
self-signed tokens): 42/42. Also not copied by iterations: `data.push_notification_channel`. Env vars renamed to
`SR_KEYCLOAK_*`. Open: the real-Keycloak check on dev, done in step 6 with the ManagerApplication.

### Step 4 — swimresults-angular ✅ (SwimResults/swimresults-angular#3, `v0.3.0`)
Meeting model fields, `MeetingService` methods (`getManageableMeetings`, `createMeeting`, `createIteration`,
`setApproval`, `deleteMeeting`), series create; also `MeetingSeriesService` and `LocationService` (list, get,
create) for the form.

### Step 5 — ManagerApplication (done: SwimResults/ManagerApplication#10)
`#/meetings` (list, admin review panel instead of a separate page), `#/meetings/new` (`?from=<id>`), `#/meetings/:id`.
Realm roles from the access token (`*srHasRole`); the header lists `meeting/manage` for managers so pending meetings
can be selected. Iterations: dates +52 weeks (same weekday), meet_id = previous id with the new year. Tests for the
form logic; UI checked against fixture data in both themes.
Follow-up (meeting-service#36, swimresults-api#6 → v0.7.3): iteration is optional (absent → series max+1 or none,
`0` = none), admins can revoke an approval (`REJECTED`), and the edit page covers all editable sub-fields (data,
layout, sponsors, tags, warnings, unpublished).

### Step 6 — Docs and rollout
`docs/architecture.md` (consumers table, auth model: meeting-service → Keycloak admin API), ManagerApplication docs.
Deploy dev, create a test meeting end to end, approve, check the apps; then prod.
Done: workspace `docs/architecture.md` (diagram, consumers, auth model, config), infrastructure
`env.env.example` (`SR_KEYCLOAK_*`, unquoted). The code is on `master` in all repos and the new routes
answer on prod. On dev, two meetings were created and approved with the new flow (BMKSWS26, PLHM26T). Open (checked
2026-12-20): no meeting on prod was created this way yet, so it isn't known whether `SR_KEYCLOAK_*` is set there.

## Decisions (defaults chosen; change before starting)
- Keycloak writes only in meeting-service; client code in service-core.
- Missing `approval` = approved (no migration).
- Admin sees pending meetings only via `GET /meeting/manage`, never in public lists.
- New routes put a static word before the id (`/meeting/iteration/:id`, `/meeting/approval/:id`), like
  `/meeting/meet/:meet_id`; `/meeting/:id/…` would be ambiguous with it.
- Group name collision → 409 instead of reusing the group.
- New iterations start in state `ANNOUNCED`. Only the meeting document is copied: no events, age groups, files or
  incidents.

## Side findings (not part of this plan)
- `ios-pkce-client` (both iOS apps) and `android-pkce-client` don't have the `manager` client scope, so their tokens
  have no `events` claim: managers using the iosManagerApplication fail every `meeting`-permission check; only admins
  work there. Fix: add `manager` as a default scope to `ios-pkce-client`.
