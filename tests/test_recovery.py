"""Fault injection for submission retries, reloads and local revision. No network access."""

from uuid import uuid4

import pandas as pd
import psycopg2
import pytest
import test_placement_flow as flow
from streamlit.testing.v1 import AppTest

import analytics
import auth_utils
import company_practice as cp
import db_utils
import llm_utils
import placement
import practice_session as progress
import question_sets as qs


def test_stable_leaderboard_uses_best_mark_before_choosing_one_attempt():
    frame = pd.DataFrame(
        [
            {
                "student_name": name,
                "score": marks,
                "max_marks": marks,
                "score_percentage": 100,
                "domain": "Placement",
                "subject": "English",
                "difficulty": "Easy",
            }
            for name, marks in [("B", 5), ("A", 10), ("B", 20), ("C", 10)]
        ]
    )
    for data in (frame, frame.iloc[::-1]):
        ranked = analytics.leaderboard_rows(data)
        assert ranked["student_name"].tolist() == ["B", "A", "C"]
        assert ranked["score"].tolist() == [20, 10, 10]


def test_numbering_and_equivalent_choices():
    q = flow.MCQ

    def accepted(*items):
        return qs.prepare(lambda *a, **kw: list(items), "Math", len(items), "Easy")

    assert not accepted(q, dict(q, ques="Q2. 2 + 2?"))
    assert not accepted(dict(q, ques="1. What is 2 + 2?", correct="b"))
    assert not accepted(dict(q, options=dict(zip("abcd", ("4", "4.00", "6", "3")))))
    assert accepted(
        dict(
            q,
            ques="Which is a Python boolean literal?",
            options=dict(zip("abcd", ("True", "TRUE", "true", "yes"))),
        )
    )
    assert qs.stem_key("2.5 + 1?") == "2.5 + 1"
    assert qs.stem_key("1. What is 2 + 2?") == "what is 2 + 2"


def test_topic_summary_keeps_older_results_and_excludes_mixed_mocks():
    row = {
        "section": cp.ENGLISH,
        "count": 5,
        "marks": 2.75,
        "attempted": 4,
        "ungraded": 0,
        "seconds": 50,
        "correct": 3,
    }
    topic = {"mode": cp.TOPIC, "topic": "Grammar", "sections": [row]}
    old = dict(row)
    old.pop("correct")
    result = cp.topic_progress(
        [topic, dict(topic, sections=[old]), dict(topic, mode=cp.FULL)]
    )
    assert len(result) == 1
    assert result[0]["Score %"] == 55 and result[0]["Accuracy %"] == 75
    assert result[0]["Skipped"] == 2 and result[0]["Seconds per question"] == 10
    assert cp.topic_progress([dict(topic, sections=[old])])[0]["Accuracy %"] is None


def test_snapshot_is_isolated_expires_and_excludes_credentials(monkeypatch):
    now = [0]

    class Clock:
        @staticmethod
        def monotonic():
            return now[0]

    monkeypatch.setattr(progress, "time", Clock)
    identity = {"username": "A", "recovery_id": uuid4().hex}
    state = dict(
        identity,
        student_assessment_started=True,
        submission_id="id",
        custom_api_key="never store this",
        saved_choices={},
        assessment_start_time=10,
        saved_reviews={1},
        pdf_context="private input",
    )
    progress.checkpoint(state)
    state["saved_reviews"].clear()
    assert not progress.restore(dict(identity, username="B"))
    assert not progress.restore(dict(identity, recovery_id="different"))
    restored = dict(identity)
    assert progress.restore(restored)
    assert restored["saved_reviews"] == {1} and restored["assessment_start_time"] == 10
    assert "custom_api_key" not in restored and "pdf_context" not in restored
    now[0] += 6 * 3600 + 1
    assert not progress.restore(dict(identity))


class Storage:
    def __init__(self):
        self.attempts = {}
        self.leaderboard = []
        self.commits = 0
        self.fail = None

    def connect(self):
        storage = self

        class Connection:
            pending = None
            board = None

            def cursor(self):
                return self

            def execute(self, sql, params):
                if "INSERT INTO attempts" in sql:
                    assert "ON CONFLICT (submission_id) DO NOTHING" in sql
                    self.rowcount = int(params[8] not in storage.attempts)
                    if self.rowcount:
                        self.pending = params
                elif "INSERT INTO leaderboard" in sql:
                    self.board = params

            def commit(self):
                storage.commits += 1
                fail, storage.fail = storage.fail, None
                if fail == "before":
                    raise psycopg2.OperationalError("simulated failed write")
                if self.pending:
                    storage.attempts[self.pending[8]] = self.pending
                if self.board:
                    storage.leaderboard.append(self.board)
                if fail == "after":
                    raise psycopg2.OperationalError("simulated lost acknowledgement")

            def rollback(self):
                self.pending = self.board = None

            def close(self):
                pass

        return Connection()


@pytest.fixture
def simulated(monkeypatch):
    store = Storage()
    monkeypatch.chdir(flow.ROOT)
    monkeypatch.setattr(auth_utils, "sync_session_state", lambda: None)
    monkeypatch.setattr(db_utils, "init_db", lambda conn: None)
    monkeypatch.setattr(db_utils, "get_db_connection", store.connect)
    monkeypatch.setattr(pd, "read_sql_query", lambda *a, **k: pd.DataFrame())
    monkeypatch.setattr(llm_utils, "generate_gemini_questions", flow.batch_of(flow.MCQ))
    monkeypatch.setattr(llm_utils, "grade_written_answer", lambda *a: None)
    monkeypatch.setattr(
        llm_utils,
        "explain_wrong_answer",
        lambda *a: pytest.fail("unsolicited explanation"),
    )
    login = uuid4().hex

    def open_page():
        at = AppTest.from_file(flow.PORTAL, default_timeout=60)
        for k, v in {
            "authenticated": True,
            "username": "mock",
            "user_role": "student",
            "recovery_id": login,
        }.items():
            at.session_state[k] = v
        at.run()
        assert not at.exception
        return at

    yield open_page, store
    progress.forget({"username": "mock", "recovery_id": login})


def click(at, label):
    next(b for b in at.button if b.label == label).click().run()
    assert not at.exception


def standard(open_page):
    at = flow.select_round(open_page(), "Other / Custom...")
    at.text_input[0].set_value("Arithmetic").run()
    return flow.start(at)


@pytest.mark.parametrize("failure", ["before", "after"])
def test_failed_standard_save_is_frozen_and_retry_is_safe(simulated, failure):
    open_page, store = simulated
    store.fail = failure
    at = standard(open_page)
    at.radio(key="sq_1").set_value("a) 4").run()
    flow.submit(at)
    assert not at.radio
    frozen = at.session_state["pending_submission"]["duration"]
    at = open_page()
    assert not at.radio
    click(at, "Retry save")
    assert len(store.attempts) == len(store.leaderboard) == 1
    assert next(iter(store.attempts.values()))[1:5] == (1, 10, 10, frozen)
    metrics = {m.label: m.value for m in at.metric}
    assert metrics["Accuracy"] == "100.0%" and metrics["Score"] == "10.0%"


@pytest.mark.parametrize("failure", ["before", "after"])
def test_refresh_restores_company_timer_and_retry_does_not_duplicate(
    simulated, failure
):
    open_page, store = simulated
    at = flow.select_round(open_page(), placement.PLACEMENT_DOMAIN, cp.MOCK)
    at.selectbox(key="practice_mode").select(cp.TOPIC).run()
    flow.start(at)
    at.radio[0].set_value("a) 4")
    at.checkbox[0].check().run()
    started = at.session_state["company_run"]["started"]
    at = open_page()
    assert at.radio[0].value == "a) 4" and at.checkbox[0].value
    assert at.session_state["company_run"]["started"] == started
    store.fail = failure
    flow.submit(at)
    assert len(store.attempts) == int(failure == "after")
    assert not any(b.label == "Take Another Assessment" for b in at.button)
    frozen = at.session_state["company_run"]["rows"][0].copy()
    at = open_page()
    assert store.commits == 1
    assert at.session_state["company_run"]["rows"][0] == frozen
    click(at, "Retry save")
    assert store.commits == 2
    assert len(store.attempts) == len(store.leaderboard) == 1
    assert at.session_state["company_run"]["saved"]
    click(at, "Take Another Assessment")
    assert "company_run" not in at.session_state


def test_notebook_can_reach_later_mistakes_even_if_first_five_are_wrong(simulated):
    open_page, store = simulated
    at = open_page()
    state = {}
    for i in range(8):
        label = "English" if i == 7 else "Maths"
        progress.remember(state, label, dict(flow.MCQ, ques=f"Sum {i}?"))
    at.session_state["mistakes"] = state["mistakes"]
    at.run()
    at.selectbox(key="revise_topic").select("Maths").run()
    click(at, "Retry missed questions")
    assert len(at.session_state["drill"]["items"]) == 5
    click(at, "Check answers")
    click(at, "Next questions")
    items = at.session_state["drill"]["items"]
    assert [q["ques"] for _, q in items] == ["Sum 5?", "Sum 6?"]
    drill_id = at.session_state["drill"]["id"]
    at.radio(key=f"revision_{drill_id}_1").set_value("a) 4").run()
    click(at, "Check answers")
    assert not any(b.label == "Next questions" for b in at.button)
    book = at.session_state["mistakes"]
    assert len(book) == 7
    assert {q["ques"] for q in book.values()} == {
        f"Sum {i}?" for i in range(8) if i != 5
    }
    assert store.commits == 0 and not store.leaderboard


def test_notebook_and_explanations_never_resubmit(simulated, monkeypatch):
    open_page, store = simulated
    calls = []

    def explain(*args):
        calls.append(args)
        return "Extra help"

    monkeypatch.setattr(llm_utils, "explain_wrong_answer", explain)
    at = standard(open_page)
    at.radio(key="sq_1").set_value("b) 5")
    at.checkbox(key="review_1").check().run()
    at = open_page()
    assert at.radio(key="sq_1").value == "b) 5"
    assert at.checkbox(key="review_1").value
    flow.submit(at)
    assert not calls
    click(at, "Explain my mistake")
    at.run()
    assert len(calls) == 1 and calls[0][2] == "a) 4"
    click(at, "Retry missed questions")
    next(r for r in at.radio if r.key.startswith("revision_")).set_value("a) 4").run()
    click(at, "Check answers")
    assert not at.session_state["mistakes"]
    assert store.commits == 1 and len(store.attempts) == 1
