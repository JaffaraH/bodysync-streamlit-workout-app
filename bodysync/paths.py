"""Folders the app reads from. Plain Python (no Streamlit), so core modules can use it too."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]  # the repo root: homepage.py, static/, components/, data/
CONTENT = ROOT / "bodysync" / "content"     # the built-in .json content (workouts, skill ladders, research)
