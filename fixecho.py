"""Compare mentions before, at and after one change. Read committed text only."""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import os
from pathlib import PurePosixPath
import re
import subprocess
import sys
import unicodedata


def git(repo, *args):
    cmd = ["git", "--no-pager", "--no-replace-objects", "--literal-pathspecs",
           "-C", repo, "-c", "log.showSignature=false", "-c", "core.quotePath=false", *args]
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_ALLOW_PROTOCOL="", GIT_OPTIONAL_LOCKS="0", GIT_TERMINAL_PROMPT="0", GIT_NO_LAZY_FETCH="1")
    proc = subprocess.run(cmd, capture_output=True, env=env)
    if proc.returncode:
        raise ValueError(proc.stderr.decode(errors="replace").strip() or "Git command failed")
    return proc.stdout.decode("utf-8", errors="strict")


def clean(text):
    return " ".join("".join(c if c.isprintable() else " " for c in text).split())


def search_text(text):
    return unicodedata.normalize("NFC", clean(text))


@dataclass(frozen=True)
class Hit:
    index: int
    file: str
    line: int
    text: str
    start: int


def additions(repo, tip, path, pattern, order):
    # One literal path per request. Never follow a rename to another document.
    name = PurePosixPath(path)
    if (name.is_absolute() or ".." in name.parts or str(name) != path
            or any(c in path for c in '"\\')
            or name.suffix.lower() not in {".md", ".txt"} or clean(path) != path):
        raise ValueError(f"Expected an exact, relative Markdown or text path: {path!r}")
    trace = git(repo, "log", "--first-parent", "--diff-merges=first-parent", "--root",
                "--no-renames", "--no-prefix", "--no-color", "--no-relative", "--no-notes", "--no-decorate",
                "--no-ext-diff", "--no-textconv", "--format=%x00%H", "-U0",
                tip, "--", path)
    if not trace:
        raise ValueError(f"No committed history for {path}")
    for patch in trace.split("\x00")[1:]:
        rev, _, body = patch.partition("\n")
        line_no = None
        for line in body.split("\n"):
            if line.startswith("diff --git "):
                if line != f"diff --git {path} {path}":
                    raise ValueError(f"{path} did not resolve to one exact file")
                line_no = None
            elif line.startswith("Binary files "):
                raise ValueError(f"Binary history in {path}; choose a text document")
            elif line.startswith("@@ "):
                line_no = int(re.search(r"\+(\d+)", line)[1])
            elif line_no is not None and line.startswith(("+", " ")):
                if line.startswith("+"):
                    value = search_text(line[1:])
                    match = pattern.search(value)
                    if match:
                        yield Hit(order[rev], path, line_no, value, match.start())
                line_no += 1


def excerpt(hit, width=96):
    left = min(max(0, hit.start - 32), max(0, len(hit.text) - width))
    return ("…" if left else "") + hit.text[left:left+width] + (
        "…" if left + width < len(hit.text) else "")


def resolve_change(repo, change):
    if change is None:
        return None
    if not re.fullmatch(r"[0-9a-fA-F]{4,64}", change):
        raise ValueError("Use a commit hash, e.g. git rev-parse --short HEAD")
    # Ordinary revision parsing can prefer a branch named like a short hash.
    matches = git(repo, "rev-parse", "--disambiguate=" + change).splitlines()
    if not matches:
        raise ValueError("Unknown commit hash; check --at against git log --first-parent")
    if len(matches) > 1:
        raise ValueError("Ambiguous commit hash; use a longer prefix for --at")
    return matches[0]


def choose_rows(by_commit, label, limit):
    # Latest first, then the earliest for a spread, then back through recent history.
    commits = list(reversed(by_commit.values()))
    if label != "Before" and len(commits) > 1:
        commits.insert(1, commits.pop())

    def candidates():
        for rows in commits:
            rows.sort(key=lambda pair: pair[1])
            yield rows[0]
        for rows in reversed(by_commit.values()):
            yield from rows[1:]

    # Ignore digit runs only to break selection ties. IDs remain part of the
    # evidence and two different numbers never count as a repeated line.
    def wording(hit):
        return tuple(re.split(r"\d+", hit.text))

    texts, files, wordings = set(), set(), set()

    def priority(pair):
        hit, _ = pair
        return hit.text not in texts, hit.file not in files, wording(hit) not in wordings

    # At most ten picks. max keeps the original commit preference on ties.
    pool = list(candidates())
    chosen = []
    while pool and len(chosen) < limit:
        pair = max(pool, key=priority)
        pool.remove(pair)
        chosen.append(pair)
        hit, _ = pair
        texts.add(hit.text)
        files.add(hit.file)
        wordings.add(wording(hit))
    return chosen


def compare(repo, change, terms, files, limit=None):
    if limit is None:
        limit = 2 if change else 3
    if not 1 <= limit <= 10:
        raise ValueError("--limit must be 1–10")
    terms = [search_text(term) for term in terms]
    if not terms or not all(terms):
        raise ValueError("Supply non-empty search terms")
    if git(repo, "rev-parse", "--show-prefix").strip():
        raise ValueError("Point --repo at the repository root")
    if git(repo, "rev-parse", "--is-shallow-repository").strip() != "false":
        raise ValueError("Shallow history: use a complete local clone")
    target = resolve_change(repo, change)
    log = git(repo, "log", "--first-parent", "--no-notes", "--no-decorate",
              "--format=%H %cs", "HEAD").splitlines()
    revs, dates = zip(*(r.split() for r in reversed(log)))
    order = {rev: i for i, rev in enumerate(revs)}
    if target and target not in order:
        raise ValueError("--at must be a commit on HEAD's first-parent history; "
                         "for a side branch use the merge commit")
    pos = order.get(target)
    regex = re.compile("|".join(map(re.escape, terms)), re.I)
    hits = [hit for path in dict.fromkeys(files)
            for hit in additions(repo, revs[-1], path, regex, order)]

    # Count repeated lines separately so a copied changelog is not new evidence.
    labels = ("Before", "Change", "After") if target else ("Timeline",)
    groups = {label: [] for label in labels}
    seen = set()
    for hit in sorted(hits, key=lambda h: h.index):
        label = "Timeline"
        if pos is not None:
            label = "Before" if hit.index < pos else "After" if hit.index > pos else "Change"
        groups[label].append((hit, hit.text in seen))
        seen.add(hit.text)

    lines = [f"HEAD {revs[-1][:10]} · first-parent"]
    if target:
        lines[0] += f" · change {target[:10]} ({dates[pos]})"
    for label, rows in groups.items():
        by_commit = {}
        for h, repeat in rows:
            by_commit.setdefault(h.index, []).append((h, repeat))
        chosen = choose_rows(by_commit, label, limit)
        lines.append(f"{label}: commits {len(by_commit)} · matches {len(rows)}"
                     f" · repeated {sum(r for _, r in rows)} · showing {len(chosen)}")
        for h, repeated in sorted(chosen, key=lambda item: item[0].index):
            mark = "[repeat] " if repeated else ""
            lines.append(f"  {dates[h.index]} {revs[h.index][:10]}:{h.file}:{h.line}  {mark}{excerpt(h)}")
    lines.append("Mentions only. A later match does not prove recurrence. Silence does not prove a fix.")
    return "\n".join(lines)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--at", dest="change", help="compare around a first-parent commit hash")
    p.add_argument("terms", nargs="+", help="literal alternatives, case-insensitive")
    p.add_argument("--repo", default=".", help="local repository root")
    p.add_argument("-f", "--file", action="append", help="tracked document; repeat for more")
    p.add_argument("--limit", type=int, help="excerpts per period, 1–10 (default 2, or 3 without --at)")
    args = p.parse_args()
    try:
        print(compare(args.repo, args.change, args.terms,
                      args.file or ["CHANGELOG.md"], args.limit))
    except (ValueError, OSError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
