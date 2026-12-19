#!/usr/bin/env python3
"""Encrypt failure logs for the private repository, and decrypt them in the report job.

    seal.py seal <log dir> <out.age> <check name>   (needs LOG_PUBLIC_KEY)
    seal.py open <dir of .age files> <out dir>       (needs LOG_PRIVATE_KEY)

Only counts and file names reach the public log, never log text.
"""
import os
import re
import sys
from pathlib import Path

REDACTIONS = [
    (re.compile(r"github_pat_[A-Za-z0-9_]{20,}"), "[redacted GitHub token]"),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}"), "[redacted GitHub token]"),
    (re.compile(r"\bdckr_pat_[A-Za-z0-9_-]{20,}"), "[redacted Docker token]"),
    (re.compile(r"AGE-SECRET-KEY-1[0-9A-Z]{20,}"), "[redacted age key]"),
    # Tauri updater signing keys are base64 of "untrusted comment: rsign encrypted secret key".
    (re.compile(r"dW50cnVzdGVkIGNvbW1lbnQ6IHJzaWdu[A-Za-z0-9+/=]*"), "[redacted signing key]"),
    (re.compile(r"(?im)^(\s*authorization:\s*).+$"), r"\1[redacted]"),
    (re.compile(r"(?i)(extraheader\s*=?\s*authorization:\s*)\S+(\s+\S+)?"), r"\1[redacted]"),
    (re.compile(r"(?i)(x-access-token:)[^@\s]+"), r"\1[redacted]"),
]


def redact(text: str) -> str:
    for pattern, replacement in REDACTIONS:
        text = pattern.sub(replacement, text)
    return text


def collect(log_dir: Path, check: str) -> str:
    failed = sorted(log_dir.glob("*.failed")) if log_dir.is_dir() else []
    passed = sorted(log_dir.glob("*.log")) if log_dir.is_dir() else []
    parts = [f"Check: {check}"]
    if passed:
        parts.append("Passed before the failure: " + ", ".join(p.stem[3:] for p in passed))
    if not failed:
        parts.append(
            "No check output was captured. The job failed in a setup step "
            "(checkout, toolchain or cache) before any check ran. "
            "The public run shows which step failed."
        )
    for path in failed:
        parts.append(path.read_text(encoding="utf-8", errors="replace"))
    return redact("\n\n".join(parts))


def seal(log_dir: str, out: str, check: str) -> None:
    import pyrage
    from pyrage import x25519

    recipient = x25519.Recipient.from_str(os.environ["LOG_PUBLIC_KEY"].strip())
    text = collect(Path(log_dir), check)
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_bytes(pyrage.encrypt(text.encode("utf-8"), [recipient]))
    print(f"Sealed {len(text)} characters for the private repository.")


def open_all(src: str, dst: str) -> None:
    import pyrage
    from pyrage import x25519

    key = os.environ["LOG_PRIVATE_KEY"]
    line = next(l.strip() for l in key.splitlines() if l.strip().startswith("AGE-SECRET-KEY-"))
    identity = x25519.Identity.from_str(line)
    out = Path(dst)
    out.mkdir(parents=True, exist_ok=True)
    files = sorted(Path(src).rglob("*.age")) if Path(src).is_dir() else []
    for path in files:
        (out / (path.stem + ".log")).write_bytes(pyrage.decrypt(path.read_bytes(), [identity]))
    print(f"Opened {len(files)} sealed log(s).")


if __name__ == "__main__":
    if len(sys.argv) == 5 and sys.argv[1] == "seal":
        seal(*sys.argv[2:])
    elif len(sys.argv) == 4 and sys.argv[1] == "open":
        open_all(*sys.argv[2:])
    else:
        sys.exit(__doc__)
