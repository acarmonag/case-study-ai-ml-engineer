"""Generate synthetic transcripts with interactive count input and duplicate-safe IDs."""
import json
import os
import re
from pathlib import Path

import anthropic

DATA_PATH = Path(__file__).parent.parent / "data" / "seed_transcripts.json"
GENERATION_MODEL = os.environ.get(
    "ANTHROPIC_GENERATION_MODEL", "claude-sonnet-4-5")
CALL_ID_PREFIX = "TWH-2026-"
DEFAULT_COUNT = 8
MAX_COUNT = 100
GENERATION_BATCH_SIZE = 4
MIN_TURNS = 8
MAX_TURNS = 16

SCHEMA_KEYS = {
    "call_id",
    "call_type",
    "duration_seconds",
    "rep_id",
    "patient_satisfaction_score",
    "ground_truth_qa",
    "transcript",
}

GROUND_TRUTH_KEYS = {"overall_score", "reviewer_notes", "dimension_scores"}

DIMENSION_KEYS = {
    "greeting_identity_verification",
    "empathy_tone",
    "accuracy_completeness",
    "protocol_adherence",
    "closing_next_steps",
}

SPEAKER_VALUES = {"rep", "patient"}

LEGACY_STRICT_PROMPT = """You are generating synthetic healthcare call transcripts for a QA system test dataset.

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


def build_generic_prompt(count: int, reserved_ids: list[str]) -> str:
    call_ids = ", ".join(reserved_ids)
    return f"""You are generating synthetic healthcare call transcripts for a QA system test dataset.

Generate exactly {count} call transcripts as a JSON array. Each transcript must match this exact schema:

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

Use these call_id values exactly once each (same order):
{call_ids}

Content rules:
- Include a realistic mix of all call_type values across the dataset
- Each transcript must have 8-16 turns and alternate speakers
- Timestamps must be realistic MM:SS and strictly increasing within each transcript
- Patient names must be realistic American names
- Generate varied quality profiles (poor, average, excellent), including a small number of protocol misses
- Keep details realistic for healthcare support calls
- Do NOT add any fields beyond the schema above
- Return ONLY the JSON array, no explanation, no markdown fences
"""


def _strip_fences(raw: str) -> str:
    raw = raw.strip()
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[1]
        raw = raw.rsplit("```", 1)[0]
    return raw.strip()


def _extract_first_json_array(raw: str) -> str | None:
    start = raw.find("[")
    if start == -1:
        return None

    depth = 0
    in_string = False
    escape = False
    for idx in range(start, len(raw)):
        ch = raw[idx]
        if in_string:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_string = False
            continue

        if ch == '"':
            in_string = True
        elif ch == "[":
            depth += 1
        elif ch == "]":
            depth -= 1
            if depth == 0:
                return raw[start:idx + 1]
    return None


def _parse_json_array(raw: str) -> list[dict]:
    candidates = [raw]
    extracted = _extract_first_json_array(raw)
    if extracted and extracted not in candidates:
        candidates.append(extracted)

    last_error: Exception | None = None
    for candidate in candidates:
        try:
            parsed = json.loads(candidate)
            if isinstance(parsed, list):
                return parsed
            last_error = ValueError("Expected a JSON array from Claude")
        except json.JSONDecodeError as err:
            last_error = err

    raise ValueError(
        f"Unable to parse valid JSON array from model output: {last_error}")


def _format_mmss(total_seconds: int) -> str:
    minutes = total_seconds // 60
    seconds = total_seconds % 60
    return f"{minutes:02d}:{seconds:02d}"


def _parse_mmss(value: object) -> int | None:
    match = re.match(r"^(\d{2}):(\d{2})$", str(value))
    if not match:
        return None
    return int(match.group(1)) * 60 + int(match.group(2))


def _normalize_turns(turns: object) -> list[dict]:
    if not isinstance(turns, list):
        raise ValueError("transcript must be a list")
    if not turns:
        turns = [{"timestamp": "00:00", "speaker": "rep",
                  "text": "Thank you for calling Third Way Health."}]

    cleaned: list[dict] = []
    last_seconds = -15
    next_speaker = "rep"

    for raw_turn in turns:
        if not isinstance(raw_turn, dict):
            continue

        parsed_seconds = _parse_mmss(raw_turn.get("timestamp"))
        if parsed_seconds is None:
            parsed_seconds = last_seconds + 20
        if parsed_seconds <= last_seconds:
            parsed_seconds = last_seconds + 20
        last_seconds = parsed_seconds

        text = raw_turn.get("text")
        if not isinstance(text, str) or not text.strip():
            text = (
                "Could you please confirm that for me?"
                if next_speaker == "rep"
                else "Yes, that sounds right."
            )

        cleaned.append(
            {
                "timestamp": _format_mmss(parsed_seconds),
                "speaker": next_speaker,
                "text": text.strip(),
            }
        )
        next_speaker = "patient" if next_speaker == "rep" else "rep"

    while len(cleaned) < MIN_TURNS:
        last_seconds += 20
        filler_text = (
            "I will summarize the next steps before we end the call."
            if next_speaker == "rep"
            else "Thank you, I understand the next steps."
        )
        cleaned.append(
            {
                "timestamp": _format_mmss(last_seconds),
                "speaker": next_speaker,
                "text": filler_text,
            }
        )
        next_speaker = "patient" if next_speaker == "rep" else "rep"

    if len(cleaned) > MAX_TURNS:
        cleaned = cleaned[:MAX_TURNS]

    return cleaned


def _normalize_transcript_batch(transcripts: list[dict]) -> list[dict]:
    normalized: list[dict] = []
    for transcript in transcripts:
        if not isinstance(transcript, dict):
            raise ValueError("Each transcript must be an object")
        item = dict(transcript)
        item["transcript"] = _normalize_turns(item.get("transcript"))
        normalized.append(item)
    return normalized


def _call_id_number(call_id: str) -> int | None:
    match = re.match(r"^TWH-2026-(\d{5})$", call_id)
    if not match:
        return None
    return int(match.group(1))


def _get_next_call_number(existing_ids: set[str]) -> int:
    numbers = [_call_id_number(cid) for cid in existing_ids]
    numbers = [n for n in numbers if n is not None]
    return max(numbers, default=0) + 1


def reserve_call_ids(existing_ids: set[str], count: int) -> list[str]:
    next_num = _get_next_call_number(existing_ids)
    reserved: list[str] = []
    while len(reserved) < count:
        call_id = f"{CALL_ID_PREFIX}{next_num:05d}"
        if call_id not in existing_ids:
            reserved.append(call_id)
        next_num += 1
    return reserved


def _validate_transcript_shape(transcript: dict) -> None:
    if set(transcript.keys()) != SCHEMA_KEYS:
        raise ValueError("Transcript fields do not match required schema")

    if not isinstance(transcript["duration_seconds"], int) or transcript["duration_seconds"] <= 0:
        raise ValueError("duration_seconds must be a positive integer")

    sat = transcript["patient_satisfaction_score"]
    if not isinstance(sat, (int, float)) or not (1.0 <= float(sat) <= 5.0):
        raise ValueError(
            "patient_satisfaction_score must be between 1.0 and 5.0")

    gt = transcript["ground_truth_qa"]
    if not isinstance(gt, dict) or set(gt.keys()) != GROUND_TRUTH_KEYS:
        raise ValueError(
            "ground_truth_qa must include overall_score, reviewer_notes, and dimension_scores")

    dims = gt["dimension_scores"]
    if not isinstance(dims, dict) or set(dims.keys()) != DIMENSION_KEYS:
        raise ValueError("dimension_scores does not match required dimensions")
    for dim_score in dims.values():
        if not isinstance(dim_score, int) or not (1 <= dim_score <= 5):
            raise ValueError("Each dimension score must be an int from 1 to 5")

    turns = transcript["transcript"]
    if not isinstance(turns, list) or not (MIN_TURNS <= len(turns) <= MAX_TURNS):
        raise ValueError(
            f"transcript must contain {MIN_TURNS}-{MAX_TURNS} turns")

    previous_seconds = -1
    expected_speaker = "rep"
    for turn in turns:
        if not isinstance(turn, dict) or set(turn.keys()) != {"timestamp", "speaker", "text"}:
            raise ValueError(
                "Each transcript turn must have timestamp, speaker, and text")
        speaker = turn["speaker"]
        if speaker not in SPEAKER_VALUES:
            raise ValueError("speaker must be either 'rep' or 'patient'")
        if speaker != expected_speaker:
            raise ValueError(
                "transcript speakers must alternate starting with rep")
        expected_speaker = "patient" if expected_speaker == "rep" else "rep"

        ts_match = re.match(r"^(\d{2}):(\d{2})$", str(turn["timestamp"]))
        if not ts_match:
            raise ValueError("timestamp must be in MM:SS format")
        total_seconds = int(ts_match.group(1)) * 60 + int(ts_match.group(2))
        if total_seconds <= previous_seconds:
            raise ValueError("timestamps must be strictly increasing")
        previous_seconds = total_seconds

        if not isinstance(turn["text"], str) or not turn["text"].strip():
            raise ValueError("turn text must be a non-empty string")


def _validate_batch(transcripts: list[dict], count: int) -> None:
    if len(transcripts) != count:
        raise ValueError(
            f"Expected {count} transcripts, got {len(transcripts)}")

    call_ids: set[str] = set()
    for transcript in transcripts:
        _validate_transcript_shape(transcript)
        call_id = transcript["call_id"]
        if call_id in call_ids:
            raise ValueError(
                f"Duplicate call_id in generated batch: {call_id}")
        call_ids.add(call_id)


def _generate_batch(
    client: anthropic.Anthropic,
    batch_ids: list[str],
    max_retries: int,
) -> list[dict]:
    batch_count = len(batch_ids)
    prompt = build_generic_prompt(batch_count, batch_ids)

    for attempt in range(max_retries + 1):
        print(
            f"[synthetic] Calling Claude to generate {batch_count} transcripts "
            f"(attempt {attempt + 1})..."
        )
        response = client.messages.create(
            model=GENERATION_MODEL,
            max_tokens=8000,
            temperature=0,
            messages=[{"role": "user", "content": prompt}],
        )
        raw = _strip_fences(response.content[0].text)
        try:
            transcripts = _parse_json_array(raw)
            transcripts = _normalize_transcript_batch(transcripts)
            _validate_batch(transcripts, batch_count)

            # Enforce deterministic unique IDs, even if model drifts.
            for idx, transcript in enumerate(transcripts):
                transcript["call_id"] = batch_ids[idx]

            print(f"[synthetic] Generated {len(transcripts)} transcripts")
            return transcripts
        except ValueError as err:
            print(f"[synthetic] Invalid generation output: {err}")
            if attempt == max_retries:
                raise ValueError(
                    "Failed to generate valid transcripts after retries. "
                    "Try a smaller count or rerun the script."
                ) from err

    raise RuntimeError("Unreachable generation state")


def generate_synthetic_transcripts(
    count: int,
    reserved_ids: list[str],
    mode: str = "generic",
    max_retries: int = 2,
) -> list[dict]:
    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    if mode != "generic":
        raise ValueError(
            "Only generic mode is supported in interactive generation")

    all_transcripts: list[dict] = []
    total_batches = (count + GENERATION_BATCH_SIZE -
                     1) // GENERATION_BATCH_SIZE
    for batch_index, start in enumerate(range(0, count, GENERATION_BATCH_SIZE), start=1):
        batch_ids = reserved_ids[start:start + GENERATION_BATCH_SIZE]
        print(
            f"[synthetic] Generating batch {batch_index}/{total_batches} "
            f"for {len(batch_ids)} transcript(s)..."
        )
        batch = _generate_batch(client, batch_ids, max_retries=max_retries)
        all_transcripts.extend(batch)

    _validate_batch(all_transcripts, count)
    return all_transcripts


def prompt_for_count() -> int:
    while True:
        raw = input(
            f"How many transcripts should be generated? [default {DEFAULT_COUNT}]: ").strip()
        if not raw:
            return DEFAULT_COUNT
        if not raw.isdigit():
            print("[synthetic] Please enter a positive integer.")
            continue
        count = int(raw)
        if count <= 0:
            print("[synthetic] Count must be greater than 0.")
            continue
        if count > MAX_COUNT:
            print(f"[synthetic] Max allowed per run is {MAX_COUNT}.")
            continue
        return count


def main():
    with open(DATA_PATH, encoding="utf-8") as f:
        seed = json.load(f)
    print(f"[synthetic] Loaded {len(seed)} seed transcripts")

    count = prompt_for_count()

    existing_ids = {t["call_id"] for t in seed}
    reserved_ids = reserve_call_ids(existing_ids, count)
    new_transcripts = generate_synthetic_transcripts(
        count=count,
        reserved_ids=reserved_ids,
        mode="generic",
    )

    added = 0
    for t in new_transcripts:
        if t["call_id"] not in existing_ids:
            seed.append(t)
            existing_ids.add(t["call_id"])
            added += 1
        else:
            print(f"[synthetic] Skipping duplicate: {t['call_id']}")

    with open(DATA_PATH, "w", encoding="utf-8") as f:
        json.dump(seed, f, indent=2)
    print(
        f"[synthetic] Done. Requested {count}. Added {added}. Total: {len(seed)}")


if __name__ == "__main__":
    main()
