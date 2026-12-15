"""Short-lived recovery and revision data, isolated by validated login and learner."""

import time
from copy import deepcopy
from threading import Lock

import placement
from question_sets import stem_key

# Avoid storing student responses, document excerpts or API keys in a new database.
# The browser's validated login identifies a process-local, size-bounded snapshot.
_MAX_LOGINS = 128
_TTL = 6 * 3600
_lock = Lock()
_snapshots = {}
_STANDARD = (
    "student_assessment_started",
    "assessment_set",
    "assessment_start_time",
    "time_limit_mins",
    "cm_val",
    "im_val",
    "selected_domain",
    "selected_subject",
    "difficulty_level",
    "placement_round",
    "num_questions",
    "submission_id",
    "pending_submission",
    "saved_choices",
    "saved_reviews",
)


def _key(state):
    return (state.get("username"), state.get("recovery_id"))


def forget(state):
    with _lock:
        _snapshots.pop(_key(state), None)


def _expire(now):
    for key, (expires, _) in list(_snapshots.items()):
        if expires <= now:
            del _snapshots[key]


def checkpoint(state):
    key = _key(state)
    if not all(key):
        return
    run = state.get("company_run")
    data = {}
    if run and run.get("owner") == key[0] and not run.get("saved"):
        data["company_run"] = run
    elif state.get("student_assessment_started"):
        data = {name: state[name] for name in _STANDARD if name in state}
    if data:
        data["custom_ai_provider"] = state.get("custom_ai_provider", "System Default")
    if state.get("mistakes"):
        data["mistakes"] = state["mistakes"]
    snapshot = deepcopy(data)
    with _lock:
        now = time.monotonic()
        _expire(now)
        _snapshots.pop(key, None)
        if snapshot:
            if len(_snapshots) >= _MAX_LOGINS:
                del _snapshots[next(iter(_snapshots))]
            _snapshots[key] = (now + _TTL, snapshot)


def restore(state):
    """Restore once per new browser session, before any answer widgets are drawn."""
    key = _key(state)
    if not all(key) or state.get("_loaded_login") == key:
        return False
    if "_loaded_login" in state:
        for field in (
            *_STANDARD,
            "company_run",
            "mistakes",
            "standard_summary",
            "custom_api_key",
            "custom_ai_provider",
            "drill",
            "company_draft",
            "question_draft",
            "pdf_context",
        ):
            state.pop(field, None)
    state["_loaded_login"] = key
    with _lock:
        _expire(time.monotonic())
        if key not in _snapshots:
            return False
        _, snapshot = _snapshots[key]
    state.update(deepcopy(snapshot))
    run = state.get("company_run")
    if run and run["phase"] == "active":
        prefix = f"practice_{run['token']}_{len(run['rows'])}"
        for q in run["questions"]:
            n = q["qno"]
            widget = f"{prefix}_{n}"
            state[widget + "_review"] = n in run["flagged"]
            if n in run["answers"]:
                answer, language = run["answers"][n]
                state[widget] = (
                    f"{answer}) {q['options'][answer]}"
                    if q["type"] == "single_mcq"
                    else answer
                )
                if language:
                    state[widget + "_lang"] = language
    elif state.get("student_assessment_started") and not state.get(
        "pending_submission"
    ):
        for n, choice in state.get("saved_choices", {}).items():
            widget = f"sq_{n}"
            answer = choice["selected"]
            state[f"review_{n}"] = n in state.get("saved_reviews", set())
            if choice["type"] == "multi_mcq":
                for i, k in enumerate(choice["options"]):
                    state[f"{widget}_{i}"] = k in placement.choice_keys(answer or [])
            elif answer is not None:
                state[widget] = answer
            if choice.get("language"):
                state[widget + "_language"] = choice["language"]
    return bool(run or state.get("student_assessment_started"))


def remember(state, label, question):
    """Keep the latest 100 missed objective items without storing the learner's answer."""
    if question["type"] in placement.WRITTEN_TYPES:
        return
    book = state.setdefault("mistakes", {})
    key = (label, stem_key(question["ques"]))
    book.pop(key, None)
    book[key] = {
        k: question.get(k, "")
        for k in ("type", "ques", "options", "correct", "explanation")
    }
    while len(book) > 100:
        del book[next(iter(book))]


def solution(question):
    if question["type"] == "numerical":
        return str(question["correct"])
    keys = placement.choice_keys(question["correct"])
    return ", ".join(f"{k}) {v}" for k, v in question["options"].items() if k in keys)
