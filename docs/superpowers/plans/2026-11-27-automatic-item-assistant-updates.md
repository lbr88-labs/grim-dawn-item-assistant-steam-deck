# Direct GitHub Releases Item Assistant Updates Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Publish tested Item Assistant/Decky pairs in the existing personal Decky repository and update transactionally from its GitHub Releases API without separate signing.

**Architecture:** GitHub Actions builds and Steam-tests an exact pair, generates repository/tag-bound metadata with SHA-256 hashes, uploads all three assets to a draft release, and publishes it last. The Deck discovers published releases from `lbr88-labs/decky-grim-dawn-item-assistant`, verifies identity, monotonic sequence and hashes, then uses the existing journaled generation transaction and rollback engine.

**Tech Stack:** Python 3 standard library, Bash, GitHub Actions, PowerShell, Proton/Wine, `unittest`.

**Spec:** `docs/superpowers/specs/2026-11-27-automatic-item-assistant-updates-design.md`

## Global Constraints

- Use only the two existing `lbr88-labs` repositories; do not create a repository or Pages channel.
- Do not require a signing key, secret, environment, public key, or detached signature.
- Accept only published, non-prerelease `gdia-update-` releases owned by `lbr88-labs/decky-grim-dawn-item-assistant`.
- Preserve locking, cache re-verification, archive bounds, disk reserve, complete current-data snapshots, controlled startup, and verified rollback.
- Keep generation 1 immutable and never execute bytes before verifying manifest size and SHA-256.
- Push non-destructively only after full local verification.

## Review Focus

- Repository or tag substitution must fail before artifacts are trusted.
- Draft/prerelease/partially populated releases must never be eligible.
- Replay or changed bytes under an existing sequence must fail.
- Failure after live mutation must restore current user data, not the old baseline.
- Publication must expose a release only after the real Deck runtime gate.

### Task 1: Repository-bound release metadata

**Files:** `scripts/gdia_update/metadata.py`, `tests/test_update_metadata.py`, `update/channel-schema.json`

- [x] Write failing tests for release selection, wrong repository, draft/prerelease, wrong tag, replay, insecure URLs, and missing artifact hashes.
- [x] Run the tests and observe missing direct-release APIs.
- [x] Implement `select_release(raw, repository)` and `verify_release_manifest(...)`.
- [x] Run targeted tests green.

### Task 2: Deck discovery and deployment

**Files:** `scripts/gdia-automatic-update.py`, `update/update-config.json`, `scripts/install-compatibility-tool.sh`

- [x] Replace signed channel retrieval with the expected GitHub releases API and deterministic manifest asset URL.
- [x] Remove public-key deployment and retain sequence/hash/transaction enforcement.
- [ ] Run the full integration suite, deploy, and simulate rollback.

### Task 3: Release workflow

**Files:** `.github/workflows/promote-update.yml`, `scripts/build-update-manifest.py`, `tests/test_update_workflows.py`

- [x] Write failing tests for the runtime dependency, correct `lbr88` integration namespace, absence of signing/Pages, and draft-last publication.
- [x] Generate repository/tag-bound metadata and publish installer, bridge, and manifest together.
- [x] Remove the signing script and Pages publication.
- [ ] Run the complete Decky suite, typecheck, and build.

### Task 4: Activation and proof

- [ ] Redeploy the compatibility tool and verify generation state.
- [ ] Force a disposable post-mutation failure and verify exact rollback.
- [ ] Perform a fresh real Steam launch and verify bridge, WebView2, UI, and game evidence.
- [ ] Commit only scoped changes in both repositories and push non-destructively to their existing branches/remotes.
- [ ] Verify GitHub workflow and release state; follow branch protection through a PR if required.

## Final verification

- [ ] Integration Python suite, Decky Python suite, TypeScript typecheck/build, shell parsing, and `git diff --check`.
- [ ] Installed files equal repository files and no signing trust root remains deployed or required.
- [ ] Rollback simulation and real Steam launch pass with fresh evidence.
- [ ] Remote branches contain the commits and GitHub workflows are visible; activating the workflow must require no repository, Pages, or secret setup.
