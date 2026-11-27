import json
import unittest

from scripts.gdia_update.metadata import MetadataError, select_release, verify_release_manifest

REPOSITORY = "lbr88-labs/decky-grim-dawn-item-assistant"


def manifest(sequence: int = 2, repository: str = REPOSITORY) -> bytes:
    tag = "gdia-update-1.5.9816.11710-2"
    payload = {
        "schemaVersion": 1, "repository": repository, "releaseTag": tag,
        "sequence": sequence, "releaseId": tag, "minimumUpdaterVersion": 1,
        "itemAssistantVersion": "1.5.9816.11710",
        "sourceCommit": "f677830c7c46115f66846dcc829dc322f523c427",
        "originalDllSha256": "a" * 64, "patchedDllSha256": "b" * 64,
        "bridgeProtocol": 1, "rollback": "safe",
        "artifacts": [
            {"name": "installer", "url": f"https://github.com/{repository}/releases/download/{tag}/GDItemAssistant.exe", "size": 12, "sha256": "c" * 64},
            {"name": "bridge", "url": f"https://github.com/{repository}/releases/download/{tag}/iagd-decky-bridge.zip", "size": 13, "sha256": "d" * 64},
        ],
    }
    return json.dumps(payload).encode()


class MetadataTests(unittest.TestCase):
    def test_selects_only_published_stable_release_with_manifest_asset(self) -> None:
        releases = [
            {"tag_name": "gdia-update-draft", "draft": True, "prerelease": False, "assets": []},
            {"tag_name": "gdia-update-beta", "draft": False, "prerelease": True, "assets": []},
            {"tag_name": "gdia-update-1.5.9816.11710-2", "draft": False, "prerelease": False,
             "html_url": f"https://github.com/{REPOSITORY}/releases/tag/gdia-update-1.5.9816.11710-2",
             "assets": [{"name": "update-manifest.json", "browser_download_url":
                         f"https://github.com/{REPOSITORY}/releases/download/gdia-update-1.5.9816.11710-2/update-manifest.json"}]},
        ]
        selected = select_release(json.dumps(releases).encode(), REPOSITORY)
        self.assertEqual(selected.tag, "gdia-update-1.5.9816.11710-2")

    def test_accepts_repository_bound_hash_manifest(self) -> None:
        release = verify_release_manifest(manifest(), repository=REPOSITORY,
                                          release_tag="gdia-update-1.5.9816.11710-2",
                                          highest_sequence=1, updater_version=1)
        self.assertEqual(release.sequence, 2)
        self.assertEqual(release.artifacts["bridge"].size, 13)

    def test_rejects_wrong_repository_replay_tag_and_nonrelease_urls(self) -> None:
        cases = [
            (manifest(repository="attacker/repo"), "gdia-update-1.5.9816.11710-2", 1),
            (manifest(sequence=1), "gdia-update-1.5.9816.11710-2", 1),
            (manifest(), "gdia-update-other", 1),
        ]
        altered = json.loads(manifest())
        altered["artifacts"][0]["url"] = "https://evil.invalid/GDItemAssistant.exe"
        cases.append((json.dumps(altered).encode(), altered["releaseTag"], 1))
        for raw, tag, highest in cases:
            with self.subTest(tag=tag), self.assertRaises(MetadataError):
                verify_release_manifest(raw, repository=REPOSITORY, release_tag=tag,
                                        highest_sequence=highest, updater_version=1)

    def test_rejects_release_api_asset_from_another_repository(self) -> None:
        releases = [{"tag_name": "gdia-update-2", "draft": False, "prerelease": False,
                     "html_url": "https://github.com/attacker/repo/releases/tag/gdia-update-2",
                     "assets": [{"name": "update-manifest.json", "browser_download_url":
                                 "https://github.com/attacker/repo/releases/download/gdia-update-2/update-manifest.json"}]}]
        with self.assertRaises(MetadataError):
            select_release(json.dumps(releases).encode(), REPOSITORY)


if __name__ == "__main__":
    unittest.main()
