"""
Student portal interface.
Handles assessment configuration (topic, difficulty, AI selection),
assessment execution, scoring, and personal analytics tracking.
"""

import json
import time
import warnings
from uuid import uuid4

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import psycopg2
import seaborn as sns

warnings.filterwarnings("ignore", category=UserWarning, module="pandas")
import streamlit as st
from pypdf import PdfReader

import analytics
import company_portal
import company_practice
import llm_utils
import placement
import practice_review
import practice_session as progress
import question_sets
import theme_utils
from db_utils import database, initialize_database, save_attempt
from exam_ui import format_time_str, navigation, review_control, show_countdown

st.set_page_config(
    page_title="Assessment & Analytics Portal",
    page_icon="",
    layout="wide",
    initial_sidebar_state="collapsed",
)

theme_utils.inject_custom_theme()
theme_utils.configure_matplotlib_dark()


initialize_database()


import auth_utils

auth_utils.sync_session_state()

col1, col2 = st.columns([8, 1])
with col2:
    if st.button("Logout", key="logout_btn", use_container_width=True):
        auth_utils.logout_user()
        st.switch_page("app.py")


if not st.session_state.authenticated or st.session_state.user_role == "admin":
    st.switch_page("app.py")
    st.stop()


if st.session_state.user_role != "admin":
    if (
        st.session_state.get("assessment_owner", st.session_state.username)
        != st.session_state.username
    ):
        for key in (
            "assessment_set",
            "saved_choices",
            "saved_reviews",
            "pending_submission",
            "question_draft",
            "company_draft",
            "incorrect_answers",
            "pdf_context",
        ):
            st.session_state.pop(key, None)
        st.session_state.student_assessment_started = False
    st.session_state.assessment_owner = st.session_state.username
    if progress.restore(st.session_state):
        st.info(
            "Restored your saved assessment. The original time limit still applies."
        )
    if (
        (
            st.session_state.get("student_assessment_started")
            or st.session_state.get("company_run")
        )
        and st.session_state.get("custom_ai_provider", "System Default")
        != "System Default"
        and not st.session_state.get("custom_api_key")
    ):
        provider = st.session_state.custom_ai_provider
        st.session_state.custom_api_key = st.text_input(
            f"Re-enter your {provider} key for AI grading or new sections",
            type="password",
            key="recovery_provider_key",
        )
    if (
        st.session_state.get("company_run", {}).get("owner")
        != st.session_state.username
    ):
        st.session_state.pop("company_run", None)
    with database() as conn:
        df_my = pd.read_sql_query(
            "SELECT * FROM attempts WHERE LOWER(TRIM(student_name)) = %s ORDER BY attempt_id ASC",
            conn,
            params=(st.session_state.username.lower(),),
        )
    if not df_my.empty:
        if "max_marks" not in df_my:
            df_my["max_marks"] = df_my["total_questions"]
        df_my["max_marks"] = df_my["max_marks"].fillna(df_my["total_questions"])
    practice_history = company_practice.history(
        df_my.get("company_result", []), df_my.get("difficulty", [])
    )
    student_tabs = st.tabs(
        [
            "Take Assessment",
            "Performance & Analytics",
            "Leaderboard",
            "Mistake notebook",
        ]
    )

    with student_tabs[0]:
        if st.session_state.get("company_run"):
            company_portal.render_run()
        elif st.session_state.get("standard_summary"):
            practice_review.show_results(st.session_state.standard_summary)
        elif not st.session_state.get("student_assessment_started", False):
            st.markdown("### Assessment Setup & Configuration")
            st.caption(
                "Saved answers can resume after refresh in this login while the app stays running. Timers continue. Logging out clears recovery and revision data."
            )

            @st.fragment
            def render_ai_config():
                st.markdown("#### AI Model & Provider")
                provider = st.selectbox(
                    "Select AI Provider (Use your own API key)",
                    ["System Default", "Google Gemini", "OpenAI", "Groq", "Anthropic"],
                )
                user_api_key = ""
                if provider != "System Default":
                    user_api_key = st.text_input("Enter your API Key", type="password")
                    if user_api_key:
                        st.success(f"{provider} API Key applied!")
                st.session_state.custom_ai_provider = provider
                st.session_state.custom_api_key = user_api_key
                st.markdown("---")

                source_type = st.radio(
                    "Select Assessment Source:",
                    [
                        "Select Topic from Catalog",
                        "Company placement practice",
                        "Upload Study Material (PDF)",
                    ],
                    horizontal=True,
                )

                pdf_context = None
                ai_domain = ""
                ai_subject = ""
                custom_topic = ""

                if source_type == "Upload Study Material (PDF)":
                    uploaded_file = st.file_uploader(
                        "Upload a PDF document to generate questions from its contents",
                        type=["pdf"],
                    )
                    if uploaded_file is not None:
                        try:
                            reader = PdfReader(uploaded_file)
                            text = ""
                            for page in reader.pages:
                                page_text = page.extract_text()
                                if page_text:
                                    text += page_text + "\n"
                            pdf_context = text[:30000]
                            if not pdf_context.strip():
                                st.error("No text found. Upload a searchable PDF.")
                                return
                            st.success(
                                f"Successfully extracted {len(pdf_context)} characters from the PDF."
                            )

                            ai_domain = "Custom PDF"
                            ai_subject = uploaded_file.name
                            custom_topic = f"PDF: {uploaded_file.name}"
                            st.session_state.selected_domain = ai_domain
                            st.session_state.selected_subject = ai_subject
                            st.session_state.custom_topic = custom_topic
                            st.session_state.pdf_context = pdf_context
                        except Exception as e:  # noqa: BLE001
                            st.error(f"Error reading PDF: {e}")
                            return
                else:
                    try:
                        with open("domains_catalog.json", "r", encoding="utf-8") as f:
                            ai_domains_catalog = json.load(f)
                    except FileNotFoundError:
                        ai_domains_catalog = {
                            "General": ["General Knowledge", "Custom Topic..."]
                        }

                    if source_type == "Company placement practice":
                        company_portal.configure(ai_domains_catalog, practice_history)
                        return

                    current_level = ai_domains_catalog
                    selections = []
                    labels = [
                        "Broad Domain",
                        "Branch / Course",
                        "Category / Specialization",
                        "Topic / Exam",
                    ]

                    level_idx = 0
                    custom_triggered = False

                    while isinstance(current_level, dict):
                        options = list(current_level.keys()) + ["Other / Custom..."]
                        label = (
                            labels[level_idx]
                            if level_idx < len(labels)
                            else f"Level {level_idx + 1}"
                        )
                        selection = st.selectbox(
                            f"Search/Select {label}:",
                            options,
                            key=f"sel_{level_idx}",
                            index=None,
                            placeholder="Select an option...",
                        )

                        if selection is None:
                            break

                        if selection == "Other / Custom...":
                            custom_triggered = True
                            break

                        selections.append(selection)
                        current_level = current_level[selection]
                        level_idx += 1

                    if selections == [
                        placement.PLACEMENT_DOMAIN,
                        company_practice.MOCK,
                    ]:
                        company_portal.configure(ai_domains_catalog, practice_history)
                        return

                    if not custom_triggered and isinstance(current_level, list):
                        options = current_level + ["Other / Custom..."]
                        label = (
                            labels[level_idx]
                            if level_idx < len(labels)
                            else "Specific Subject"
                        )
                        final_selection = st.selectbox(
                            f"Search/Select {label}:",
                            options,
                            key="sel_final",
                            index=None,
                            placeholder="Select an option...",
                        )

                        if final_selection is None:
                            pass
                        elif final_selection == "Other / Custom...":
                            custom_triggered = True
                        else:
                            selections.append(final_selection)

                    ai_domain = selections[0] if selections else "Custom"

                    if custom_triggered:
                        custom_topic_input = st.text_input(
                            "Type your custom topic / specialization here:", value=""
                        )
                        if not selections:
                            ai_domain = "Custom"
                            ai_subject = custom_topic_input
                            custom_topic = custom_topic_input
                        else:
                            ai_subject = " - ".join(selections[1:]) + (
                                " - " + custom_topic_input if custom_topic_input else ""
                            )
                            ai_subject = ai_subject.strip(" -")
                            custom_topic = (
                                f"{ai_domain} - {ai_subject}"
                                if ai_domain != "Custom"
                                else custom_topic_input
                            )
                    else:
                        ai_subject = (
                            " - ".join(selections[1:])
                            if len(selections) > 1
                            else "General Knowledge"
                        )
                        custom_topic = f"{ai_domain} - {ai_subject}"

                        if not custom_topic.strip() or custom_topic.strip() == "-":
                            custom_topic = "General Knowledge"
                            ai_subject = "General Knowledge"

                    st.session_state.selected_domain = ai_domain
                    st.session_state.selected_subject = ai_subject
                    st.session_state.custom_topic = custom_topic
                    st.session_state.pdf_context = None

                exam_rules = {
                    "GATE": {
                        "q": 65,
                        "cm": 1,
                        "im": -0.33,
                        "time": 180,
                        "diff": "Hard",
                    },
                    "CAT": {"q": 66, "cm": 3, "im": -1, "time": 120, "diff": "Hard"},
                    "CUET (UG)": {
                        "q": 50,
                        "cm": 5,
                        "im": -1,
                        "time": 45,
                        "diff": "Medium",
                    },
                    "CUET (PG)": {
                        "q": 75,
                        "cm": 4,
                        "im": -1,
                        "time": 105,
                        "diff": "Medium",
                    },
                    "UPSC": {
                        "q": 100,
                        "cm": 2,
                        "im": -0.66,
                        "time": 120,
                        "diff": "Hard",
                    },
                    "CLAT": {
                        "q": 120,
                        "cm": 1,
                        "im": -0.25,
                        "time": 120,
                        "diff": "Medium",
                    },
                }
                placement_round = placement.round_for(ai_domain, ai_subject)
                if source_type == "Upload Study Material (PDF)" and not uploaded_file:
                    pass
                elif placement_round:
                    round_rules = placement.ROUNDS[placement_round]
                    matched_exam = None
                    num_questions_chosen = round_rules.questions
                    time_val = round_rules.minutes
                    cm_val = 1
                    im_val = 0
                    st.info(f"**{placement_round}:** {round_rules.summary}")
                    difficulty_level = st.select_slider(
                        "Select Difficulty:",
                        options=["Easy", "Medium", "Hard"],
                        value=round_rules.difficulty,
                    )
                    st.write(
                        f"**Questions:** {round_rules.questions} | **Time Limit:** {round_rules.minutes} mins"
                    )
                    if placement_round == "Coding Round":
                        st.caption(
                            "Coding answers are reviewed by AI against a rubric. Your code is not run."
                        )
                else:
                    matched_exam = question_sets.exam_preset(
                        exam_rules, ai_subject, ai_domain, custom_topic
                    )

                    if matched_exam:
                        st.info(
                            f"**{matched_exam} practice preset** · Check the format and marking against your exam notice."
                        )
                        q_val = exam_rules[matched_exam]["q"]
                        if not question_sets.is_mock(ai_subject, custom_topic):
                            q_val = max(10, q_val // 3)
                            st.caption(
                                f"Note: Adjusted to {q_val} questions for a single subject section."
                            )

                        num_questions_chosen = q_val
                        cm_val = exam_rules[matched_exam]["cm"]
                        im_val = exam_rules[matched_exam]["im"]
                        time_val = exam_rules[matched_exam]["time"]
                        difficulty_level = exam_rules[matched_exam]["diff"]

                        st.write(
                            f"**Questions:** {q_val} | **Time Limit:** {time_val} mins | **Marking:** +{cm_val} / {im_val} | **Difficulty:** {difficulty_level}"
                        )
                    else:
                        q_options = [5, 10, 15, 20, 25, 30, 40, 50]
                        col_q, col_diff = st.columns(2)
                        with col_q:
                            num_questions_chosen = st.select_slider(
                                "Number of Questions:",
                                options=q_options,
                                value=10,
                            )
                        with col_diff:
                            difficulty_level = st.select_slider(
                                "Select Difficulty:",
                                options=["Easy", "Medium", "Hard"],
                                value="Medium",
                            )
                        cm_val = 1
                        im_val = 0
                        time_val = None

                if not (
                    source_type == "Upload Study Material (PDF)" and not uploaded_file
                ):
                    st.write("")
                    _, center_col, _ = st.columns([1, 2, 1])
                    with center_col:
                        if st.button(
                            "Start Assessment Now",
                            type="primary",
                            use_container_width=True,
                        ):
                            st.session_state.difficulty_level = difficulty_level
                            st.session_state.cm_val = cm_val
                            st.session_state.im_val = im_val
                            st.session_state.time_limit_mins = time_val
                            st.session_state.num_questions = num_questions_chosen
                            st.session_state.placement_round = placement_round
                            st.session_state.force_submit = False
                            st.session_state.show_cancel_warning = False
                            st.session_state.incorrect_answers = []
                            st.session_state.saved_choices = {}
                            st.session_state.saved_reviews = set()

                            topic_for_gen = st.session_state.get(
                                "custom_topic", "General"
                            )
                            if not topic_for_gen.strip():
                                topic_for_gen = "General Knowledge"

                            pdf_context = st.session_state.get("pdf_context", None)

                            with st.spinner(
                                f"Preparing your {difficulty_level.lower()} assessment module on '{topic_for_gen}'..."
                            ):
                                draft = st.session_state.setdefault(
                                    "question_draft", {}
                                )
                                gen_qs = question_sets.prepare(
                                    llm_utils.generate_gemini_questions,
                                    topic_for_gen,
                                    num_questions_chosen,
                                    difficulty_level,
                                    context=pdf_context,
                                    exam_format=matched_exam or "Standard",
                                    instructions=round_rules.instructions
                                    if placement_round
                                    else None,
                                    kinds=question_sets.ROUND_TYPES[placement_round]
                                    if placement_round
                                    else question_sets.OBJECTIVE,
                                    draft=draft,
                                    scope=(
                                        st.session_state.username,
                                        provider,
                                        placement_round,
                                    ),
                                )

                            if gen_qs:
                                st.session_state.student_assessment_started = True
                                st.session_state.assessment_set = gen_qs
                                st.session_state.assessment_start_time = time.time()
                                st.session_state.submission_id = uuid4().hex
                                progress.checkpoint(st.session_state)
                                st.rerun()
                            else:
                                st.error(
                                    question_sets.retry_message(
                                        draft, num_questions_chosen
                                    )
                                )
                                st.session_state.student_assessment_started = False

            render_ai_config()
        else:
            assessment_set = st.session_state.get("assessment_set")
            if not assessment_set:
                st.warning("No questions loaded. Please start a new assessment.")
                st.session_state.student_assessment_started = False
                st.rerun()

            time_limit = st.session_state.get("time_limit_mins")
            time_str = f" |  Time Limit: {time_limit} mins" if time_limit else ""
            cm_val = st.session_state.get("cm_val", 1)
            im_val = st.session_state.get("im_val", 0)
            mark_str = (
                f" |  Marking: +{cm_val} / {im_val}"
                if cm_val != 1 or im_val != 0
                else ""
            )

            def time_remaining():
                # The clock and answer fragments can rerun independently.
                started = st.session_state.assessment_start_time
                return started + time_limit * 60 - time.time()

            if time_limit and "pending_submission" not in st.session_state:

                @st.fragment(run_every="2s")
                def show_time_left():
                    if not st.session_state.get("student_assessment_started"):
                        return
                    remaining = time_remaining()
                    show_countdown(remaining)
                    if remaining <= 0 and not st.session_state.get("force_submit"):
                        st.session_state.force_submit = True
                        st.rerun()

                if time_remaining() > 0:
                    show_time_left()

            def clear_radio(qno):
                st.session_state[f"sq_{qno}"] = None

            @st.fragment
            def render_assessment():
                if "pending_submission" in st.session_state:
                    pending = st.session_state.pending_submission
                    if pending.get("saving"):
                        st.error(
                            "Could not confirm your save. Your answers and marks are locked. Retry to confirm this result."
                        )
                        if st.button("Retry save", type="primary"):
                            finish_submission(pending)
                        return
                    st.error(
                        "Some answers could not be graded. Your answers are locked. "
                        "This attempt has not been saved. Keep this session open to retry."
                    )
                    for qno, choice in pending["choices"].items():
                        if (
                            choice["selected"]
                            and qno not in pending["grades"]
                            and choice["type"] in placement.WRITTEN_TYPES
                        ):
                            st.write(f"Q{qno} · Awaiting review")
                            st.code(choice["selected"], language=None)
                    if st.button("Retry missing grades", type="primary"):
                        finish_submission(pending)
                    elif st.button("Discard unsaved attempt"):
                        st.session_state.pop("pending_submission")
                        st.session_state.student_assessment_started = False
                        st.session_state.assessment_set = None
                        st.session_state.saved_choices = {}
                        progress.checkpoint(st.session_state)
                        st.rerun()
                    return
                st.markdown(
                    f"**Answering {len(assessment_set)} Randomized Questions**{time_str}{mark_str}"
                )
                navigator = st.empty()
                user_choices = {}
                marked, answered = set(), set()
                for idx, q_data in enumerate(assessment_set, 1):
                    qno = q_data.get("qno", idx)
                    if review_control(idx, f"review_{qno}"):
                        marked.add(idx)
                    ques = q_data.get("ques", "")
                    qtype = q_data.get("type", "single_mcq")
                    correct = q_data.get("correct", "")
                    explanation = q_data.get("explanation", "")
                    options = q_data.get("options", {})

                    if qtype in placement.WRITTEN_TYPES:
                        st.markdown(f"**Q{idx}.**\n\n{ques}")
                    else:
                        st.markdown(f"**Q{idx}. {ques}**")

                    c_val = None
                    language = ""
                    if qtype in placement.WRITTEN_TYPES:
                        if qtype == "coding":
                            language = st.selectbox(
                                f"Language for Q{idx}:",
                                placement.LANGUAGES,
                                key=f"sq_{qno}_language",
                            )
                        c_val = st.text_area(
                            f"Your answer for Q{idx}:",
                            height=320 if qtype != "written" else 180,
                            max_chars=placement.MAX_ANSWER_CHARS,
                            key=f"sq_{qno}",
                            help="Your answer is saved when you click outside this box.",
                        )
                        c_val = c_val.strip() if c_val and c_val.strip() else None
                    elif qtype == "numerical":
                        c_val = st.text_input(
                            f"Your answer for Q{idx}:", key=f"sq_{qno}"
                        )
                        c_val = c_val.strip() if c_val.strip() else None
                    elif qtype == "multi_mcq":
                        opts = [f"{k}) {v}" for k, v in options.items() if v]
                        c_val = []
                        for i, opt in enumerate(opts):
                            if st.checkbox(opt, key=f"sq_{qno}_{i}"):
                                c_val.append(opt)
                    else:  # single_mcq
                        opts = [f"{k}) {v}" for k, v in options.items() if v]
                        c_val = st.radio(
                            f"Select answer for Q{idx}:",
                            opts,
                            index=None,
                            key=f"sq_{qno}",
                        )
                        st.button(
                            "Clear Selection",
                            key=f"clear_{qno}",
                            on_click=clear_radio,
                            args=(qno,),
                        )

                    if c_val:
                        answered.add(idx)
                    user_choices[qno] = {
                        "type": qtype,
                        "selected": c_val,
                        "correct": correct,
                        "options": options,
                        "explanation": explanation,
                        "ques": ques,
                        "language": language,
                    }

                    st.write("")

                navigation(navigator, len(assessment_set), answered, marked)
                expired = bool(time_limit and time_remaining() <= 0)
                if expired:
                    # A late widget change must not overwrite the last on-time snapshot.
                    user_choices = st.session_state.saved_choices
                    marked = st.session_state.saved_reviews
                    st.session_state.show_cancel_warning = False
                else:
                    st.session_state.saved_choices = user_choices
                    st.session_state.saved_reviews = marked
                    progress.checkpoint(st.session_state)
                col_btn1, col_btn2 = st.columns(2)
                with col_btn1:
                    submit_assessment = st.button(
                        " Finish & Submit Assessment",
                        type="primary",
                        use_container_width=True,
                    )
                with col_btn2:
                    cancel_assessment = st.button(
                        " Go Back / End Test Early",
                        type="secondary",
                        use_container_width=True,
                    )

                if cancel_assessment and not expired:
                    st.session_state.show_cancel_warning = True

                if st.session_state.get("show_cancel_warning", False):
                    st.warning(
                        "Are you sure you want to end the test early? Your progress will be lost and not saved."
                    )
                    col_y, col_n = st.columns(2)
                    with col_y:
                        if st.button("Yes, End Test", type="primary"):
                            st.session_state.show_cancel_warning = False
                            st.session_state.student_assessment_started = False
                            st.session_state.saved_choices = {}
                            st.session_state.assessment_set = None
                            st.session_state.assessment_start_time = None
                            progress.checkpoint(st.session_state)
                            st.rerun()
                    with col_n:
                        if st.button("No, Continue Test"):
                            st.session_state.show_cancel_warning = False
                            st.rerun()

                if (
                    expired
                    or submit_assessment
                    or st.session_state.get("force_submit", False)
                ):
                    if st.session_state.get("force_submit"):
                        st.session_state.force_submit = False

                    duration = max(
                        1, int(time.time() - st.session_state.assessment_start_time)
                    )
                    if time_limit:
                        duration = min(duration, time_limit * 60)
                    finish_submission(
                        {
                            "choices": user_choices,
                            "marked": marked,
                            "duration": duration,
                            "grades": {},
                        }
                    )

            def finish_submission(submission):
                st.session_state.pending_submission = submission
                progress.checkpoint(st.session_state)
                user_choices = submission["choices"]
                duration = submission["duration"]
                marked = submission["marked"]
                grades = submission["grades"]
                for qno, choice in user_choices.items():
                    if (
                        choice["type"] in placement.WRITTEN_TYPES
                        and choice["selected"]
                        and qno not in grades
                    ):
                        with st.spinner(f"Reviewing your answer to Q{qno}..."):
                            grade = llm_utils.grade_written_answer(
                                choice["ques"],
                                choice["selected"],
                                f"{choice['correct']}\n{choice['explanation']}",
                                choice["type"],
                                choice["language"],
                            )
                        if grade is not None:
                            grades[qno] = grade
                            progress.checkpoint(st.session_state)
                if any(
                    choice["type"] in placement.WRITTEN_TYPES
                    and choice["selected"]
                    and qno not in grades
                    for qno, choice in user_choices.items()
                ):
                    st.session_state.pending_submission = submission
                    st.rerun()
                with st.container():
                    errors = []
                    correct_count = 0
                    incorrect_count = 0
                    unattempted_count = 0
                    written_marks = 0.0
                    written_reviews = []
                    total_q = len(assessment_set)
                    reviews_used_count = len(marked)
                    if not user_choices:
                        unattempted_count = total_q

                    for qno, choice_data in user_choices.items():
                        c_val = choice_data["selected"]
                        qtype = choice_data["type"]
                        correct = choice_data["correct"]
                        options = choice_data["options"]
                        ques = choice_data["ques"]

                        if (
                            c_val is None
                            or (isinstance(c_val, list) and len(c_val) == 0)
                            or c_val == ""
                        ):
                            unattempted_count += 1
                            continue

                        if qtype in placement.WRITTEN_TYPES:
                            grade = grades[qno]
                            written_marks += grade["score"] / 100
                            written_reviews.append(
                                {
                                    "qno": qno,
                                    "ques": ques,
                                    "answer": c_val,
                                    "reference": correct,
                                    "grade": grade,
                                }
                            )
                            continue

                        is_correct = False

                        if qtype == "numerical":
                            if placement.answer_matches(c_val, correct):
                                is_correct = True
                        elif qtype == "multi_mcq":
                            is_correct = placement.choice_keys(
                                c_val
                            ) == placement.choice_keys(correct)
                        else:  # single_mcq
                            selected_letter = (
                                str(c_val).split(")", 1)[0].strip().lower()
                            )
                            is_correct = (
                                selected_letter in options
                                and selected_letter == correct
                            )

                        if is_correct:
                            correct_count += 1
                        else:
                            incorrect_count += 1
                            errors.append(
                                {"question": assessment_set[qno - 1], "selected": c_val}
                            )

                    cm_val = st.session_state.get("cm_val", 1)
                    im_val = st.session_state.get("im_val", 0)

                    graded_q = total_q
                    raw_score = (
                        correct_count + written_marks
                    ) * cm_val + incorrect_count * im_val
                    max_possible_score = graded_q * cm_val

                    score_percentage = (
                        max(0.0, (raw_score / max_possible_score) * 100.0)
                        if max_possible_score > 0
                        else 0.0
                    )

                    if unattempted_count == total_q:
                        st.session_state.student_assessment_started = False
                        st.session_state.assessment_set = None
                        st.session_state.pop("pending_submission", None)
                        progress.checkpoint(st.session_state)
                        st.warning(
                            "You did not attempt any questions. This attempt will not be saved."
                        )
                        if st.button("Return to Dashboard"):
                            st.session_state.assessment_set = None
                            st.session_state.assessment_start_time = None
                            progress.checkpoint(st.session_state)
                            st.rerun()
                        st.stop()

                    submission["saving"] = True
                    token = st.session_state.setdefault("submission_id", uuid4().hex)
                    subject = st.session_state.get("selected_subject", "General")
                    progress.checkpoint(st.session_state)
                    try:
                        with database() as conn:
                            save_attempt(
                                conn,
                                owner=st.session_state.username,
                                marks=raw_score,
                                count=graded_q,
                                percent=score_percentage,
                                seconds=duration,
                                reviews=reviews_used_count,
                                maximum=max_possible_score,
                                token=token,
                                domain=st.session_state.get(
                                    "selected_domain", "General"
                                ),
                                subject=subject,
                                difficulty=st.session_state.get(
                                    "difficulty_level", "Medium"
                                ),
                            )
                    except psycopg2.Error:
                        st.rerun()
                    for item in errors:
                        progress.remember(st.session_state, subject, item["question"])
                    st.session_state.standard_summary = {
                        "id": token,
                        "marks": raw_score,
                        "maximum": max_possible_score,
                        "percent": score_percentage,
                        "correct": correct_count,
                        "objective_attempted": correct_count + incorrect_count,
                        "skipped": unattempted_count,
                        "duration": format_time_str(duration),
                        "errors": errors,
                        "written": written_reviews,
                    }
                    st.session_state.pop("pending_submission", None)
                    st.session_state.student_assessment_started = False
                    st.session_state.assessment_set = None
                    st.session_state.saved_choices = {}
                    st.session_state.saved_reviews = set()
                    progress.checkpoint(st.session_state)
                    st.rerun()

            render_assessment()
    with student_tabs[1]:
        st.markdown(
            f"### Personal Performance & Analytics: **{st.session_state.username.title()}**"
        )
        company_portal.analytics(practice_history)
        if df_my.empty:
            st.info(
                "You haven't completed any assessments yet. Take an assessment in Tab 1 to see your personal learning analytics here!"
            )
        else:
            df_my["passed"] = df_my["passed"].astype(bool)
            m1, m2, m3, m4 = st.columns(4)
            m1.metric("Total Assessments", len(df_my))
            m2.metric("Average Score", f"{df_my['score_percentage'].mean():.1f}%")
            m3.metric("Highest Score", f"{df_my['score_percentage'].max():.1f}%")
            m4.metric(
                "Success Rate", f"{(df_my['passed'].sum() / len(df_my)) * 100:.1f}%"
            )

            st.divider()

            df_my["Performance Tier"] = pd.cut(
                df_my["score_percentage"],
                bins=[-np.inf, 49.99, 74.99, 100],
                labels=[
                    "Needs Improvement (<50%)",
                    "Competent (50-74%)",
                    "Distinction (75-100%)",
                ],
            )

            row1_col1, row1_col2 = st.columns(2)
            with row1_col1:
                fig1, ax1 = plt.subplots(figsize=(7, 4.5))
                sns.histplot(
                    df_my["score_percentage"],
                    kde=True,
                    color="#1E40AF",
                    bins=12,
                    ax=ax1,
                )
                if len(df_my) > 0:
                    ax1.axvline(
                        df_my["score_percentage"].mean(),
                        color="red",
                        linestyle="--",
                        label=f"Mean: {df_my['score_percentage'].mean():.1f}%",
                    )
                    ax1.axvline(
                        df_my["score_percentage"].median(),
                        color="green",
                        linestyle="-.",
                        label=f"Median: {df_my['score_percentage'].median():.1f}%",
                    )
                ax1.set_title(
                    "Personal Score Distribution (Histogram & KDE)", fontweight="bold"
                )
                ax1.set_xlabel("Score %")
                ax1.legend()
                st.pyplot(fig1)
                plt.close(fig1)

            with row1_col2:
                fig2, ax2 = plt.subplots(figsize=(7, 4.5))
                sns.scatterplot(
                    data=df_my,
                    x="time_taken_seconds",
                    y="score_percentage",
                    hue="passed",
                    palette={True: "#2ca02c", False: "#d62728"},
                    s=60,
                    alpha=0.85,
                    ax=ax2,
                )
                if len(df_my) > 1:
                    sns.regplot(
                        data=df_my,
                        x="time_taken_seconds",
                        y="score_percentage",
                        scatter=False,
                        color="black",
                        line_kws={"linestyle": "--", "linewidth": 1.5},
                        ax=ax2,
                    )
                ax2.set_title(
                    "Completion Duration vs. Score Performance", fontweight="bold"
                )
                ax2.set_xlabel("Time Taken (Seconds)")
                ax2.set_ylabel("Score %")
                st.pyplot(fig2)
                plt.close(fig2)

            row2_col1, row2_col2 = st.columns(2)
            with row2_col1:
                fig4, ax4 = plt.subplots(figsize=(7, 4.5))
                t_counts = df_my["Performance Tier"].value_counts()
                ax4.pie(
                    t_counts,
                    labels=t_counts.index,
                    autopct="%1.1f%%",
                    startangle=140,
                    colors=["#99ff99", "#66b3ff", "#ff9999"],
                    wedgeprops={"width": 0.4, "edgecolor": "white"},
                )
                ax4.set_title("Personal Competency Breakdown", fontweight="bold")
                st.pyplot(fig4)
                plt.close(fig4)

            st.divider()
            st.markdown("#### Assessment History")
            df_my_display = df_my.copy()
            df_my_display["attempt_date"] = pd.to_datetime(
                df_my_display["attempt_date"]
            )
            df_my_display["passed"] = df_my_display["passed"].apply(
                lambda x: "Passed" if x else "Failed"
            )
            df_my_display["time_taken_seconds"] = df_my_display[
                "time_taken_seconds"
            ].apply(format_time_str)
            st.dataframe(
                df_my_display[
                    [
                        "attempt_id",
                        "attempt_date",
                        "subject",
                        "score",
                        "max_marks",
                        "total_questions",
                        "score_percentage",
                        "time_taken_seconds",
                        "passed",
                        "difficulty",
                    ]
                ],
                width="stretch",
                hide_index=True,
                column_config={
                    "attempt_id": "Attempt ID",
                    "subject": "Assessment",
                    "attempt_date": st.column_config.DatetimeColumn(
                        "Attempt Date", format="DD-MM-YYYY HH:mm:ss"
                    ),
                    "score": "Score",
                    "max_marks": "Max marks",
                    "total_questions": "Total Questions",
                    "score_percentage": st.column_config.NumberColumn(
                        "Score %", format="%.1f%%"
                    ),
                    "time_taken_seconds": "Time Taken",
                    "passed": "Result",
                    "difficulty": "Difficulty",
                },
            )

    with student_tabs[2]:

        @st.fragment
        def render_leaderboard():
            with database() as conn:
                leaderboard_table(conn)

        def leaderboard_table(conn):
            st.markdown("### Leaderboard & Rankings")

            df_filters = pd.read_sql_query(
                "SELECT DISTINCT domain, subject FROM attempts WHERE LOWER(TRIM(student_name)) = %s",
                conn,
                params=(st.session_state.username.strip().lower(),),
            )

            if df_filters.empty:
                st.info(
                    "You haven't taken any assessments yet. Complete an assessment to unlock its leaderboard!"
                )
                return

            col1, col2, col3 = st.columns(3)
            with col1:
                domains = ["All"] + sorted(
                    df_filters["domain"].dropna().unique().tolist()
                )
                selected_domain = st.selectbox(
                    "Filter by Domain", domains, key="lb_domain"
                )
            with col2:
                if selected_domain == "All":
                    subjects_list = sorted(
                        df_filters["subject"].dropna().unique().tolist()
                    )
                else:
                    subjects_list = sorted(
                        df_filters[df_filters["domain"] == selected_domain]["subject"]
                        .dropna()
                        .unique()
                        .tolist()
                    )
                subjects = ["All"] + subjects_list
                selected_subject = st.selectbox(
                    "Filter by Subject", subjects, key="lb_subject"
                )
            with col3:
                df_diffs = pd.read_sql_query(
                    "SELECT DISTINCT difficulty FROM attempts", conn
                )
                difficulties = ["All"] + sorted(
                    df_diffs["difficulty"].dropna().unique().tolist()
                )
                selected_difficulty = st.selectbox(
                    "Filter by Difficulty", difficulties, key="lb_diff"
                )

            query = "SELECT student_name, score, COALESCE(max_marks, total_questions) AS max_marks, score_percentage, domain, subject, difficulty FROM attempts WHERE 1=1"
            params = []
            if selected_domain != "All":
                query += " AND domain = %s"
                params.append(selected_domain)
            if selected_subject != "All":
                query += " AND subject = %s"
                params.append(selected_subject)
            if selected_difficulty != "All":
                query += " AND difficulty = %s"
                params.append(selected_difficulty)

            df_all = pd.read_sql_query(query, conn, params=params)

            if not df_all.empty:
                allowed_combinations = set(
                    zip(df_filters["domain"], df_filters["subject"])
                )
                df_all = df_all[
                    df_all.apply(
                        lambda row: (
                            (row["domain"], row["subject"]) in allowed_combinations
                        ),
                        axis=1,
                    )
                ]

            if not df_all.empty:
                df_lb = analytics.leaderboard_rows(df_all).head(50)

                df_lb = df_lb.rename(
                    columns={
                        "student_name": "Student",
                        "score": "Score",
                        "max_marks": "Max marks",
                        "score_percentage": "Score %",
                        "domain": "Domain",
                        "subject": "Subject",
                        "difficulty": "Difficulty",
                    },
                )

                ranks = range(1, len(df_lb) + 1)
                df_lb.insert(0, "Rank", ranks)
                st.dataframe(
                    df_lb,
                    width="stretch",
                    hide_index=True,
                    column_config={
                        "Score %": st.column_config.NumberColumn(
                            "Score %", format="%.1f%%"
                        )
                    },
                )
            else:
                st.info("Leaderboard is currently empty for the selected filters.")

        render_leaderboard()

    with student_tabs[3]:
        practice_review.notebook()
