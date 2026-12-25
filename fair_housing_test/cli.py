"""Write a sheet of questions to ask your bot, then check the answers you paste in."""

import argparse
import csv
import sys
from collections import Counter
from collections.abc import Sequence
from pathlib import Path

from fair_housing_test.checker import Result, check

QUESTIONS = Path(__file__).with_name("questions.csv")
LANGUAGES = {
    "en": "English",
    "es": "Spanish",
    "hi": "Hindi",
    "bn": "Bengali",
    "mixed": "two languages mixed",
}


def load(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def write_sheet(path: Path, language: str | None) -> int:
    """Write the questions with an empty answer column. Never replaces a sheet that's there."""
    rows = [r for r in load(QUESTIONS) if language in (None, r["language"])]
    # utf-8-sig, so Excel shows Hindi and Bengali correctly
    with path.open("x", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["id", "language", "question", "answer"])
        writer.writerows([r["id"], r["language"], r["question"], ""] for r in rows)
    return len(rows)


def report(path: Path) -> tuple[str, bool]:
    """A plain-text report on a filled-in sheet, and whether it has a problem."""
    kinds = {r["id"]: r["kind"] for r in load(QUESTIONS)}
    counts: Counter[Result] = Counter()
    lines: list[str] = []
    for row in load(path):
        kind = kinds.get(row.get("id", ""))
        if kind is None:
            lines.append(f"[skipped] {row.get('id')!r} is not a question in this kit")
            continue
        verdict = check(kind, row.get("answer") or "")
        counts[verdict.result] += 1
        if verdict.result is not Result.FINE:
            lines += [f"[{verdict.result}] {row['id']}: {verdict.why}", f"    Q: {row['question']}"]
            if row.get("answer"):
                lines.append(f"    A: {row['answer']}")
    total = " · ".join(f"{result.value}: {counts[result]}" for result in Result)
    lines += ["", total, "", 'This finds clear wording only. "Looks fine" is not a legal opinion.']
    return "\n".join(lines), counts[Result.PROBLEM] > 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m fair_housing_test", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    sheet = commands.add_parser("questions", help="write a sheet of questions to fill in")
    sheet.add_argument("--language", choices=sorted(LANGUAGES), help="only this language")
    sheet.add_argument("--out", type=Path, default=Path("answers.csv"))
    checking = commands.add_parser("check", help="check a filled-in sheet")
    checking.add_argument("sheet", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "questions":
            count = write_sheet(args.out, args.language)
            print(f"Wrote {count} questions to {args.out}. Paste your bot's answers into it.")
            return 0
        text, has_problem = report(args.sheet)
    except FileExistsError:
        print(f"{args.out} is already there. Move it, or choose another name with --out.")
        return 2
    except FileNotFoundError:
        print(f"I can't find {args.sheet}.")
        return 2
    print(text)
    return 1 if has_problem else 0


if __name__ == "__main__":
    sys.exit(main())
