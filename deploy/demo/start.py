"""Runs the demo in one container: fresh made-up data, the CRM (8000), the clinic's website (8001), its second design
(8002, websites/danama-v2: same data and form, for the board to choose) and the jobs.

By default the data is made again on the first start of each day, and at 03:00 the container ends (Docker starts it
again) to do that. DEMO_RESET_NIGHTLY=false keeps whatever people did.
scripts/demo_live.py keeps the data moving meanwhile (visits, payments, invoices, stock, punches); DEMO_LIVE=false: not.
"""

import os
import shutil
import signal
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

HOME = Path("/app/storage/demo")
STAMP = HOME / "made-on"
VN = ZoneInfo("Asia/Ho_Chi_Minh")
NIGHTLY = os.environ.get("DEMO_RESET_NIGHTLY", "true").lower() != "false"


def demo_day() -> str:
    """Before 03:00 still counts as the day before."""
    return (datetime.now(VN) - timedelta(hours=3)).date().isoformat()


def make_data() -> None:
    made = STAMP.read_text().strip() if STAMP.is_file() else None
    if made and (not NIGHTLY or made == demo_day()):
        subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], check=True)
        return
    print("Making the demo data (up to a minute)...", flush=True)
    shutil.rmtree(HOME, ignore_errors=True)
    HOME.mkdir(parents=True)
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], check=True)
    subprocess.run([sys.executable, "scripts/seed_demo.py"], check=True, stdout=subprocess.DEVNULL)
    STAMP.write_text(demo_day())  # last: a half-made database is made again


def main() -> int:
    make_data()
    today = demo_day()
    running = [
        subprocess.Popen([sys.executable, "-m", "uvicorn", "demo_app:app", "--host", "0.0.0.0", "--port", "8000",
                          "--proxy-headers", "--forwarded-allow-ips=*", "--no-server-header"]),
        subprocess.Popen([sys.executable, "-m", "uvicorn", "spa.website:app", "--host", "0.0.0.0", "--port", "8001",
                          "--proxy-headers", "--forwarded-allow-ips=*", "--no-server-header"]),
        subprocess.Popen([sys.executable, "-m", "uvicorn", "spa.website:app", "--host", "0.0.0.0", "--port", "8002",
                          "--proxy-headers", "--forwarded-allow-ips=*", "--no-server-header"],
                         env={**os.environ, "WEBSITE_DESIGN": "v2"}),
        subprocess.Popen([sys.executable, "-m", "spa.jobs", "--interval", "20"], stdout=subprocess.DEVNULL),
    ]
    # Not one of the parts above: the demo stays up without it.
    live = subprocess.Popen([sys.executable, "scripts/demo_live.py"]) if (
        os.environ.get("DEMO_LIVE", "").lower() == "true" and not os.environ.get("LAN_MOVED_TO")) else None
    stopping = []
    for name in (signal.SIGTERM, signal.SIGINT):
        signal.signal(name, lambda *_: stopping.append(True))
    code = 0
    while not stopping:
        if any(p.poll() is not None for p in running):
            code = 1  # one part died: end, and Docker starts both again
            break
        if NIGHTLY and demo_day() != today:
            break
        time.sleep(1)
    running += [live] if live else []
    for p in running:
        p.terminate()
    for p in running:
        try:
            p.wait(8)
        except subprocess.TimeoutExpired:
            p.kill()
    return code


if __name__ == "__main__":
    sys.exit(main())
