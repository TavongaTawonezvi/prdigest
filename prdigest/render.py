"""Render stage — pure, no model. Markdown out."""

import datetime


def render_repo_digest(repo, body, window_days):
    today = datetime.date.today().isoformat()
    header = f"# PR Digest — {repo}\n\n_Last {window_days} days · generated {today}_\n\n"
    return header + body.strip() + "\n"
