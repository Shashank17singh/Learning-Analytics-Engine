"""Streamlit controls for company practice. Each section has its own clock."""

import json
import time
from uuid import uuid4

import psycopg2
import streamlit as st
from pypdf import PdfReader
from pypdf.errors import PyPdfError

import company_practice as cp
import daily_practice as daily
import llm_utils
import placement
import practice_session as progress
import question_sets
from db_utils import database, save_attempt
from exam_ui import navigation, review_control, show_countdown


def _reference():
    st.caption(
        "Upload a past paper you can share with the selected AI provider. "
        "The first 12,000 characters guide question style. The practice plan controls counts and timing."
    )
    pdf = st.file_uploader("Previous-year paper", type="pdf", key="practice_paper")
    if not pdf:
        return None
    try:
        chunks = []
        size = 0
        for page in PdfReader(pdf).pages:
            chunk = (page.extract_text() or "").strip()
            chunks.append(chunk)
            size += len(chunk)
            if size >= 12000:
                break
        reference = "\n".join(chunks).strip()[:12000]
    except (PyPdfError, ValueError, OSError, KeyError):
        st.error("Could not read this PDF. Try an unlocked, text-based file.")
        return None
    if not reference:
        st.error("No text found. Upload a searchable copy of the paper.")
        return None
    return reference


def _preview(plan):
    sections = plan.sections
    count = sum(s.count for s in sections)
    minutes = sum(s.minutes for s in sections)
    st.markdown(f"#### {count} questions · {minutes} minutes")
    rows = ["Section | Questions | Minutes", "--- | ---: | ---:"]
    rows.extend(f"{s.name} | {s.count} | {s.minutes}" for s in sections)
    st.markdown("\n".join(rows))
    st.caption(
        "Each section locks when submitted or when time expires. Loading time is excluded. "
        "Each question is worth 1 mark. Skips score 0. Quantitative aptitude covers maths."
    )
    if any(s.kind != "single_mcq" for s in sections):
        st.caption(
            "AI reviews written answers for partial credit. Code is reviewed without execution."
        )
    if plan.mode == daily.MODE:
        return
    if plan.company == "HCLTech" and plan.role.startswith("Ascend"):
        st.caption(
            "[HCLTech Ascend](https://www.hcltech.com/careers/campus-hiring) describes "
            "about 90 minutes of cognitive testing and 60–90 minutes of coding or technical testing. "
            "Spoken English and listening are outside this written mock."
        )
    if plan.company == "TCS NQT":
        st.caption(
            "[TCS NQT hiring, 2024–26 batches](https://www.tcs.com/careers/india/tcs-all-india-nqt-hiring) "
            "lists 75 minutes for Foundation and 115 for Advanced. Choose Integrated for both."
        )


def _adjust_sections(sections, company, role, mode):
    """Let students match the section counts and times on their placement notice."""
    with st.expander("Adjust question counts and timers"):
        st.caption("Set a count to zero to leave a section out.")
        selected = []
        for s in sections:
            key = f"plan_{company}_{role}_{mode}_{s.name}"
            left, right = st.columns(2)
            count = left.number_input(
                f"{s.name} · questions",
                min_value=0,
                max_value=60 if s.kind == "single_mcq" else 5,
                value=s.count,
                key=key + "_count",
            )
            minutes = right.number_input(
                f"{s.name} · minutes",
                min_value=1,
                max_value=180,
                value=s.minutes,
                key=key + "_minutes",
                disabled=not count,
            )
            if count:
                selected.append(cp.Section(s.name, count, minutes))
        return tuple(selected)


def configure(catalog, history):
    st.markdown("### Company placement practice")
    st.caption(
        "These are unofficial practice plans. Daily aptitude uses built-in questions. Other modes use AI."
    )
    left, right = st.columns(2)
    company = left.selectbox("Company", list(cp.PROFILES), key="practice_company")
    roles = cp.PROFILES[company]
    role = right.selectbox(
        "Job role / track", list(roles), key=f"practice_role_{company}"
    )
    profile = roles[role]
    mode = st.selectbox("Assessment", [*cp.MODES, daily.MODE], key="practice_mode")
    if mode == daily.MODE:
        _daily_plan(company, role, history.get((company, role), []))
        return
    topics = cp.topic_choices(catalog)
    focus = None
    topic = ""
    reference = None
    if mode in (cp.SECTION, cp.TOPIC):
        focus = st.selectbox("Section", list(topics), key="practice_section")
        if mode == cp.TOPIC:
            topic = st.selectbox("Topic", topics[focus], key=f"practice_topic_{focus}")
    elif mode == cp.WEAK:
        scores = cp.section_scores(history.get((company, role), []))
        if not scores:
            st.info(
                "Complete a mock or a sectional test for this company and role first."
            )
            return
        focus = next(iter(scores))
        st.info(
            f"Your lowest section score for this role is {focus} ({scores[focus]:.1f}%)."
        )
    elif mode == cp.PAST:
        reference = _reference()
        if not reference:
            return
    elif mode == cp.APTITUDE and not any(
        s.name in cp.COGNITIVE for s in profile.sections
    ):
        st.caption(
            "This role has a technical mock. This optional aptitude set uses general section timings."
        )
    sections = cp.sections_for(profile, mode, focus)
    adjusted = _adjust_sections(sections, company, role, mode)
    if not adjusted:
        st.info("Include at least one question to start practice.")
        return
    default_level = profile.difficulty
    if focus:
        default_level, prior = cp.recommended_level(
            history.get((company, role), []), focus, profile.difficulty
        )
        if prior is not None:
            st.caption(
                f"Your recent {focus} score is {prior:.1f}%. Suggested difficulty · {default_level}. You can change it below."
            )
    left, right = st.columns(2)
    difficulty = left.select_slider(
        "Difficulty",
        ["Easy", "Medium", "Hard"],
        value=default_level,
        key=f"practice_level_{company}_{role}_{focus}_{default_level}",
    )
    penalty = 0
    if any(s.kind == "single_mcq" for s in adjusted):
        penalty = right.selectbox(
            "Deduction per wrong MCQ", [0.0, 0.25, 0.5], key="practice_penalty"
        )
    target = st.selectbox(
        "Personal target for each section",
        [0, 50, 60, 65, 70, 75, 80, 85, 90, 95, 100],
        format_func=lambda n: f"{n}%" if n else "Off",
        key="practice_target",
        help="A practice goal. It does not affect your saved grade or represent a hiring cutoff.",
    )
    plan = cp.Plan(
        company,
        role,
        mode,
        adjusted,
        difficulty,
        topic,
        penalty,
        adjusted != sections,
        target,
    )
    _preview(plan)
    if mode == cp.FULL:
        if plan.adjusted or penalty or difficulty != profile.difficulty:
            st.caption(
                f"For readiness, use the preset sections and timers, {profile.difficulty} difficulty "
                "and no deduction. This custom result will still appear in section progress."
            )
        else:
            st.caption(
                "Each section has equal weight in readiness. The test score counts individual marks."
            )
    _start_button(plan, reference)


def _daily_plan(company, role, attempts):
    day = daily.day_number()
    covered, streak, active_days = daily.activity(attempts, day)
    st.markdown("#### Today's aptitude practice")
    st.caption(
        "No AI key required. These general aptitude questions rotate at midnight in India. "
        "The mixed set starts with your lowest recent section score for this role. "
        "Each skill uses up to three graded visits. Untried skills follow."
    )
    left, middle, right = st.columns(3)
    left.metric("Skills practised today", f"{len(covered)}/{len(daily.SKILLS)}")
    middle.metric("Day streak", streak)
    right.metric("Active days in the last 7", f"{active_days}/7")
    st.caption(
        "For this company and role, a skill counts after you save at least one answer in a daily set. "
        "Repeats use the same questions and count once per day. Yesterday's streak stays open until midnight."
    )
    choices = ["Mixed · all four skills", *daily.SKILLS]
    if len(covered) == len(daily.SKILLS):
        st.success("You've practised all four skills today.")
    elif covered:
        choices.insert(0, daily.REMAINING)
        st.write(
            "Still to practise · "
            + ", ".join(s for s in daily.SKILLS if s not in covered)
        )
    focus = st.selectbox("Daily set", choices, key="daily_focus")
    sections = daily.sections(attempts, focus, covered=covered)
    recent = dict(daily.priorities(attempts))
    first = sections[0].name
    if recent[first] is not None:
        st.info(f"Start with {first} · recent score {recent[first]:.1f}%")
    target = st.selectbox(
        "Personal target for each section",
        [0, 50, 60, 70, 80, 90, 100],
        key="daily_target",
        format_func=lambda n: f"{n}%" if n else "Off",
    )
    plan = cp.Plan(
        company,
        role,
        daily.MODE,
        sections,
        "Medium",
        adjusted=focus == daily.REMAINING,
        target=target,
    )
    _preview(plan)
    st.caption(
        "Daily sets count toward section progress. Full-mock readiness stays separate."
    )
    _start_button(plan, None, day)


def _start_button(plan, reference, day=None):
    if st.button("Start Assessment Now", type="primary", key="practice_start"):
        run = {
            "plan": plan,
            "owner": st.session_state.username,
            "token": uuid4().hex,
            "reference": reference,
            "rows": [],
            "reviews": [],
            "phase": "ready",
            "practice_day": day,
        }
        _start_section(run)


def _start_section(run):
    plan = run["plan"]
    section = plan.sections[len(run["rows"])]
    if plan.mode == daily.MODE:
        questions = daily.questions(plan, section, run["practice_day"])
    else:
        draft = st.session_state.setdefault("company_draft", {})
        with st.spinner(f"Preparing {section.name}…"):
            questions = cp.generate_section(
                plan,
                section,
                llm_utils.generate_gemini_questions,
                run["reference"],
                draft=draft,
                owner=(run["owner"], st.session_state.get("custom_ai_provider")),
            )
        if not questions:
            st.error(question_sets.retry_message(draft, section.count))
            return
    run.update(
        questions=questions, answers={}, flagged=set(), started=None, phase="active"
    )
    st.session_state.company_run = run
    progress.checkpoint(st.session_state)
    st.rerun()


def _reset():
    st.session_state.pop("company_run", None)
    st.session_state.pop("company_draft", None)
    progress.checkpoint(st.session_state)
    st.rerun()


def _remaining(run, section):
    return run["started"] + section.minutes * 60 - time.time()


@st.fragment(run_every="2s")
def _clock():
    run = st.session_state.get("company_run")
    if not run or run["phase"] != "active":
        return
    section = run["plan"].sections[len(run["rows"])]
    remaining = _remaining(run, section)
    if remaining <= 0:
        st.rerun()
    show_countdown(remaining)


def _lock_section(run, section):
    elapsed = max(1, min(section.minutes * 60, int(time.time() - run["started"])))
    run.setdefault("locked_seconds", elapsed)
    run["phase"] = "grading"
    progress.checkpoint(st.session_state)
    with st.spinner("Scoring this section…"):
        row, review = cp.score_section(
            section,
            run["questions"],
            run["answers"],
            run["locked_seconds"],
            run["plan"].penalty,
            llm_utils.grade_written_answer,
        )
    row["reviews"] = len(run["flagged"])
    for i, item in enumerate(review, 1):
        item["flagged"] = i in run["flagged"]
    run.pop("locked_seconds", None)
    run["rows"].append(row)
    run["reviews"].append(review)
    run["phase"] = (
        "finished" if len(run["rows"]) == len(run["plan"].sections) else "ready"
    )
    progress.checkpoint(st.session_state)
    st.rerun()


@st.fragment
def _questions():
    run = st.session_state.get("company_run")
    if not run or run["phase"] != "active":
        return
    index = len(run["rows"])
    section = run["plan"].sections[index]
    key = f"practice_{run['token']}_{index}"
    answers = {}
    navigator = st.empty()
    flagged = set()
    for q in run["questions"]:
        number = q["qno"]
        widget = f"{key}_{number}"
        if review_control(number, widget + "_review"):
            flagged.add(number)
        if q.get("topic") and run["plan"].mode == daily.MODE:
            st.caption(q["topic"])
        st.markdown(f"**Q{number}**\n\n{q['ques']}")
        language = ""
        if section.kind == "single_mcq":
            options = [f"{k}) {q['options'][k]}" for k in "abcd"]
            choice = st.radio(
                f"Answer {number}",
                options,
                index=None,
                key=widget,
                label_visibility="collapsed",
            )
            answer = choice[0] if choice else ""
            st.button(
                "Clear selection",
                key=widget + "_clear",
                on_click=_clear,
                args=(widget,),
            )
        else:
            if section.kind == "coding":
                language = st.selectbox(
                    f"Language for Q{number}", placement.LANGUAGES, key=widget + "_lang"
                )
            answer = st.text_area(
                f"Answer {number}",
                key=widget,
                max_chars=placement.MAX_ANSWER_CHARS,
                height=240,
                help="Click outside the answer box to save before the timer expires.",
            ).strip()
        if answer:
            answers[number] = (answer, language)
    if _remaining(run, section) <= 0:
        _lock_section(run, section)
    run["answers"] = answers
    run["flagged"] = flagged
    progress.checkpoint(st.session_state)
    navigation(navigator, section.count, answers, flagged)
    st.caption(
        f"{len(answers)} of {section.count} answered · Submitted sections cannot be reopened."
    )
    final = index + 1 == len(run["plan"].sections)
    if st.button(
        "Finish & Submit Assessment" if final else "Submit section", type="primary"
    ):
        _lock_section(run, section)
    _discard()


def _clear(key):
    st.session_state[key] = None


def _discard():
    if st.checkbox("End practice without saving", key="discard_practice") and st.button(
        "Discard this attempt"
    ):
        _reset()


def _save(conn, run, score):
    plan = run["plan"]
    detail = json.dumps(
        {
            "company": plan.company,
            "role": plan.role,
            "mode": plan.mode,
            "practice_day": run.get("practice_day"),
            "difficulty": plan.difficulty,
            "topic": plan.topic,
            "sections": run["rows"],
            "penalty": plan.penalty,
            "adjusted": plan.adjusted,
            "target": plan.target,
        }
    )
    save_attempt(
        conn,
        owner=run["owner"],
        marks=score["marks"],
        count=score["possible"],
        percent=score["percent"],
        seconds=score["seconds"],
        reviews=sum(row.get("reviews", 0) for row in run["rows"]),
        maximum=score["possible"],
        token=run["token"],
        domain=placement.PLACEMENT_DOMAIN,
        subject=plan.subject,
        difficulty=plan.difficulty,
        detail=detail,
    )


def _review(run, score):
    pending = sum(row["ungraded"] for row in run["rows"])
    if pending:
        st.warning(
            f"Waiting for {pending} written or coding grade(s). This attempt is locked and has not been saved. "
            "Keep this session open to retry."
        )
        if st.button("Retry missing grades", type="primary"):
            with st.spinner("Reviewing pending answers…"):
                cp.retry_ungraded(run, llm_utils.grade_written_answer)
                progress.checkpoint(st.session_state)
            st.rerun()
    elif score["attempted"]:
        st.markdown(f"### Score · {score['percent']:.1f}%")
        st.caption(
            f"{score['marks']:.2f} / {score['possible']} marks · {score['seconds'] // 60}m {score['seconds'] % 60}s"
        )
    else:
        st.warning("No answers could be scored. This attempt was not saved.")
    objective = [r for r in run["rows"] if r.get("correct") is not None]
    answered = sum(r["attempted"] for r in objective)
    if answered:
        correct = sum(r["correct"] for r in objective)
        st.caption(
            f"Objective accuracy · {100 * correct / answered:.1f}% · {correct} correct out of {answered} attempted"
        )
    target = run["plan"].target
    rows = [
        "Section | Answered | Marks | Score | Time",
        "--- | ---: | ---: | ---: | ---:",
    ]
    for row in run["rows"]:
        pct = cp.totals([row])["percent"]
        status = "Ungraded" if pct is None else f"{pct:.1f}%"
        if row["ungraded"]:
            status = f"{row['ungraded']} pending"
        elif target and pct is not None:
            status += " · Target met" if pct >= target else f" · Below {target}%"
        rows.append(
            f"{row['section']} | {row['attempted']}/{row['count']} | "
            f"{row['marks']:.2f}/{row['count'] - row['ungraded']} | "
            f"{status} | {row['seconds'] // 60}m {row['seconds'] % 60}s"
        )
    st.markdown("\n".join(rows))
    if target and not pending and score["attempted"]:
        below = [
            r["section"] for r in run["rows"] if cp.totals([r])["percent"] < target
        ]
        if below:
            st.info(f"Below your {target}% target · " + ", ".join(below))
        else:
            st.success(f"Every section met your {target}% practice target.")
    if score["attempted"] and not pending:
        scores = cp.section_scores([{"sections": run["rows"]}])
        if scores and min(scores.values()) < 100:
            st.info(f"Practise next · {next(iter(scores))}")
    notes = cp.study_notes(run)
    if notes:
        st.download_button(
            "Save missed and marked questions",
            notes,
            file_name="practice-review.txt",
            mime="text/plain",
        )
    for row, reviews in zip(run["rows"], run["reviews"]):
        with st.expander(f"Review · {row['section']}"):
            for i, review in enumerate(reviews, 1):
                q = review["question"]
                points = review["points"]
                label = "Ungraded" if points is None else f"{points:g} / 1"
                if review.get("flagged"):
                    label += " · Marked for review"
                st.markdown(f"**Q{i} · {label}**\n\n{q['ques']}")
                answer = review["answer"]
                if q["type"] == "single_mcq":
                    st.write("Your answer", q["options"].get(answer, "Skipped"))
                    st.write("Correct answer", q["options"][q["correct"]])
                else:
                    st.code(answer or "Skipped", language=None)
                    st.write(review.get("feedback", ""))
                    st.write("Reference", q["correct"])
                st.write(q.get("explanation", ""))
                st.divider()
    if pending or run.get("save_pending"):
        _discard()
    elif st.button("Take Another Assessment", type="primary"):
        _reset()


def render_run():
    run = st.session_state.company_run
    plan = run["plan"]
    st.markdown(f"### {plan.company} · {plan.role}")
    st.caption(" · ".join(filter(None, [plan.mode, plan.topic, plan.difficulty])))
    index = len(run["rows"])
    if run["phase"] == "finished":
        score = cp.totals(run["rows"])
        complete = not any(row["ungraded"] for row in run["rows"])
        if complete and score["attempted"] and not run.get("saved"):
            if run.get("save_pending"):
                st.error(
                    "Save not confirmed. Your answers and marks are locked. "
                    "Retry to confirm this result without grading it again."
                )
                if not st.button("Retry save", type="primary"):
                    _review(run, score)
                    return
            try:
                with database() as conn:
                    _save(conn, run, score)
            except psycopg2.Error:
                run["save_pending"] = True
                progress.checkpoint(st.session_state)
                st.rerun()
            else:
                run.pop("save_pending", None)
                run["saved"] = True
                for row, reviews in zip(run["rows"], run["reviews"]):
                    label = " · ".join(
                        filter(
                            None, [plan.company, plan.role, row["section"], plan.topic]
                        )
                    )
                    for review in reviews:
                        if review["answer"] and review["points"] != 1:
                            progress.remember(
                                st.session_state, label, review["question"]
                            )
                progress.checkpoint(st.session_state)
                st.rerun()
        _review(run, score)
        return
    section = plan.sections[index]
    st.markdown(f"#### Section {index + 1} of {len(plan.sections)} · {section.name}")
    if run["phase"] == "grading":
        st.info("This section is locked. Continue grading your saved answers.")
        if st.button("Continue grading", type="primary"):
            _lock_section(run, section)
        _discard()
        return
    if run["phase"] == "ready":
        st.success(
            f"{run['rows'][-1]['section']} is locked. Your next timer starts when the questions load."
        )
        st.write(f"{section.count} questions · {section.minutes} minutes")
        if st.button("Start next section", type="primary"):
            _start_section(run)
        _discard()
        return
    if run["started"] is None:
        run["started"] = time.time()
        progress.checkpoint(st.session_state)
    if _remaining(run, section) <= 0:
        _lock_section(run, section)
    _clock()
    _questions()


def analytics(history):
    if not history:
        return
    st.markdown("#### Company practice")
    st.caption(
        "Readiness gives every section equal weight. It averages up to three recent, fully graded "
        "full mocks with preset counts, timers and difficulty and no deduction. "
        "This is a practice measure only. Section progress includes other practice."
    )
    rows = [
        "Company | Role | Attempts | Readiness | Latest change | Lowest section",
        "--- | --- | ---: | ---: | ---: | ---",
    ]
    for (company, role), attempts in history.items():
        full = cp.readiness_scores(cp.PROFILES.get(company, {}).get(role), attempts)
        readiness = (
            f"{sum(full) / len(full):.1f}% ({len(full)} used)"
            if full
            else "No qualifying mock"
        )
        change = f"{full[-1] - full[-2]:+.1f} pp" if len(full) > 1 else "—"
        scores = cp.section_scores(attempts)
        weakest = (
            f"{next(iter(scores))} ({min(scores.values()):.1f}%)" if scores else "—"
        )
        rows.append(
            f"{company} | {role} | {len(attempts)} | {readiness} | {change} | {weakest}"
        )
    st.markdown("\n".join(rows))
    st.caption(
        "Latest change compares the last two qualifying mocks in percentage points (pp)."
    )

    for (company, role), attempts in history.items():
        pace = daily.pace(attempts)
        if pace:
            with st.expander(f"{company} · {role} · Speed and accuracy"):
                st.caption(
                    "Last three graded objective visits per skill with recorded correct counts. Seconds per answer includes time spent on skipped questions."
                )
                st.dataframe(pace, hide_index=True, width="stretch")
        topics = cp.topic_progress(attempts)
        if topics:
            with st.expander(f"{company} · {role} · Topic progress"):
                st.caption(
                    "Topic drills, weakest score first. Accuracy uses attempted objective items with recorded correct counts. Time includes skips."
                )
                st.dataframe(topics, hide_index=True, width="stretch")
        with st.expander(f"{company} · {role} · Section progress"):
            detail = [
                "Section | Score across attempts | Suggested level",
                "--- | ---: | ---",
            ]
            for name, pct in cp.section_scores(attempts).items():
                level, _ = cp.recommended_level(attempts, name, "More practice needed")
                detail.append(f"{name} | {pct:.1f}% | {level}")
            st.markdown("\n".join(detail))
            st.caption(
                "Suggested levels use your last three attempts per section once you have at least five graded questions."
            )
