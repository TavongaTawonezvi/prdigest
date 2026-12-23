"""Synthesize stage — the ONLY model-aware code in the pipeline.

Everything above (gather) and below (render) is model-free. Swapping the
backend is a one-line change here plus env vars, which is what keeps the
tool portable: the value lives in the prompt + the gathered structure,
not in any single provider.
"""

import json
import os
import subprocess
import urllib.request


def load_prompt(path):
    with open(path) as fh:
        return fh.read()


def build_repo_prompt(template, bundle):
    """Turn a gathered bundle into a compact, structured brief and splice it
    into the prompt template at {{BRIEF}}."""
    prs = bundle["prs"]
    sig = bundle["signals"]
    out = [
        f"REPO: {bundle['repo']}",
        f"WINDOW: last {bundle['window_days']} days",
        f"MERGED PRS: {len(prs)}",
        "",
        "## Pre-computed signals (deterministic, trust these)",
        "Top churn areas (dir : lines changed): "
        + (", ".join(f"{a}:{n}" for a, n in sig["top_areas"]) or "n/a"),
        "Top churn files: "
        + (", ".join(f"{p}:{n}" for p, n in sig["top_files"]) or "n/a"),
    ]
    if sig["dep_changes"]:
        out.append("Dependency-manifest changes: "
                   + ", ".join(f"#{n} {p}" for n, p in sig["dep_changes"]))
    if sig["migrations"]:
        out.append("Migration / schema paths touched: "
                   + ", ".join(f"#{n} {p}" for n, p in sig["migrations"]))

    out += ["", "## Merged PRs"]
    for pr in prs:
        author = (pr.get("author") or {}).get("login", "?")
        labels = ", ".join(l.get("name", "") for l in (pr.get("labels") or [])) or "none"
        out.append(f"### #{pr['number']} {pr['title']}  (by {author}; labels: {labels})")
        body = (pr.get("body") or "").strip()
        if body:
            out.append(body[:600])
        diff = pr.get("diff", "")
        if diff:
            out += ["DIFF (may be truncated):", diff]
        out.append("")

    return template.replace("{{BRIEF}}", "\n".join(out))


def summarize(prompt, model="claude", timeout=600):
    """Dispatch on model. 'claude' uses the local Claude Code CLI; anything
    else goes to an OpenAI-compatible endpoint (LLM_BASE_URL / LLM_API_KEY)."""
    if model == "claude":
        return _summarize_claude(prompt, timeout)
    return _summarize_openai_compat(prompt, model, timeout)


def _summarize_claude(prompt, timeout):
    # Prompt goes via stdin, not argv: a busy week's brief (many diffs) easily
    # exceeds Linux's ~128 KB single-argument limit and would fail as an argv string.
    try:
        res = subprocess.run(
            ["claude", "-p"], input=prompt,
            capture_output=True, text=True, timeout=timeout,
        )
    except FileNotFoundError:
        raise RuntimeError(
            "the 'claude' CLI isn't on your PATH. Install Claude Code "
            "(curl -fsSL https://claude.ai/install.sh | bash), open a new shell, and "
            "confirm with 'claude --version' — or run with --model <id> plus "
            "LLM_API_KEY to use another provider instead."
        )
    if res.returncode != 0:
        raise RuntimeError(f"claude -p failed: {res.stderr.strip()}")
    return res.stdout.strip()


def _summarize_openai_compat(prompt, model, timeout):
    base = os.environ.get("LLM_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    key = os.environ.get("LLM_API_KEY") or os.environ.get("OPENAI_API_KEY")
    if not key:
        raise RuntimeError(f"model '{model}' needs LLM_API_KEY (and optionally LLM_BASE_URL)")
    payload = json.dumps({
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.2,
    }).encode()
    req = urllib.request.Request(
        f"{base}/chat/completions",
        data=payload,
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read())
    return data["choices"][0]["message"]["content"].strip()
