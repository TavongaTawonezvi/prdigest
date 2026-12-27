"""Config loading and repo resolution.

The resolution rule (include / deny / globs) is the contract we agreed on:

  1. include non-empty  -> candidate set is exactly those (glob-expanded);
     the org-wide discovery query is skipped.
     include empty       -> candidates are all repos with merged PRs in window.
  2. subtract `deny` from the candidate set.
  3. deny wins when a repo matches both.

Single-repo mode is just this with include == [that one repo].
"""

import datetime
import fnmatch
import json
import subprocess
import time

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

DEFAULTS = {
    "org": None,
    "window_days": 7,
    "repos": {"include": [], "deny": []},
    "model": "claude",
    "output": "stdout",
    "diffs": True,
    "diff_max_chars": 20000,
}


def load_config(path):
    if yaml is None:
        raise RuntimeError("PyYAML is required for config mode: pip install pyyaml")
    with open(path) as fh:
        raw = yaml.safe_load(fh) or {}
    cfg = {**DEFAULTS, **raw}
    cfg["repos"] = {**DEFAULTS["repos"], **(raw.get("repos") or {})}
    return cfg


def _has_glob(pattern):
    return any(ch in pattern for ch in "*?[")


def _short(name):
    """Normalise OWNER/NAME -> NAME so include/deny tolerate either form."""
    return name.split("/", 1)[1] if "/" in name else name


def _match(name, pattern):
    return fnmatch.fnmatch(name, _short(pattern))


def discover_active_repos(org, window_days, limit=500):
    """Repos in `org` with at least one PR merged inside the window.

    Silent-this-week repos are simply absent, which is what we want.
    """
    since = (datetime.date.today() - datetime.timedelta(days=window_days)).isoformat()
    cmd = ["gh", "search", "prs", "--owner", org, "--merged",
           "--merged-at", f">={since}", "--json", "repository", "--limit", str(limit)]
    out, last = None, ""
    for i in range(3):
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode == 0:
            out = res.stdout
            break
        last = res.stderr.strip()
        if i < 2:
            time.sleep(3 * (i + 1))
    if out is None:
        raise RuntimeError(f"gh search prs failed after 3 attempts: {last}")
    names = set()
    for row in json.loads(out or "[]"):
        repo = row.get("repository") or {}
        nm = repo.get("name") or repo.get("nameWithOwner", "").split("/")[-1]
        if nm:
            names.add(nm)
    return sorted(names)


def resolve_repos(include, deny, active_repos):
    """Apply the include/deny/glob rule. Returns sorted short repo names."""
    active = [_short(r) for r in active_repos]

    if include:
        candidates = set()
        for pat in include:
            matched = [r for r in active if _match(r, pat)]
            if matched:
                candidates.update(matched)
            elif not _has_glob(pat):
                # A literal name is honoured even if it was silent this window;
                # it will just yield an empty section downstream.
                candidates.add(_short(pat))
    else:
        candidates = set(active)

    deny_norm = deny or []
    kept = {r for r in candidates if not any(_match(r, d) for d in deny_norm)}
    return sorted(kept)
