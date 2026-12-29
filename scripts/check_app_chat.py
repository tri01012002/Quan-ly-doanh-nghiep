"""Check that the APEC app's assistant reaches Claude: one short question, then what came back. Costs one small request.

    docker compose -f deploy/app-apec/docker-compose.yml exec app python scripts/check_app_chat.py ["a question"]
"""
import sys
from datetime import date
from pathlib import Path
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from spa.services import app_chat  # noqa: E402

if not app_chat.ready():
    raise SystemExit("ANTHROPIC_API_KEY is empty: the assistant answers from its own rules.")
question = sys.argv[1] if len(sys.argv) > 1 else "Hi, can you speak Vietnamese?"
started = perf_counter()
try:
    answer = app_chat.reply("check", [app_chat.Turn(who="customer", text=question)], lang="en", today=date.today(),
                            clinic={"name": "APEC", "address": "Da Nang", "phone": "-", "hours": "7:30-17:30"})
except Exception as exc:
    raise SystemExit(f"NOT WORKING: {exc} ({exc.__cause__ or 'no more details'})") from None
print(f"OK ({app_chat.MODEL}, {perf_counter() - started:.1f} s): {answer}")
