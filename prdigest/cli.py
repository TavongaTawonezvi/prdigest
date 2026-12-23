"""CLI entry point.

  prdigest --repo your-org/your-repo --since 7d      # Phase 1: single repo
  prdigest --config config.yml                        # Phase 2: org (map only, for now)

Single-repo mode and config mode share one pipeline: a single repo is just
the resolved list with one entry.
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


def _digest_one_repo(repo, window_days, model, with_diffs, diff_max_chars):
    bundle = gathermod.gather_repo(repo, window_days, with_diffs, diff_max_chars)
    if not bundle["prs"]:
        return f"## {repo}\n\n_No PRs merged in the last {window_days} days._"
    template = synthmod.load_prompt(os.path.abspath(PROMPT_PATH))
    prompt = synthmod.build_repo_prompt(template, bundle)
    body = synthmod.summarize(prompt, model=model)
    return rendermod.render_repo_digest(repo, body, window_days)


def main(argv=None):
    p = argparse.ArgumentParser(prog="prdigest", description="Weekly PR synthesis digest.")
    p.add_argument("--repo", help="OWNER/NAME — single-repo mode (Phase 1)")
    p.add_argument("--config", help="path to config.yml — org mode (Phase 2)")
    p.add_argument("--since", default="7d", help="window, e.g. 7d or 14d (default 7d)")
    p.add_argument("--model", help="model override (default: config's, else 'claude')")
    p.add_argument("--no-diffs", action="store_true", help="skip per-PR diffs (faster, coarser)")
    p.add_argument("-o", "--output", help="write to file instead of stdout")
    args = p.parse_args(argv)

    if not args.repo and not args.config:
        p.error("provide --repo (Phase 1) or --config (Phase 2)")

    window = _parse_window(args.since)
    with_diffs = not args.no_diffs

    if args.repo:
        out = _digest_one_repo(args.repo, window, args.model or "claude", with_diffs, 20000)
    else:
        cfg = cfgmod.load_config(args.config)
        if args.since == "7d":            # CLI --since not given -> take config window
            window = cfg["window_days"]
        model = args.model or cfg.get("model", "claude")
        with_diffs = cfg.get("diffs", True) and with_diffs
        active = cfgmod.discover_active_repos(cfg["org"], window)
        repos = cfgmod.resolve_repos(cfg["repos"]["include"], cfg["repos"]["deny"], active)
        if not repos:
            out = "_No active repos matched after include/deny resolution._"
        else:
            # Phase 1 boundary: per-repo digests, concatenated.
            # Phase 2 adds the reduce pass -> one sectioned org digest.
            parts = [
                _digest_one_repo(f"{cfg['org']}/{r}", window, model,
                                 with_diffs, cfg["diff_max_chars"])
                for r in repos
            ]
            out = "\n\n---\n\n".join(parts)

    if args.output:
        with open(args.output, "w") as fh:
            fh.write(out)
        print(f"wrote {args.output}", file=sys.stderr)
    else:
        print(out)


if __name__ == "__main__":
    main()
