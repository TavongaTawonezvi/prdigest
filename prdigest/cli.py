"""CLI entry point.

  prdigest --repo your-org/your-repo --since 7d      # single repo
  prdigest --config config.yml                        # org mode

Single-repo mode and config mode share one pipeline: a single repo is just
the resolved list with one entry. Progress milestones go to stderr, so the
digest on stdout (or in --output) stays clean.
"""

import argparse
import os
import sys

from . import config as cfgmod
from . import gather as gathermod
from . import render as rendermod
from . import synthesize as synthmod

PROMPT_PATH = os.path.join(os.path.dirname(__file__), os.pardir, "prompts", "repo_digest.md")


def _parse_window(s):
    s = s.strip().lower()
    return int(s[:-1]) if s.endswith("d") else int(s)


def _progress(quiet):
    """Return emit(msg, phase=False, inplace=False) that writes milestones to
    stderr, leaving stdout clean for the digest. In-place counters only on a TTY."""
    tty = sys.stderr.isatty()

    def emit(msg, phase=False, inplace=False):
        if quiet:
            return
        if inplace:
            if tty:
                print("\r\033[K    " + msg, end="", file=sys.stderr, flush=True)
            return
        if tty:
            print("\r\033[K", end="", file=sys.stderr)  # clear any pending in-place line
        print(("==> " if phase else "    ") + msg, file=sys.stderr, flush=True)

    return emit


def _digest_one_repo(repo, window_days, model, with_diffs, diff_max_chars, emit=None):
    def _e(msg, **kw):
        if emit:
            emit(msg, **kw)

    _e(f"gather   {repo}  (last {window_days}d)", phase=True)
    bundle = gathermod.gather_repo(repo, window_days, with_diffs, diff_max_chars, emit=emit)
    if not bundle["prs"]:
        _e("nothing merged in this window")
        return f"## {repo}\n\n_No PRs merged in the last {window_days} days._"
    _e(f"synthesize   model: {model}", phase=True)
    template = synthmod.load_prompt(os.path.abspath(PROMPT_PATH))
    prompt = synthmod.build_repo_prompt(template, bundle)
    body = synthmod.summarize(prompt, model=model)
    _e("render", phase=True)
    return rendermod.render_repo_digest(repo, body, window_days)


def main(argv=None):
    p = argparse.ArgumentParser(prog="prdigest", description="Weekly PR synthesis digest.")
    p.add_argument("--repo", help="OWNER/NAME — single-repo mode")
    p.add_argument("--config", help="path to config.yml — org mode")
    p.add_argument("--since", default="7d", help="window, e.g. 7d or 14d (default 7d)")
    p.add_argument("--model", help="model override (default: config's, else 'claude')")
    p.add_argument("--no-diffs", action="store_true", help="skip per-PR diffs (faster, coarser)")
    p.add_argument("--quiet", action="store_true", help="suppress progress milestones on stderr")
    p.add_argument("-o", "--output", help="write to file instead of stdout")
    args = p.parse_args(argv)

    if not args.repo and not args.config:
        p.error("provide --repo (single repo) or --config (org mode)")

    emit = _progress(args.quiet)
    window = _parse_window(args.since)
    with_diffs = not args.no_diffs

    if args.repo:
        out = _digest_one_repo(args.repo, window, args.model or "claude", with_diffs, 20000, emit=emit)
    else:
        cfg = cfgmod.load_config(args.config)
        if args.since == "7d":            # CLI --since not given -> take config window
            window = cfg["window_days"]
        model = args.model or cfg.get("model", "claude")
        with_diffs = cfg.get("diffs", True) and with_diffs
        emit(f"discover   org: {cfg['org']}", phase=True)
        active = cfgmod.discover_active_repos(cfg["org"], window)
        repos = cfgmod.resolve_repos(cfg["repos"]["include"], cfg["repos"]["deny"], active)
        if not repos:
            out = "_No active repos matched after include/deny resolution._"
        else:
            emit(f"{len(repos)} repo(s) in scope: {', '.join(repos)}")
            parts = []
            for i, r in enumerate(repos, 1):
                emit(f"[{i}/{len(repos)}] {r}", phase=True)
                parts.append(_digest_one_repo(f"{cfg['org']}/{r}", window, model,
                                              with_diffs, cfg["diff_max_chars"], emit=emit))
            out = "\n\n---\n\n".join(parts)

    if args.output:
        parent = os.path.dirname(args.output)
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(args.output, "w") as fh:
            fh.write(out)
        emit(f"wrote {args.output}", phase=True)
    else:
        print(out)


if __name__ == "__main__":
    main()
