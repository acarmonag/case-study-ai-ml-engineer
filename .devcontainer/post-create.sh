#!/usr/bin/env bash
set -e

echo "================================================"
echo "  Third Way Health — AI/ML Case Study Setup"
echo "================================================"
echo ""

# Install Python dependencies
echo "[1/3] Installing Python dependencies..."
pip install --quiet --upgrade pip
pip install --quiet -r requirements.txt

# Verify Anthropic SDK is importable
echo "[2/3] Verifying Anthropic SDK..."
python -c "import anthropic; print(f'  anthropic SDK v{anthropic.__version__} — OK')"

# Install Claude Code CLI
echo "[3/4] Installing Claude Code CLI..."
npm install -g @anthropic-ai/claude-code
echo "  Claude Code installed — OK"

# Check for API key
echo "[4/4] Checking API key..."
if [ -z "$ANTHROPIC_API_KEY" ]; then
  echo ""
  echo "  ⚠️  ANTHROPIC_API_KEY is not set."
  echo "  If you're seeing this during the live session, please notify your interviewer."
  echo "  The key should be injected automatically via Codespaces secrets."
  echo ""
else
  echo "  ANTHROPIC_API_KEY is set — OK"
fi

echo ""
echo "================================================"
echo "  Setup complete! You're ready to build."
echo ""
echo "  Quick reference:"
echo "    Seed data:     ./data/seed_transcripts.json"
echo "    Your code:     ./src/"
echo "    Health check:  python verify_setup.py"
echo ""
echo "  Common ports:"
echo "    Streamlit:     8501"
echo "    FastAPI:       8000"
echo "    Gradio:        7860"
echo "================================================"
