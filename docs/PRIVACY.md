# Local Git privacy checks

Use a full Git checkout, Git 2.31+ and Python 3.10+. No service, account token or external scanner is needed. Run from the root of a trusted game repository or specify `--project DIR`. With a matching bootstrap installation, substitute `bash scripts/gbc.sh` for `gbc-agent`.

## Review a change

```sh
gbc-agent privacy-check --staged
gbc-agent privacy-check --base origin/main
gbc-agent privacy-check
```

All modes inspect the effective author and committer and the complete index, including staged versions of files edited again after staging. Unstaged and untracked files are outside this scope. The second command also checks every commit reachable from HEAD but not the selected base. Fetch the intended remote branch first. The third checks every commit reachable from HEAD, including prior versions of removed files. It may flag old, already published objects. It does not scan unrelated branches or reflogs.

Exit 0 means no findings in scope. Exit 1 means review is required. Exit 2 means the scan was incomplete or the arguments were invalid. The read-only MCP tool `privacy_check` returns the same report for the server's project. Check `ok` and the tool error flag. The report shows the first 50 findings and total count. Locations identify an identity or commit, blob and line without printing the matched content or file name. To resolve a blob prefix locally, compare it with `git ls-files --stage` or `git ls-tree -r COMMIT`. Keep raw diagnostics private.

## Configure a clone

By default, human identities must use GitHub's users.noreply.github.com domain. Historical GitHub web committer identities are recognized. To enforce an exact alias and address, obtain the public address in GitHub email settings, verify the intended alias and set both shell variables privately before continuing.

```sh
git config --local user.name "${PUBLIC_ALIAS:?}"
git config --local user.email "${PUBLIC_NOREPLY:?}"
git config --local user.useConfigOnly true
git config --local gbcPrivacy.name "$PUBLIC_ALIAS"
git config --local gbcPrivacy.email "$PUBLIC_NOREPLY"
```

Additional approved names and no-reply addresses can be added with `git config --local --add`. Names and emails are checked independently. Environment overrides are checked too. Use `git config --local --edit` to add repeated `term` entries in the `[gbcPrivacy]` section, one private literal per entry. Matching is case-insensitive. Avoid credentials in policy values. Local Git config is plaintext, shared between linked worktrees and excluded from ordinary commits. Never distribute the Git directory.

## Optional automatic blocking

```sh
gbc-agent privacy-check --staged --install-hooks
```

Installation is explicit and can succeed even when the scan reports findings. Check `hooks_installed`. Each clone needs separate installation. The installer copies a standalone Python scanner into Git's private hooks directory. It requires python3 on PATH, preserves unrelated hooks and refuses custom hook paths or conflicting files.

- pre-commit checks the index and Git identities.
- commit-msg checks the proposed message.
- pre-push reads the actual ref updates from Git, checks destination names and inspects every outgoing commit, both identities, messages, paths and file contents. A new branch checks all reachable history. Deletions carry no new objects. Missing history, unavailable base commits, unsupported objects such as annotated tags and scan errors block publication.

To remove or upgrade, inspect the local hooks first. Move only the three DevKit wrappers and their gbc-privacy.py copy outside the hooks directory, then reinstall if desired. Local hooks can be bypassed and do not apply to website uploads or other clones.

## Resolve findings

Check private paths and links, email addresses, credential patterns, private project terms, internal notes and build outputs. Review root handoff and state documents before intentionally sharing them. Binary, non-UTF-8 and oversized blobs (over 8 MiB) require manual review. Submodules are unsupported. For an independently reviewed file use `git config --local --add gbcPrivacy.reviewedBlob FULL_BLOB_ID`. This waives artifact and binary review for those exact bytes across paths. Path text and ordinary UTF-8 content still undergo scanning. Never approve unreviewed files. A changed blob needs fresh review.

Fix unpublished commits containing private data before pushing. A later deletion leaves earlier objects intact. Rotate exposed credentials promptly. Review published history with collaborators before considering any rewrite. These checks are heuristic and cannot guarantee secrecy or validate all encoded content.
