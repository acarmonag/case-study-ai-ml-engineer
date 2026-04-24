import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path(__file__).parent.parent / "data" / "evaluations.db"

WEIGHTS = {
    "dim_greeting": 0.15,
    "dim_empathy": 0.25,
    "dim_accuracy": 0.25,
    "dim_protocol": 0.25,
    "dim_closing": 0.15,
}

CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS evaluations (
    call_id TEXT PRIMARY KEY,
    rep_id TEXT NOT NULL,
    call_type TEXT NOT NULL,
    safety_flag INTEGER NOT NULL DEFAULT 0,
    safety_notes TEXT NOT NULL DEFAULT '',
    dim_greeting INTEGER,
    dim_empathy INTEGER,
    dim_accuracy INTEGER,
    dim_protocol INTEGER,
    dim_closing INTEGER,
    evidence_greeting TEXT,
    evidence_empathy TEXT,
    evidence_accuracy TEXT,
    evidence_protocol TEXT,
    evidence_closing TEXT,
    suggestion_greeting TEXT,
    suggestion_empathy TEXT,
    suggestion_accuracy TEXT,
    suggestion_protocol TEXT,
    suggestion_closing TEXT,
    llm_weighted_score REAL,
    computed_weighted_score REAL,
    overall_summary TEXT,
    top_strength TEXT,
    top_improvement TEXT,
    evaluated_at TEXT NOT NULL
)
"""


def normalize_rep_id(rep_id: str) -> str:
    m = re.match(r"^REP-0*(\d+)$", rep_id, re.IGNORECASE)
    return f"REP-{int(m.group(1)):04d}" if m else rep_id


def get_conn() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute(CREATE_TABLE)
    conn.commit()
    return conn


def compute_weighted_score(dims: dict) -> float:
    return round(
        0.15 * dims["dim_greeting"]
        + 0.25 * dims["dim_empathy"]
        + 0.25 * dims["dim_accuracy"]
        + 0.25 * dims["dim_protocol"]
        + 0.15 * dims["dim_closing"],
        2,
    )


def save_evaluation(eval_dict: dict) -> bool:
    """Returns True if saved, False if duplicate call_id."""
    conn = get_conn()
    d = eval_dict["dimensions"]
    dims = {
        "dim_greeting": d["greeting_identity_verification"]["score"],
        "dim_empathy": d["empathy_tone"]["score"],
        "dim_accuracy": d["accuracy_completeness"]["score"],
        "dim_protocol": d["protocol_adherence"]["score"],
        "dim_closing": d["closing_next_steps"]["score"],
    }
    row = {
        "call_id": eval_dict["call_id"],
        "rep_id": normalize_rep_id(eval_dict["rep_id"]),
        "call_type": eval_dict["call_type"],
        "safety_flag": 1 if eval_dict.get("safety_flag") else 0,
        "safety_notes": eval_dict.get("safety_notes", ""),
        **dims,
        "evidence_greeting": d["greeting_identity_verification"]["evidence"],
        "evidence_empathy": d["empathy_tone"]["evidence"],
        "evidence_accuracy": d["accuracy_completeness"]["evidence"],
        "evidence_protocol": d["protocol_adherence"]["evidence"],
        "evidence_closing": d["closing_next_steps"]["evidence"],
        "suggestion_greeting": d["greeting_identity_verification"]["suggestion"],
        "suggestion_empathy": d["empathy_tone"]["suggestion"],
        "suggestion_accuracy": d["accuracy_completeness"]["suggestion"],
        "suggestion_protocol": d["protocol_adherence"]["suggestion"],
        "suggestion_closing": d["closing_next_steps"]["suggestion"],
        "llm_weighted_score": eval_dict.get("weighted_score"),
        "computed_weighted_score": compute_weighted_score(dims),
        "overall_summary": eval_dict.get("overall_summary", ""),
        "top_strength": eval_dict.get("top_strength", ""),
        "top_improvement": eval_dict.get("top_improvement", ""),
        "evaluated_at": datetime.now(timezone.utc).isoformat(),
    }
    try:
        with conn:
            conn.execute(
                f"INSERT INTO evaluations ({','.join(row)}) VALUES ({','.join('?' * len(row))})",
                list(row.values()),
            )
        return True
    except sqlite3.IntegrityError:
        print(f"[store] Duplicate call_id skipped: {row['call_id']}")
        return False
    finally:
        conn.close()


def get_all_evaluations() -> list[dict]:
    conn = get_conn()
    rows = conn.execute(
        "SELECT * FROM evaluations ORDER BY evaluated_at DESC"
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_evaluation(call_id: str) -> dict | None:
    conn = get_conn()
    row = conn.execute(
        "SELECT * FROM evaluations WHERE call_id = ?", (call_id,)
    ).fetchone()
    conn.close()
    return dict(row) if row else None


def get_evaluations_by_rep(rep_id: str) -> list[dict]:
    conn = get_conn()
    rows = conn.execute(
        "SELECT * FROM evaluations WHERE rep_id = ? ORDER BY evaluated_at",
        (normalize_rep_id(rep_id),),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_rep_ids() -> list[str]:
    conn = get_conn()
    rows = conn.execute(
        "SELECT DISTINCT rep_id FROM evaluations ORDER BY rep_id"
    ).fetchall()
    conn.close()
    return [r[0] for r in rows]
