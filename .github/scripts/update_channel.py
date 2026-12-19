#!/usr/bin/env python3
"""Point the beta update channel at a newly published version.

  update_channel.py <latest.json>

Prerelease desktop apps check
https://github.com/<repo>/releases/download/channel-beta/latest.json, because
GitHub's releases/latest never points at a prerelease. Every published version,
prerelease or not, is offered on this channel. channel-beta is itself a
prerelease that is never marked latest, so the public download page and
releases/latest are not affected. An older version never replaces a newer one.

Needs the gh CLI, GH_TOKEN and GITHUB_REPOSITORY.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

CHANNEL_TAG = "channel-beta"
CHANNEL_TITLE = "Beta update channel"
CHANNEL_NOTES = (
    "This is not a FileToss version. It holds the update manifest that test "
    "versions of the desktop app check for automatic updates.\n\n"
    "这不是一个 FileToss 版本，只存放测试版桌面客户端自动更新读取的清单。"
)

SEMVER = re.compile(r"^(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?(?:\+[0-9A-Za-z.-]+)?$")


def version_key(version: str):
    """Sort key following SemVer precedence: a release ranks above its prereleases."""
    match = SEMVER.match(version)
    if not match:
        raise ValueError(f"Not a semantic version: {version!r}")
    core = tuple(int(part) for part in match.group(1, 2, 3))
    pre = match.group(4)
    if pre is None:
        return core, (1,)
    idents = tuple(
        (0, int(part), "") if part.isdigit() else (1, 0, part) for part in pre.split(".")
    )
    return core, (0, idents)


def is_newer(candidate: str, current: str) -> bool:
    return version_key(candidate) > version_key(current)


def run(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(args, check=check, capture_output=True, text=True)


def publish(manifest: Path, repo: str, gh=run) -> str:
    version = json.loads(manifest.read_text())["version"]
    version_key(version)
    if manifest.name != "latest.json":
        raise SystemExit("The manifest must be named latest.json")

    if gh("gh", "release", "view", CHANNEL_TAG, "--repo", repo, check=False).returncode != 0:
        gh("gh", "release", "create", CHANNEL_TAG, "--repo", repo, "--target", "main",
           "--prerelease", "--latest=false", "--title", CHANNEL_TITLE, "--notes", CHANNEL_NOTES)

    with tempfile.TemporaryDirectory() as tmp:
        fetched = gh("gh", "release", "download", CHANNEL_TAG, "--repo", repo,
                     "--pattern", "latest.json", "--dir", tmp, check=False)
        current_file = Path(tmp, "latest.json")
        if fetched.returncode == 0 and current_file.exists():
            current = json.loads(current_file.read_text())["version"]
            if not is_newer(version, current):
                return f"The beta channel already offers {current}; kept it."

    gh("gh", "release", "upload", CHANNEL_TAG, str(manifest), "--repo", repo, "--clobber")
    return f"The beta channel now offers {version}."


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    print(publish(Path(sys.argv[1]), os.environ["GITHUB_REPOSITORY"]))
