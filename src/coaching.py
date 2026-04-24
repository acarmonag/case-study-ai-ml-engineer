import os
import sys
from pathlib import Path
import anthropic

sys.path.insert(0, str(Path(__file__).parent))
from store import get_evaluations_by_rep, normalize_rep_id

COACHING_MODEL = "claude-sonnet-4-20250514"
WEAKNESS_AVG_THRESHOLD = 3.0
WEAKNESS_MIN_OCCURRENCES = 2

DIM_LABELS = {
    "dim_greeting": "Greeting & Identity Verification",
    "dim_empathy": "Empathy & Tone",
    "dim_accuracy": "Accuracy & Completeness",
    "dim_protocol": "Protocol Adherence",
    "dim_closing": "Closing & Next Steps",
}


def get_rep_stats(rep_id: str) -> dict | None:
    evals = get_evaluations_by_rep(rep_id)
    if len(evals) < 2:
        return None

    n = len(evals)
    avgs = {dim: sum(e[dim] for e in evals) / n for dim in DIM_LABELS}
    safety_calls = sum(1 for e in evals if e["safety_flag"])
    safety_notes = [e["safety_notes"] for e in evals if e["safety_flag"] and e["safety_notes"]]
    avg_overall = sum(e["computed_weighted_score"] for e in evals) / n

    return {
        "rep_id": normalize_rep_id(rep_id),
        "total_calls": n,
        "avg_overall": round(avg_overall, 2),
        "avgs": {k: round(v, 2) for k, v in avgs.items()},
        "safety_calls": safety_calls,
        "safety_notes": safety_notes,
        "evals": evals,
    }


def detect_weaknesses(stats: dict) -> list[str]:
    evals = stats["evals"]
    weaknesses = []
    for dim, label in DIM_LABELS.items():
        avg = stats["avgs"][dim]
        low_count = sum(1 for e in evals if e[dim] < 3)
        if avg < WEAKNESS_AVG_THRESHOLD and low_count >= WEAKNESS_MIN_OCCURRENCES:
            weaknesses.append(f"{label} (avg: {avg}/5.0, below 3.0 in {low_count} calls)")
    return weaknesses


def detect_strengths(stats: dict) -> str:
    best_dim = max(stats["avgs"], key=lambda d: stats["avgs"][d])
    best_avg = stats["avgs"][best_dim]
    return f"{DIM_LABELS[best_dim]} (avg: {best_avg}/5.0)"


def generate_coaching_summary(rep_id: str) -> str:
    stats = get_rep_stats(rep_id)
    if stats is None:
        return "Insufficient data — at least 2 evaluated calls required to generate a coaching summary."

    weaknesses = detect_weaknesses(stats)
    top_strength = detect_strengths(stats)
    avgs = stats["avgs"]

    safety_section = ""
    if stats["safety_calls"] > 0:
        notes_text = "\n".join(f"- {n}" for n in stats["safety_notes"]) or "See flagged calls."
        safety_section = f"""SAFETY EVENTS — MANDATORY SECTION
This rep handled {stats['safety_calls']} call(s) with a safety-critical patient signal that was missed.
The coaching summary MUST address safety protocol first, before any communication feedback.
Missed safety events identified:
{notes_text}"""

    weakness_list = "\n".join(f"- {w}" for w in weaknesses) if weaknesses else "None identified."

    prompt = f"""You are a QA coaching specialist for a healthcare call center.
Write a coaching summary for rep {stats['rep_id']} based on these performance metrics.
Do not make up information. Use only the data provided.

PERFORMANCE DATA
Rep: {stats['rep_id']}
Total calls evaluated: {stats['total_calls']}
Average overall score: {stats['avg_overall']}/5.0

DIMENSION AVERAGES
- Greeting & Identity Verification: {avgs['dim_greeting']}/5.0
- Empathy & Tone: {avgs['dim_empathy']}/5.0
- Accuracy & Completeness: {avgs['dim_accuracy']}/5.0
- Protocol Adherence: {avgs['dim_protocol']}/5.0
- Closing & Next Steps: {avgs['dim_closing']}/5.0

{safety_section}

RECURRING WEAKNESSES (appeared in 2+ calls with avg < 3.0)
{weakness_list}

PRIMARY STRENGTH
{top_strength}

Write a 200-300 word coaching summary structured as:
1. [SAFETY — only if safety events exist] Describe the missed safety event(s), the correct action required, and why it is non-negotiable.
2. [STRENGTHS] One paragraph on what the rep does well.
3. [AREAS FOR IMPROVEMENT] One paragraph addressing the top 2 recurring weaknesses with specific behavioral guidance.
4. [NEXT STEPS] 2-3 concrete practice actions.

Output plain text only. No JSON. Use the section labels in brackets as shown."""

    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        raise EnvironmentError("ANTHROPIC_API_KEY is not set")
    client = anthropic.Anthropic(api_key=api_key)
    response = client.messages.create(
        model=COACHING_MODEL,
        max_tokens=600,
        messages=[{"role": "user", "content": prompt}],
    )
    return response.content[0].text
