import os
from dotenv import load_dotenv

load_dotenv()

def _clean_url(v: str) -> str:
    v = v.strip().strip('"').strip("'").strip()
    if v.upper().startswith("TEAMS_WEBHOOK_URL="):
        v = v.split("=", 1)[1].strip().strip('"').strip("'")
    return v


TEAMS_WEBHOOK_URL = _clean_url(os.getenv("TEAMS_WEBHOOK_URL", ""))
DD_WEBHOOK_SECRET = os.getenv("DD_WEBHOOK_SECRET", "change-me")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "").strip()
ANTHROPIC_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-5-6")
MOCK_LLM = os.getenv("MOCK_LLM", "0") == "1" or not ANTHROPIC_API_KEY
# WINDOW_SECONDS is the quiet period: flush once no new alert has arrived for this long.
WINDOW_SECONDS = int(os.getenv("WINDOW_SECONDS", "20"))
# Never hold the oldest alert longer than this, even if alerts keep arriving.
MAX_WAIT_SECONDS = int(os.getenv("MAX_WAIT_SECONDS", "180"))
TICK_SECONDS = max(1, int(os.getenv("TICK_SECONDS", "5")))
MAX_GROUPS = int(os.getenv("MAX_GROUPS", "30"))
