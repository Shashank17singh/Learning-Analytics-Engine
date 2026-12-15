"""Shared assessment controls. Local anchors let students move without losing answers."""

import math

import pandas as pd
import streamlit as st


def format_time_str(seconds):
    if pd.isna(seconds):
        return ""
    minutes, seconds = divmod(max(0, int(seconds)), 60)
    hours, minutes = divmod(minutes, 60)
    return " ".join(
        part
        for part in (
            f"{hours}h" if hours else "",
            f"{minutes}m" if minutes else "",
            f"{seconds}s",
        )
        if part
    )


def show_countdown(seconds):
    left = max(0, math.ceil(seconds))
    label = f"Time remaining · {left // 60:02}:{left % 60:02}"
    if left <= 60:
        st.warning(f"{label} · Only saved answers count when time expires.")
    elif left <= 300:
        st.warning(label)
    else:
        st.info(label)


def review_control(number, key):
    st.markdown(f'<span id="exam-q{number}"></span>', unsafe_allow_html=True)
    return st.checkbox(f"Mark Q{number} for review", key=key)


def navigation(slot, count, answered, marked):
    """Use only the generated ordinal for each anchor, never model text."""
    links = []
    for n in range(1, count + 1):
        symbol = "★" if n in marked else "✓" if n in answered else "○"
        links.append(f"[{symbol} {n}](#exam-q{n})")
    slot.markdown(
        f"**{len(answered)}/{count} answered** · {count - len(answered)} unanswered · {len(marked)} marked for review  \n"
        "Jump to a question · ✓ answered · ○ unanswered · ★ review\n\n"
        + "　".join(links)
    )
