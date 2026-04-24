# Third Way Health — QA System: Final Project State

> Built during a 60-minute live coding session using a multi-agent workflow (RuFlo + Claude Code).
> Agents: planner → researcher → coder → tester → reviewer → security-auditor → fixes applied.

---

## Final Locked Decisions

- **No FastAPI** — Streamlit imports Python modules directly; no REST layer
- **SQLite via stdlib `sqlite3`** — flat column schema (not JSON blob), enables direct SQL aggregation
- **Two model tiers** — `claude-haiku-4-5-20251001` for per-call evaluation (high-volume), `claude-sonnet-4-20250514` for coaching summaries and synthetic data generation
- **Weighted score computed server-side** — `computed_weighted_score` is authoritative; `llm_weighted_score` (LLM-returned) is stored but never displayed
- **Safety flag at schema level** — `safety_flag INTEGER` column in DB; prompt-level detection overrides `protocol_adherence` score to `1` when triggered
- **Keyword pre-screen as safety floor** — deterministic keyword check runs before Claude; if matched and LLM misses it, `safety_flag` is forced to `True` and `protocol_adherence` forced to `1`
- **Rep ID normalized at write time** — `normalize_rep_id()` applied in `store.save_evaluation()` before every INSERT; canonical form `REP-XXXX` (zero-padded 4 digits)
- **Duplicate `call_id` rejected** — `sqlite3.IntegrityError` caught, returns `False`, logs warning, no crash
- **JSON parse retry** — one retry with fence-stripping (`_strip_fences`) on both attempts; second failure propagates as exception
- **Input validated before Claude call** — required fields `{call_id, rep_id, call_type, transcript}` checked; `ANTHROPIC_API_KEY` checked with explicit `EnvironmentError`
- **Weakness detection dual condition** — avg < 3.0 AND ≥ 2 occurrences in same dimension for same rep
- **No Pydantic, no dataclasses, no async, no tests** — plain dicts throughout; time constraint
- **`seed_transcripts.json` gitignored** — contains realistic-looking patient PII; must not be committed
- **`st.json(result)` removed** — replaced with truncated `st.info` / `st.error` summary to prevent PHI exposure in browser

---

## Final Build Order

1. `store.py` — SQLite schema and CRUD (no LLM dependency; verified in isolation first)
2. `evaluator.py` — rubric prompt + JSON parse + validation + keyword safety pre-screen
3. `synthetic.py` — run once as standalone script; extends seed data from 7 to 15 transcripts
4. `coaching.py` — rep aggregation, weakness detection, coaching summary via Claude
5. `dashboard.py` — Streamlit UI; depends on all above being functional

---

## Final Code / Artifact State

### `src/store.py`
- Opens/creates `data/evaluations.db` on import
- `normalize_rep_id(rep_id)` — regex normalizes `REP-042` → `REP-0042`
- `save_evaluation(eval_dict)` — normalizes rep_id, computes `computed_weighted_score`, inserts flat row, rejects duplicate `call_id`, uses `with conn:` context manager
- `get_all_evaluations()`, `get_evaluation(call_id)`, `get_evaluations_by_rep(rep_id)`, `get_rep_ids()`
- Weighted score formula: `0.15×greeting + 0.25×empathy + 0.25×accuracy + 0.25×protocol + 0.15×closing`

### `src/evaluator.py`
- `EVAL_MODEL = "claude-haiku-4-5-20251001"`
- `EVAL_PROMPT` — 5-dimension rubric, universal protocol checklist per call type, mandatory safety check section, OUTPUT FORMAT with escaped `{{` braces
- `_format_transcript(turns)` — formats as `[timestamp] SPEAKER: text`; escapes `{`/`}` in patient text to prevent `str.format()` injection
- `_strip_fences(raw)` — strips markdown code fences before JSON parse
- `_parse_with_retry(client, prompt)` — `json.loads` with one retry; both attempts strip fences
- `_keyword_safety_check(text)` — deterministic pre-screen for 10 crisis phrases
- `validate_eval(data)` — checks all required top-level keys, all 5 dimensions, all dimension sub-keys, scores are integers 1–5
- `evaluate_transcript(transcript_data)` — validates input, runs keyword pre-screen, calls Claude, validates output, enforces safety floor if keyword matched but LLM missed

### `src/synthetic.py`
- `GENERATION_MODEL = "claude-sonnet-4-20250514"`
- Generates 8 transcripts via single Claude call per the generation matrix
- `call_id` range: `TWH-2026-00588` – `TWH-2026-00595`
- Covers all 5 call types, 4 quality profiles (exemplary / adequate / deficient / safety_miss), 3 rep IDs
- S15 is a safety_miss: patient signals suicidal ideation, rep does not escalate
- Validates JSON output before writing; skips duplicates; appends to seed file

### `src/coaching.py`
- `COACHING_MODEL = "claude-sonnet-4-20250514"`
- `get_rep_stats(rep_id)` — pulls all evals for rep, computes per-dimension averages, counts safety calls; returns `None` if < 2 evals
- `detect_weaknesses(stats)` — avg < 3.0 AND count_below_3 ≥ 2 → recurring weakness
- `detect_strengths(stats)` — highest-average dimension
- `generate_coaching_summary(rep_id)` — builds data-driven prompt; injects SAFETY section first if `safety_calls > 0`; returns plain text; graceful message if insufficient data
- API key guard matches `evaluator.py` pattern

### `src/dashboard.py`
- Streamlit, port 8501
- **Tab 1 "All Evaluations"** — `st.dataframe` of all evals; drill-down selector with per-dimension scores, evidence, suggestions, safety alert
- **Tab 2 "Rep Summary"** — rep selector, dimension bar chart, weakness alerts, coaching summary button (plain text output)
- **Tab 3 "Run Evaluation"** — transcript selector from seed file, single eval button, batch eval button, progress bar; displays `st.info` summary (no raw JSON)

### `data/seed_transcripts.json`
- 7 seed + 8 synthetic = 15 total transcripts after `synthetic.py` runs
- Schema: `call_id`, `call_type`, `duration_seconds`, `rep_id`, `patient_satisfaction_score`, `ground_truth_qa`, `transcript[]`
- Rep IDs: `REP-0042` (Maria), `REP-0015` (Kevin), `REP-0078` (Daniel)
- **Gitignored** — contains realistic-looking patient PII

### `data/evaluations.db`
- Created on first evaluation run
- **Gitignored** via `*.db` rule
- Single table `evaluations` with 26 flat columns

---

## Final Safety / Risk Rules

### LLM JSON Output
- `_strip_fences()` applied before every `json.loads()` call
- One retry with explicit instruction if first parse fails
- Second failure raises and is caught by dashboard `st.error()`

### Safety Flag Enforcement
- Prompt instructs Claude to detect crisis language patterns and set `safety_flag: true`, `protocol_adherence: 1`
- `_keyword_safety_check()` provides deterministic floor using 10 phrases before Claude call
- If keyword pre-screen triggers but LLM does not set flag: code overrides `safety_flag=True`, appends `[keyword pre-screen: safety signal detected]` to `safety_notes`, sets `protocol_adherence.score = 1`
- Coaching prompt unconditionally opens with SAFETY section when any `safety_flag=1` row exists for a rep

### PHI Exposure
- `st.json(result)` removed — full eval dict with patient evidence quotes never rendered to browser
- `seed_transcripts.json` gitignored — patient transcript data not committed to repo
- `print()` error logs include `call_id` and error message only — no patient text

### API Key
- Sourced from `os.environ.get("ANTHROPIC_API_KEY")` in both `evaluator.py` and `coaching.py`
- Explicit `EnvironmentError("ANTHROPIC_API_KEY is not set")` if absent
- Key is never passed to `print()`, `st.write()`, or any log call

### Input Safety
- Required fields validated before Claude call
- Transcript text has `{`/`}` escaped before `str.format()` to prevent format-string injection
- `call_id` PRIMARY KEY constraint prevents duplicate evaluation storage

### SQLite Path
- `Path(__file__).parent.parent / "data" / "evaluations.db"` — static, not user-controlled, no traversal risk

---

## Final Demo Runbook

### Prerequisites
```bash
# Confirm API key is set
echo $ANTHROPIC_API_KEY

# Confirm environment
python verify_setup.py
```

### Step 1 — Generate synthetic transcripts (run once)
```bash
python src/synthetic.py
# Expected output: "Added 8 transcripts. Total: 15"
```

### Step 2 — Launch dashboard
```bash
streamlit run src/dashboard.py
# Opens on port 8501 (auto-forwarded in Codespace)
```

### Demo Flow

| Step | Tab | Action |
|---|---|---|
| 1 | Run Evaluation | Select any transcript → "Run QA Evaluation" → confirm score appears |
| 2 | Run Evaluation | Click "Evaluate ALL pending transcripts" → wait for all remaining |
| 3 | All Evaluations | Show full evaluation table with scores |
| 4 | All Evaluations | Select `TWH-2026-00587` from drill-down → show SAFETY FLAG alert |
| 5 | Rep Summary | Select `REP-0015` (Kevin) → show dimension bar chart and recurring weaknesses |
| 6 | Rep Summary | Click "Generate Coaching Summary" → show coaching output with SAFETY section first |

### Talk Track Anchors
- Weighted score is computed deterministically server-side, not trusted from LLM
- Safety flag has two enforcement layers: keyword pre-screen + LLM prompt
- Model tier selection: Haiku for volume ($), Sonnet for coaching (quality)
- Flat DB schema enables direct SQL aggregation without deserialization

---

## Final Known Limitations

- **No coaching audit trail** — generated coaching summaries are displayed but not stored; cannot show longitudinal correlation between coaching and score improvement
- **Ground truth not used** — `ground_truth_qa` field in seed data is never compared against LLM evaluation scores; no inter-rater reliability metric is produced
- **Sequential evaluation loop** — 15 Claude calls run sequentially; ~60–90 seconds total; no parallelism
- **`max_tokens=2000`** — sufficient for most transcripts but not validated against the longest seed transcript (TWH-2026-00512, 30 turns); truncation would cause a JSON parse failure caught by retry
- **Safety flag is probabilistic** — keyword pre-screen covers 10 explicit phrases; novel or indirect expressions of crisis not in the keyword list depend entirely on LLM detection
- **No access control** — Streamlit dashboard has no authentication; any user with port access can evaluate transcripts, view all patient call evaluations, and generate coaching summaries
- **`sys.path.insert(0, ...)` in `coaching.py` and `dashboard.py`** — mutates module search path; a file named `json.py`, `os.py`, or `anthropic.py` added to `src/` would shadow the real module silently
- **No tests** — no unit or integration test suite; all validation was done via static analysis and manual API calls during development
