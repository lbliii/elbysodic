# Security And Tenant Boundaries

Elbysodic is a single-community MVP with multi-tenant architecture. The app
should behave as if multiple communities already exist, because that is how we
avoid data leaks when hosted or multi-community features arrive later.

## Boundary Model

- `User` is global and private.
- `CommunityMembership` is the writer identity inside one community.
- `Character` is a public face owned by one membership in one community.
- Staff power belongs to membership and role context, never directly to the
  global user.
- Product objects such as boards, threads, posts, facets, materials, wanted
  hooks, applications, reserves, and plotting rooms are community-scoped.

## Repository Rules

Repository methods that read or write product objects should accept
`community_id` and include it in the query. Writes that join two scoped objects
must resolve both objects through the same community before inserting the join
row.

When a workflow stores both writer and character identity, validate both:

- membership id for ownership and permission checks
- character id for public authorship or story context
- character membership id when a character is claimed by a writer action

Raise `TenantBoundaryError` when a write would connect rows across communities
or attach a character to the wrong membership.

## Permission Rules

Page handlers should not make permission decisions directly. They should call
service methods, and services should route decisions through policy helpers.

Policy checks expose named capabilities backed by community-local role grants:

- `manage_threads`
- `manage_world`
- `manage_applications`
- `manage_casting`
- `manage_navigation`

Named capabilities should remain membership-scoped. A global user with staff
power in one community must not gain staff power in another.

When adding a staff workflow, add or reuse a named capability in
`src/elbysodic/services/policies.py` and route service-layer checks through the
helper. Avoid direct `role.is_admin` checks outside the policy module.

Policy diagnostics use the same named capability contract. When a maintainer or
future recovery surface needs to explain a denial, use the service-owned
capability diagnostic helper rather than inspecting role fields in a page or
template. Diagnostics may name the requested capability and a generic reason,
such as inactive membership, missing role, cross-community role, mismatched
role assignment, or role lacking staff power. They must not include private
target details, staff notes, application body, access-request notes, raw
tokens, or role/member display names.

Schema version 24 stores grants in `role_capabilities`. The migration expands
each legacy `roles.is_admin = 1` director role to every registered capability;
new partial staff roles may receive any validated subset. `roles.is_admin`
remains a compatibility and seed-input field, not the policy authority. Page
handlers and workflow services depend on named policy helpers rather than that
legacy flag.

`src/elbysodic/services/policies.py` owns the current staff capability contract
registry. Each entry names the helper, storage contract, membership actor
contract, protected workflow families, and audit-event actions. Durable events
are community-scoped and carry actor membership, optional owned face,
capability, target family/id, action, outcome, optional reason, sanitized public
aftermath, and time. Reading all capabilities requires `manage_world`; a
partial staff role can read only the capability trail it holds. This is not
public output and must not introduce global user staff power or page-local
checks.

Program Blueprint preview and apply require the current membership's
`manage_world` capability. Apply accepts only a validated packet whose program
slug matches the resolved realm and whose preview fingerprint is still current.
Unsafe CSS, script, font, and template input is rejected before mutation. The
accepted audit event commits with hydration; rejected and failed events store a
director-safe reason, never raw Blueprint source, database exceptions, secrets,
or another community's object labels.

## Production Request Identity

Production mode is enabled with `ELBYSODIC_ENV=production` or `staging`.
Production request identity is session-backed:

- normal app routes require a valid `elbysodic_session`
- `/health`, `/login`, `/logout`, `/`, `/network`, `/search`,
  `/request-access`, `/invite/{token}`, and static assets are public
- signed-out shared-host tenant preview routes are public for `GET`/`HEAD` only:
  `/c/{community}/`, `/c/{community}/world`,
  `/c/{community}/world/{material_slug}`, `/c/{community}/wanted`,
  `/c/{community}/wanted/{wanted_slug}`, `/c/{community}/search`, and
  `/c/{community}/request-access`
- dev identity headers are ignored
- unsigned `elbysodic_dev_identity` cookies are ignored and are not issued
- `/dev/personas` is unavailable even when `ELBYSODIC_DEV_TOOLS` is set
- logout revokes the stored session and clears its selected community and
  membership so stale cookies cannot carry forward active realm identity state

The web stack resolves that database-backed session once per request and adapts
its global `User` through Chirp `AuthMiddleware`. `request.user` therefore names
only the authenticated login account. The tenant resolver consumes the same
cached request login before it selects a community membership, role, or active
face; none of those community-local identities are added to Chirp's global-user
adapter. Revoked, expired, missing, or orphaned app sessions resolve as
anonymous even when a Chirp session cookie still contains an older user id.

Chirp session cookies are newly signed with SHA-256. The SHA-1 fallback remains
read-only for cookies issued before this rollout: a readable SHA-1 cookie is
reissued with SHA-256 on its next request, and no new cookie is SHA-1-signed.
Review removal on or after **2026-08-20**, once the 30-day app-session window has
elapsed and production evidence shows no pre-rollout Chirp sessions remain.

Anonymous public catalog `GET`/`HEAD` requests that do not arrive with a Chirp
session do not emit `Set-Cookie` or vary on cookies, so `/`, `/network`, health,
static assets, and public tenant preview reads remain eligible for shared
caching. `/login`, `/login/passkeys/*`, `/invite/*`, and tenant or global
`/request-access` intentionally touch Chirp session state for CSRF or passkey
ceremonies and are not part of that cacheable catalog contract.

`auth_trust_posture()` in `src/elbysodic/services/auth.py` provides a redacted
operations diagnostic for this posture. It reports environment, production
mode, demo-mode seed password posture, secret-key presence/minimum status,
session cookie name, session TTL, development identity availability, and
session-required status without exposing secret values, token hashes, raw
cookies, account emails, membership names, or private identity state. Each
warning also has a stable code, severity, affected surface, recommended fix,
production-blocking flag, and local-development exception flag. The operator
remediation guide lives in `docs/operations/auth-trust-posture.md`.

The logged-out `/` and `/network` surfaces use public catalog read models.
They can show realm names, public premise or current-event summaries, public
media, roster counts, and wanted-hook counts. They must not render membership
names, active faces, unread counts, staff signals, identity switch forms, or
private writer queues.

Signed-out tenant previews use the same posture inside one public-ready realm.
They can show published guidebook materials, public premise/current-event
summaries, non-archived wanted hooks, public media, face counts, and
request-access/login calls to action. A scene explicitly marked
`public_preview` on a non-private board may additionally expose only its public
face presentation, public scene metadata, and first four sanitized post bodies.
The public scene read model excludes membership ownership, writer links, read
state, watches, member navigation, reply actions, and staff controls; member-only,
private-board, and legacy-private scenes fail as not found. Other raw
scene/thread activity, draft materials, wanted interest notes, reserves,
plotting-room links, lifecycle controls, identity menus, unread counts, and all
mutating forms remain private. Raising interest, reserving, applying, replying,
watching, and staff workflow actions still require a valid session and
community-local membership.

A signed-in account without a membership in the current community keeps the
same public-safe preview boundary. The shell may identify the global account
and offer request-access or network-return actions, but it must not render the
community shell, Desk, active face, unread counts, private continuation, or
staff controls.

Community access requests are interest records, not permission records.
`CommunityAccessRequest` rows are scoped by `community_id` and may include the
writer's email, display name, face concept, wanted-hook interest, and private
notes for directors. When the visitor is already signed in to Elbysodic, the
request may link `account_user_id` and the rendered request flow should treat it
as an account-linked entry request rather than asking the writer to retype or
exchange contact email. Creating a request must not create a `User`,
`CommunityMembership`, role, character, reserve, claim, invitation, session, or
active-face state. Public realm previews may submit a request and show
account-vs-anonymous posture, but only director-capable memberships in the same
community can list or inspect request details.

Duplicate open access requests are deduplicated by email inside one community.
If a later duplicate arrives from a signed-in account for the same email, the
existing anonymous request may link `account_user_id`; it must not create a
second request or grant membership, role, face, invite, reserve, claim, session,
or active-face state. The account-link event is recorded for director-visible
history, but it does not change request status or expose private request details
to the applicant or public preview.

The access-request lifecycle is service-owned and director-private. Repository
transitions reject illegal movement, services own transactional invitation
effects and durable events, the public route receives a minimal receipt read
model, and Studio receives the private management read model.
Access requests are interest records; only explicit invitation acceptance can
create or reuse a global `User`, create `CommunityMembership`, create a first
face, select session identity, or hand the writer into first-face/application
work.

| State | Entry Transition | Allowed Next Transitions | Idempotency And Replay | Visibility |
|---|---|---|---|---|
| `pending` | Public or account visitor submits request access for one community. | Review, invite, decline, owner withdrawal, or director expiry. | Duplicate open request for the same community/email returns or links the existing record; it does not grant any identity or permission state. | Public/account visitor sees receipt posture only; same-community directors inspect details. |
| Account-linked event | A signed-in account submits a duplicate request for its own global email. The stored lifecycle state does not change. | The current state keeps its normal transitions. | Repeated same-account linking is a no-op; mismatched account/email and forged withdrawal attempts return generic unavailable copy. | Applicant cannot see review state, invite linkage, staff history, or another request. |
| `reviewed` | Director marks the request reviewed. | Invite, decline, owner withdrawal, or director expiry. | Re-review is a no-op and never sends or recovers an invite token. | Director-only state. |
| `invited` | Director creates an invitation from the request. | Accept, explicit revoke back to reviewed, explicit reissue while invited, owner withdrawal, or director expiry. | Replayed invite creation fails; reissue revokes the old invitation, stores a fresh hash/link, and exposes the raw token only in that response. | Directors see linked invitation state; applicants never see request status or token. |
| `accepted` | Invitation token is accepted and creates/reuses account plus local membership. | Archive. | Acceptance updates invitation and request lifecycle in one transaction; token replay fails closed. | Writer sees membership continuation; private request history remains director-only. |
| `declined` | Director declines the request. | Archive. | Replayed decline is a no-op. A later public submission is a new request and does not reveal prior state. | Applicant receives no director-state detail. |
| `withdrawn` | The linked global account withdraws its own open request. | Archive. | Replayed owner withdrawal is a no-op; wrong-account and cross-community attempts use identical unavailable copy. A pending invitation is revoked transactionally. | Account visitor sees generic withdrawal confirmation only. |
| `expired` | Director closes stale interest. | Archive. | Replayed expiry is a no-op; any pending linked invitation is revoked and stale links fail closed. | Expiry reason and history stay director-private. |
| `archived` | Director archives an accepted, declined, withdrawn, or expired request. | None. | Replayed archive is a no-op. | Director history only. |

Visibility rules:

| Viewer | May See | Must Not See |
|---|---|---|
| Public visitor | Public request-access form, receipt posture, and realm-safe entry copy. | Applicant email from another request, private notes, review state, invitation link, account-link history, staff queues, or membership state. |
| Account visitor | Account-linked receipt posture and an owner-only withdrawal action immediately after submission/recovery. | Lifecycle status, director notes, invite linkage, raw token, another account's request, or local membership controls before invitation acceptance. |
| Ordinary member | Public-safe preview and member shell for their own realm. | Request queue, applicant notes, invitation state, account-link history, or director review state. |
| Inactive member | Public-safe preview or recovery copy only. | Request queue, switch options, private request data, staff controls, or local entry grants. |
| Director/staff with capability | Current-community request details, lifecycle history, duplicate/account-link context, and linked invitation state. | Raw invite token after creation/reissue, token hashes, passwords, sessions, other-community requests, or unrelated applicant data. |
| Cross-community staff/director | Nothing beyond public-safe preview for the target realm. | Request existence, applicant email, notes, review state, linked invitation, lifecycle history, or counts. |

Implemented transition proof:

- Service tests for legal transitions, duplicate email recovery,
  same-account idempotency, wrong-account replay, stale invite replay, decline,
  withdrawal, expiry, acceptance synchronization, linked revoke/reissue, and
  archival.
- Rendered privacy tests for public visitor, account visitor, ordinary member,
  inactive member, same-community director, and cross-community staff/director
  if any route or read model changes.
- Security tests proving raw tokens appear only in creation/reissue responses
  and token hashes, private notes, applicant emails, and staff review history do
  not leak through public/account/member surfaces.
- Repository tests proving request, event, invitation, actor membership, and
  account link rows remain scoped to the same `community_id`.

Director-visible access-request activity events are stored in
`community_access_request_events` with `community_id`, request id, optional
actor membership, status transition, optional invitation id, and timestamp.
Submitted, account-linked, reviewed, invited, invitation-reissued,
invitation-revoked, accepted, declined, withdrawn, expired, and archived events
are staff workflow history, not public preview data.

Community export manifests are director-only backend read models. They may count
community-scoped workflow rows and preserve source links, membership ownership,
and character authorship, but the general manifest excludes global users,
password hashes, session state, token hashes, raw invitation tokens, and private
access-request notes. A future detail export for staff workflow records needs a
separate privacy review before it can include applicant emails, notes, or
invitation audit material.

The export service also owns privacy profiles for four archive tiers. A public
export profile is limited to public-safe realm identity, approved roster,
non-archived wanted hooks, claimed public casting values, and published material
metadata. A member profile may add member-visible threads and posts, but not
staff queues, private notes, another writer's private records, draft materials,
notification rows, inactive identities, or cross-community records. A staff
profile may include current-community operational state only for workflows the
staff capability covers; it still excludes global auth material, sessions, raw
invite tokens, notification rows, and other communities. A director archive
profile names sensitive domains such as membership state, roles, inactive
identities, draft materials, private plotting rooms, invitation state,
notification rows, and staff queues, while still excluding global users,
password hashes, sessions, raw invite tokens, applicant private notes, and
cross-community rows. The export inclusion, redaction, provenance, and proof
matrix lives in `docs/architecture/primitives.md`.

First-realm creation is not a public web permission. The current setup path is
the operator-only `bootstrap-first-realm` CLI command, which creates a global
login user plus a community-local director membership in the same transaction.
An empty configured realm remains backstage in public catalog read models until
it has public-ready content. Directors see setup continuation through their own
membership; ordinary members cannot enter `/studio/launch`.

Director-created invitation links are the only public account/membership
creation path. Invite acceptance resolves the token server-side, rejects
accepted, revoked, or expired tokens, creates or reuses the global `User`,
creates the `CommunityMembership` only inside the invited community, and can
create the writer's first face as that membership's default character. Invite
tokens must not grant access to Studio, staff queues, draft materials, or any
other realm. Studio invitation management may list invitation state and revoke
pending invites, but only the creation response renders the raw invite link
because stored invitations retain token hashes.

When an existing global account accepts an invitation for another community,
the new membership and optional first face are local to the invited community.
Existing memberships, default faces, roles, and active-face state in other
communities must not be changed by the invite acceptance flow.

Invitation delivery is copy-only until a sender policy exists. "Resend" means
reissue, not recover: a director revokes the pending invitation and creates a
fresh token for the same email. Accepted, revoked, or expired invitations do
not expose raw tokens and should not be resurrected. Bounced email, mistaken
recipient, or lost-link support follows the same rule: if the invitation is
still pending, revoke and reissue; if it is accepted, revoked, or expired, use
membership/account support or create a deliberately new invitation after
confirming the corrected recipient. Support replies may name the email and
state but must not include token hashes, raw tokens recovered from storage, staff
notes, or private access-request details.

Current community and membership selection is stored on `user_sessions` as
`selected_community_id` and `selected_membership_id`. Switching membership
validates that the target membership belongs to the session user and is active
before updating the session row. Staff power continues to resolve from the
selected membership's community-local role.

Development mode can still use seed fallback identity, dev headers,
`elbysodic_dev_identity`, and the `/dev/personas` switcher for browser QA.
Those shortcuts must not participate in production request resolution.

Production also requires `ELBYSODIC_SECRET_KEY` with at least 32 characters.
Seed `dev-password-hash` accounts are accepted in production only when
`ELBYSODIC_DEMO_MODE=1` is set; otherwise those hashes are rejected.

New real accounts store argon2id hashes through Chirp's password primitives.
The login service can verify the previous Elbysodic PBKDF2 format and Chirp's
scrypt PHC format, then derives an argon2id replacement only after the password
has verified. The repository persists that replacement with a compare-and-swap
against the exact hash that was verified, so concurrent successful logins may
both establish sessions but only one can replace the legacy value. A failed
password never writes, a current argon2id hash is not rewritten, and a
`dev-password-hash` seed account stays on the explicit demo-mode boundary.
Password hashes remain global login-account material; the upgrade does not
change community membership, role, active face, or tenant ownership.

An unknown login account still runs Chirp's process-wide decoy password
verification and returns the same generic rendered failure as a known account
with a wrong password. Malformed legacy or PHC hashes fail closed without
creating a session or mutating credentials. This credential check remains a
global-user authentication boundary; membership and active-face resolution
still happen only after authentication succeeds.

Production mutating requests are protected by Chirp session-backed CSRF.
Rendered POST form templates include the active CSRF field explicitly, and
unsafe methods are rejected when the token is missing or invalid.

Notification inbox rows, shell counts, redirects, and mark-read actions are
also privacy boundaries. Each supported notification kind must use the
service-owned target contract for required fields and visibility. The
target-kind matrix lives in
`docs/architecture/request-identity-and-command-protocol.md`. A notification
delivered to the right membership is still treated as inaccessible when its
target is private, belongs to another community, lacks the required target
fields, or resolves to a row the membership cannot view. Post mention and
watched-thread fanout also runs that target contract before inserting
notifications, so inactive members and memberships that cannot enter the target
board do not receive rows merely to be filtered later.

Production responses also set a Content Security Policy sized to the current
server-rendered Chirp and Chirp-UI stack. The policy keeps framing, object,
base URI, image, and connection boundaries narrow, while allowing inline styles
and Alpine expression evaluation until those upstream-rendered shell, theme,
and progressive-enhancement patterns are replaced with CSP-stricter assets.

## Nullable Identity Shapes

Some PBP workflows support a character-backed path and a prospective-character
path. Examples include wanted interest and plotting rooms. These flows need
partial unique indexes rather than one broad unique constraint with nullable
columns, because SQLite allows multiple `NULL` values in a unique constraint.

Use separate uniqueness rules for:

- existing character identity
- prospective/new-character identity
- membership-only ownership when no character is present

## Tests To Add With New Features

For every new first-class primitive, add at least one boundary test that seeds
two communities and proves:

- community A cannot read community B's object through an A-scoped resolver
- a membership cannot act with a character owned by another membership
- a non-staff membership cannot use staff-only actions
- an inactive membership cannot act
- nullable/prospective identity flows cannot create duplicate live rows

Rendered page tests should cover privacy when a workflow exposes a new route or
surface. Repository-only tests are enough for low-level constraints, but not
for user-visible private rooms, staff desks, or notification inboxes.

Use `docs/architecture/rendered-route-privacy-matrix.md` as the standing route
checklist for rendered privacy coverage. Update it when adding a new route
family, identity shape, or user-visible scoped data surface.

Use `docs/architecture/seed-personas.md` when a test or browser QA pass needs a
stable seeded account, membership, role, and active-face combination.

## Continuity Graph Gate

Schema version 27 and its repository/service/export backend satisfy the manual
backend gates in `docs/architecture/continuity-graph-readiness.md`. Proposal
authors must be active source participants (unless they hold `manage_world`),
reviewers need active community-local `manage_world`, public approval rechecks
every source and affected object through an anonymous viewer, and review writes,
canon materialization, and audit writes commit atomically.

There is still no continuity route family and no notification fanout. Public or
member routes, unread-count effects, notification copy, additional source
families, archive formats, or automatic canon from thread text, plotting-room
notes, application review, staff notes, or access-request notes require a new
privacy review and rendered proof.

## Hosted authoring

The global `POST /mcp` endpoint uses stateless [Streamable HTTP](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports) with JSON responses. Its draft functions receive no app services. The handler runs before tenant rewriting and cookie resolution. No session cookie, bearer token or realm identifier grants authority here. Only the separate board endpoint below shares this transport. The CLI command allowlist remains empty.

The endpoint accepts a single bounded JSON-RPC message, validates supplied origins against configured HTTPS hosts, limits POST requests per trusted client IP in each worker and returns uncached responses. The payload limit is 64 KiB. The named tools accept only closed field sets with bounded text and lists. They serialize structured arguments to YAML for the existing validator. Media references stay inert. No arbitrary YAML parsing, URL fetching, durable drafts or background jobs are exposed through these tools.

A successful response means the supplied content fits the draft format. Any changes to a realm still require the signed-in Studio preview, permissions, ownership checks and accepted diff fingerprint. Keep account-linked read and write tools separate from this public endpoint. Those require scoped authorization, tenant binding, review, idempotency and audit records.

## Board agents

The HTTPS board resource `/mcp/admin` advertises
[MCP authorization](https://modelcontextprotocol.io/specification/2025-11-25/basic/authorization)
through a bearer challenge and protected resource metadata. The authorization
server publishes `/.well-known/oauth-authorization-server` with
[dynamic registration](https://www.rfc-editor.org/rfc/rfc7591.html),
authorization, token and revocation endpoints. Production uses the Railway
public domain or an explicit HTTPS `ELBYSODIC_OAUTH_ORIGIN`. Keep the
issuer stable for existing clients. Local development supports loopback.
Only the board resource is an accepted audience. The public draft endpoint
ignores all credentials.

Studio uses the configured public HTTPS issuer for both the Claude connector
link and the [ChatGPT plugin package](https://developers.openai.com/plugins/build/plugins).
The public GET /integrations/chatgpt serves only the mark and configuration.
The default package uses the board resource and OAuth. The mode=drafts variant
only points to the anonymous draft service. Neither includes credentials, user
identity, realm data or a preselected grant. Opening an assistant or downloading
a ZIP grants no access. Studio checks for a new grant on return.

After [directory approval](https://developers.openai.com/plugins/deploy/submission),
set ELBYSODIC_CHATGPT_PLUGIN_URL for the board plugin or
ELBYSODIC_CHATGPT_DRAFTS_URL for the draft plugin to the matching ChatGPT
listing on that deployment. Leave these unset on staging to avoid redirecting
test users to a production integration.

Registration accepts public clients and HTTP Basic or form-authenticated
confidential clients. Treat client names as unverified. Do not fetch client
metadata or logos. Registered redirects must match exactly, use HTTPS or a
loopback callback with an explicit port and contain no fragment. No ambient
cookie authorizes an MCP request. Only the browser authorization page uses
the normal account login, CSRF protection and a single-use consent ticket
bound to the session for ten minutes. The page always asks for one eligible
realm. The read scope is `boards:read`. If requested, `boards:propose` is
an explicit opt-in. No OAuth scope grants publication.

Following [OAuth security guidance](https://www.rfc-editor.org/rfc/rfc9700.html),
codes require S256 PKCE and expire in two minutes. Access tokens last at most
one hour. Refresh tokens rotate on each use within a 30-day grant. Replaying a
valid redeemed code during its lifetime or reusing a rotated refresh token
revokes the grant. The client can revoke via `/oauth/revoke` or the owner
can disconnect in Studio. Both close pending reviews. Only SHA-256 digests
of opaque credentials are stored. Keep authorization headers, callbacks and
token responses out of logs. Studio also supports seven-day manual keys for
older clients. Every access checks current membership, role and ownership.

Read access covers non-private board metadata, including boards hidden from
navigation. Children of private locations are excluded. Proposal access
adds a bounded review queue. The server validates closed fields, media pairs,
parent type and slug uniqueness. Proposals never fetch media. A proposal
expires after 24 hours or when its grant expires, whichever comes first.
Only its owner can apply or decline it in Studio. Approval validates the
stored plan against a fresh board fingerprint and current policy. The
decision, board edits, subzones and staff audit event commit together.
Duplicate pending plans reuse a review. An accepted review cannot apply twice.
Issued and revoked keys and review decisions are audited without the key.

Run `uv run pytest tests/test_oauth.py tests/test_board_agents.py` for scope and isolation
checks and `uv run python scripts/agent_qa.py` for disposable browser tests.

## Recovery and private review

Account reset consumes the stored code digest once, revokes browser sessions,
passkeys and agent authorizations across realms, and preserves memberships.
Reports and decisions belong to one realm. Recheck board visibility,
current membership, reviewer independence and capability at decision time.
Never expose report evidence or internal notes in a reporter receipt, agent
response or public scene. A suspension applies to one membership only.

Database snapshots contain sensitive identity and moderation state. Restrict
operator access and reconcile restored credentials and access decisions
before reopening traffic. See [Protecting the writing](../../operations/protect-writing/).

Private drafts are scoped by realm, editor membership, kind, target and
character. Authority to edit a post does not grant another writer’s draft.
Only a personal account can sync. Recheck board and face access on every
exchange. Publishing or discarding clears only the matching saved version.
Withdrawal replaces the visible text while keeping private revision history.
A restore is another revision and requires the current post version.
