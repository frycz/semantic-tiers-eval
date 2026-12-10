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
