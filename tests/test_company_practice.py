import json
from pathlib import Path

import pytest

import company_practice as cp

CATALOG = json.loads(
    (Path(__file__).resolve().parents[1] / "domains_catalog.json").read_text(
        encoding="utf-8"
    )
)
MCQ = {
    "ques": "Pick one",
    "type": "single_mcq",
    "options": dict(zip("abcd", "1234")),
    "correct": "B",
}


def test_all_role_plans_have_sections_topics_and_an_aptitude_path():
    topics = cp.topic_choices(CATALOG)
    assert {
        cp.VERBAL,
        cp.ENGLISH,
        cp.MATH,
        cp.LOGIC,
        cp.DATA,
        cp.READING,
    } <= topics.keys()
    assert len(cp.PROFILES) >= 13
    for roles in cp.PROFILES.values():
        assert len({p.sections for p in roles.values()}) == len(roles)
        for profile in roles.values():
            full = cp.sections_for(profile, cp.FULL)
            assert full and full == cp.sections_for(profile, cp.PAST)
            for s in full:
                assert s.count > 0 and s.minutes > 0 and topics[s.name]
                assert cp.sections_for(profile, cp.SECTION, s.name) == (s,)
            aptitude = cp.sections_for(profile, cp.APTITUDE)
            assert aptitude and all(
                s.name in cp.COGNITIVE and s.kind == "single_mcq" for s in aptitude
            )


def test_reference_tracks_and_topic_isolation():
    foundation, integrated = cp.PROFILES["TCS NQT"].values()
    assert sum(s.minutes for s in foundation.sections) == 75
    assert sum(s.minutes for s in integrated.sections) == 190
    assert sum(s.minutes for s in cp.HCL_CORE) == 90
    for mode in [cp.TOPIC, cp.WEAK]:
        assert cp.sections_for(integrated, mode, cp.ENGLISH) == (
            cp.Section(cp.ENGLISH, 5, 8),
        )


def test_generator_limits_batches_and_uses_the_role_and_paper():
    section = cp.Section(cp.VERBAL, 10, 15)
    plan = cp.Plan("HCLTech", "GET", cp.TOPIC, (section,), "Easy", "Word Analogies")
    calls = []

    def gen(topic, count, difficulty, **kwargs):
        calls.append(count)
        assert "HCLTech / GET / Verbal Reasoning / only Word Analogies" in topic
        assert difficulty == "Easy"
        assert kwargs["context"] == "sample"
        assert "analogies" in kwargs["round_instructions"]
        return [dict(MCQ, ques=f"Item {len(calls)}-{i}") for i in range(count)]

    qs = cp.generate_section(plan, section, gen, "sample")
    assert calls == [8, 2]
    assert [q["qno"] for q in qs] == list(range(1, 11))
    assert all(q["correct"] == "b" for q in qs)


@pytest.mark.parametrize(
    "raw",
    [
        None,
        [MCQ],
        [MCQ, MCQ],
        [MCQ, dict(MCQ, ques="Second", correct="z")],
        [MCQ, dict(MCQ, ques="Second", type="coding")],
        [MCQ, dict(MCQ, ques="Second", options=dict(zip("abcd", "1224")))],
    ],
)
def test_incomplete_or_invalid_output_cannot_start_a_section(raw):
    section = cp.Section(cp.MATH, 2, 3)
    plan = cp.Plan("TCS NQT", "Digital", cp.SECTION, (section,), "Medium")
    assert cp.generate_section(plan, section, lambda *a, **kw: raw) == []


def test_scoring_penalty_partial_credit_and_unavailable_grades():
    questions = [dict(MCQ, qno=i, correct="b") for i in range(1, 4)]
    row, answers = cp.score_section(
        cp.Section(cp.MATH, 3, 5),
        questions,
        {1: ("b", ""), 2: ("c", "")},
        10,
        0.25,
        None,
    )
    assert [a["points"] for a in answers] == [1, -0.25, 0]

    def grade(_q, answer, _reference, kind, lang):
        assert (kind, lang) == ("coding", "Java")
        return {"score": 75, "feedback": "Good"} if answer == "first" else None

    code, reviews = cp.score_section(
        cp.PROGRAMMING,
        [
            dict(q, type="coding", correct="Use a loop", options={})
            for q in questions[:2]
        ],
        {1: ("first", "Java"), 2: ("second", "Java")},
        5,
        0,
        grade,
    )
    assert reviews[1]["points"] is None
    assert cp.totals([row, code]) == {
        "seconds": 15,
        "marks": 1.5,
        "possible": 4,
        "attempted": 3,
        "percent": 37.5,
    }
    attempts = cp.history(
        [
            None,
            json.dumps({"company": "IBM", "role": "Analyst", "sections": [row, code]}),
            json.dumps({"company": "IBM", "role": "Other", "sections": [code]}),
        ]
    )
    assert cp.section_scores(attempts["IBM", "Analyst"]) == {cp.MATH: 25, cp.CODE: 75}
    assert cp.section_scores(attempts["IBM", "Other"]) == {cp.CODE: 75}
