import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from fixecho import compare


class HistoryTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.repo = Path(folder.name).resolve()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
                        GIT_ALLOW_PROTOCOL="")
        self.git("init", "-q", "-b", "trunk", "--template=")
        self.git("config", "user.name", "Example")
        self.git("config", "user.email", "example@example.invalid")
        self.a = self.save("CHANGELOG.md", "Notes\nEcho: I already had a plan.\n")
        self.b = self.save("CHANGELOG.md", "Notes\nECHO: avoid restating plans.\n")
        self.c = self.save("CHANGELOG.md", "Notes\nEcho: I already had a plan.\n")

    def git(self, *args):
        return subprocess.check_output(
            ["git", *args], cwd=self.repo, env=self.env, text=True).strip()

    def save(self, name, text):
        (self.repo / name).write_text(text, encoding="utf-8")
        self.git("add", name)
        self.git("commit", "-qm", "note")
        return self.git("rev-parse", "HEAD")

    def run_cli(self, *args):
        return subprocess.check_output(
            [sys.executable, "-B", str(Path(__file__).with_name("fixecho.py").resolve()),
             "--repo", self.repo, *args], text=True)

    def test_repeated_after_change_has_a_location(self):
        text = self.run_cli("--at", self.b[:9], "echo")
        self.assertIn("Before: commits 1", text)
        self.assertIn("Change: commits 1", text)
        self.assertIn("After: commits 1 · matches 1 · repeated 1", text)
        self.assertIn(self.c[:10] + ":CHANGELOG.md:2  [repeat] Echo:", text)

    def test_copied_phrases_use_the_same_normalization_as_repeats(self):
        name = "notes.md"
        first = self.save(name, "- Retry  Café [a]\n")
        change = self.save(name, "- Resolved\n")
        last = self.save(name, "- Retry\tCafe\u0301 [a]\n")
        for phrase in ["retry  café [a]", "retry\tcafe\u0301 [a]"]:
            with self.subTest(phrase=phrase):
                text = self.run_cli("--at", change, phrase, "-f", name)
                self.assertIn("Before: commits 1 · matches 1 · repeated 0", text)
                self.assertIn("After: commits 1 · matches 1 · repeated 1", text)
                self.assertIn(first[:10] + ":notes.md:1  - Retry Café [a]", text)
                self.assertIn(last[:10] + ":notes.md:1  [repeat] - Retry Café [a]", text)
        with self.assertRaisesRegex(ValueError, "non-empty"):
            compare(self.repo, None, ["\u200b"], [name])

    def test_anchor_is_a_hash_even_if_a_branch_has_the_same_name(self):
        short = self.b[:10]
        self.git("branch", short, self.c)
        text = self.run_cli("--at", short, "echo")
        self.assertIn("change " + short, text)
        self.assertIn("After: commits 1", text)

    def test_empty_or_unknown_anchor_does_not_fall_back_to_a_timeline(self):
        for anchor in ["", "0" * 40]:
            with self.subTest(anchor=anchor), self.assertRaisesRegex(ValueError, "commit hash"):
                compare(self.repo, anchor, ["echo"], ["CHANGELOG.md"])

    def test_no_anchor_exact_file_and_dirty_worktree(self):
        name = "记录 甲.md"
        self.save(name, "新观察 [a]\n第二行 [a]\n")
        (self.repo / name).write_text("未提交 [a]", encoding="utf-8")
        with patch.dict(os.environ, GIT_DIR="does-not-exist"):
            result = self.run_cli("[a]", "-f", name)
        self.assertIn("Timeline: commits 1 · matches 2", result)
        self.assertIn(name + ":2", result)
        self.assertNotIn("未提交", result)
        self.assertNotIn("Echo:", result)

    def test_bound_and_later_amendments(self):
        for i in range(4):
            self.save("CHANGELOG.md", "Echo " + str(i) + "\n")
        text = self.run_cli("Echo", "--at", self.b)
        self.assertIn("After: commits 5", text)
        self.assertIn("[repeat]", text)
        self.assertIn("Echo 3", text)
        self.assertNotIn("Echo 1", text)
        self.assertIn("matches 0", self.run_cli("missing-pattern"))

    def test_repeated_reports_leave_room_for_a_different_line(self):
        report = "Echo weekly review\n"
        first = self.save("CHANGELOG.md", report)
        middle = self.save("CHANGELOG.md", "Echo reader feedback\n")
        last = self.save("CHANGELOG.md", report)

        text = self.run_cli("Echo", "--at", self.c)
        self.assertIn("After: commits 3 · matches 3 · repeated 1 · showing 2", text)
        self.assertIn(middle[:10] + ":CHANGELOG.md:1  Echo reader feedback", text)
        self.assertIn(last[:10] + ":CHANGELOG.md:1  [repeat] Echo weekly review", text)
        self.assertNotIn(first[:10], text)

        full = self.run_cli("Echo", "--at", self.c, "--limit", "3")
        self.assertIn(first[:10] + ":CHANGELOG.md:1  Echo weekly review", full)
        self.assertEqual(full.count("Echo weekly review"), 2)

    def test_identical_lines_still_show_first_and_last_locations(self):
        line = "Echo review\n"
        first = self.save("CHANGELOG.md", line)
        self.save("CHANGELOG.md", line * 2)
        last = self.save("CHANGELOG.md", line * 3)
        text = self.run_cli("Echo", "--at", self.c)
        self.assertIn("After: commits 3 · matches 3 · repeated 2 · showing 2", text)
        self.assertIn(first[:10] + ":CHANGELOG.md:1  Echo review", text)
        self.assertIn(last[:10] + ":CHANGELOG.md:3  [repeat] Echo review", text)

    def test_numbered_updates_leave_room_for_another_source(self):
        updates, note = "运行记录.txt", "notes.md"
        for number in range(1, 16):
            latest = self.save(updates, f"Batch {number}: check export\n")
            if number == 4:
                letter = self.save(note, "Context\nExport lost row 207 on retry.\n")
        for limit in (2, 10):
            args = [] if limit == 2 else ["--limit", str(limit)]
            text = self.run_cli("--at", self.c, "export", "-f", updates, "-f", note, *args)
            self.assertIn(f"After: commits 16 · matches 16 · repeated 0 · showing {limit}", text)
            self.assertIn(f"{letter[:10]}:{note}:2  Export lost row 207 on retry.", text)
            self.assertIn(f"{latest[:10]}:{updates}:1  Batch 15: check export", text)
            self.assertEqual(text.count("Batch "), limit - 1)

    def test_same_document_keeps_numbered_evidence_and_counts(self):
        path = "ledger.md"
        first = self.save(path, "巡检 18 号订单\n")
        middle = self.save(path, "订单 270 已付款，仍显示未付\n")
        last = self.save(path, "巡检 19 号订单\n")
        args = ["订单", "-f", path]
        text = self.run_cli(*args, "--limit", "2")
        self.assertIn("Timeline: commits 3 · matches 3 · repeated 0 · showing 2", text)
        self.assertIn(f"{middle[:10]}:{path}:1  订单 270 已付款，仍显示未付", text)
        self.assertIn(f"{last[:10]}:{path}:1  巡检 19 号订单", text)
        self.assertIn(f"{first[:10]}:{path}:1  巡检 18 号订单", self.run_cli(*args))

    def test_other_source_can_share_a_commit_with_the_latest_update(self):
        self.save("one.md", "Print queue inspected\n")
        (self.repo / "two.txt").write_text("Print job 552\n", encoding="utf-8")
        self.git("add", "two.txt")
        rev = self.save("one.md", "Print job 551\n")
        text = self.run_cli("--at", self.c, "print", "-f", "one.md", "-f", "two.txt")
        self.assertIn("After: commits 2 · matches 3 · repeated 0 · showing 2", text)
        self.assertIn(f"{rev[:10]}:one.md:1  Print job 551", text)
        self.assertIn(f"{rev[:10]}:two.txt:1  Print job 552", text)

    def test_merge_dates_the_change_when_integrated(self):
        self.git("switch", "-qc", "topic")
        side = self.save("CHANGELOG.md", "Echo after merge\n")
        self.git("switch", "-q", "trunk")
        self.git("merge", "--no-ff", "-qm", "integrate", "topic")
        merge = self.git("rev-parse", "HEAD")
        self.assertIn(merge[:10]+":CHANGELOG.md:1", self.run_cli("echo"))
        with self.assertRaisesRegex(ValueError, "first-parent"):
            compare(self.repo, side, ["Echo"], ["CHANGELOG.md"])

    def test_directory_and_missing_path_rejected(self):
        (self.repo / "nested.md").mkdir()
        self.save("nested.md/inside.md", "echo\n")
        for name in ["nested.md", "../escape.md", "no.md", "*.md"]:
            with self.subTest(name=name), self.assertRaises(ValueError):
                compare(self.repo, self.a, ["echo"], [name])


if __name__ == "__main__":
    unittest.main()
