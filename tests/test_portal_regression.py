"""Behavioural checks with synthetic learners only. No live services."""

from pathlib import Path
from unittest.mock import MagicMock

import matplotlib.pyplot as plt
import pandas as pd
import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

import auth_utils
import company_practice as cp
import db_utils
import placement
from exam_ui import format_time_str
from ml_models import BASE_FEATURES, AssessmentAnalyticsModel

ROOT = Path(__file__).resolve().parents[1]


def sample(n=20):
    return pd.DataFrame(
        [
            {
                "attempt_id": i + 1,
                "student_name": f"student{i % 4}",
                "score": i % 10,
                "total_questions": 10,
                "score_percentage": float(i % 10) * 10,
                "passed": int(i % 10 >= 5),
                "time_taken_seconds": 55 + i,
                "reviews_used": 0,
                "attempt_date": f"2026-01-{i + 1:02}",
                "difficulty": "Medium",
                "domain": "Practice",
                "subject": "Maths",
            }
            for i in range(n)
        ]
    )


@pytest.mark.parametrize(
    ("duration", "value"),
    [
        (600, "10m 0s"),
        (1200, "20m 0s"),
        (1800, "30m 0s"),
        (3601, "1h 1s"),
        (0, "0s"),
        (None, ""),
    ],
)
def test_elapsed_time(duration, value):
    assert format_time_str(duration) == value


def test_answer_key_formats_and_zero():
    assert placement.choice_keys("C, a") == placement.choice_keys(
        ["a) one", "c) three"]
    )
    assert placement.choice_keys(["B", "A"]) != placement.choice_keys("a")
    assert placement.clean_questions(
        [{"type": "numerical", "ques": "Zero?", "correct": 0}]
    )


def test_forecasts_never_use_current_or_later_results():
    model = AssessmentAnalyticsModel()
    attempts = sample()
    before = model.forecast_frame(attempts)
    attempts.loc[15:, ["score", "score_percentage", "time_taken_seconds", "passed"]] = 0
    after = model.forecast_frame(attempts.iloc[::-1])
    pd.testing.assert_frame_equal(
        before.loc[before.attempt_id <= 16, BASE_FEATURES],
        after.loc[after.attempt_id <= 16, BASE_FEATURES],
    )
    assert after.previous_percentage.iloc[0] == 0
    assert after.attempt_id.iloc[0] == 5
    assert after.previous_seconds.iloc[0] == 55


def test_sparse_history_and_identical_clusters():
    model = AssessmentAnalyticsModel()
    attempts = sample()
    attempts["student_name"] = [str(i) for i in range(20)]
    assert model.train_regression(attempts) is None
    assert not model.train_classifiers(attempts)
    attempts["score_percentage"] = 50
    attempts["time_taken_seconds"] = 120
    assert not model.train_clustering(attempts)


def test_adaptive_difficulty_is_local_to_section_and_recent_results():
    def row(name, marks):
        return {
            "sections": [
                {
                    "section": name,
                    "count": 5,
                    "attempted": 5,
                    "marks": marks,
                    "ungraded": 0,
                    "seconds": 45,
                }
            ]
        }

    records = [
        row(cp.MATH, 0),
        row(cp.MATH, 5),
        row(cp.VERBAL, 1),
        row(cp.MATH, 5),
        row(cp.MATH, 5),
    ]
    assert cp.recommended_level(records, cp.MATH, "Medium") == ("Hard", 100)
    assert cp.recommended_level(records, cp.VERBAL, "Medium") == ("Easy", 20)
    assert cp.recommended_level(records, cp.CODE, "Medium") == ("Medium", None)
    assert not cp.history([None, "", "invalid", "[]", '{"sections":[null]}'])


def test_notes_omit_student_code_and_include_marked_correct():
    run = {
        "plan": cp.Plan("IBM", "Analyst", cp.SECTION, (cp.PROGRAMMING,), "Medium"),
        "rows": [{"section": cp.CODE}],
        "reviews": [
            [
                {
                    "points": 1,
                    "flagged": True,
                    "answer": "personal solution",
                    "question": {
                        "type": "coding",
                        "ques": "Example Q",
                        "correct": "Expected approach",
                    },
                }
            ]
        ],
    }
    notes = cp.study_notes(run)
    assert (
        "Example Q" in notes
        and "Expected approach" in notes
        and "personal solution" not in notes
    )


def test_existing_database_widens_scores_and_preserves_previous_rows():
    cursor = MagicMock()
    cursor.fetchall.return_value = [
        ("attempts", "score", "integer"),
        ("leaderboard", "score", "integer"),
    ]
    db_utils._ensure_schema(cursor)
    sql = " ".join(c.args[0] for c in cursor.execute.call_args_list)
    assert sql.count("ALTER COLUMN score TYPE DOUBLE PRECISION") == 2
    assert "ADD COLUMN IF NOT EXISTS full_name" in sql and "max_marks" in sql
    assert "DROP " not in sql and "DELETE " not in sql


def test_database_cleanup_on_error(monkeypatch):
    con = MagicMock()
    monkeypatch.setattr(db_utils, "get_db_connection", lambda: con)
    with pytest.raises(RuntimeError), db_utils.database():
        raise RuntimeError("interrupted")
    con.close.assert_called_once()


def offline(monkeypatch):
    monkeypatch.chdir(ROOT)
    connections = []

    def connect():
        conn = MagicMock()
        connections.append(conn)
        return conn

    monkeypatch.setattr(db_utils, "get_db_connection", connect)
    monkeypatch.setattr(db_utils, "init_db", lambda c: None)
    monkeypatch.setattr(auth_utils, "sync_session_state", lambda: None)
    return connections


def test_admin_at_twenty_rows_including_all_ml_tabs(monkeypatch):
    connections = offline(monkeypatch)
    data = sample()

    def query(sql, *a, **kw):
        if "SELECT * FROM attempts" in sql:
            return data.copy()
        if "SELECT DISTINCT domain" in sql:
            return data[["domain", "subject", "difficulty"]].drop_duplicates()
        if "WHERE 1=1" in sql:
            return data.assign(max_marks=10)
        return pd.DataFrame()

    monkeypatch.setattr(pd, "read_sql_query", query)
    monkeypatch.setattr(st, "pyplot", lambda fig, **kw: plt.close(fig))
    at = AppTest.from_file(str(ROOT / "pages" / "Admin_Portal.py"), default_timeout=90)
    at.session_state["authenticated"] = True
    at.session_state["username"] = "test_admin"
    at.session_state["user_role"] = "admin"
    at.run()
    assert not at.exception, [e.message for e in at.exception]
    assert any("Silhouette" in metric.label for metric in at.metric)
    assert all(c.close.called for c in connections)


def test_registration_stores_name_and_closes_connection(monkeypatch):
    connections = offline(monkeypatch)

    def fake_connect():
        c = MagicMock()
        c.cursor.return_value.fetchone.return_value = None
        connections.append(c)
        return c

    monkeypatch.setattr(db_utils, "get_db_connection", fake_connect)
    monkeypatch.setattr(auth_utils, "hash_password", lambda _: "fake-hash")
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60)
    at.session_state["authenticated"] = False
    at.run()
    for field, value in zip(
        list(at.text_input)[-4:],
        ["Demo Learner", "demo_learner", "Example-password", "Example-password"],
    ):
        field.set_value(value)
    next(b for b in at.button if b.label == "Create Account").click().run()
    assert not at.exception
    sql, params = connections[-1].cursor.return_value.execute.call_args.args
    assert "full_name" in sql and params == (
        "demo_learner",
        "fake-hash",
        "Demo Learner",
    )
    assert all(c.close.called for c in connections)
