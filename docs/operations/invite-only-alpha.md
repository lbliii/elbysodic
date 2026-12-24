# Invite-Only Alpha Runbook

This runbook is the narrow operating path for Elbysodic's first real realm:
one director-owned realm, invite-only access, SQLite on a single Railway
replica, and explicit smoke evidence before writers are invited.

See [Protecting the writing](../protect-writing/) for recovery, moderation and local snapshot limits.

## 1. Prepare

- Read `docs/operations/production-bootstrap.md`.
- Confirm the Railway Volume and database path through Studio Operations.
- Take a SQLite backup or confirm the database is empty.
- Keep `public-preview` off until signed-out privacy smoke passes.

## 2. Bootstrap

- Run `elbysodic bootstrap-first-realm` only after the go criteria pass.
- Log in as the director.
- Use Operations on the Launch page (`/studio?inspect=1`) to verify the console shows the expected environment, database path,
  schema version, migration ledger, realm count, and launch status.
- Confirm `/studio/launch` starts at `backstage`.

## 3. Shape The Realm

- The first director can run the realm without creating a character. From
  Launch, give the first scene hub a name, describe the premise, and tell
  writers what to put in an application. Creating the packet leaves the
  realm backstage. Publish any existing drafts from Content.
- Add or review premise, application guide, scene hub, claims posture, wanted
  hooks, and appearance.
- Keep the launch checklist green before inviting writers.

## 4. Open Invite-Only

- Set launch status to `invite-only`.
- Create a separate writer invitation for each of two writers. Returning to
  backstage pauses pending links until invitations reopen. Revoke a link to
  cancel it permanently.
- Use **Preview message** to check the realm name and instructions. **Copy invitation**
  copies the message and the personal link. **Copy link** copies just the URL.
  Share privately with the intended writer. No email is sent. Keep links out
  of screenshots, support tickets and group chats.
- If the link is lost or shared with the wrong person while it is still
  pending, use `Reissue invitation` to revoke it and create a fresh invitation
  for the same email.
- Confirm expired, revoked, and accepted links do not grant access.
- When inviting an existing Elbysodic account into another realm, acceptance
  reuses the global account but creates membership and any first face only in
  the invited realm.
- If a prospect submitted request-access before logging in, a later signed-in
  duplicate for the same email should link that account to the existing open
  request instead of creating a second queue item or granting membership. Studio
  records that account-link event in the director-visible request history.
- Account-linked prospects can withdraw only their own open request from the
  receipt surface. The public response never renders lifecycle state, director
  notes, invitation linkage, or the applicant fields. A pending linked invite
  is revoked in the same transaction.
- Directors can expire stale pending/reviewed/invited requests and archive
  accepted, declined, withdrawn, or expired history. Reissuing or revoking an
  invitation from Studio updates the linked request and records a durable event.
- Invite acceptance moves a linked request to accepted in the same transaction
  that creates membership and records invitation acceptance.
- Use the access-request lifecycle matrix in
  `docs/architecture/security-boundaries.md` before changing request review,
  duplicate, invitation, withdrawal, expiry, or replay behavior.

### Invitation Delivery Policy

Until an email sender is configured and approved, Elbysodic does not claim that
Studio can send, resend, or recover an invitation link. Directors see the raw
invite URL only in the creation response because the database stores only a
token hash. The supported recovery path is reissue: revoke the still-pending
invitation, create a new invitation for the same email, copy the new URL, and
keep the old invitation row plus any linked access-request activity as audit
history.

Accepted, revoked, and expired invitations are terminal for link delivery. Do
not reissue them as though the same token can be recovered. If a writer already
accepted the invitation, use membership support workflows instead of creating a
second invite.

| State | Director action | Token posture | Support language |
|---|---|---|---|
| Pending | Copy the creation link now, revoke it, or reissue it. | Raw token is visible only in the creation/reissue response. | If the link is lost or sent to the wrong person, reissue: revoke the pending row and create a fresh invitation for the same email. |
| Accepted | No resend or reissue. Support the membership. | Raw token is not recoverable and the accepted token no longer grants access. | Help the writer sign in, reset their account route, or adjust the community membership; do not create a duplicate membership. |
| Revoked | No resend or reissue. Create a new invite only after confirming intent. | Raw token is not recoverable and the revoked token is dead. | Tell the recipient the prior invite was revoked; create a new invitation only for the corrected recipient. |
| Expired | No resend or recovery. Create a new invite if still wanted. | Raw token is not recoverable and the expired token is dead. | Explain that the window closed; issue a fresh invite if the director still wants that writer. |
| Bounced or mistaken recipient | Revoke pending invite, then create a new invite for the corrected email. | Never paste stored hashes or staff notes into support replies. | Confirm only the recipient email and state; keep staff notes and access-request details inside Studio. |

## 5. Prove the first scene

Run `PYTHON_GIL=1 .venv/bin/python scripts/first_realm_qa.py` on a host
with Playwright Chromium and WebKit installed and loopback port 8001 free.
The check creates a disposable unseeded database, runs the production app
over local HTTPS, and uses separate browser sessions. It accepts no hosted
target. Set `FIRST_REALM_SCREENSHOTS` to an output directory for screenshots.

- The first writer joins without a character, reads the guide, drafts a
  character and submits it. The second supplies a name on the invitation.
  That name creates a draft. Both writers need approval before playing.
- The director requests a revision, then verifies the resubmitted text.
  Writer-facing notes reach the applicant. Staff notes stay in the review room.
- After approval the first writer follows Writer Desk into the scene hub and
  starts a scene open to realm members. The second writer joins and replies.
- The first writer signs back in and resumes from Home. The other writer sees
  a waiting scene. Confirm Community and Search work for members and the guest
  cannot read the private scene.

### Run a small private session

Before inviting anyone, agree on a private way to ask for help and identify
an independent reviewer for reports involving the director. Keep the realm
invite-only. Give two consenting writers a premise and one place to meet.
Let them decide who opens the scene. Allow time for an asynchronous reply.

From Studio, open **First exchanges**. Follow up on applications awaiting
review. If a writer has posted alone, offer a connection to a partner with
their consent. A shared scene requires posts by two different writers.
Private boards, private scenes and withdrawn posts are excluded. The view
shows current progress, never draft text. A missing exchange does not mean
someone is inactive. Ask the writers directly whether they found their way
back to the scene after a reply.

With permission, record where each writer got stuck, what they expected
and whether they needed help. Compare invitation acceptance, application
review, first exchange and return. Leave out names, addresses, links,
private writing and staff notes. Pause invitations if anyone sees another
writer's private material or loses work.

### Hosted smoke

- Run the Railway smoke checklist.
- Confirm restart persistence for launch status, realm content, director login,
  writer membership, and invitation state.
- Confirm public `/network` does not expose the realm until launch status is
  `public-preview` and public-ready content exists.

## 6. Decide

Stay invite-only unless all are true:

- backup/restore has been rehearsed recently
- the copied backup reports `restore-check ok` without leaking secrets or
  private content, following the operator contract in
  `docs/operations/sqlite-production.md`
- notification/sidebar privacy tests are green
- public catalog copy is intentional
- signed-out preview routes expose only published public content
- directors understand invite revoke and copy-only delivery

Record the alpha decision with date, URL, launch status, smoke result, backup
path, and any deferred risks.
