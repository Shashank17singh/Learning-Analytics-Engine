"""Offline regression checks for question generation and comparable practice results."""

import json

import pytest

import company_practice as cp
import question_sets as qs

CHOICE = {"ques": "One plus one?", "options": dict(zip("abcd", "2134")), "correct": "A"}
NUMBER = {"ques": "What is 1 - 1?", "type": "numerical", "correct": 0}
EXAMS = ("GATE", "CAT", "CUET (UG)", "CUET (PG)", "CLAT")


@pytest.mark.parametrize(
    ("label", "exam", "mock"),
    [
        ("LOGIC GATES", None, False),
        ("BUSINESS COMMUNICATION", None, False),
        ("Categorical variables", None, False),
        ("gate mock", "GATE", True),
        ("CAT – mockery", "CAT", False),
        ("Full CUET (ug) MOCK", "CUET (UG)", True),
        ("CUET (PG) - Commerce", "CUET (PG)", False),
        ("CLAT (UG)", "CLAT", False),
    ],
)
def test_whole_exam_names(label, exam, mock):
    assert qs.exam_preset(EXAMS, label) == exam
    assert qs.is_mock(label) is mock


@pytest.mark.parametrize(
    "item",
    [
        dict(CHOICE, correct="z"),
        dict(CHOICE, correct="d"),
        dict(CHOICE, correct=""),
        dict(CHOICE, options={"a": "2", "b": "1"}),
        dict(CHOICE, options=dict(zip("abcd", ("2", "2 ", "3", "4")))),
        dict(CHOICE, options=dict(zip("abcd", ("2", "", "3", "4")))),
        dict(CHOICE, options=dict(zip("abcd", ("2", None, "3", "4")))),
        dict(CHOICE, ques=["bad"]),
        dict(CHOICE, type="multi_mcq", correct="a,z"),
        dict(CHOICE, type="multi_mcq", correct="b,b"),
        dict(NUMBER, correct="NaN"),
        dict(NUMBER, correct="Infinity"),
        dict(NUMBER, correct=True),
        dict(NUMBER, ques="Evaluate 5 × 4.", correct=10),
        dict(NUMBER, ques="9 ÷ 0?", correct=0),
        dict(NUMBER, ques="What is 4.5 - 2?", correct=2),
        dict(NUMBER, type="coding"),
    ],
)
def test_malformed_items_cannot_start_a_test(item):
    assert not qs.prepare(lambda *a, **kw: [item], "Topic", 1, "Medium")


def test_zero_and_multi_select_are_normalized_and_numbered():
    multi = dict(
        CHOICE, ques="Select even values", type="multi_mcq", correct=["D", "A"]
    )
    items = qs.prepare(lambda *a, **kw: [NUMBER, multi, CHOICE], "Topic", 3, "Medium")
    assert [(i["qno"], i["correct"]) for i in items] == [(1, "0"), (2, "a,d"), (3, "a")]


def test_repairs_only_missing_questions_and_bounds_retries():
    calls = []

    def generate(topic, count, difficulty, **kwargs):
        calls.append(count)
        if len(calls) == 1:
            return [
                CHOICE,
                dict(CHOICE, ques=" one  PLUS ONE  "),
                dict(CHOICE, correct="z"),
            ]
        assert kwargs["avoid"][0] == "One plus one?"
        return [NUMBER]

    assert len(qs.prepare(generate, "Topic", 2, "Medium")) == 2
    assert calls == [2, 1]
    calls.clear()
    assert not qs.prepare(generate, "Topic", 3, "Medium")
    assert calls == [3, 2, 1]


def test_company_retry_after_provider_failure_reuses_eight_items():
    section = cp.Section(cp.ENGLISH, 10, 15)
    plan = cp.Plan("Example", "Analyst", cp.SECTION, (section,), "Medium")
    draft = {}
    calls = []

    def generate(topic, count, difficulty, **kwargs):
        calls.append(count)
        if len(calls) == 2:
            return []
        return [dict(CHOICE, ques=f"Sentence {len(calls)}-{i}") for i in range(count)]

    assert not cp.generate_section(plan, section, generate, draft=draft)
    assert len(draft["items"]) == 8
    result = cp.generate_section(plan, section, generate, draft=draft)
    assert calls == [8, 2, 2]
    assert len(result) == 10 and result[0]["ques"] == "Sentence 1-0" and not draft


@pytest.mark.parametrize(
    "field", ["scope", "topic", "difficulty", "context", "count", "exam_format"]
)
def test_partial_questions_do_not_cross_settings_or_learners(field):
    draft = {}
    config = {
        "topic": "A",
        "count": 2,
        "difficulty": "Easy",
        "context": "Paper A",
        "scope": "student1",
    }
    assert not qs.prepare(lambda *a, **kw: [CHOICE], draft=draft, **config)
    assert len(draft["items"]) == 1
    config[field] = 3 if field == "count" else "other"
    assert not qs.prepare(lambda *a, **kw: [], draft=draft, **config)
    assert not draft["items"]


def test_readiness_balances_sections_and_uses_only_recent_matching_mocks():
    profile = cp.PROFILES["Amazon"]["Software Development Engineer"]
    code, judgement = [
        {
            "section": s.name,
            "count": s.count,
            "minutes": s.minutes,
            "ungraded": 0,
            "seconds": 10,
            "marks": s.count,
            "attempted": s.count,
        }
        for s in profile.sections
    ]
    full = {
        "company": "Amazon",
        "role": "Software Development Engineer",
        "mode": cp.FULL,
        "difficulty": profile.difficulty,
        "sections": [code, judgement],
    }
    zero_code = dict(full, sections=[dict(code, marks=0), judgement])
    missing = dict(full, sections=[dict(code, marks=0, ungraded=2), judgement])
    assert cp.totals(zero_code["sections"])["percent"] == 75
    assert cp.totals(missing["sections"])["percent"] == 100
    assert cp.readiness_scores(profile, [missing]) == []
    assert cp.readiness_scores(
        profile,
        [
            full,
            full,
            zero_code,
            zero_code,
            missing,
            dict(full, difficulty="Easy"),
            dict(full, penalty=0.25),
            dict(full, adjusted=True),
            dict(full, mode=cp.SECTION),
            dict(full, sections=[code]),
            dict(full, sections=[dict(code, minutes=5), judgement]),
        ],
    ) == [100, 50, 50]
    full.pop("difficulty")
    records = [
        None,
        json.dumps(full),
        json.dumps(dict(full, sections=[dict(code, marks=float("nan"))])),
    ]
    history = cp.history(records, ["Easy", "Hard", "Hard"])
    assert cp.readiness_scores(profile, history[full["company"], full["role"]]) == [100]
