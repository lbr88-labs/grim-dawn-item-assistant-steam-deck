# Automatic Item Assistant Updates Design

Date: 2026-11-27

Status: Approved and implemented

## Intent

Deliver a tested official Item Assistant installer and its exactly matching Decky bridge directly from GitHub Releases in `lbr88-labs/decky-grim-dawn-item-assistant`. The Steam launcher treats the pair as one transaction, validates it under Proton, and restores the last-known-working generation on failure.

## Deliberately reduced trust model

This personal-repository design trusts HTTPS and control of the GitHub repository `lbr88-labs/decky-grim-dawn-item-assistant`. It deliberately has no detached signature, signing key, signing secret, protected signing environment, GitHub Pages branch, or separate channel pointer.

The Deck verifies the GitHub API response names the expected owner/repository, accepts only published non-draft non-prerelease tags beginning `gdia-update-`, downloads an immutable versioned `update-manifest.json` asset from that same repository and tag, and verifies declared sizes and SHA-256 hashes before execution. Sequence values must increase locally.

This protects against accidental mismatches, partial publication, stale releases, corrupted downloads, and artifact substitution outside the expected repository. It does not protect against compromise of the GitHub account/repository or GitHub itself. That tradeoff is intentional for this personal installation.

## Release eligibility

The promotion workflow:

1. Pins the exact upstream `marius00/iagd` tag and source commit.
2. Downloads and hashes the official installer.
3. Builds the matching patched bridge and manifest.
4. Runs both repositories' tests and bridge checks.
5. Runs the candidate on a self-hosted Steam Deck and requires fresh Item Assistant, WebView2, bridge, UI, and Steam launch evidence.
6. Generates immutable metadata containing repository, release tag, monotonic workflow sequence, compatibility fields, artifact sizes, and SHA-256 hashes.
7. Creates a draft GitHub Release with the installer, bridge, and manifest, then exposes it by clearing draft status only after every gate passed.

Existing versioned releases are never overwritten. There is no mutable “latest channel” file; the releases API is the discovery mechanism.

## Deck update state machine

State lives under `${XDG_DATA_HOME:-$HOME/.local/share}/gdia-steam-deck/update`.

- Acquire one exclusive updater lock.
- Recover an interrupted transaction before configuration or network checks.
- Verify or capture the protected baseline generation.
- Query the expected repository's releases API with a bounded timeout.
- Select only a fully published compatible release and verify repository/tag-bound metadata.
- Reject replayed sequences and locally failed candidates.
- Download content-addressed artifacts and reverify cached bytes.
- Check disk reserve, snapshot the current complete program and user-data directories, and journal before mutation.
- Run the official installer, verify its original DLL, atomically install the matching bridge, run preflight, then perform controlled startup validation.
- Commit a new generation only after fresh readiness evidence.
- On any post-mutation failure, restore and verify the current-data snapshot and preflight it before launch.

Archive traversal, links, special files, oversized entries, and expansion beyond the configured bound are rejected. Lock contention, damaged rollback state, and unexpected updater exits fail closed. Offline and pre-mutation network failures retain the verified active generation.

## Baseline and rollback

Generation 1 is Item Assistant `1.5.9816.11710` with bridge SHA-256 `b216467285fca364d91a1ceba6d6584941b2c51a8bd690d08eba4fbb4125cf5f`. Protected generations and any generation referenced by an incomplete journal cannot be discarded. Each attempt snapshots current user data immediately before mutation, so rollback preserves items added after the original baseline.

## Repositories

- Integration and Deck launcher: `lbr88-labs/grim-dawn-item-assistant-steam-deck`
- Decky bridge and update releases: `lbr88-labs/decky-grim-dawn-item-assistant`
- Official upstream Item Assistant: `marius00/iagd`

No new repository is required.
