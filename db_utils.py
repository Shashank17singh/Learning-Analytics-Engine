"""
Database connection and schema initialization using psycopg2.
"""

import os
import time
from contextlib import closing, contextmanager

import psycopg2
import streamlit as st

import auth_rules
import auth_utils


def get_db_connection():
    """Establish and return a connection to the PostgreSQL database."""
    db_url = st.secrets.get("DATABASE_URL", os.getenv("DATABASE_URL"))
    if not db_url:
        st.error("DATABASE_URL not found in secrets.")
        return None
    return psycopg2.connect(db_url)


@contextmanager
def database():
    """Close on normal return, errors and Streamlit reruns."""
    conn = get_db_connection()
    if conn is None:
        st.stop()
    with closing(conn):
        yield conn


def initialize_database():
    with database() as conn:
        init_db(conn)


def _ensure_admin(cur, admin_password):
    """
    Create the admin account, and retire the old default password.

    Without ADMIN_PASSWORD no admin is created. An existing admin still using the old
    default gets the configured password, or is disabled if none is configured.
    """
    cur.execute("SELECT TRIM(password) FROM login WHERE username = 'admin'")
    row = cur.fetchone()
    if row is None:
        if admin_password:
            cur.execute(
                "INSERT INTO login (username, password, role, status) VALUES ('admin', %s, 'admin', 'active')",
                (auth_utils.hash_password(admin_password),),
            )
        return
    if row[0] != auth_utils.legacy_hash("admin123"):
        return
    if admin_password:
        cur.execute(
            "UPDATE login SET password = %s WHERE username = 'admin'",
            (auth_utils.hash_password(admin_password),),
        )
    else:
        cur.execute("UPDATE login SET status = 'disabled' WHERE username = 'admin'")


def is_login_locked(cur, username):
    """Return True while an account is locked out after repeated failed logins."""
    cur.execute(
        "SELECT failures, last_failure FROM login_failures WHERE username = %s",
        (username,),
    )
    row = cur.fetchone()
    return bool(row) and auth_rules.is_locked_out(row[0], row[1], time.time())


def record_login_failure(cur, username):
    """Count a failed login, starting again if the last one was long enough ago."""
    now = time.time()
    cur.execute(
        """
        INSERT INTO login_failures (username, failures, last_failure)
        VALUES (%s, 1, %s)
        ON CONFLICT (username) DO UPDATE SET
            failures = CASE
                WHEN login_failures.last_failure < %s THEN 1
                ELSE login_failures.failures + 1
            END,
            last_failure = EXCLUDED.last_failure
        """,
        (username, now, now - auth_rules.LOCKOUT_SECONDS),
    )


def clear_login_failures(cur, username):
    cur.execute("DELETE FROM login_failures WHERE username = %s", (username,))


def init_db(conn):
    """Initialize the database schema if it doesn't already exist."""
    if not conn:
        return
    with closing(conn.cursor()) as cur:
        _ensure_schema(cur)
        _ensure_admin(cur, auth_utils.get_admin_password())
    conn.commit()


def _ensure_schema(cur):
    cur.execute("""
    CREATE TABLE IF NOT EXISTS login (
        username TEXT PRIMARY KEY,
        password TEXT,
        role TEXT,
        status TEXT,
        full_name TEXT
    )""")

    cur.execute("""
    CREATE TABLE IF NOT EXISTS login_failures (
        username TEXT PRIMARY KEY,
        failures INTEGER NOT NULL,
        last_failure DOUBLE PRECISION NOT NULL
    )""")

    cur.execute("""
    CREATE TABLE IF NOT EXISTS leaderboard (
        name TEXT,
        score DOUBLE PRECISION,
        total_questions INTEGER,
        scoreper REAL,
        domain TEXT DEFAULT 'General',
        subject TEXT DEFAULT 'General'
    )""")

    cur.execute("""
    CREATE TABLE IF NOT EXISTS attempts (
        attempt_id SERIAL PRIMARY KEY,
        student_name TEXT,
        score DOUBLE PRECISION,
        total_questions INTEGER,
        score_percentage REAL,
        time_taken_seconds INTEGER,
        reviews_used INTEGER,
        attempt_date TEXT,
        passed INTEGER,
        domain TEXT DEFAULT 'General',
        subject TEXT DEFAULT 'General',
        difficulty TEXT DEFAULT 'Medium',
        company_result TEXT,
        submission_id TEXT,
        max_marks DOUBLE PRECISION
    )""")

    cur.execute("""
        SELECT table_name, column_name, data_type FROM information_schema.columns
        WHERE table_schema = current_schema() AND table_name IN ('login', 'attempts', 'leaderboard')
    """)
    columns = {(table, name): kind for table, name, kind in cur.fetchall()}
    if ("attempts", "difficulty") not in columns:
        cur.execute(
            "ALTER TABLE attempts ADD COLUMN IF NOT EXISTS difficulty TEXT DEFAULT 'Medium'"
        )
    if ("attempts", "company_result") not in columns:
        cur.execute("ALTER TABLE attempts ADD COLUMN IF NOT EXISTS company_result TEXT")
    if ("attempts", "submission_id") not in columns:
        cur.execute("ALTER TABLE attempts ADD COLUMN IF NOT EXISTS submission_id TEXT")
    cur.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS attempts_submission_id_idx ON attempts (submission_id)"
    )
    if ("attempts", "max_marks") not in columns:
        cur.execute(
            "ALTER TABLE attempts ADD COLUMN IF NOT EXISTS max_marks DOUBLE PRECISION"
        )
    if ("login", "full_name") not in columns:
        cur.execute("ALTER TABLE login ADD COLUMN IF NOT EXISTS full_name TEXT")
    if columns.get(("attempts", "score")) in ("integer", "smallint", "bigint"):
        cur.execute("ALTER TABLE attempts ALTER COLUMN score TYPE DOUBLE PRECISION")
    if columns.get(("leaderboard", "score")) in ("integer", "smallint", "bigint"):
        cur.execute("ALTER TABLE leaderboard ALTER COLUMN score TYPE DOUBLE PRECISION")


def save_attempt(
    conn,
    *,
    owner,
    marks,
    count,
    percent,
    seconds,
    reviews,
    maximum,
    token,
    domain,
    subject,
    difficulty,
    detail=None,
):
    """Record one attempt and its legacy leaderboard row together, even on retry."""
    if not token:
        raise ValueError("A stable submission ID is required")
    try:
        with closing(conn.cursor()) as cur:
            cur.execute(
                """INSERT INTO attempts (
                   student_name, score, total_questions, score_percentage, time_taken_seconds,
                   reviews_used, attempt_date, passed, max_marks, submission_id, domain, subject,
                   difficulty, company_result
                ) VALUES (%s, %s, %s, %s, %s, %s, NOW(), %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (submission_id) DO NOTHING""",
                (
                    owner,
                    marks,
                    count,
                    percent,
                    seconds,
                    reviews,
                    int(percent >= 50),
                    maximum,
                    token,
                    domain,
                    subject,
                    difficulty,
                    detail,
                ),
            )
            if cur.rowcount == 1:
                cur.execute(
                    """INSERT INTO leaderboard (name, score, total_questions, scoreper)
                       VALUES (%s, %s, %s, %s)""",
                    (owner, marks, count, percent),
                )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
