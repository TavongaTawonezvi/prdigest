# PR Digest — cli/cli

_Last 7 days · generated 2026-12-23_

## TL;DR
Most of this week's code went into making `gh skill install` faster: #15365 alone adds a ~1.5k-line GraphQL blob-fetching layer, and the skills area accounts for roughly 85% of all churn. The change most people will feel is #15108: `gh auth login` now asks for expiring, auto-refreshed tokens by default. The old `--expiring` flag is deprecated and no longer does anything. Smaller items: `gh event` picks up a new event type and a proper error for the subscription limit, the repo moves to Go 1.27.5, and the issue-triage bot gets a `new-arch` label.

## Themes

**`gh skill install` now fetches files in bulk instead of one request at a time.** The new file `internal/skills/discovery/graphql.go` fetches skill files as batched GraphQL `Blob.text` queries. Each batch holds at most 80 blobs or about 768 KiB. Large blobs (over 450 KiB) and files with known binary extensions go straight to REST, and both paths run up to 16 requests in parallel. A new `BlobCache` keeps fetched files, verified by their SHA-1, so each file is downloaded once across discovery, description loading and installing to several agent hosts. It holds up to 16 MiB in memory and can optionally overflow into a temp directory. A `byteBudget` limits how much data is in flight at once. Discovery changed too: the recursive repository tree is fetched once (`FetchRecursiveTree`, which now takes a context), and with `DiscoverOptions{IncludeFiles: true}` each `Skill` comes back with its full `Files` list, so installers no longer request each skill's subtree separately. The installer and lockfile changes appear to build on this, but those parts of the diff were cut off. Separately, #15389 adds the **Tirion** agent host (user-scope skills go to `~/.tirion/user/skills`; project scope uses the shared `.agents/skills`). (#15365, #15389)

**Expiring tokens are now the default for `gh auth login`.** The `expiring_credentials` config default changes from `disabled` to `enabled`. A new `--no-expiring` flag opts out. `--expiring` still parses but prints a deprecation warning and has no effect. The tip that used to suggest `--expiring` after login is gone. If the host doesn't issue an expiring token, login now prints `! Host did not issue an expiring refreshable token` and continues with a normal token. A related fix: `gh auth login` now recognises its own credential helper when it was configured by hand as an absolute path without the leading `!` (e.g. `/usr/bin/gh auth git-credential`), so it no longer warns those users and offers to replace a working setup. (#15108, #15407)

**`gh event` keeps up with the Events API.** `com.github.pull_request.comment.created.v1` is added to `shared.EventTypes`, which feeds help text, shell completion and the agent skill docs. Review comments are not included. On a 422, the client now looks for the `{"resource":"EventSubscription","code":"limit_exceeded"}` error item and returns a new `ErrSubscriptionLimitReached`. Without that item it falls back to the old guess (`ErrSubscriptionLimit`), so it still works against API versions that don't send it. (#15371, #15377)

**Toolchain and triage automation.** Go goes to 1.27.5 (the `go` directive in `go.mod` stays at 1.27.3), with golangci-lint v2.16.0 and govulncheck v1.11.0. The issue-triage agent can now apply `new-arch` to requests for a new OS or CPU architecture. The label only sorts issues; it doesn't mean the target will be supported. (#15367, #15425)

## Worth knowing
- **Behaviour change: `--expiring=false` is now silently ignored** (#15108). Scripts that used it to get a non-expiring token will now get an expiring one, plus a deprecation warning on stderr. Use `--no-expiring` or set `expiring_credentials: disabled`. If you use expiring tokens for git, git ≥ 2.46 is recommended; older git credential caches may store and reuse an expired token.
- **New config default:** `expiring_credentials` is now `enabled` (#15108).
- **New exported API in `internal/skills/discovery`:** `RecursiveTree`, `FetchRecursiveTree`, `DiscoverSkillsFromTree`, `BlobCache`, plus the `Skill.BlobSize` and `Skill.Files` fields. `FetchDescriptionsConcurrent` is now a thin wrapper around `FetchDescriptionsWithCache`. Local discovery now skips `.git/` directories (#15365).
- **New error sentinel:** `client.ErrSubscriptionLimitReached`. Anything matching on `ErrSubscriptionLimit` should check both; `shared.SubscriptionLimitError` already does (#15377).
- **Dependencies:** bubbletea 2.3.0 brings in new indirect dependencies (`charm.land/cvt`, `bits-and-blooms/bitset`) (#15339). `x/crypto` 0.62.0 lowers the priority of the X25519 and P-256 SSH key exchanges, which matters if you work on SSH-based code paths (#15418). mimetype 1.4.17 makes its JSON detection stricter (#15419).

## Hotspots
- **`internal/skills/discovery`**: about 2.9k lines this week, mostly the new `graphql.go` and its test. Read it before touching skill install or discovery; the concurrency and caching are not trivial.
- **`pkg/cmd/skills/install` + `internal/skills/installer`**: about 1.4k lines across #15365 and #15389. Part of the diff was cut off in the brief, so check the code itself.
- **`pkg/cmd/auth/login`**: small in line count, but a big behaviour change. Re-read the flag precedence if you maintain auth code or scripts.

## Open questions / direction
- **Skills is where the effort is going.** Both feature PRs from BagToad are about `gh skill`: performance and agent coverage. The registry keeps growing one agent host at a time. The new GraphQL/cache layer is a big jump in complexity for one command; it's unclear whether other commands that fetch blobs will reuse it or whether it stays specific to skills.
- **Expiring credentials have gone from opt-in to the default.** The deprecated `--expiring` flag looks set for removal eventually. GHES older than 3.23 still gets non-expiring tokens, so watch for support issues there and from users on older git.
- **`gh event` is following an API that's still in preview.** These are small, steady additions: new event types and machine-readable error codes. Expect more of these as the API grows.
