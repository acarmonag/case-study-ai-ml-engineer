# Third Way Health — AI/ML Engineer Case Study

## Call Transcript QA & Conversational Agent Self-Improvement System

**Time:** 90 minutes · **Format:** Live screenshared session · **LLM:** Anthropic Claude (API key provided)

---

## Quick Start

Your environment is pre-configured. Open a terminal and run:

```bash
python verify_setup.py
```

You should see all green checks. If anything fails, let your interviewer know immediately.

---

## The Scenario

Third Way Health's service representatives handle thousands of patient-facing calls daily — scheduling appointments, verifying insurance, answering billing questions, and triaging clinical concerns. We are building AI systems to support these representatives in real time and to continuously improve the quality of care patients receive.

Your task is to build a **prototype system** with three components:

1. **Automated Call Transcript QA Engine** — Analyze call transcripts against a quality rubric and produce structured evaluations.
2. **Agent Self-Improvement Loop** — Use QA findings to generate actionable coaching feedback and track improvement over time.
3. **Admin Dashboard** — A simple web UI where a QA manager can review evaluations, see trends, and drill into individual calls.

---

## What You're Given

### Seed Data (`./data/seed_transcripts.json`)

Seven sample call transcripts representing different call types. Each includes timestamped utterances, call metadata, and ground-truth QA scores from a human reviewer.

You are expected to **augment this seed data** by generating additional synthetic transcripts (15–30 total). This is part of the evaluation.

### Quality Rubric

Your QA engine should evaluate transcripts against these five dimensions:

| Dimension | Description | Weight |
|---|---|---|
| **Greeting & Identity Verification** | Rep introduced themselves, verified patient identity (name + DOB), stated purpose | 15% |
| **Empathy & Tone** | Acknowledged concerns, empathetic language, professional tone throughout | 25% |
| **Accuracy & Completeness** | Correct information, all questions addressed, no loose ends | 25% |
| **Protocol Adherence** | Followed appropriate workflow for the call type (protocols are documented in the company's internal knowledge base) | 25% |
| **Closing & Next Steps** | Summarized actions, confirmed next steps, closed appropriately | 15% |

Each dimension: scored 1–5. Overall score: weighted average.

---

## What You Need to Build

### Component 1: QA Evaluation Engine

A Python service that:

- Accepts a call transcript (JSON) as input
- Sends it to Claude with an evaluation prompt based on the rubric
- Returns a **structured evaluation** (JSON) with per-dimension scores, an overall weighted score, evidence quotes, and improvement suggestions
- Handles basic error cases (malformed input, API failures)

### Component 2: Self-Improvement Loop

Extend the system so that:

- QA evaluations are stored (in-memory or SQLite — your choice)
- The system aggregates evaluations by rep ID and identifies recurring weaknesses
- Given a rep's history, it generates a **personalized coaching summary** via Claude
- Bonus: design a feedback mechanism where coaching insights are automatically incorporated into future call handling

### Component 3: Admin Dashboard

A simple web UI (Streamlit, Gradio, Flask, FastAPI + HTML — your choice) that:

- Lists all evaluated transcripts with QA scores
- Drill into a single evaluation (per-dimension scores, evidence, suggestions)
- Rep-level summary view with score trends
- Button to generate coaching summary for a selected rep

**Fidelity:** We want functional and well-structured, not polished. A Streamlit app with a few pages is perfectly fine.

---

## How You'll Be Evaluated

| Dimension | Weight | What We're Looking For |
|---|---|---|
| System Design & Architecture | 20% | Clean separation of concerns, meaningful abstractions, extensible structure |
| AI Integration Quality | 25% | Thoughtful prompts, structured output handling, error handling, token awareness |
| Data Thinking | 15% | Realistic synthetic data, edge cases, systematic generation approach |
| Working Style & Tool Usage | 25% | Effective use of AI assistants, fast iteration, debugging skill, time management |
| Communication | 15% | Thinking out loud, explaining design choices, articulating trade-offs |

---

## Rules

### You MAY (and should):
- Use AI coding assistants (Claude, Copilot, ChatGPT, Cursor, etc.)
- Use any open-source libraries or frameworks
- Google documentation, Stack Overflow, etc.
- Copy-paste from your own prior work if relevant
- Ask the interviewers clarifying questions at any time

### You may NOT:
- Use a pre-built solution prepared specifically for this exercise
- Have another person assist you during the session
- Use any Third Way Health proprietary code or data

### Suggested Time Allocation

| Phase | Time | Focus |
|---|---|---|
| 0–10 min | Read the brief, ask questions, plan your approach out loud |
| 10–50 min | QA engine + data generation + self-improvement logic |
| 50–75 min | Admin dashboard, wire everything together |
| 75–85 min | Test, fix bugs, polish |
| 85–90 min | Walk us through what you built and what you'd do next |

It's completely fine — and expected — that you won't finish everything. We'd rather see a well-architected partial solution than a rushed complete one.

---

## Environment Reference

| What | Where / How |
|---|---|
| Python | 3.11+ (pre-installed) |
| Node.js | 20+ (pre-installed) |
| Anthropic SDK | `import anthropic` (pre-installed) |
| API Key | `os.environ["ANTHROPIC_API_KEY"]` (auto-injected) |
| Seed data | `./data/seed_transcripts.json` |
| Your code | `./src/` (empty — build here) |
| Streamlit | Port 8501 (auto-forwarded) |
| FastAPI | Port 8000 (auto-forwarded) |
| Gradio | Port 7860 (auto-forwarded) |

Install anything else you need with `pip install <package>`.

---

## Questions?

Ask your interviewers — we want you to succeed. Good luck!
