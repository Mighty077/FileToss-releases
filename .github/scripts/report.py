#!/usr/bin/env python3
"""Report a verify run back to the private source repository.

    report.py pending   set the commit status to pending (and skip stale PR runs)
    report.py final     set the final commit status; on failure post the logs

Failure logs go to the PR as comments, or to an open Issue labelled ci-failed when
the run has no PR. This script never prints log text: the public log only shows
counts and HTTP status codes.
"""
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

SOURCE = "Mighty077/FileToss"
API = "https://api.github.com"
LABEL = "ci-failed"
MAX_BODY = 60000          # GitHub allows 65536 characters per comment
CONTENT_BUDGET = MAX_BODY - 600
MAX_COMMENTS = 30         # first parts and last parts are kept when a log is huge
KEEP_HEAD = 5

HINTS = {
    "statuses": "CI_REPORT_TOKEN needs Commit statuses: Read and write on Mighty077/FileToss.",
    "pulls": "CI_REPORT_TOKEN needs Pull requests: Read and write on Mighty077/FileToss.",
    "comments": "CI_REPORT_TOKEN needs Issues and Pull requests: Read and write on Mighty077/FileToss.",
    "issues": "CI_REPORT_TOKEN needs Issues: Read and write on Mighty077/FileToss.",
    "labels": "CI_REPORT_TOKEN needs Issues: Read and write on Mighty077/FileToss.",
}


class HttpError(RuntimeError):
    def __init__(self, method, path, code):
        self.code = code
        kind = next((k for k in HINTS if k in path), None)
        hint = f" {HINTS[kind]}" if kind and code in (401, 403, 404) else ""
        super().__init__(f"{method} {path.split('?')[0]} returned HTTP {code}.{hint}")


def call(method, path, token, body=None):
    request = urllib.request.Request(
        f"{API}{path}",
        method=method,
        data=None if body is None else json.dumps(body).encode(),
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "filetoss-verify",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            raw = response.read()
            return json.loads(raw) if raw else None
    except urllib.error.HTTPError as error:
        raise HttpError(method, path, error.code) from None


# ---- text layout -----------------------------------------------------------

def fence_for(text):
    longest = max((len(m) for m in re.findall(r"`+", text)), default=0)
    return "`" * max(3, longest + 1)


def split_text(text, budget=CONTENT_BUDGET):
    """Split by lines; a line longer than the budget is split by characters."""
    chunks, current, size = [], [], 0
    for line in text.splitlines(keepends=True):
        while len(line) > budget:
            if current:
                chunks.append("".join(current))
                current, size = [], 0
            chunks.append(line[:budget])
            line = line[budget:]
        if size + len(line) > budget and current:
            chunks.append("".join(current))
            current, size = [], 0
        current.append(line)
        size += len(line)
    if current:
        chunks.append("".join(current))
    return chunks or [""]


def log_parts(logs):
    """logs: list of (check name, text). Returns (parts, omitted note or None)."""
    parts = []
    for name, text in logs:
        chunks = split_text(text)
        for i, chunk in enumerate(chunks, 1):
            fence = fence_for(chunk)
            label = f"{name} · part {i} of {len(chunks)}" if len(chunks) > 1 else name
            parts.append(f"#### {label}\n\n{fence}text\n{chunk.rstrip(chr(10))}\n{fence}")
    if len(parts) <= MAX_COMMENTS:
        return parts, None
    tail = MAX_COMMENTS - KEEP_HEAD
    dropped = parts[KEEP_HEAD:-tail]
    note = (
        f"The logs were too long for {MAX_COMMENTS} comments: parts {KEEP_HEAD + 1} to "
        f"{KEEP_HEAD + len(dropped)} ({sum(len(p) for p in dropped)} characters) are left out. "
        "Run the failing command locally to see them."
    )
    return parts[:KEEP_HEAD] + parts[-tail:], note


def summary_table(jobs):
    icons = {"success": "✅ passed", "failure": "❌ failed", "cancelled": "⏹️ cancelled",
             "skipped": "⏭️ skipped", "timed_out": "⏱️ timed out"}
    rows = ["| Check | Result |", "| --- | --- |"]
    rows += [f"| {name} | {icons.get(result, '⚠️ ' + str(result or 'did not finish'))} |" for name, result in jobs]
    return "\n".join(rows)


def kind():
    """Report kind, such as "Verify" or "Release". Keeps the two reports of one run apart."""
    return os.environ.get("REPORT_KIND", "Verify")


def marker(run, attempt=None, part=None):
    slug = kind().lower()
    if attempt is None:
        return f"<!-- filetoss-{slug} run={run} -->"
    return f"<!-- filetoss-{slug} run={run} attempt={attempt} part={part} -->"


# ---- GitHub ----------------------------------------------------------------

def env(name, default=None):
    value = os.environ.get(name, default)
    if value is None:
        sys.exit(f"{name} is not set")
    return value


def set_status(token, sha, state, description, url):
    call("POST", f"/repos/{SOURCE}/statuses/{sha}", token,
         {"state": state, "context": f"FileToss {kind()}", "description": description[:140], "target_url": url})


def select_jobs(jobs, prefix="", exclude=""):
    """Keep this report's jobs. A called workflow's jobs are named "<caller> / <job>"."""
    picked = []
    for name, result in jobs:
        if exclude and name.startswith(exclude):
            continue
        if prefix:
            if not name.startswith(prefix):
                continue
            name = name[len(prefix):]
        if name not in ("Start", "Report"):
            picked.append((name, result))
    return picked


def run_jobs(public_token, repo, run, attempt):
    jobs, page = [], 1
    while True:
        data = call("GET", f"/repos/{repo}/actions/runs/{run}/attempts/{attempt}/jobs?per_page=100&page={page}",
                    public_token)
        jobs += [(j["name"], j["conclusion"]) for j in data["jobs"]]
        if len(data["jobs"]) < 100:
            break
        page += 1
    return select_jobs(jobs, os.environ.get("JOB_PREFIX", ""), os.environ.get("EXCLUDE_PREFIX", ""))


def posted_parts(token, number, run, attempt):
    found, page = set(), 1
    prefix = f"filetoss-{kind().lower()} run={run} attempt={attempt} part="
    while page <= 10:
        comments = call("GET", f"/repos/{SOURCE}/issues/{number}/comments?per_page=100&page={page}", token)
        for comment in comments:
            for m in re.finditer(re.escape(prefix) + r"(\d+)", comment.get("body") or ""):
                found.add(int(m.group(1)))
        if len(comments) < 100:
            break
        page += 1
    return found


def find_or_open_issue(token, run, title, body):
    tag = marker(run)
    issues = call("GET", f"/repos/{SOURCE}/issues?labels={LABEL}&state=open&per_page=100", token)
    for issue in issues:
        if tag in (issue.get("body") or ""):
            return issue["number"]
    try:
        call("GET", f"/repos/{SOURCE}/labels/{LABEL}", token)
    except HttpError as error:
        if error.code != 404:
            raise
        call("POST", f"/repos/{SOURCE}/labels", token,
             {"name": LABEL, "color": "d73a4a", "description": "FileToss Verify failed; logs inside"})
    issue = call("POST", f"/repos/{SOURCE}/issues", token, {"title": title, "body": body, "labels": [LABEL]})
    return issue["number"]


def pending():
    token, sha, pr = env("REPORT_TOKEN"), env("SOURCE_SHA"), env("SOURCE_PR", "")
    url = env("RUN_URL")
    proceed = "true"
    if pr:
        pull = call("GET", f"/repos/{SOURCE}/pulls/{pr}", token)
        if pull["head"]["repo"] is None or pull["head"]["repo"]["full_name"] != SOURCE:
            sys.exit("The PR does not come from the source repository.")
        if pull["head"]["sha"] != sha:
            proceed = "false"
            print("The PR has newer commits. Skipping this run.")
    if proceed == "true":
        set_status(token, sha, "pending", "Checks are running", url)
        print("Commit status set to pending.")
    with open(env("GITHUB_OUTPUT"), "a") as out:
        out.write(f"proceed={proceed}\n")


def final():
    token, sha, pr = env("REPORT_TOKEN"), env("SOURCE_SHA"), env("SOURCE_PR", "")
    run, attempt, url = env("RUN_ID"), env("RUN_ATTEMPT"), env("RUN_URL")
    where = env("SOURCE_LABEL", "main")
    jobs = run_jobs(env("GH_TOKEN"), env("PUBLIC_REPO"), run, attempt)
    failed = [name for name, result in jobs if result != "success"]
    ok = bool(jobs) and not failed

    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a") as out:
            out.write(f"## FileToss {kind()}\n\n{summary_table(jobs)}\n\n")
            if not ok:
                out.write("Logs of failed checks are sent to the private repository.\n")

    description = (f"All {len(jobs)} checks passed" if ok
                   else f"{len(failed)} of {len(jobs)} checks failed" if jobs else "No checks ran")
    set_status(token, sha, "success" if ok else "failure", description, url)
    print(f"Commit status: {description}.")
    if ok:
        return

    logs = []
    log_dir = Path(env("LOG_DIR"))
    if log_dir.is_dir():
        for path in sorted(log_dir.glob("*.log")):
            logs.append((path.stem, path.read_text(encoding="utf-8", errors="replace")))
    parts, omitted = log_parts(logs)
    source = f"PR #{pr}" if pr else where
    header = "\n".join([
        f"### FileToss {kind()} failed · {source}",
        "",
        f"Commit `{sha}` · [public run {run}, attempt {attempt}]({url})",
        "",
        summary_table(jobs),
        "",
        f"Logs for {len(logs)} failed check(s) follow in {len(parts)} comment(s)." if parts
        else "No logs were received. Open the public run to see which step failed.",
    ] + ([f"\n{omitted}"] if omitted else []))

    if pr:
        number = int(pr)
    else:
        title = f"[CI] {kind()} failed · {where} · {sha[:7]} · run {run}"
        body = f"{kind()} failed on {where} at `{sha}`. [Public run]({url}). Logs are in the comments.\n\n{marker(run)}"
        number = find_or_open_issue(token, run, title, body)

    comments = [header] + [f"**Log {i} of {len(parts)}**\n\n{p}" for i, p in enumerate(parts, 1)]
    done = posted_parts(token, number, run, attempt)
    sent = 0
    for i, body in enumerate(comments):
        if i in done:
            continue
        call("POST", f"/repos/{SOURCE}/issues/{number}/comments", token,
             {"body": f"{body}\n\n{marker(run, attempt, i)}"})
        sent += 1
    target = "the PR" if pr else "an Issue labelled ci-failed"
    print(f"Posted {sent} comment(s) to {target} in the private repository ({len(done)} already there).")


if __name__ == "__main__":
    mode = {"pending": pending, "final": final}.get(sys.argv[1] if len(sys.argv) == 2 else "")
    if mode is None:
        sys.exit(__doc__)
    try:
        mode()
    except HttpError as error:
        sys.exit(f"::error::{error}")
