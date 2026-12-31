"""Replay a fictional support case in a fresh local Git repository."""
import argparse
from datetime import date, timedelta
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def replay(repo):
    # Neither the sample commits nor the queries need the caller's Git setup.
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(HOME=str(repo), XDG_CONFIG_HOME=str(repo), GIT_CONFIG_NOSYSTEM="1",
               GIT_CONFIG_GLOBAL=os.devnull, GIT_ALLOW_PROTOCOL="")

    def git(*args):
        return subprocess.check_output(
            ["git", "--no-pager", *args], cwd=repo, env=env, text=True).strip()

    def save(day, path, content, message):
        (repo / path).write_text(content, encoding="utf-8", newline="\n")
        env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"] = f"{day}T12:00:00Z"
        git("add", "--", path)
        git("commit", "-qm", message)
        return git("rev-parse", "--short=10", "HEAD")

    git("init", "-q", "-b", "main", "--template=")
    git("config", "user.name", "Example Maintainer")
    git("config", "user.email", "demo@example.invalid")

    log = "# Booking alerts\n- Feedback: I got two reminders for one booking after reconnecting.\n"
    save(date(2025, 1, 3), "CHANGELOG.md", log, "Record the first report")
    log += "- Fix: deduplicate reminders by booking ID before sending.\n"
    fix = save(date(2025, 1, 6), "CHANGELOG.md", log, "Deduplicate delivery")

    weekly = "# Operations\n"
    for issue in range(1, 16):
        day = date(2025, 1, 6) + timedelta(weeks=issue)
        weekly += f"- Week {issue}: review reminder delivery rates.\n"
        save(day, "weekly.md", weekly, f"Publish week {issue}")
        if issue == 4:
            letter = save(day + timedelta(days=1), "inbox.txt",
                          "Booking 8041\nI got two reminders after rescheduling.\n"
                          "Both showed the new time. I was online throughout.\n",
                          "Log a rescheduling report")
            save(day + timedelta(days=2), "inbox.txt", "Inbox cleared.\n", "Clear the inbox")

    def query(*args):
        tool = Path(__file__).resolve().with_name("fixecho.py")
        print(f"$ python3 fixecho.py --repo {repo.name}", *args, flush=True)
        subprocess.run([sys.executable, tool, "--repo", repo, *args], env=env, check=True)

    print("1. Find the fix / 从反馈找到修复")
    query("reminder")
    print("\n2. Compare around the fix / 查修复前后的记录")
    query("--at", fix, "reminder", "-f", "CHANGELOG.md", "-f", "weekly.md", "-f", "inbox.txt")
    print("\n3. Read the original letter / 核对后来移出收件箱的来信")
    print(f"$ git -C {repo.name} show {letter}:inbox.txt")
    print(git("show", f"{letter}:inbox.txt"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--keep", action="store_true", help="keep a new ./fixecho-demo repository")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        repo = (Path.cwd() if args.keep else Path(temp)) / "fixecho-demo"
        try:
            repo.mkdir()
        except FileExistsError:
            parser.error("fixecho-demo already exists. Run without --keep or use a fresh directory.")
        replay(repo)
    if not args.keep:
        print("\nUse --keep to explore the repository / 加 --keep 可保留示例仓库")


if __name__ == "__main__":
    main()
