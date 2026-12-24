# Protecting the writing

## Writers and directors

- In Identity, confirm the current password and save the single-use code in a password manager. Replacing it invalidates the previous code. If locked out, open **Sign in → Recover**, enter the account email and saved code, choose a new password, then sign in again. Generate a new code and reconnect trusted passkeys and agents. A director cannot reset a writer’s global account. Without a saved code or another sign-in method, self-service recovery is unavailable.
- With a personal account, wait for **Synced privately** before switching devices. Open the same scene or start an opening in the same board and choose the same character. This applies to openings, replies and post edits. Directors editing a writer’s post have their own working copy. Shared demo accounts keep drafts in this browser only. If the encoded draft exceeds 256 KiB, sync pauses and the copy stays local. Publishing while offline can leave an older copy on the server for review. Earlier unsynced drafts stay local until edited.
- **Compare drafts** keeps both versions visible when two devices disagree. Copy any passages to keep before choosing. If sync pauses, retry on this device. Clearing site data removes local drafts. Anyone using the same browser profile may have access to them. Older drafts with no recorded editor cannot be safely reassigned.
- **Draft options → Discard from all devices** clears the synced copy. Other browsers can retain local text until they reconnect. Discarding a draft does not remove the published post. Existing snapshots can still contain earlier text.
- Use **Edit → Withdraw post** and confirm to hide a published post in place. Post history keeps the text for the author and eligible staff. Open **Post history → Restore this version** to preview the previous text and confirm publication. The previous state remains in history. An author reverses their own withdrawal. Only eligible staff can reverse a staff withdrawal. Withdrawal does not recall copies people have already read, quoted or saved.
- Use the flag under another writer’s post. Include only details needed for review. **Notifications → Private reports** shows the receipt and outcome. The report retains the post as filed. Staff can infer identity from context even when a name is omitted.

## Directors

Arrange independent coverage for each private board before inviting writers. In Studio, open **Review private reports**. Only eligible thread managers with board access can review. Neither party can review their own case. Without another eligible person the case waits. Agree on a separate confidential escalation channel for that situation.

Review the text as filed alongside the current scene. Record a private reason. A director with both world and thread authority can confirm suspension of a non-director in this realm and later restore access from that case. Posts and characters remain. The writer’s other realms are unaffected. Revoked agent grants require new authorization.

## Operators

The single-replica web command checks an existing database under `RAILWAY_VOLUME_MOUNT_PATH` before upgrading. A failed pre-upgrade copy blocks migration. In the hidden `.<database filename>-snapshots` directory alongside the database, keep the verified `before-v*` copy until rollback is ruled out. Review these manually after upgrades. Never serve this directory over HTTP.

While running, the server checks at startup and every 30 minutes for the current UTC day and week beginning Monday. It retains four daily and two weekly copies. It skips a write if the remaining space would fall below the larger of 64 MiB or the logical database size. Check **Studio → Technical checks** and service logs for stale or missing copies and disk space after every release. Investigate a failed snapshot immediately. Do not delete the last good copy to make room.

## Encrypted copies outside the volume

Daily and weekly files also go to a separate private S3-compatible bucket for each environment. The app retains 14 daily and 8 weekly objects, plus the 3 most recent pre-upgrade and 3 post-upgrade objects in its key namespace. Copy checks run with the same 30-minute worker. A missed day cannot be reconstructed. Local files stay available during a bucket outage.

Set `ELB_BACKUP_PUBLIC_KEY` to a base64 DER SubjectPublicKeyInfo RSA-3072 public key. Set `ELB_BACKUP_BUCKET`, `ELB_BACKUP_ENDPOINT`, `ELB_BACKUP_ACCESS_KEY_ID`, `ELB_BACKUP_SECRET_ACCESS_KEY` and `ELB_BACKUP_REGION` through the corresponding private [Railway bucket references](https://docs.railway.com/storage-buckets). Never put the private PEM in Railway or source control. Keep another protected copy in independent custody. Keep prior keys until every dependent archive expires. Rotation starts a new retention namespace.

The app generates a fresh AES-256-GCM key per file and wraps it with RSA-OAEP SHA-256. It authenticates the header, downloads each new object and checks the recovered bytes against the local file, SQLite integrity and foreign keys using the still-resident data key. Only then is the upload marked verified. Later checks verify object presence and retry missing uploads. This does not test operator key custody. Monitor **Technical checks** and Railway logs for failures, stale checks and storage pressure. These buckets share the Railway project and are not immutable. Protect project administration separately.

Backups contain private writing including synced drafts, reports, revisions and credentials. They exclude browser-only text and externally hosted media. Restore in private storage only.

1. Download the selected `writing/v1/<key fingerprint>/*.enc` object from the correct environment using operator credentials. Check the date in the object name and keep the original archive. Do not upload a private key to a hosted service.
2. Use a fresh private working directory outside the deployment and run the following from the checkout, substituting local paths.

```sh
uv run python scripts/recover_archive.py --archive /private/work/snapshot.enc --key /private/keys/environment.pem --output /private/work/candidate.sqlite3
```

3. The script authenticates the file and refuses to replace an existing file. Follow the drill below on the candidate. Rehearse after a key change and periodically with a new download. A successful decrypt does not authorize a cutover.

## Restore drill

1. Use an isolated copy and matching app version. Follow the [SQLite restore checks](../sqlite-production/) for integrity, foreign keys, schema and realm counts. Never point a test server at the live volume.
2. In isolation, check the latest post, author, order, character ownership, private board visibility, invitations and director access against the expected recovery point. Verify a signed-out reader still cannot read private posts. Run `uv run pytest tests/test_writing_backups.py tests/test_realm_protection.py` for the disposable fixture drill.
3. Before an actual restore, obtain approval, pause traffic and writes, preserve a verified copy of the current state, and record the gap since the snapshot. Reconcile newer writing and moderation decisions. A rollback can revive passwords, used recovery codes, sessions, passkeys, grants and invitations. Invalidate stale credentials and review memberships before reopening. Never mix old WAL or journal files into a restored database.
4. Repeat the access and writing checks before resuming traffic. Record the recovery point, missing changes and time to recover without including private content or credentials.
