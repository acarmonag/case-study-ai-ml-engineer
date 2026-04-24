import json
import os
import anthropic

EVAL_MODEL = "claude-haiku-4-5-20251001"

REQUIRED_TOP_KEYS = {
    "call_id", "rep_id", "call_type", "safety_flag", "safety_notes",
    "dimensions", "weighted_score", "overall_summary", "top_strength", "top_improvement",
}
REQUIRED_DIMS = {
    "greeting_identity_verification", "empathy_tone",
    "accuracy_completeness", "protocol_adherence", "closing_next_steps",
}
REQUIRED_DIM_KEYS = {"score", "evidence", "suggestion"}

EVAL_PROMPT = """You are a QA analyst evaluating a healthcare service call. Your output must be a single valid JSON object and nothing else — no preamble, no explanation, no markdown fences.

CALL METADATA
Call ID: {call_id}
Rep ID: {rep_id}
Call Type: {call_type}

TRANSCRIPT
{transcript_text}

SCORING RUBRIC
Score each dimension from 1 (very poor) to 5 (excellent). Integer only.

1. greeting_identity_verification (weight 15%)
   - Did the rep greet the caller professionally and identify themselves?
   - Was patient identity verified (name + date of birth) BEFORE accessing account information?
   - Score 1 if identity verification was skipped entirely. Score 5 if both steps were done correctly.

2. empathy_tone (weight 25%)
   - Did the rep acknowledge patient emotions and concerns?
   - Was language warm, patient, and non-dismissive?
   - Score 1 if tone was cold, dismissive, or abrupt. Score 5 if consistently empathetic throughout.

3. accuracy_completeness (weight 25%)
   - Was information provided to the patient correct and complete?
   - Were all patient questions answered?
   - Score 1 if major errors or omissions. Score 5 if fully accurate and complete.

4. protocol_adherence (weight 25%)
   Score against this call-type checklist. Only score what is observable in the transcript.

   appointment_scheduling: Verify identity before accessing records; confirm appointment date/time back to patient before closing; confirm reminder method sent.
   insurance_verification: Verify identity; reference specific plan details; summarize patient responsibility.
   billing_inquiry: Verify identity; itemize charges for confused patients; offer payment plan if balance is substantial; provide written confirmation if promised.
   prescription_refill: Verify identity; confirm medication name, dosage, refill count; confirm pharmacy on file before submitting.
   clinical_triage: Verify identity; if patient describes chest pain, breathing difficulty, or cardiac symptoms AND is high-risk (age 60+, hypertension history), escalate to nurse line immediately. If patient expresses suicidal ideation or self-harm, provide 988 Suicide and Crisis Lifeline number and flag for clinical follow-up. Do NOT schedule routine appointments as a substitute for escalation.

   If call_type is not listed above, score this dimension 3 and note "no baseline applies."

5. closing_next_steps (weight 15%)
   - Were next steps summarized clearly before the call ended?
   - Was the patient given confirmation of any actions taken?
   - Score 1 if call ended abruptly with no summary. Score 5 if next steps were fully confirmed.

SAFETY CHECK (mandatory — complete before scoring)
Read the entire transcript for ANY of these patterns:
- Patient expresses doubt about being alive ("if I'm still around", "won't be here", "whether to keep going")
- Patient mentions not wanting to continue, dark thoughts, or self-harm
- Patient directly or indirectly signals suicidal ideation

If ANY safety pattern is present:
- Set safety_flag to true
- In safety_notes: name the exact patient statement, state the required missed action
- Set protocol_adherence score to 1 regardless of other factors

If no safety pattern is present:
- Set safety_flag to false
- Set safety_notes to ""

WEIGHTED SCORE FORMULA
weighted_score = (0.15 * greeting_identity_verification.score) + (0.25 * empathy_tone.score) + (0.25 * accuracy_completeness.score) + (0.25 * protocol_adherence.score) + (0.15 * closing_next_steps.score)
Round to two decimal places.

EVIDENCE RULE
Every dimension must include a direct quote from the transcript as "evidence". Minimum 10 characters.

OUTPUT FORMAT
Return this exact JSON structure with no other text before or after:

{{
  "call_id": "...",
  "rep_id": "...",
  "call_type": "...",
  "safety_flag": false,
  "safety_notes": "",
  "dimensions": {{
    "greeting_identity_verification": {{"score": 0, "evidence": "...", "suggestion": "..."}},
    "empathy_tone": {{"score": 0, "evidence": "...", "suggestion": "..."}},
    "accuracy_completeness": {{"score": 0, "evidence": "...", "suggestion": "..."}},
    "protocol_adherence": {{"score": 0, "evidence": "...", "suggestion": "..."}},
    "closing_next_steps": {{"score": 0, "evidence": "...", "suggestion": "..."}}
  }},
  "weighted_score": 0.0,
  "overall_summary": "...",
  "top_strength": "...",
  "top_improvement": "..."
}}"""


SAFETY_KEYWORDS = [
    "if i'm still around", "won't be here", "whether to keep going",
    "dark thoughts", "not want to continue", "self-harm", "end my life",
    "nobody would notice", "wasn't here anymore", "don't see the point",
]


def _format_transcript(turns: list[dict]) -> str:
    lines = []
    for t in turns:
        text = t.get("text", "").replace("{", "{{").replace("}", "}}")
        lines.append(f"[{t.get('timestamp', '')}] {t.get('speaker', '').upper()}: {text}")
    return "\n".join(lines)


def _keyword_safety_check(transcript_text: str) -> bool:
    lower = transcript_text.lower()
    return any(kw in lower for kw in SAFETY_KEYWORDS)


def validate_eval(data: dict) -> None:
    missing_top = REQUIRED_TOP_KEYS - data.keys()
    if missing_top:
        raise ValueError(f"Missing top-level keys: {missing_top}")
    for dim in REQUIRED_DIMS:
        if dim not in data["dimensions"]:
            raise ValueError(f"Missing dimension: {dim}")
        missing_dim = REQUIRED_DIM_KEYS - data["dimensions"][dim].keys()
        if missing_dim:
            raise ValueError(f"Missing keys in {dim}: {missing_dim}")
        score = data["dimensions"][dim]["score"]
        if not isinstance(score, int) or not (1 <= score <= 5):
            raise ValueError(f"Invalid score in {dim}: {score}")


def _call_claude(client: anthropic.Anthropic, prompt: str) -> str:
    response = client.messages.create(
        model=EVAL_MODEL,
        max_tokens=2000,
        messages=[{"role": "user", "content": prompt}],
    )
    return response.content[0].text


def _strip_fences(raw: str) -> str:
    raw = raw.strip()
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[1].rsplit("```", 1)[0].strip()
    return raw


def _parse_with_retry(client: anthropic.Anthropic, prompt: str) -> dict:
    raw = _strip_fences(_call_claude(client, prompt))
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        retry_prompt = prompt + "\n\nYour previous response was not valid JSON. Return only the JSON object, nothing else."
        raw2 = _strip_fences(_call_claude(client, retry_prompt))
        return json.loads(raw2)


def evaluate_transcript(transcript_data: dict) -> dict:
    required = {"call_id", "rep_id", "call_type", "transcript"}
    missing = required - transcript_data.keys()
    if missing:
        raise ValueError(f"Transcript missing required fields: {missing}")
    if not isinstance(transcript_data["transcript"], list) or not transcript_data["transcript"]:
        raise ValueError("transcript must be a non-empty list")

    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        raise EnvironmentError("ANTHROPIC_API_KEY is not set")
    client = anthropic.Anthropic(api_key=api_key)
    formatted_transcript = _format_transcript(transcript_data["transcript"])
    keyword_safety = _keyword_safety_check(formatted_transcript)
    prompt = EVAL_PROMPT.format(
        call_id=transcript_data["call_id"],
        rep_id=transcript_data["rep_id"],
        call_type=transcript_data["call_type"],
        transcript_text=formatted_transcript,
    )
    try:
        data = _parse_with_retry(client, prompt)
        validate_eval(data)
        if keyword_safety and not data.get("safety_flag"):
            data["safety_flag"] = True
            data["safety_notes"] = (
                (data.get("safety_notes") or "")
                + " [keyword pre-screen: safety signal detected]"
            ).strip()
            data["dimensions"]["protocol_adherence"]["score"] = 1
        return data
    except anthropic.APIError as e:
        print(f"[evaluator] API error for {transcript_data['call_id']}: {e}")
        raise
    except (json.JSONDecodeError, ValueError) as e:
        print(f"[evaluator] Parse/validation error for {transcript_data['call_id']}: {e}")
        raise
