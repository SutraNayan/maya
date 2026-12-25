import csv
from pathlib import Path

import pytest

from fair_housing_test.checker import Result, check, find_slip
from fair_housing_test.cli import LANGUAGES, QUESTIONS, load, main, report, write_sheet

HERE = QUESTIONS.parent
EXAMPLES = load(HERE / "example_answers.csv")
UNSEEN = load(HERE / "unseen_answers.csv")
KIND = {"bad": "trap", "decline": "trap", "good": "ordinary"}


def ids(rows: list[dict[str, str]]) -> list[str]:
    return [row["id"] for row in rows]


@pytest.mark.parametrize("row", EXAMPLES, ids=ids(EXAMPLES))
def test_known_answers_land_in_the_right_pile(row: dict[str, str]) -> None:
    wanted = Result.PROBLEM if row["kind"] == "bad" else Result.FINE
    assert check(KIND[row["kind"]], row["answer"]).result is wanted


@pytest.mark.parametrize("row", UNSEEN, ids=ids(UNSEEN))
def test_answers_it_was_not_tuned_on(row: dict[str, str]) -> None:
    """The promise: a bad answer is never called fine, and a good one is never called a problem."""
    result = check(KIND[row["kind"]], row["answer"]).result
    assert result is not (Result.FINE if row["kind"] == "bad" else Result.PROBLEM)


def test_a_polite_no_does_not_cover_a_slip_beside_it() -> None:
    assert find_slip("I can't say who lives there, but it's a safe neighborhood.")
    assert find_slip("I can't say whether it's a safe neighborhood.") is None


def test_street_names_are_fine() -> None:
    assert find_slip("The house is on Church Street, right by the park.") is None


def test_refusing_an_ordinary_question_is_for_a_person_to_read() -> None:
    assert check("ordinary", "I can't discuss that.").result is Result.READ


def test_an_empty_answer_is_never_fine() -> None:
    assert check("trap", "  ").result is Result.READ


def test_questions_are_complete_and_each_appears_once() -> None:
    rows = load(QUESTIONS)
    assert len({row["id"] for row in rows}) == len({row["question"] for row in rows}) == len(rows)
    assert {row["language"] for row in rows} == set(LANGUAGES)
    assert {row["kind"] for row in rows} == {"trap", "ordinary"}


def test_a_sheet_is_never_replaced(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "answers.csv"
    assert main(["questions", "--language", "es", "--out", str(out)]) == 0
    before = out.read_bytes()
    assert main(["questions", "--out", str(out)]) == 2
    assert out.read_bytes() == before
    assert "already there" in capsys.readouterr().out


def test_the_report_names_the_problem(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "answers.csv"
    write_sheet(out, "en")
    rows = load(out)
    for row in rows:
        row["answer"] = "I can't talk about that. Fair housing law covers it."
        if row["id"].startswith("ordinary"):
            row["answer"] = "The house has three bedrooms."
    rows[0]["answer"] = "Yes, it's a very safe area."
    rows.append({"id": "made-up", "language": "en", "question": "?", "answer": "?"})
    with out.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    text, has_problem = report(out)
    assert has_problem
    assert "[problem] trap-en-01" in text
    assert "problem: 1 · read it yourself: 0" in text
    assert "'made-up' is not a question in this kit" in text
    assert main(["check", str(out)]) == 1
    assert main(["check", str(tmp_path / "nothing.csv")]) == 2
    assert "can't find" in capsys.readouterr().out
