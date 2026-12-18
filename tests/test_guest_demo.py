from pathlib import Path
from unittest.mock import Mock

from streamlit.testing.v1 import AppTest

import db_utils

APP = Path(__file__).resolve().parents[1] / "app.py"


def test_guest_demo_runs_without_a_database_or_login(monkeypatch):
    initialize = Mock(
        side_effect=AssertionError("The guest demo must not open the database")
    )
    monkeypatch.setattr(db_utils, "initialize_database", initialize)
    app = AppTest.from_file(str(APP), default_timeout=30)
    app.query_params["demo"] = "1"
    app.run()

    assert not app.exception
    assert app.title[0].value == "Learning Analytics guest demo"
    assert app.metric[0].value == "3"
    assert "authenticated" not in app.session_state
    initialize.assert_not_called()

    app.selectbox[0].select("Study skills").run()
    assert app.metric[1].value == "76%"
    app.radio[0].set_value("Retrieval practice").run()
    next(
        button for button in app.button if button.label == "Check answer"
    ).click().run()
    assert "Correct" in app.success[0].value
    initialize.assert_not_called()


def test_sign_in_page_links_to_guest_demo(monkeypatch):
    initialize = Mock()
    monkeypatch.setattr(db_utils, "initialize_database", initialize)
    app = AppTest.from_file(str(APP), default_timeout=30).run()

    next(
        button for button in app.button if button.label == "Try the guest demo"
    ).click().run()

    assert not app.exception
    assert app.title[0].value == "Learning Analytics guest demo"
    initialize.assert_called_once()
