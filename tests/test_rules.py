import pytest
from app import rules


def check(answer, cited, outcome="answer", question="q", context="", lines=True, decision=False):
    return rules.check_reply({"outcome": outcome, "answer": answer, "lines": [1]}, cited, context, question, lines, decision)


@pytest.mark.parametrize("answer,cited", [
    ("The fee is Rs. 1,45,030.", "TOTAL: GEN/OBC Rs. 1,45,030; SC/ST/PH Rs. 45,030"),
    ("Pay by 8 January 2027.", "last date is 8 January 2027."),
    ("You need five days of leave.", "Minimum of 5 consecutive days"),
    ("कम से कम ५ दिन", "Minimum of 5 consecutive days"),
    ("The break is from 20 March.", "break 09 days (20.03.2027 to 28.03.2027)"),
])
def test_supported_answers_pass(answer, cited):
    assert check(answer, cited) == ""


@pytest.mark.parametrize("answer,cited", [
    ("The fee is Rs. 1,45,000.", "TOTAL: Rs. 1,45,030"), ("Pay by 8 February.", "last date is 8 January"),
    ("You need four days.", "Minimum of 5 consecutive days"), ("Write to help@fake.com", "Write to office.acad@iith.ac.in"),
    ("Pay at https://evil.example/pay", "Pay on the student portal"),
])
def test_unsupported_facts_are_caught(answer, cited):
    assert check(answer, cited)


def test_answer_needs_a_source_and_real_lines():
    assert check("Classes start soon.", "")
    assert check("Fee is due.", "Fee is due", lines=False)


@pytest.mark.parametrize("answer", ["You are eligible for the scholarship.", "No, your request will be rejected.", "Yes"])
def test_no_personal_decisions(answer):
    assert check(answer, "CGPA of 7.0", outcome="needs_human") == "gave a personal decision"


def test_question_numbers_are_not_trusted():
    assert check("Yes, the fine is Rs. 5000.", "penalty of Rs. 1,000", question="Is the fine Rs. 5000?")


@pytest.mark.parametrize("text", ["my mail is a.b@gmail.com", "call 98765 43210", "roll CS25BTECH11023", "aadhaar 1234 5678 9012"])
def test_personal_details_removed(text):
    clean, found = rules.redact(text)
    assert found and "[removed]" in clean


def test_normal_numbers_are_not_removed():
    assert rules.redact("fee for 2025 batch is 1,45,030?")[1] is False


@pytest.mark.parametrize("q", ["Am I eligible for MCM?", "Please waive my fine", "Can you approve my rebate?", "Will I get the scholarship?"])
def test_decision_requests(q):
    assert rules.asks_for_decision(q)


@pytest.mark.parametrize("q", ["Who is eligible for MCM?", "What is the fine?", "Can I drop a course?"])
def test_information_requests(q):
    assert not rules.asks_for_decision(q)


def test_similar_questions_stay_different():
    assert rules.normalise("BTech fee?") != rules.normalise("MTech fee?")
    assert rules.normalise("Hi, please tell me the BTech fee?") == rules.normalise("the btech fee")


@pytest.mark.parametrize("q,want", [("fee for MTech", ("PG", None)), ("fee for 2023 batch", ("UG", 202307)), ("total fee", ("UG", 202507)), ("fee for the July 2026 BTech batch", ("UG", 202607)), ("fee in January 2027 for my batch", ("UG", 202507)), ("jan 2026 batch phd fee", ("PhD", 202601))])
def test_audience(q, want):
    assert rules.audience(q, "UG", 202507) == want


@pytest.mark.parametrize("q,want", [("late fee for registration", "fees"), ("bus fare to Miyapur", "transport"), ("mess rebate days", "mess"), ("who won the match", None), ("transcript fee", "certificates")])
def test_topic(q, want):
    assert rules.topic_of(q) == want


def test_counting_sources_in_a_conflict_is_fine():
    reply = {"outcome": "answer", "conflict": True, "answer": "Two sources give different values: Rs. 200 and Rs. 500.", "lines": [1]}
    assert rules.check_reply(reply, "Rs.200/- Rs. 500/-", "", "q", True, False) == ""
    assert rules.check_reply({**reply, "conflict": False, "answer": "You need two days."}, "Minimum of 5 days", "", "q", True, False)
