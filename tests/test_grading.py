import pytest

from semantic_tiers_eval.grading import grade, parse_number

KEY = {
    "c01": {"answer_type": "number", "value": 1000.0, "tolerance": 0.001, "trap_value": 1210.0},
    "c02": {"answer_type": "date", "value": "2026-03-01"},
    "q21": {"answer_type": "label", "value": [{"grp": "Paid Search", "roas": 3.2}, {"grp": "Social", "roas": 2.1}], "tolerance": 0.01},
    "r01": {"answer_type": "rubric"},
}


def run(qid, value=None, end="submitted", explanation="", **extra):
    return {"question_id": qid, "end": end, "answer": {"value": value, "explanation": explanation}, **extra}


def test_numbers_within_tolerance_and_parsed_from_strings():
    assert grade(run("c01", 1000.5), KEY)["result"] == "correct"
    assert grade(run("c01", 1002), KEY)["result"] == "wrong"
    assert grade(run("c01", "$1,000"), KEY)["result"] == "correct"
    assert parse_number("25%") == (0.25, ["parsed_from_string", "percent_given"])


def test_trap_value_is_marked():
    assert grade(run("c01", 1210), KEY).get("trap_hit") is True


def test_dates_match_exactly():
    assert grade(run("c02", "2026-03-01"), KEY)["result"] == "correct"
    assert grade(run("c02", "2026-03-02"), KEY)["result"] == "wrong"


def test_label_names_the_gold_group_only_and_its_roas():
    assert grade(run("q21", "Paid Search, 3.2"), KEY)["result"] == "correct"
    assert grade(run("q21", "Paid Search", explanation="ROAS was 3.21"), KEY)["result"] == "correct"
    assert grade(run("q21", "Paid Search or Social"), KEY)["result"] == "wrong"
    assert grade(run("q21", "Paid Search, 4.0"), KEY)["result"] == "wrong"


def test_declined_not_submitted_and_rubric():
    assert grade(run("c01", None), KEY)["result"] == "declined"
    assert grade(run("c01", end="tool_limit"), KEY)["result"] == "not_submitted"
    assert grade(run("r01", "anything"), KEY)["result"] == "rubric"
    assert grade(run("zz", 1), KEY)["result"] == "unknown"


def test_a_failed_run_is_not_graded():
    g = grade(run("c01", end="error", error="RuntimeError: HTTP 400"), KEY)
    assert g == {"result": "error", "notes": ["RuntimeError: HTTP 400"]}


@pytest.mark.parametrize("text, number", [
    ("1,234", 1234.0), ("1,234,567.5", 1234567.5), ("1.234,56", 1234.56), ("2,41", 2.41), ("0,5", 0.5),
    ("1 234,5 zł", 1234.5), ("12.5%", 0.125), ("2,5%", 0.025), ("abc", None),
])
def test_separators_and_decimal_commas(text, number):
    assert parse_number(text)[0] == (pytest.approx(number) if number is not None else None)


def test_dates_with_a_time_part():
    assert grade(run("c02", "2026-03-01T00:00:00"), KEY) == {"result": "correct", "notes": ["parsed_from_datetime"]}
    assert grade(run("c02", "2026-03-01 12:30"), KEY)["result"] == "correct"
    assert grade(run("c02", "March 1, 2026"), KEY) == {"result": "wrong", "notes": ["not_a_date"]}


def test_label_roas_with_thousands_separators():
    key = {"q21": {**KEY["q21"], "value": [{"grp": "Paid Search", "roas": 1234.5}, {"grp": "Social", "roas": 2.1}]}}
    assert grade(run("q21", "Paid Search, 1,234.5"), key)["result"] == "correct"
    assert grade(run("q21", "Paid Search", explanation="ROAS of 1,234.5 on spend"), key)["result"] == "correct"


def test_rubric_runs_are_graded_by_hand_and_unsubmitted_ones_are_wrong(tmp_path):
    from semantic_tiers_eval.grading import load_hand_grades
    grades = tmp_path / "rubric_grades.yaml"
    grades.write_text("abcdef12: correct\n99999999: null\n")
    hand = load_hand_grades(grades)
    assert grade(run("r01", "x", run_id="abcdef1234567890"), KEY, hand) == {"result": "correct", "notes": ["hand_graded"]}
    assert grade(run("r01", "x", run_id="99999999aaaa"), KEY, hand)["result"] == "rubric"
    assert grade(run("r01", end="no_submit", run_id="abcdef1234567890"), KEY, hand)["result"] == "not_submitted"
    grades.write_text("abcdef12: maybe\n")
    with pytest.raises(ValueError, match="maybe"):
        load_hand_grades(grades)


def test_right_answer_in_text_without_submit_is_spotted():
    from semantic_tiers_eval.grading import answer_in_text
    r = run("c01", end="no_submit", responses=[{"text": "The total is **1,000.2**."}])
    assert answer_in_text(r, KEY["c01"]) and not answer_in_text({**r, "responses": [{"text": "about 900"}]}, KEY["c01"])
