"""Review saved results and practise missed questions without changing exam grades."""

from uuid import uuid4

import streamlit as st

import llm_utils
import placement
import practice_session as progress


def show_results(summary):
    pct = summary["percent"]
    st.markdown("### Assessment results")
    left, middle, right = st.columns(3)
    left.metric(
        "Score",
        f"{pct:.1f}%",
        help="Marks earned across the whole assessment, including any deduction.",
    )
    count = summary["objective_attempted"]
    middle.metric(
        "Accuracy",
        f"{100 * summary['correct'] / count:.1f}%" if count else "—",
        help="Correct objective answers divided by attempted objective questions. Skips, penalties and written marks are excluded.",
    )
    right.metric("Duration", summary["duration"])
    st.caption(
        f"{summary['marks']:.2f} / {summary['maximum']} marks · {summary['skipped']} skipped · "
        f"{summary['correct']} of {count} attempted objective answers correct · "
        + ("Passed" if pct >= 50 else "Below 50%")
    )
    if summary["errors"]:
        st.markdown("#### Review incorrect answers")
        st.caption(
            "Try these questions again in the Mistake notebook. Extra AI explanations are optional."
        )
        for item in summary["errors"]:
            q = item["question"]
            with st.expander(f"Q{q['qno']} · {q['ques']}"):
                answer = item["selected"]
                solution = progress.solution(q)
                st.write(
                    "Your answer",
                    ", ".join(answer) if isinstance(answer, list) else answer,
                )
                st.write("Correct answer", solution)
                if q.get("explanation"):
                    st.write(q["explanation"])
                if "extra" not in item and st.button(
                    "Explain my mistake", key=f"explain_{summary['id']}_{q['qno']}"
                ):
                    with st.spinner("Preparing an explanation…"):
                        item["extra"] = llm_utils.explain_wrong_answer(
                            q["ques"], str(answer), solution, q.get("explanation", "")
                        )
                if item.get("extra") and item["extra"] != q.get("explanation"):
                    st.write(item["extra"])
    if summary["written"]:
        st.markdown("#### Written feedback")
        for review in summary["written"]:
            grade = review["grade"]
            with st.expander(
                f"Q{review['qno']} · {grade['score']:.0f} / 100", expanded=True
            ):
                st.markdown(review["ques"])
                st.code(review["answer"], language=None)
                st.write(grade["feedback"])
                for title, items in (
                    ("What went well", grade["strengths"]),
                    ("What to improve", grade["gaps"]),
                ):
                    if items:
                        st.markdown(f"**{title}**")
                        st.markdown("\n".join(f"- {item}" for item in items))
                st.write("Reference", review["reference"])
    if st.button("Take Another Assessment", type="primary"):
        st.session_state.pop("standard_summary", None)
        st.rerun()


def _start_drill(state, book, keys):
    state.drill = {
        "items": [(key, book[key]) for key in keys[:5]],
        "remaining": keys[5:],
        "id": uuid4().hex,
    }
    st.rerun()


def notebook():
    state = st.session_state
    st.markdown("### Mistake notebook")
    st.caption(
        "Retry missed objective questions without affecting scores or rankings. "
        "Your latest 100 mistakes stay in memory for this login. Correct answers leave the notebook."
    )
    run = state.get("company_run")
    if state.get("student_assessment_started") or (run and not run.get("saved")):
        st.info(
            "Finish or discard the active assessment before opening revision questions."
        )
        return
    book = state.get("mistakes", {})
    if "drill" not in state:
        if not book:
            st.info("Missed questions from new tests will appear here.")
            return
        labels = sorted({label for label, _ in book})
        focus = st.selectbox(
            "Practise mistakes from", ["All topics", *labels], key="revise_topic"
        )
        keys = [key for key in book if focus == "All topics" or key[0] == focus]
        st.write(f"{len(keys)} questions to revisit")
        if st.button("Retry missed questions", type="primary"):
            _start_drill(state, book, keys)
        return

    drill = state.drill
    if "results" in drill:
        correct = sum(drill["results"].values())
        st.write(f"{correct} of {len(drill['items'])} correct in this set")
    answers = {}
    for i, (key, q) in enumerate(drill["items"], 1):
        st.caption(key[0])
        st.markdown(f"**Q{i}** · {q['ques']}")
        if "results" in drill:
            if drill["results"][key]:
                st.success("Correct · removed from the notebook")
            else:
                st.info("Keep practising · " + progress.solution(q))
            if q.get("explanation"):
                st.write(q["explanation"])
            continue
        widget = f"revision_{drill['id']}_{i}"
        if q["type"] == "numerical":
            value = st.text_input(f"Answer {i}", key=widget).strip()
            answers[key] = bool(value) and placement.answer_matches(value, q["correct"])
        else:
            options = [f"{k}) {v}" for k, v in q["options"].items()]
            if q["type"] == "multi_mcq":
                checked = [
                    opt
                    for j, opt in enumerate(options)
                    if st.checkbox(opt, key=f"{widget}_{j}")
                ]
                answers[key] = placement.choice_keys(checked) == placement.choice_keys(
                    q["correct"]
                )
            else:
                value = st.radio(f"Answer {i}", options, index=None, key=widget)
                answers[key] = bool(value) and value[0] == q["correct"]
    if "results" not in drill and st.button("Check answers", type="primary"):
        drill["results"] = answers
        for key, correct in answers.items():
            if correct:
                book.pop(key, None)
        progress.checkpoint(state)
        st.rerun()
    if "results" in drill:
        remaining = [k for k in drill.get("remaining", []) if k in book]
        if remaining:
            st.caption(f"{len(remaining)} more questions in this selection")
            if st.button("Next questions", type="primary"):
                _start_drill(state, book, remaining)
    if st.button("Back to notebook"):
        state.pop("drill", None)
        st.rerun()
