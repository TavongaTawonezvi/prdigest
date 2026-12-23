"""Gather stage — pure `gh`, no model.

Pulls the window's merged PRs and computes cheap, deterministic signals
(churn, dependency-manifest changes, migration/schema touches) that get
handed to the model as pre-computed structure. The model never has to
count lines or guess what a lockfile is; it reasons over facts.
"""

import datetime
import json
import subprocess
from collections import defaultdict

DEP_FILES = {
    "package.json", "package-lock.json", "yarn.lock", "pnpm-lock.yaml",
    "pom.xml", "build.gradle", "build.gradle.kts",
    "requirements.txt", "poetry.lock", "Pipfile.lock",
    "go.mod", "go.sum", "Cargo.toml", "Cargo.lock",
    "Gemfile", "Gemfile.lock", "composer.json", "composer.lock",
}

MIGRATION_HINTS = (
    "migration", "migrations", "db/migrate", "flyway", "liquibase", "alembic",
)


def _run(cmd):
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"command failed: {' '.join(cmd)}\n{res.stderr.strip()}")
    return res.stdout


def _since(window_days):
    return (datetime.date.today() - datetime.timedelta(days=window_days)).isoformat()


def list_merged_prs(repo, window_days, limit=200):
    out = _run([
        "gh", "pr", "list", "--repo", repo, "--state", "merged",
        "--search", f"merged:>={_since(window_days)}",
        "--json", "number,title,author,mergedAt,url,body,labels,files,additions,deletions",
        "--limit", str(limit),
    ])
    return json.loads(out)


def fetch_diff(repo, number, max_chars=20000):
    try:
        diff = _run(["gh", "pr", "diff", str(number), "--repo", repo])
    except RuntimeError:
        return ""  # diff unavailable (e.g. too large / gone) — not fatal
    if len(diff) > max_chars:
        diff = diff[:max_chars] + f"\n... [diff truncated at {max_chars} chars]"
    return diff


def compute_signals(prs):
    churn = defaultdict(int)       # path -> lines changed
    area_churn = defaultdict(int)  # top-level dir -> lines changed
    dep_changes, migrations = [], []

    for pr in prs:
        for f in pr.get("files") or []:
            path = f.get("path", "")
            if not path:
                continue
            lines = (f.get("additions") or 0) + (f.get("deletions") or 0)
            churn[path] += lines
            top = path.split("/", 1)[0] if "/" in path else path
            area_churn[top] += lines
            if path.rsplit("/", 1)[-1] in DEP_FILES:
                dep_changes.append((pr["number"], path))
            low = path.lower()
            if any(h in low for h in MIGRATION_HINTS):
                migrations.append((pr["number"], path))

    return {
        "top_files": sorted(churn.items(), key=lambda x: -x[1])[:10],
        "top_areas": sorted(area_churn.items(), key=lambda x: -x[1])[:8],
        "dep_changes": dep_changes,
        "migrations": migrations,
    }


def gather_repo(repo, window_days, with_diffs=True, diff_max_chars=20000, emit=None):
    def _e(msg, **kw):
        if emit:
            emit(msg, **kw)

    prs = list_merged_prs(repo, window_days)
    _e(f"{len(prs)} merged PRs in the last {window_days} days")
    if with_diffs and prs:
        n = len(prs)
        for i, pr in enumerate(prs, 1):
            pr["diff"] = fetch_diff(repo, pr["number"], diff_max_chars)
            _e(f"fetching diffs... {i}/{n}", inplace=True)
        _e(f"fetched {n} diffs")
    return {
        "repo": repo,
        "window_days": window_days,
        "prs": prs,
        "signals": compute_signals(prs),
    }
