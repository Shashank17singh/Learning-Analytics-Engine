import matplotlib.pyplot as plt
import seaborn as sns
import streamlit as st

import auth_utils
import theme_utils
from db_utils import initialize_database


def setup_portal():
    st.set_page_config(
        page_title="Assessment & Analytics Portal",
        page_icon="",
        layout="wide",
        initial_sidebar_state="collapsed",
    )

    theme_utils.inject_custom_theme()
    theme_utils.configure_matplotlib_dark()


    initialize_database()


    auth_utils.sync_session_state()

    _, col2 = st.columns([8, 1])
    with col2:
        if st.button("Logout", key="logout_btn", use_container_width=True):
            auth_utils.logout_user()
            st.switch_page("app.py")



def show_completion_plot(attempts, palette, *, show_trend):
    fig, ax = plt.subplots(figsize=(7, 4.5))
    sns.scatterplot(
        data=attempts,
        x="time_taken_seconds",
        y="score_percentage",
        hue="passed",
        palette=palette,
        s=60,
        alpha=0.85,
        ax=ax,
    )
    if show_trend:
        sns.regplot(
            data=attempts,
            x="time_taken_seconds",
            y="score_percentage",
            scatter=False,
            color="black",
            line_kws={"linestyle": "--", "linewidth": 1.5},
            ax=ax,
        )
    ax.set_title("Completion Duration vs. Score Performance", fontweight="bold")
    ax.set_xlabel("Time Taken (Seconds)")
    ax.set_ylabel("Score %")
    st.pyplot(fig)
    plt.close(fig)


def show_competency_breakdown(attempts, title):
    fig, ax = plt.subplots(figsize=(7, 4.5))
    tier_counts = attempts["Performance Tier"].value_counts()
    ax.pie(
        tier_counts,
        labels=tier_counts.index,
        autopct="%1.1f%%",
        startangle=140,
        colors=["#99ff99", "#66b3ff", "#ff9999"],
        wedgeprops={"width": 0.4, "edgecolor": "white"},
    )
    ax.set_title(title, fontweight="bold")
    st.pyplot(fig)
    plt.close(fig)
