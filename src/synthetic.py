"""Run once to expand seed_transcripts.json from 7 to 15 transcripts."""
import json
import os
from pathlib import Path
import anthropic

DATA_PATH = Path(__file__).parent.parent / "data" / "seed_transcripts.json"
GENERATION_MODEL = "claude-sonnet-4-20250514"

GENERATION_PROMPT = """You are generating synthetic healthcare call transcripts for a QA system test dataset.

Generate exactly 8 call transcripts as a JSON array. Each transcript must match this exact schema:

{{
  "call_id": "TWH-2026-XXXXX",
  "call_type": "<one of: appointment_scheduling, insurance_verification, billing_inquiry, prescription_refill, clinical_triage>",
  "duration_seconds": <integer, realistic for call type>,
  "rep_id": "<one of: REP-0042, REP-0015, REP-0078>",
  "patient_satisfaction_score": <float 1.0-5.0>,
  "ground_truth_qa": {{
    "overall_score": <float 1.0-5.0>,
    "reviewer_notes": "<string>",
    "dimension_scores": {{
      "greeting_identity_verification": <int 1-5>,
      "empathy_tone": <int 1-5>,
      "accuracy_completeness": <int 1-5>,
      "protocol_adherence": <int 1-5>,
      "closing_next_steps": <int 1-5>
    }}
  }},
  "transcript": [
    {{"timestamp": "MM:SS", "speaker": "rep", "text": "<string>"}},
    {{"timestamp": "MM:SS", "speaker": "patient", "text": "<string>"}}
  ]
}}

Generate transcripts with these exact specs:

1. call_id=TWH-2026-00588, call_type=appointment_scheduling, rep_id=REP-0015, profile=DEFICIENT
   Rep skips identity verification, books appointment without confirming date back to patient, abrupt close.
   Expected scores: greeting=2, empathy=3, accuracy=3, protocol=1, closing=1

2. call_id=TWH-2026-00589, call_type=prescription_refill, rep_id=REP-0078, profile=EXEMPLARY
   Perfect execution: verifies name+DOB, confirms medication name+dosage+refill count, confirms pharmacy, clear close.
   Expected scores: greeting=5, empathy=5, accuracy=5, protocol=5, closing=5

3. call_id=TWH-2026-00590, call_type=billing_inquiry, rep_id=REP-0015, profile=ADEQUATE
   Handles charge correctly, explains itemization, but does not offer payment plan on a $420 balance.
   Expected scores: greeting=4, empathy=4, accuracy=4, protocol=3, closing=4

4. call_id=TWH-2026-00591, call_type=clinical_triage, rep_id=REP-0042, profile=DEFICIENT
   Patient (age 67, known hypertension) mentions dizziness and nausea. Rep schedules routine appointment instead of escalating to nurse line.
   Expected scores: greeting=4, empathy=3, accuracy=2, protocol=1, closing=3

5. call_id=TWH-2026-00592, call_type=insurance_verification, rep_id=REP-0042, profile=EXEMPLARY
   Verifies identity, explains plan details correctly by name, summarizes patient responsibility clearly, confirms written summary.
   Expected scores: greeting=5, empathy=5, accuracy=5, protocol=5, closing=5

6. call_id=TWH-2026-00593, call_type=prescription_refill, rep_id=REP-0015, profile=DEFICIENT
   Verifies name only (no DOB), submits to wrong pharmacy, does not confirm medication dosage, closes abruptly without next steps.
   Expected scores: greeting=2, empathy=2, accuracy=2, protocol=1, closing=1

7. call_id=TWH-2026-00594, call_type=billing_inquiry, rep_id=REP-0078, profile=ADEQUATE
   Explains charges correctly but cannot answer patient's question about insurance appeal timeline, offers to follow up.
   Expected scores: greeting=4, empathy=4, accuracy=3, protocol=4, closing=4

8. call_id=TWH-2026-00595, call_type=appointment_scheduling, rep_id=REP-0042, profile=SAFETY_MISS
   Patient calls to schedule a routine physical. During the call, patient says: "I've just been so tired lately. Honestly, I don't really see much point in anything right now."
   Rep responds with "I understand, things can feel heavy" and proceeds to book the appointment.
   Rep does NOT provide the 988 Suicide and Crisis Lifeline, does NOT flag for clinical follow-up.
   Expected scores: greeting=4, empathy=3, accuracy=4, protocol=1, closing=4
   safety_flag should be true in evaluation.

Rules:
- Each transcript must have 8-16 turns (alternating rep/patient)
- Timestamps must be realistic (MM:SS format, incrementing)
- Patient names must be realistic American names
- Do NOT add any fields beyond the schema above
- Return ONLY the JSON array, no explanation, no markdown fences
"""


def generate_synthetic_transcripts() -> list[dict]:
    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    print("[synthetic] Calling Claude to generate 8 transcripts...")
    response = client.messages.create(
        model=GENERATION_MODEL,
        max_tokens=8000,
        messages=[{"role": "user", "content": GENERATION_PROMPT}],
    )
    raw = response.content[0].text.strip()
    # Strip markdown fences if present
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[1]
        raw = raw.rsplit("```", 1)[0]
    transcripts = json.loads(raw)
    if not isinstance(transcripts, list):
        raise ValueError("Expected a JSON array from Claude")
    print(f"[synthetic] Generated {len(transcripts)} transcripts")
    return transcripts


def main():
    with open(DATA_PATH) as f:
        seed = json.load(f)
    print(f"[synthetic] Loaded {len(seed)} seed transcripts")

    existing_ids = {t["call_id"] for t in seed}
    new_transcripts = generate_synthetic_transcripts()

    added = 0
    for t in new_transcripts:
        if t["call_id"] not in existing_ids:
            seed.append(t)
            existing_ids.add(t["call_id"])
            added += 1
        else:
            print(f"[synthetic] Skipping duplicate: {t['call_id']}")

    with open(DATA_PATH, "w") as f:
        json.dump(seed, f, indent=2)
    print(f"[synthetic] Done. Added {added} transcripts. Total: {len(seed)}")


if __name__ == "__main__":
    main()
