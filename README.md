# Fix Echo

[简体中文](README.zh-CN.md) · [Token benchmark](#token-benchmark)

**“Didn’t we already fix those duplicate reminders?”**

The first report came from a customer who got two reminders for one booking after reconnecting. About a month after the fix, another report came in. This time, the last line stood out.

> I got two reminders after rescheduling. Both showed the new time. I was online throughout.

Now there’s a reason to check the rescheduling code first.

If you keep feedback and release notes in Git, Fix Echo lets you compare what people reported before and after a fix. Give it the commit, the files to search and a phrase. Each match includes a commit, filename and line number, so you can read the full message even after it’s gone from the inbox.

## Try it

Run this in the unpacked directory with Python 3.10+ and Git 2.39+. No packages to install.

```sh
python3 demo.py
```

The demo builds a fictional booking system's Git history in a temporary directory, runs real queries and removes the sample when done.

1. Search the changelog for `reminder`. A customer received two reminders after reconnecting. The next entry records a fix to deduplicate sends by booking ID. Its commit hash appears just before the filename.
2. Pass that hash to `--at` and search for the same word across the changelog, weekly reports and inbox. The default view shows two of the 16 later matches.

   ```text
   After: commits 16 · matches 16 · repeated 0 · showing 2
   ```

   Look for week 15 and the letter about rescheduling.
3. Open the old inbox with `git show`. The next line says both reminders showed the new time and the customer stayed online. That gives you a different action to investigate. The cause is still unknown.

To explore, run `python3 demo.py --keep`. It creates `./fixecho-demo` and stops if that name already exists. Rerun any printed command without the leading `$`.

## Search your own repository

You only need `fixecho.py`. Run from the repository root or pass its location with `--repo`. Adjust the script path, terms and files to suit your project.

```sh
# Search CHANGELOG.md and copy the hash of the fix
python3 /path/to/fixecho.py "reminder" "sent twice"

# Replace abc1234 with that hash. The -f list replaces the default file
python3 /path/to/fixecho.py --at abc1234 "reminder" "sent twice" \
  -f CHANGELOG.md -f weekly.md -f inbox.txt
```

- Any literal term can match. Quote phrases containing spaces. Searches cover added or edited lines in the named UTF-8 `.md` and `.txt` files. Uncommitted changes and deletions are ignored. Include old paths explicitly for renamed files.
- Order follows the first-parent history of `HEAD`. Side branch changes appear at the merge. Use a full commit hash or a unique hexadecimal prefix of at least four characters for `--at`. Check `git log --first-parent` if unsure.
- `abc1234567:inbox.txt:2` points to line 2 at that revision. Read the original with `git show abc1234567:inbox.txt`. Dates are committer dates. Excerpts contain up to 96 characters plus ellipses and the source location.

## How excerpts are picked

By default you get three timeline excerpts or two per period with `--at` (`Before`, `Change`, `After`). Set `--limit` from 1 to 10.

- `commits` counts matching commits. `matches` counts added lines, once per line even if several terms match. `showing` counts the excerpts displayed.
- `repeated` and `[repeat]` track full lines seen earlier across all periods. Both search and comparison trim and collapse whitespace and normalize Unicode to NFC. Search ignores case. Repeat detection preserves case and numbers. Weeks 1 and 15 count separately.
- Each period starts with the newest match. Further picks favor unseen full lines, then new source files, then different wording. Lines differing only in digits share a wording for that last tie-break. Ties favor different commits, most recent first in `Before` and both ends elsewhere. Results appear in commit order.

The tool can't tell which message matters most. With many sources or different phrasing, try fewer files, a phrase from the letter or a larger limit. A later mention doesn't prove recurrence. Silence doesn't prove a fix.

## Token benchmark

Across 12 tasks on fictional Git histories, Codex used 179,928 tokens with Git and the changelog alone. With [Fix Echo RC1](https://github.com/HaoPan036/fix-echo/blob/v0.1.0-rc.1/fixecho.py) also available, it used 40,900 tokens, **139,028 fewer (77.3%)**. Both setups passed all 12 tasks. Codex used fewer tokens with RC1 in every pair.

| Weekly reports | Git + changelog | Same tools + RC1 | Change |
|---:|---:|---:|---:|
| 15 | 15,400 | 9,504 | −38.3% |
| 30 | 19,085 | 13,232 | −30.7% |
| 75 | 54,006 | 8,964 | −83.4% |
| 180 | 91,437 | 9,200 | −89.9% |
| **Total** | **179,928** | **40,900** | **−77.3%** |

Long histories account for much of the difference. Three Git runs hit the 30,000-character command output limit. Excluding those three pairs, the remaining nine used 76,256 tokens with Git and 30,576 with RC1, **a 59.9% reduction**.

<details>
<summary>All 12 pairs and test method</summary>

| Weekly reports | Scenario | Git tokens | RC1 tokens | Git output truncated |
|---:|---|---:|---:|:---:|
| 15 | Identical reviews, new report | 3,450 | 2,615 | — |
| 15 | Numbered reviews, new report | 4,720 | 2,592 | — |
| 15 | Numbered reviews, no new report | 7,230 | 4,297 | — |
| 30 | Identical reviews, new report | 6,134 | 5,085 | — |
| 30 | Numbered reviews, new report | 6,415 | 2,601 | — |
| 30 | Numbered reviews, no new report | 6,536 | 5,546 | — |
| 75 | Identical reviews, new report | 9,614 | 2,599 | — |
| 75 | Numbered reviews, new report | 13,068 | 2,638 | — |
| 75 | Numbered reviews, no new report | 31,324 | 3,727 | Yes |
| 180 | Identical reviews, new report | 19,089 | 2,603 | — |
| 180 | Numbered reviews, new report | 24,746 | 2,815 | Yes |
| 180 | Numbered reviews, no new report | 47,602 | 3,782 | Yes |

On December 31, 2026, both setups ran each task once in fresh sessions starting from the same commit. Each history length had three tasks. Codex had to identify the fix, decide whether a new report came in and, if so, cite the commit, file and line where it first appeared. Weekly reviews of an old incident didn’t count. In cases with a new report, a later commit removed it.

Codex CLI `0.180.0-alpha.5.1` ran `gpt-6.3-astra` at low reasoning effort. Both setups had read-only Git and changelog access. Codex chose its queries and used Fix Echo in all 12 runs where available. Totals include client-reported input and output tokens, counting cached input once. The first run in each group completed after connection retries. We didn’t compare bills or elapsed time.

[Paired test protocol](https://github.com/HaoPan036/agent-handoff-eval/blob/35641c7a74b8ece8b2a4c987b8dd575f9d5e183f/docs/protocol.md#run-a-history-lookup-pair) · [Earlier prototype results](https://github.com/HaoPan036/fix-echo/blob/f8a41634ad88f035d1acd1e8430d618b6a0678d7/README.md#token-benchmark)

</details>

## Local use

Use a trusted, complete local repository. Searches are read-only and require no index or model. Time and memory grow with patch history. Check before sharing output, which may include deleted sensitive text.

Run `python3 -B -m unittest -v` for tests using temporary fictional repositories.

## License

The standalone Fix Echo package is licensed under the [MIT License](LICENSE). This license applies only to the original code, documentation and fictional examples in this package. It excludes external material, searched repositories and their excerpts.
