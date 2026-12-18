"""Public activities backed by fictional data."""

import streamlit as st

SAMPLE_COHORTS = {
    "Data literacy": (72, 84, 90),
    "Study skills": (68, 76, 84),
}


def render_guest_demo() -> None:
    st.title("Learning Analytics guest demo")
    st.caption("Explore fictional assessment results and try a practice question.")

    if st.button("Return to sign in"):
        del st.query_params["demo"]
        st.rerun()

    st.header("Cohort results")
    cohort = st.selectbox("Sample cohort", tuple(SAMPLE_COHORTS))
    scores = SAMPLE_COHORTS[cohort]
    first, second = st.columns(2)
    first.metric("Learners", len(scores))
    second.metric("Average score", f"{sum(scores) / len(scores):.0f}%")
    st.dataframe(
        [
            {"Learner": f"Sample learner {index}", "Score": f"{score}%"}
            for index, score in enumerate(scores, start=1)
        ],
        hide_index=True,
    )

    st.header("Practice question")
    answer = st.radio(
        "Which study technique involves recalling information from memory?",
        ("Rereading", "Retrieval practice", "Highlighting"),
        index=None,
    )
    if st.button("Check answer", disabled=answer is None):
        if answer == "Retrieval practice":
            st.success(
                "Correct. Retrieval practice means recalling what you learned without looking it up."
            )
        else:
            st.info(
                "Try again. Think of testing what you remember before opening your notes."
            )
