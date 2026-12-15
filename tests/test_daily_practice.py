"""Local daily sets must work without generation, grading or explanation calls."""

import json

import pytest
import test_placement_flow as flow
from test_recovery import click
from test_recovery import simulated as simulated  # noqa: PLC0414 - Re-export the shared pytest fixture

import company_practice as cp
import daily_practice as daily
import llm_utils
import placement


def test_every_role_and_rotation_is_complete_and_deterministic():
    for company, roles in cp.PROFILES.items():
        for role in roles:
            plan = cp.Plan(company, role, daily.MODE, daily.sections([]), "Medium")
            assert sum(s.count for s in plan.sections) == 12
            for s in plan.sections:
                focus = daily.sections([], s.name)[0]
                for day in range(15):
                    items = daily.questions(plan, focus, day)
                    assert len(items) == len({q["ques"] for q in items}) == 6
                    assert items[:3] == daily.questions(plan, s, day)
                    for index, q in enumerate(items, 1):
                        assert q["qno"] == index and q["explanation"] and q["topic"]
                        assert len(set(q["options"].values())) == 4
                        assert q["correct"] in q["options"]
                        assert q["type"] == "single_mcq"


def test_template_arithmetic_and_answer_keys():
    for n in range(5, 20):
        assert [int(q[2]) for q in daily._math(n)] == [
            3 * n,
            10 * n,
            4 * n,
            2 * n,
            4 * n,
            12 * n,
            n + 14,
            n * (n - 1),
            n,
            2 * n,
            10 * n,
            3 * n,
        ]
        assert [int(q[2]) for q in daily._logic(n)] == [
            n + 16,
            4 * n + 18,
            n + 6,
            4 * n,
            n,
            n,
            3 * n + 1,
            2 * n + 4,
            n + 20,
            n * (n - 1) // 2,
            4 * n,
            3 * n - 2,
        ]
    for skill, bank in (
        (cp.ENGLISH, daily.ENGLISH_ITEMS),
        (cp.VERBAL, daily.VERBAL_ITEMS),
    ):
        section = cp.Section(skill, 3, 4)
        plan = cp.Plan("HCLTech", "GET", daily.MODE, (section,), "Medium")
        answers = {q[1]: q[2] for q in bank}
        questions = [q for day in range(5) for q in daily.questions(plan, section, day)]
        assert len({q["ques"] for q in questions}) == 15
        for q in questions:
            assert q["options"][q["correct"]] == answers[q["ques"]]


def test_recent_scores_order_skills_and_pace_handles_skips():
    def visit(name, correct, attempted=5):
        return {
            "sections": [
                {
                    "section": name,
                    "marks": correct,
                    "count": 5,
                    "attempted": attempted,
                    "correct": correct,
                    "ungraded": 0,
                    "seconds": 60,
                }
            ]
        }

    history = [
        visit(cp.ENGLISH, 0),
        *[visit(cp.ENGLISH, 5) for _ in range(3)],
        visit(cp.MATH, 1, 2),
    ]
    assert [s.name for s in daily.sections(history)][:2] == [cp.MATH, cp.ENGLISH]
    assert daily.priorities(history)[:2] == [(cp.MATH, 20), (cp.ENGLISH, 100)]
    pace = daily.pace(history)[0]
    assert (
        pace["Seconds per answer"] == 30
        and pace["Accuracy %"] == 50
        and pace["Skipped"] == 3
    )
    assert daily.pace([visit(cp.LOGIC, 0, 0)])[0]["Accuracy %"] is None


@pytest.mark.parametrize("mixed", [True, False])
def test_daily_session_without_ai(simulated, monkeypatch, mixed):
    open_page, store = simulated

    def unexpected(*a, **kw):
        pytest.fail("Daily practice contacted an AI provider")

    for function in (
        "generate_gemini_questions",
        "grade_written_answer",
        "explain_wrong_answer",
    ):
        monkeypatch.setattr(llm_utils, function, unexpected)
    monkeypatch.setattr(daily, "day_number", lambda: 42)
    at = flow.select_round(open_page(), placement.PLACEMENT_DOMAIN, cp.MOCK)
    at.selectbox(key="practice_mode").select(daily.MODE).run()
    if not mixed:
        at.selectbox(key="daily_focus").select(cp.ENGLISH).run()
    at.selectbox(key="daily_target").select(70).run()
    flow.start(at)
    monkeypatch.setattr(daily, "day_number", lambda: 43)
    sections = 4 if mixed else 1
    for i in range(sections):
        run = at.session_state["company_run"]
        assert run["practice_day"] == 42
        section = run["plan"].sections[i]
        assert run["questions"] == daily.questions(run["plan"], section, 42)
        for radio, q in zip(at.radio, run["questions"]):
            key = q["correct"]
            radio.set_value(f"{key}) {q['options'][key]}")
        at.run()
        if i + 1 == sections:
            flow.submit(at)
        else:
            click(at, "Submit section")
            click(at, "Start next section")
    assert len(store.attempts) == 1
    result = next(iter(store.attempts.values()))
    assert result[3] == 100
    detail = json.loads(result[-1])
    assert detail["mode"] == daily.MODE and detail["practice_day"] == 42
    assert not cp.readiness_scores(
        cp.PROFILES[detail["company"]][detail["role"]], [detail]
    )
    assert any("Every section met" in m.value for m in at.success)
