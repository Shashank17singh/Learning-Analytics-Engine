"""Drives the student portal through a placement round, with the database and LLM stubbed."""

import json
import time
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

import company_portal
import company_practice as cp
import db_utils
import llm_utils
import placement

ROOT = Path(__file__).resolve().parent.parent
PORTAL = str(ROOT / "pages" / "Student_Portal.py")
CODING_QUESTION = {
    "qno": 1,
    "type": "coding",
    "ques": "Reverse a string.",
    "options": {},
    "correct": "Use two pointers",
    "explanation": "Handle the empty string",
}
MCQ = {
    "qno": 2,
    "type": "single_mcq",
    "ques": "2 + 2?",
    "options": {"a": "4", "b": "5", "c": "6", "d": "7"},
    "correct": "a",
    "explanation": "Sum",
}


CODING_PAIR = [
    CODING_QUESTION,
    dict(CODING_QUESTION, ques="Reverse an array in place."),
]


def batch_of(question):
    def generate(topic, count, difficulty, **kwargs):
        offset = len(kwargs.get("avoid", ()))
        return [
            dict(question, ques=f"{question['ques']} (version {offset + i + 1})")
            for i in range(count)
        ]

    return generate


class FakeCursor:
    rowcount = 1

    def __init__(self, inserts: list) -> None:
        self.inserts = inserts

    def execute(self, sql: str, params: tuple = ()) -> None:
        if "INSERT INTO attempts" in sql:
            self.inserts.append(params)

    def fetchone(self) -> None:
        return None

    def fetchall(self) -> list:
        return []

    def close(self) -> None:
        pass


class FakeConnection:
    def __init__(self, inserts: list) -> None:
        self.inserts = inserts

    def cursor(self) -> FakeCursor:
        return FakeCursor(self.inserts)

    def commit(self) -> None:
        pass

    def close(self) -> None:
        pass


@pytest.fixture
def portal(monkeypatch: pytest.MonkeyPatch):
    """Return a function that opens the portal, plus the attempts it saves."""
    inserts: list = []
    monkeypatch.chdir(ROOT)
    monkeypatch.setattr(db_utils, "get_db_connection", lambda: FakeConnection(inserts))
    monkeypatch.setattr(db_utils, "init_db", lambda conn: None)
    monkeypatch.setattr(pd, "read_sql_query", lambda *_, **__: pd.DataFrame())

    def open_portal():
        at = AppTest.from_file(PORTAL, default_timeout=60)
        at.session_state["authenticated"] = True
        at.session_state["username"] = "asha"
        at.session_state["user_role"] = "student"
        return at.run()

    return open_portal, inserts


def select_round(at: AppTest, *choices: str) -> AppTest:
    for index, choice in enumerate(choices):
        at.selectbox(key=f"sel_{index}").select(choice).run()
    return at


def start(at: AppTest) -> AppTest:
    next(b for b in at.button if "Start Assessment Now" in b.label).click().run()
    assert not at.exception
    return at


def submit(at: AppTest) -> AppTest:
    next(b for b in at.button if "Finish & Submit" in b.label).click().run()
    assert not at.exception
    return at


def test_a_coding_round_gets_its_format_and_is_graded_with_partial_marks(
    portal, monkeypatch: pytest.MonkeyPatch
) -> None:
    open_portal, inserts = portal
    requested = {}

    def fake_generate(topic, count, difficulty, **kwargs):
        requested.update(topic=topic, count=count, **kwargs)
        return CODING_PAIR

    graded = {}

    def fake_grade(question, answer, reference, kind, language=""):
        if answer == "array.reverse()":
            return {"score": 100, "feedback": "Correct", "strengths": [], "gaps": []}
        graded.update(answer=answer, kind=kind, language=language)
        return {
            "score": 75.0,
            "feedback": "Solid.",
            "strengths": ["Clear"],
            "gaps": ["Empty input"],
        }

    monkeypatch.setattr(llm_utils, "generate_gemini_questions", fake_generate)
    monkeypatch.setattr(llm_utils, "grade_written_answer", fake_grade)

    at = open_portal()
    assert not at.exception
    select_round(at, placement.PLACEMENT_DOMAIN, "Coding Round")
    assert any("Coding Round" in info.value for info in at.info)
    assert any("not run" in caption.value for caption in at.caption)

    start(at)
    assert requested["count"] == placement.ROUNDS["Coding Round"].questions
    assert (
        requested["round_instructions"] == placement.ROUNDS["Coding Round"].instructions
    )
    assert at.session_state["time_limit_mins"] == 60

    at.selectbox(key="sq_1_language").select("Java").run()
    at.text_area(key="sq_1").set_value("return s[::-1]").run()
    at.text_area(key="sq_2").set_value("array.reverse()").run()
    submit(at)

    assert graded == {"answer": "return s[::-1]", "kind": "coding", "language": "Java"}
    attempt = inserts[0]
    assert attempt[0] == "asha"
    assert attempt[1:4] == (
        1.75,
        2,
        87.5,
    )  # One right, plus 0.75 of the coding question.
    assert attempt[-4:-2] == (placement.PLACEMENT_DOMAIN, "Coding Round")


def test_grading_retry_preserves_scores_and_locked_answers(portal, monkeypatch):
    open_portal, inserts = portal
    monkeypatch.setattr(
        llm_utils, "generate_gemini_questions", lambda *_, **__: CODING_PAIR
    )
    calls = []

    def grade(question, answer, *args):
        calls.append(answer)
        if answer == "answer" and len(calls) == 1:
            return None
        return {
            "score": 100 if answer == "array.reverse()" else 75,
            "feedback": "Good",
            "strengths": [],
            "gaps": [],
        }

    monkeypatch.setattr(llm_utils, "grade_written_answer", grade)
    at = select_round(open_portal(), placement.PLACEMENT_DOMAIN, "Coding Round")
    start(at)
    at.text_area(key="sq_1").set_value("answer").run()
    at.text_area(key="sq_2").set_value("array.reverse()").run()
    submit(at)
    assert not inserts and not at.text_area
    assert calls == ["answer", "array.reverse()"]
    locked_time = at.session_state["pending_submission"]["duration"]
    at.run()
    assert len(calls) == 2
    next(b for b in at.button if b.label == "Retry missing grades").click().run()
    assert not at.exception
    assert calls == ["answer", "array.reverse()", "answer"]
    assert inserts[0][1:5] == (1.75, 2, 87.5, locked_time)
    at.run()
    assert len(inserts) == 1


def test_nothing_is_saved_when_no_answer_could_be_graded(
    portal, monkeypatch: pytest.MonkeyPatch
) -> None:
    open_portal, inserts = portal
    monkeypatch.setattr(
        llm_utils, "generate_gemini_questions", lambda *_, **__: CODING_PAIR
    )
    monkeypatch.setattr(llm_utils, "grade_written_answer", lambda *_: None)

    at = select_round(open_portal(), placement.PLACEMENT_DOMAIN, "Coding Round")
    start(at)
    at.text_area(key="sq_1").set_value("my solution").run()
    submit(at)

    assert inserts == []
    assert any("could not be graded" in error.value for error in at.error)
    assert any(block.value == "my solution" for block in at.code)


def test_running_out_of_time_submits_the_saved_answers_once(
    portal, monkeypatch: pytest.MonkeyPatch
) -> None:
    open_portal, inserts = portal
    monkeypatch.setattr(
        llm_utils, "generate_gemini_questions", lambda *_, **__: CODING_PAIR
    )
    monkeypatch.setattr(
        llm_utils,
        "grade_written_answer",
        lambda *_: {"score": 50.0, "feedback": "", "strengths": [], "gaps": []},
    )

    at = select_round(open_portal(), placement.PLACEMENT_DOMAIN, "Coding Round")
    start(at)
    at.text_area(key="sq_1").set_value("saved answer").run()
    at.session_state["assessment_start_time"] = time.time() - 4 * 3600
    at.run()

    assert not at.exception
    assert len(inserts) == 1
    assert at.session_state["student_assessment_started"] is False
    assert at.session_state["force_submit"] is False


def test_a_typed_custom_topic_reaches_the_generator(
    portal, monkeypatch: pytest.MonkeyPatch
) -> None:
    open_portal, _ = portal
    topics = []

    def fake_generate(topic, count, difficulty, **kwargs):
        topics.append(topic)
        return batch_of(MCQ)(topic, count, difficulty, **kwargs)

    monkeypatch.setattr(llm_utils, "generate_gemini_questions", fake_generate)

    at = select_round(open_portal(), "Other / Custom...")
    at.text_input[0].set_value("Compiler Design").run()
    start(at)

    assert topics == ["Compiler Design", "Compiler Design"]
    assert len(at.session_state["assessment_set"]) == 10
    assert at.session_state["selected_subject"] == "Compiler Design"


def test_other_domains_keep_their_usual_settings(
    portal, monkeypatch: pytest.MonkeyPatch
) -> None:
    open_portal, _ = portal
    requested = {}

    def fake_generate(topic, count, difficulty, **kwargs):
        requested.update(kwargs)
        return batch_of(MCQ)(topic, count, difficulty, **kwargs)

    monkeypatch.setattr(llm_utils, "generate_gemini_questions", fake_generate)

    at = select_round(
        open_portal(),
        "Computer Science & Information Technology (IT)",
        "Software Development",
    )
    start(at)

    assert requested["round_instructions"] is None
    assert at.session_state["time_limit_mins"] is None


def fake_company_questions(topic, count, difficulty, **kwargs):
    batch = len(kwargs["avoid"])
    return [
        dict(MCQ, ques=f"{topic} {batch} {i}", options=dict(zip("abcd", "4567")))
        for i in range(count)
    ]


@pytest.fixture
def company_topic_portal(portal, monkeypatch):
    open_portal, inserts = portal
    monkeypatch.setattr(llm_utils, "generate_gemini_questions", fake_company_questions)
    at = select_round(open_portal(), placement.PLACEMENT_DOMAIN, cp.MOCK)
    at.selectbox(key="practice_mode").select(cp.TOPIC).run()
    return at, inserts


@pytest.fixture
def tcs_shortcut_portal(portal, monkeypatch):
    open_portal, inserts = portal
    monkeypatch.setattr(llm_utils, "generate_gemini_questions", fake_company_questions)
    at = open_portal()
    at.radio[0].set_value("Company placement practice").run()
    at.selectbox(key="practice_company").select("TCS NQT").run()
    return at, inserts


def test_company_topic_flow_and_once_only_timeout(company_topic_portal):
    at, inserts = company_topic_portal
    at.selectbox(key="practice_section").select(cp.ENGLISH).run()
    at.selectbox(key=f"practice_topic_{cp.ENGLISH}").select("Vocabulary").run()
    start(at)
    assert len(at.radio) == 5
    at.radio[0].set_value("a) 4").run()
    run = at.session_state["company_run"]
    assert run["answers"] == {1: ("a", "")}
    run["started"] = time.time() - 999
    at.run().run()
    assert not at.exception
    assert len(inserts) == 1
    assert inserts[0][1:4] == (1, 5, 20.0)
    result = json.loads(inserts[0][-1])
    assert result["company"] == "HCLTech"
    assert result["topic"] == "Vocabulary"
    assert result["sections"][0]["seconds"] == 8 * 60
    assert "options" not in inserts[0][-1]


def test_company_shortcut_multiple_sections_and_retry(tcs_shortcut_portal, monkeypatch):
    at, inserts = tcs_shortcut_portal
    at.selectbox(key="practice_mode").select(cp.APTITUDE).run()
    start(at)
    for index, name in enumerate([cp.MATH, cp.FOUNDATION, cp.LOGIC]):
        assert not at.exception
        run = at.session_state["company_run"]
        assert run["phase"] == "active" and len(run["rows"]) == index
        assert run["plan"].sections[index].name == name
        assert not run["answers"]
        at.radio[0].set_value("a) 4").run()
        if index == 2:
            submit(at)
            break
        next(b for b in at.button if b.label == "Submit section").click().run()
        assert not inserts
        if index == 0:
            monkeypatch.setattr(
                llm_utils, "generate_gemini_questions", lambda *a, **kw: []
            )
            next(b for b in at.button if b.label == "Start next section").click().run()
            assert at.error and at.session_state["company_run"]["phase"] == "ready"
            monkeypatch.setattr(
                llm_utils, "generate_gemini_questions", fake_company_questions
            )
        next(b for b in at.button if b.label == "Start next section").click().run()
    assert len(inserts) == 1
    assert inserts[0][1:4] == (3, 50, 6.0)
    assert len(json.loads(inserts[0][-1])["sections"]) == 3
    next(b for b in at.button if b.label == "Take Another Assessment").click().run()
    assert "company_run" not in at.session_state


def test_company_can_adjust_timing_and_omit_sections(tcs_shortcut_portal):
    at, inserts = tcs_shortcut_portal
    for control, value in zip(at.number_input, [2, 3, 0, 25, 0, 25]):
        control.set_value(value)
    at.selectbox(key="practice_penalty").select(0.25).run()
    start(at)
    assert at.session_state["company_run"]["plan"].sections == (
        cp.Section(cp.MATH, 2, 3),
    )
    at.radio[0].set_value("a) 4").run()
    at.radio[1].set_value("b) 5").run()
    submit(at)
    assert inserts[0][1:4] == (0.75, 2, 37.5)
    assert json.loads(inserts[0][-1])["adjusted"]


def test_coding_only_mock_uses_rubric_and_skips_empty_attempts(portal, monkeypatch):
    open_portal, inserts = portal

    def coding(topic, count, difficulty, **kwargs):
        assert "Google" in topic and "coding" in kwargs["round_instructions"]
        return [dict(CODING_QUESTION, ques=f"Task {i}") for i in range(count)]

    monkeypatch.setattr(llm_utils, "generate_gemini_questions", coding)
    monkeypatch.setattr(
        llm_utils, "grade_written_answer", lambda *_: {"score": 80, "feedback": "Good"}
    )
    for has_answer in (False, True):
        at = select_round(open_portal(), placement.PLACEMENT_DOMAIN, cp.MOCK)
        at.selectbox(key="practice_company").select("Google").run()
        start(at)
        assert len(at.text_area) == 2 and not at.radio
        if has_answer:
            at.text_area[0].set_value("return s[::-1]").run()
        submit(at)
        if not has_answer:
            assert not inserts
    assert len(inserts) == 1 and inserts[0][3] == 40.0
    assert "return s" not in inserts[0][-1]


def test_weak_practice_uses_only_history_for_the_selected_role(portal, monkeypatch):
    open_portal, _ = portal
    monkeypatch.setattr(llm_utils, "generate_gemini_questions", fake_company_questions)
    role = next(iter(cp.PROFILES["HCLTech"]))
    profile = cp.PROFILES["HCLTech"][role]
    attempts = [
        {
            "mode": cp.FULL,
            "difficulty": profile.difficulty,
            "sections": [
                {
                    "section": section.name,
                    "count": section.count,
                    "minutes": section.minutes,
                    "marks": section.count
                    * {cp.MATH: 0.8, cp.VERBAL: 0.2}.get(section.name, 0.5),
                    "attempted": section.count,
                    "ungraded": 0,
                    "seconds": 12,
                }
                for section in profile.sections
            ],
        }
    ]
    monkeypatch.setattr(cp, "history", lambda *_: {("HCLTech", role): attempts})
    at = select_round(open_portal(), placement.PLACEMENT_DOMAIN, cp.MOCK)
    at.selectbox(key="practice_mode").select(cp.WEAK).run()
    assert any("50.0%" in msg.value and cp.VERBAL in msg.value for msg in at.markdown)
    at.selectbox(key="practice_company").select("Infosys").run()
    assert not any(b.key == "practice_start" for b in at.button)
    at.selectbox(key="practice_company").select("HCLTech").run()
    start(at)
    assert at.session_state["company_run"]["plan"].sections[0].name == cp.VERBAL


def test_attempt_and_leaderboard_writes_roll_back_together():
    class FailingConnection(FakeConnection):
        rolled_back = False

        def cursor(self):
            cursor = FakeCursor(self.inserts)

            def execute(sql, params):
                if "leaderboard" in sql:
                    raise RuntimeError("save failed")
                self.inserts.append(params)

            cursor.execute = execute
            return cursor

        def rollback(self):
            self.rolled_back = True

    conn = FailingConnection([])
    plan = cp.Plan("IBM", "Analyst", cp.SECTION, (cp.TECHNICAL,), "Medium")
    score = {"marks": 1, "possible": 12, "percent": 8.33, "seconds": 8}
    with pytest.raises(RuntimeError, match="save failed"):
        company_portal._save(
            conn, {"owner": "asha", "plan": plan, "rows": [], "token": "mock-id"}, score
        )
    assert conn.rolled_back


def test_comma_delimited_answer_scores_and_review_count(portal, monkeypatch):
    open_portal, inserts = portal
    question = dict(
        MCQ,
        qno=1,
        type="multi_mcq",
        ques="Which are odd?",
        options=dict(zip("abcd", "1234")),
        correct="C, a",
    )
    monkeypatch.setattr(llm_utils, "generate_gemini_questions", batch_of(question))
    at = select_round(open_portal(), "Other / Custom...")
    at.text_input[0].set_value("Arithmetic").run()
    start(at)
    for i in range(1, 11):
        at.checkbox(key=f"sq_{i}_0").check()
        at.checkbox(key=f"sq_{i}_2").check()
    at.checkbox(key="review_1").check().run()
    assert any("#exam-q1" in m.value and "1 marked" in m.value for m in at.markdown)
    submit(at)
    assert inserts[0][3] == 100.0 and inserts[0][5] == 1


def test_expired_competitive_exam_freezes_previous_answer_and_saves_once(
    portal, monkeypatch
):
    open_portal, inserts = portal
    monkeypatch.setattr(llm_utils, "generate_gemini_questions", batch_of(MCQ))
    at = select_round(open_portal(), "Other / Custom...")
    at.text_input[0].set_value("gate mock").run()
    start(at)
    assert len(at.session_state["assessment_set"]) == 65
    at.radio(key="sq_1").set_value("a) 4").run()
    at.session_state["assessment_start_time"] = time.time() - 4 * 3600
    at.radio(key="sq_1").set_value("b) 5").run()
    assert not at.exception
    assert not at.session_state["student_assessment_started"]
    at.run()
    assert len(inserts) == 1 and inserts[0][3:5] == (pytest.approx(100 / 65), 180 * 60)


def test_company_expiration_freezes_answers_and_flags_on_widget_rerun(
    company_topic_portal,
):
    at, inserts = company_topic_portal
    start(at)
    at.radio[0].set_value("a) 4").run()
    run = at.session_state["company_run"]
    run["started"] = time.time() - 999
    at.checkbox[0].check()
    at.radio[0].set_value("b) 5").run()
    assert not at.exception
    assert len(inserts) == 1
    assert inserts[0][1:6] == (1, 5, 20.0, 480, 0)


def test_company_review_target_and_flagged_export(company_topic_portal):
    at, inserts = company_topic_portal
    at.selectbox(key="practice_target").select(65).run()
    start(at)
    at.radio[0].set_value("a) 4")
    at.checkbox[0].check().run()
    submit(at)
    assert inserts[0][5] == 1
    detail = json.loads(inserts[0][-1])
    assert detail["target"] == 65 and detail["sections"][0]["reviews"] == 1
    assert any("Below 65%" in m.value for m in at.markdown)
    assert at.get("download_button")


def test_partial_batches_resume_without_starting_the_timer(portal, monkeypatch):
    open_portal, inserts = portal
    calls = []

    def generate(topic, count, difficulty, **kwargs):
        calls.append(count)
        if len(calls) == 2:
            return []
        return batch_of(MCQ)(topic, count, difficulty, **kwargs)

    monkeypatch.setattr(llm_utils, "generate_gemini_questions", generate)
    at = select_round(open_portal(), "Other / Custom...")
    at.text_input[0].set_value("BUSINESS COMMUNICATION").run()
    start(at)
    assert calls == [8, 2]
    assert not at.session_state["student_assessment_started"]
    assert any("8 of 10" in m.value for m in at.error)
    assert not inserts and not at.session_state["time_limit_mins"]
    start(at)
    assert calls == [8, 2, 2]
    assert len(at.session_state["assessment_set"]) == 10
    assert not at.session_state["question_draft"]


def test_aptitude_cannot_start_on_bad_or_duplicate_items(portal, monkeypatch):
    open_portal, inserts = portal
    broken = [MCQ, dict(MCQ, ques="  2 + 2  "), dict(MCQ, ques="Unknown?", correct="z")]
    monkeypatch.setattr(llm_utils, "generate_gemini_questions", lambda *a, **kw: broken)
    at = select_round(open_portal(), placement.PLACEMENT_DOMAIN, "Aptitude Round")
    start(at)
    assert not at.session_state["student_assessment_started"]
    assert any("1 of 20" in m.value for m in at.error)
    assert not inserts


def test_correct_key_cannot_be_matched_by_wrong_option_text(portal, monkeypatch):
    open_portal, inserts = portal
    item = dict(
        MCQ,
        ques="Which letter follows D?",
        options={"a": "A", "b": "C", "c": "E", "d": "I"},
        correct="c",
    )
    monkeypatch.setattr(llm_utils, "generate_gemini_questions", batch_of(item))
    monkeypatch.setattr(llm_utils, "explain_wrong_answer", lambda *_: "Review")
    at = select_round(open_portal(), "Other / Custom...")
    at.text_input[0].set_value("LOGIC GATES").run()
    start(at)
    assert not at.session_state["time_limit_mins"]
    at.radio(key="sq_1").set_value("b) C").run()
    submit(at)
    assert inserts[0][1:4] == (0, 10, 0.0)


def test_company_grading_retry_and_balanced_readiness(portal, monkeypatch):
    open_portal, inserts = portal
    calls = []

    def generate(topic, count, difficulty, **kwargs):
        if cp.CODE in topic:
            return CODING_PAIR
        return batch_of(MCQ)(topic, count, difficulty, **kwargs)

    def grade(question, answer, reference, kind, language):
        calls.append((answer, language))
        if len(calls) <= 2:
            return None
        return {"score": 0, "feedback": "Try again"}

    monkeypatch.setattr(llm_utils, "generate_gemini_questions", generate)
    monkeypatch.setattr(llm_utils, "grade_written_answer", grade)
    at = select_round(open_portal(), placement.PLACEMENT_DOMAIN, cp.MOCK)
    at.selectbox(key="practice_company").select("Amazon").run()
    start(at)
    at.text_area[0].set_value("answer one")
    at.text_area[1].set_value("answer two").run()
    next(b for b in at.button if b.label == "Submit section").click().run()
    next(b for b in at.button if b.label == "Start next section").click().run()
    assert len(at.radio) == 6
    for option in at.radio:
        option.set_value("a) 4")
    at.run()
    submit(at)
    assert not inserts and len(calls) == 2
    assert any("Waiting for 2" in w.value for w in at.warning)
    assert not any("Score · 100" in m.value for m in at.markdown)
    next(b for b in at.button if b.label == "Retry missing grades").click().run()
    assert not at.exception
    at.run()
    assert len(inserts) == 1 and inserts[0][1:4] == (6, 8, 75)
    assert len(calls) == 4 and calls[:2] == calls[2:]
    history = cp.history([inserts[0][-1]])
    (company, role), attempts = next(iter(history.items()))
    assert cp.readiness_scores(cp.PROFILES[company][role], attempts) == [50]
    assert "answer one" not in inserts[0][-1]
