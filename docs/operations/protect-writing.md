# Protecting the writing

## Writers and directors

- In Identity, confirm the current password and save the single-use code in a password manager. Replacing it invalidates the previous code. If locked out, open **Sign in → Recover**, enter the account email and saved code, choose a new password, then sign in again. Generate a new code and reconnect trusted passkeys and agents. A director cannot reset a writer’s global account. Without a saved code or another sign-in method, self-service recovery is unavailable.
- On the same browser profile, reopen the scene and select the same character. Check restored text, cast and visibility before posting. If storage fails or another tab has a different draft, copy the text somewhere private before closing. Clearing site data removes drafts. Anyone with access to the browser profile can read local data. Older edits without a recorded editor cannot be safely reassigned.
- Use the flag under another writer’s post. Include only details needed for review. **Notifications → Private reports** shows the receipt and outcome. The report retains the post as filed. Staff can infer identity from context even when a name is omitted.

## Directors

Arrange independent coverage for each private board before inviting writers. In Studio, open **Review private reports**. Only eligible thread managers with board access can review. Neither party can review their own case. Without another eligible person the case waits. Agree on a separate confidential escalation channel for that situation.

Review the text as filed alongside the current scene. Record a private reason. A director with both world and thread authority can confirm suspension of a non-director in this realm and later restore access from that case. Posts and characters remain. The writer’s other realms are unaffected. Revoked agent grants require new authorization.

## Operators

The single-replica web command checks an existing database under `RAILWAY_VOLUME_MOUNT_PATH` before upgrading. A failed pre-upgrade copy blocks migration. In the hidden `.<database filename>-snapshots` directory alongside the database, keep the verified `before-v*` copy until rollback is ruled out. Review these manually after upgrades. Never serve this directory over HTTP.

While running, the server checks at startup and every 30 minutes for the current UTC day and week beginning Monday. It retains four daily and two weekly copies. It skips a write if the remaining space would fall below the larger of 64 MiB or the logical database size. Check **Studio → Technical checks** and service logs for stale or missing copies and disk space after every release. Investigate a failed snapshot immediately. Do not delete the last good copy to make room.

These are local rollback points. Losing the volume loses all of them. Before admitting real writers, arrange a separate encrypted backup with independent retention and restricted operator access, and rehearse recovery from that location. Database copies contain private writing, reports and credentials. They exclude unsent browser drafts and any externally hosted images.

## Restore drill

1. Use an isolated copy and matching app version. Follow the [SQLite restore checks](../sqlite-production/) for integrity, foreign keys, schema and realm counts. Never point a test server at the live volume.
2. In isolation, check the latest post, author, order, character ownership, private board visibility, invitations and director access against the expected recovery point. Verify a signed-out reader still cannot read private posts. Run `uv run pytest tests/test_writing_backups.py tests/test_realm_protection.py` for the disposable fixture drill.
3. Before an actual restore, obtain approval, pause traffic and writes, preserve a verified copy of the current state, and record the gap since the snapshot. Reconcile newer writing and moderation decisions. A rollback can revive passwords, used recovery codes, sessions, passkeys, grants and invitations. Invalidate stale credentials and review memberships before reopening. Never mix old WAL or journal files into a restored database.
4. Repeat the access and writing checks before resuming traffic. Record the recovery point, missing changes and time to recover without including private content or credentials.
