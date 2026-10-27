"""DocShield SA backend."""
from pathlib import Path

from dotenv import load_dotenv

# Load settings such as ANTHROPIC_API_KEY from backend/.env before any module
# reads them. Variables already set in the environment take priority.
load_dotenv(Path(__file__).resolve().parents[1] / ".env", override=False)
