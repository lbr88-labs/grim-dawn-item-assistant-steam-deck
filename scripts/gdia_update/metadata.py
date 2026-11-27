from __future__ import annotations

import json
import re
from dataclasses import dataclass
from urllib.parse import urlparse


class MetadataError(ValueError):
    pass


@dataclass(frozen=True)
class Artifact:
    name: str
    url: str
    size: int
    sha256: str


@dataclass(frozen=True)
class ReleaseListing:
    tag: str
    manifest_url: str


@dataclass(frozen=True)
class ReleaseManifest:
    sequence: int
    release_id: str
    item_assistant_version: str
    source_commit: str
    original_dll_sha256: str
    patched_dll_sha256: str
    bridge_protocol: int
    artifacts: dict[str, Artifact]
    raw: dict


def _release_prefix(repository: str, tag: str) -> str:
    return f"https://github.com/{repository}/releases/download/{tag}/"


def select_release(raw: bytes, repository: str) -> ReleaseListing:
    try:
        releases = json.loads(raw)
    except (TypeError, json.JSONDecodeError) as error:
        raise MetadataError("invalid GitHub releases response") from error
    if not isinstance(releases, list):
        raise MetadataError("invalid GitHub releases response")
    repo_release = f"https://github.com/{repository}/releases/tag/"
    for release in releases:
        if release.get("draft") or release.get("prerelease"):
            continue
        tag = release.get("tag_name")
        if not isinstance(tag, str) or not tag.startswith("gdia-update-"):
            continue
        if release.get("html_url") != repo_release + tag:
            raise MetadataError("release repository identity mismatch")
        expected = _release_prefix(repository, tag) + "update-manifest.json"
        for asset in release.get("assets", []):
            if asset.get("name") == "update-manifest.json":
                if asset.get("browser_download_url") != expected:
                    raise MetadataError("manifest asset repository identity mismatch")
                return ReleaseListing(tag, expected)
    raise MetadataError("no eligible published release")


def verify_release_manifest(raw: bytes, *, repository: str, release_tag: str,
                            highest_sequence: int, updater_version: int) -> ReleaseManifest:
    try:
        payload = json.loads(raw)
    except (TypeError, json.JSONDecodeError) as error:
        raise MetadataError("invalid release manifest") from error
    if payload.get("schemaVersion") != 1:
        raise MetadataError("unsupported schema")
    if payload.get("repository") != repository or payload.get("releaseTag") != release_tag:
        raise MetadataError("manifest repository or release tag mismatch")
    if payload.get("releaseId") != release_tag:
        raise MetadataError("release identity mismatch")
    sequence = payload.get("sequence")
    if not isinstance(sequence, int) or sequence <= highest_sequence:
        raise MetadataError("manifest sequence is not newer")
    minimum = payload.get("minimumUpdaterVersion")
    if not isinstance(minimum, int) or minimum > updater_version:
        raise MetadataError("updater is too old")
    if payload.get("rollback") != "safe":
        raise MetadataError("release is not rollback-safe")
    hashes = payload.get("originalDllSha256"), payload.get("patchedDllSha256")
    if not all(isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) for value in hashes):
        raise MetadataError("invalid DLL hash")
    prefix = _release_prefix(repository, release_tag)
    artifacts: dict[str, Artifact] = {}
    for item in payload.get("artifacts", []):
        try:
            artifact = Artifact(item["name"], item["url"], item["size"], item["sha256"])
        except (KeyError, TypeError) as error:
            raise MetadataError("invalid artifact") from error
        parsed = urlparse(artifact.url)
        if parsed.scheme != "https" or parsed.hostname != "github.com" or not artifact.url.startswith(prefix):
            raise MetadataError("artifact is not an immutable release asset")
        if artifact.name in artifacts or artifact.size <= 0 or artifact.size > 1024**3:
            raise MetadataError("invalid artifact name or size")
        if not re.fullmatch(r"[0-9a-f]{64}", artifact.sha256):
            raise MetadataError("invalid artifact hash")
        artifacts[artifact.name] = artifact
    if set(artifacts) != {"installer", "bridge"}:
        raise MetadataError("installer and bridge artifacts are required")
    return ReleaseManifest(
        sequence, payload["releaseId"], payload["itemAssistantVersion"], payload["sourceCommit"],
        hashes[0], hashes[1], payload["bridgeProtocol"], artifacts, payload,
    )
