import json
import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).parent))
import store
import evaluator
import coaching

DATA_PATH = Path(__file__).parent.parent / "data" / "seed_transcripts.json"

st.set_page_config(page_title="Third Way Health QA Dashboard", layout="wide")
st.title("Third Way Health — Call QA Dashboard")

tab1, tab2, tab3 = st.tabs(["All Evaluations", "Rep Summary", "Run Evaluation"])

# --- Tab 1: All Evaluations ---
with tab1:
    st.subheader("All Evaluated Calls")
    evals = store.get_all_evaluations()
    if not evals:
        st.info("No evaluations yet. Run an evaluation in the 'Run Evaluation' tab.")
    else:
        display_cols = [
            "call_id", "rep_id", "call_type", "computed_weighted_score",
            "dim_greeting", "dim_empathy", "dim_accuracy", "dim_protocol",
            "dim_closing", "safety_flag", "evaluated_at",
        ]
        rows = [{c: e[c] for c in display_cols} for e in evals]
        st.dataframe(rows, use_container_width=True)

        st.subheader("Drill-Down")
        call_ids = [e["call_id"] for e in evals]
        selected = st.selectbox("Select a call to inspect", call_ids)
        if selected:
            ev = store.get_evaluation(selected)
            if ev:
                col1, col2 = st.columns(2)
                with col1:
                    st.metric("Overall Score", f"{ev['computed_weighted_score']:.2f} / 5.0")
                    if ev["safety_flag"]:
                        st.error(f"SAFETY FLAG: {ev['safety_notes']}")
                    st.write("**Summary:**", ev["overall_summary"])
                    st.write("**Top Strength:**", ev["top_strength"])
                    st.write("**Top Improvement:**", ev["top_improvement"])
                with col2:
                    for dim_key, label in [
                        ("dim_greeting", "Greeting & Identity"),
                        ("dim_empathy", "Empathy & Tone"),
                        ("dim_accuracy", "Accuracy & Completeness"),
                        ("dim_protocol", "Protocol Adherence"),
                        ("dim_closing", "Closing & Next Steps"),
                    ]:
                        short = dim_key.split("_")[1]
                        st.markdown(
                            f"**{label}:** {ev[dim_key]}/5  \n"
                            f"*Evidence:* {ev[f'evidence_{short}']}  \n"
                            f"*Suggestion:* {ev[f'suggestion_{short}']}"
                        )
                        st.divider()

# --- Tab 2: Rep Summary ---
with tab2:
    st.subheader("Rep-Level Performance")
    rep_ids = store.get_rep_ids()
    if not rep_ids:
        st.info("No evaluations stored yet.")
    else:
        selected_rep = st.selectbox("Select a rep", rep_ids)
        stats = coaching.get_rep_stats(selected_rep)
        if stats is None:
            st.warning("Need at least 2 evaluated calls for this rep.")
        else:
            col1, col2 = st.columns(2)
            with col1:
                st.metric("Avg Overall Score", f"{stats['avg_overall']:.2f} / 5.0")
                st.metric("Total Calls Evaluated", stats["total_calls"])
                if stats["safety_calls"] > 0:
                    st.error(f"Safety events: {stats['safety_calls']} call(s)")
            with col2:
                avgs = stats["avgs"]
                st.bar_chart({
                    "Greeting": avgs["dim_greeting"],
                    "Empathy": avgs["dim_empathy"],
                    "Accuracy": avgs["dim_accuracy"],
                    "Protocol": avgs["dim_protocol"],
                    "Closing": avgs["dim_closing"],
                })

            weaknesses = coaching.detect_weaknesses(stats)
            if weaknesses:
                st.warning("**Recurring Weaknesses:**\n" + "\n".join(f"- {w}" for w in weaknesses))

            if st.button("Generate Coaching Summary"):
                with st.spinner("Generating coaching summary..."):
                    summary = coaching.generate_coaching_summary(selected_rep)
                st.text_area("Coaching Summary", summary, height=300)

# --- Tab 3: Run Evaluation ---
with tab3:
    st.subheader("Evaluate a Transcript")

    with open(DATA_PATH) as f:
        all_transcripts = json.load(f)
    transcript_map = {t["call_id"]: t for t in all_transcripts}

    already_evaluated = {e["call_id"] for e in store.get_all_evaluations()}
    unevaluated = [cid for cid in transcript_map if cid not in already_evaluated]

    st.write(f"**{len(all_transcripts)}** transcripts loaded · **{len(already_evaluated)}** evaluated · **{len(unevaluated)}** pending")

    if unevaluated:
        selected_call = st.selectbox("Select transcript to evaluate", unevaluated)
        if st.button("Run QA Evaluation"):
            transcript = transcript_map[selected_call]
            with st.spinner(f"Evaluating {selected_call}..."):
                try:
                    result = evaluator.evaluate_transcript(transcript)
                    saved = store.save_evaluation(result)
                    if saved:
                        st.success(f"Evaluation saved. Score: {result['weighted_score']:.2f}/5.0")
                    else:
                        st.warning("Evaluation complete but call_id already in database.")
                    if result.get("safety_flag"):
                        st.error(f"SAFETY FLAG RAISED: {result.get('safety_notes', '')[:200]}")
                    st.info(f"Summary: {result.get('overall_summary', '')[:200]}")
                except Exception as e:
                    st.error(f"Evaluation failed: {e}")

        if st.button("Evaluate ALL pending transcripts"):
            progress = st.progress(0)
            results = []
            for i, cid in enumerate(unevaluated):
                with st.spinner(f"Evaluating {cid} ({i+1}/{len(unevaluated)})..."):
                    try:
                        result = evaluator.evaluate_transcript(transcript_map[cid])
                        store.save_evaluation(result)
                        results.append({"call_id": cid, "score": result["weighted_score"], "status": "ok"})
                    except Exception as e:
                        results.append({"call_id": cid, "score": None, "status": str(e)})
                progress.progress((i + 1) / len(unevaluated))
            st.success(f"Done. {sum(1 for r in results if r['status'] == 'ok')} succeeded.")
            st.dataframe(results)
    else:
        st.success("All transcripts have been evaluated.")
