# prdigest

A weekly **PR synthesis digest**. It reads the pull requests merged in your repo
(or across a whole org) over the last week and writes a short brief that answers
one question: *where did the codebase move, and what do I now need to understand?*

Your releases channel is a **log** — it tells you a change happened. `prdigest` is
**synthesis**: it clusters the week into themes, flags the structural changes that
shift your mental model, points at the files that churned most, and gives an honest
read of where things seem to be heading. If the output could have been produced by a
webhook reading commit metadata, it's doing nothing — the whole point is the
synthesis.

The model is a **swappable backend** behind a model-free pipeline. The value lives in
the prompt and the gathered structure, not in any single provider, so it defaults to
Claude but runs against any OpenAI-compatible model.

## Example output

`prdigest` run on a real public repo — [`cli/cli`](https://github.com/cli/cli), one
week, no setup beyond `gh auth`:

> **TL;DR** — Most of this week's code went into making `gh skill install` faster:
> #15365 alone adds a ~1.5k-line GraphQL blob-fetching layer, and the skills area is
> ~85% of all churn. The change most people will feel is #15108: `gh auth login` now
> asks for expiring, auto-refreshed tokens by default.

> **Themes**
> - **`gh skill install` fetches files in bulk** — batched GraphQL `Blob.text` queries,
>   up to 16 in parallel, behind a SHA-verified `BlobCache` (#15365, #15389)
> - **Expiring tokens are now the default for `gh auth login`** — `--expiring`
>   deprecated and ignored; `--no-expiring` to opt out (#15108)
> - **`gh event` keeps up with the Events API** — new event type + a machine-readable
>   subscription-limit error (#15371, #15377)

> **Worth knowing** — behaviour change: `--expiring=false` is now silently ignored;
> new exported API in `internal/skills/discovery`; bubbletea 2.3.0 pulls in new
> indirect deps.

A releases log couldn't tell you *why* skills churned 85% of the week, or that an auth
default quietly flipped. **Read the full digest → [`examples/sample-digest.md`](examples/sample-digest.md).**

## How it works

```
gather (pure gh)  ──▶  synthesize (the only model call)  ──▶  render (markdown)
   │                        ▲
   └ pre-computed signals ──┘   churn hotspots · dependency changes · migrations
```

The gather stage computes deterministic signals with `git`/`gh` (so the model never
guesses what a lockfile is or counts lines), then hands the model a structured brief.
Only the synthesize stage knows about a model; swap it with one env var.

## Requirements

- [GitHub CLI](https://cli.github.com/) (`gh`), authenticated: `gh auth login`
- For the default model: the [Claude Code](https://docs.claude.com/en/docs/claude-code) CLI (`claude`) on your PATH
- Python 3.9+ (only `PyYAML`, and only for org/config mode — single-repo mode has no deps)

## Quickstart — single repo

```bash
python -m prdigest --repo your-org/your-repo --since 7d
python -m prdigest --repo your-org/your-repo --since 14d -o digest.md
python -m prdigest --repo your-org/your-repo --no-diffs      # faster, coarser
python -m prdigest --repo your-org/your-repo --quiet         # no progress on stderr
```

As it runs it prints progress milestones to stderr (gather → synthesize → render), so
the digest on stdout (or in `--output`) stays clean. `--quiet` turns them off.

### Use a different model

```bash
export LLM_API_KEY=sk-...            # and LLM_BASE_URL if not OpenAI
python -m prdigest --repo your-org/your-repo --model gpt-5
```

## Org mode

Track a whole org (or a chosen subset of its repos) with a config file:

```bash
pip install -r requirements.txt      # PyYAML
cp config.example.yml config.yml     # then edit config.yml (it is gitignored)
python -m prdigest --config config.yml
```

`config.yml` controls which repos are in scope. Repo selection rule:

1. `include` non-empty → exactly those repos (globs expanded); org discovery is skipped.
   Empty → every repo with merged PRs in the window.
2. `deny` is subtracted from that set.
3. A repo matching **both** is excluded — **deny wins**.

So `include: [api, web]` tracks just those two without listing everything else in
`deny`; or leave `include` empty and prune noise with `deny: ["*-sandbox"]`. Globs
(`your-org-*`, `*-service`) work in both. A single repo is just `include` with one
entry.

> **Note:** `config.yml` is gitignored on purpose — your real org and repo list stay
> private and never get committed. Only `config.example.yml` ships in the repo.

## Tuning the output

The synthesis prompt lives in [`prompts/repo_digest.md`](prompts/repo_digest.md). That
file is the actual asset — it decides what gets clustered, what gets flagged, and what
gets ignored. Edit it to match how your team thinks about its codebase. Everything else
is plumbing.

## Scheduling it (optional)

To run it weekly, wrap it in a scheduled job (e.g. a GitHub Action on a cron) that runs
the pipeline headless and writes/posts the digest somewhere your team reads. Keep any
model API key and tokens in secrets, never in the repo.

**Privacy:** org mode reads every in-scope repo and sends diffs to a model API. That's
normal for internal tooling, but it's a wider blast radius than one repo — get sign-off
from whoever owns security before running it unattended on a schedule, and don't publish
the digests it produces if they describe private code.

## Layout

```
prdigest/
  config.py       repo resolution (include/deny/globs) + org discovery
  gather.py       gh-driven PR fetch + deterministic signals   (no model)
  synthesize.py   the model seam — the only model-aware code
  render.py       markdown out                                 (no model)
  cli.py          entry point
prompts/
  repo_digest.md  the synthesis prompt — the core asset
examples/
  sample-digest.md  a real run against cli/cli
config.example.yml  copy to config.yml (gitignored) and edit
```

## License

MIT — see [LICENSE](LICENSE).
