"""Load test, repeatable: reads the screens staff open most, with more and more people at once (test sheet TC-012-01, 03).

    python scripts/load_test.py --url http://localhost:8000 --email owner@spa.demo --levels 5,20,50 --seconds 10

Only reads, changes nothing. Prints for each level: requests per second, errors, median, 95th percentile, slowest.
It gives numbers, not a verdict: compare them with the limits in the approved technical document. Never run it against
the live system during opening hours. The password comes from LOAD_TEST_PASSWORD (default: the demo password).
"""

from __future__ import annotations

import argparse
import json
import os
import threading
import time
from datetime import date

import httpx


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--url", default="http://localhost:8000")
    parser.add_argument("--email", default="owner@spa.demo")
    parser.add_argument("--levels", default="5,20,50", help="people at once, comma-separated")
    parser.add_argument("--seconds", type=int, default=10, help="per level")
    parser.add_argument("--json", help="also write the figures to this file")
    parser.add_argument("--max-p95-ms", type=int, help="approved limit: 95%% of answers within this time")
    parser.add_argument("--max-error-pct", type=float, help="approved limit: errors, in percent")
    args = parser.parse_args()
    base = args.url.rstrip("/") + "/api/v1"
    login = httpx.post(f"{base}/auth/login", json={"email": args.email, "password": os.environ.get("LOAD_TEST_PASSWORD", "Demo-spa-2026")})
    if login.status_code != 200 or not login.json().get("access_token"):
        print("Sign-in failed:", login.text[:200])
        return 1
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    branch = httpx.get(f"{base}/branches", headers=headers).json()[0]["id"]
    today = date.today().isoformat()
    paths = [("/calendar/day", {"branch_id": branch, "day": today}), ("/customers", {"limit": 50}), ("/customers", {"q": "nguyen"}),
             ("/finance/day", {"branch_id": branch, "day": today}), ("/notifications", {}), ("/chat/unread", {}),
             ("/invoices", {"branch_id": branch, "month": today[:7]})]
    report = []
    print(f"{'Người':>6} {'Yêu cầu/s':>10} {'Lỗi':>6} {'Trung vị':>10} {'95%':>8} {'Chậm nhất':>10}")
    for level in (int(x) for x in args.levels.split(",")):
        times: list[float] = []
        errors = 0
        lock, stop = threading.Lock(), time.monotonic() + args.seconds

        def person(offset: int) -> None:
            nonlocal errors
            with httpx.Client(headers=headers, timeout=30) as client:
                n = offset
                while time.monotonic() < stop:
                    path, params = paths[n % len(paths)]
                    n += 1
                    started = time.perf_counter()
                    try:
                        ok = client.get(base + path, params=params).status_code == 200
                    except httpx.HTTPError:
                        ok = False
                    with lock:
                        times.append((time.perf_counter() - started) * 1000)
                        errors += not ok

        threads = [threading.Thread(target=person, args=(i,)) for i in range(level)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        times.sort()
        row = {"people": level, "requests": len(times), "per_second": round(len(times) / args.seconds, 1), "errors": errors,
               "median_ms": round(times[len(times) // 2]), "p95_ms": round(times[int(len(times) * 0.95)]), "max_ms": round(times[-1])}
        report.append(row)
        print(f"{level:>6} {row['per_second']:>10} {errors:>6} {row['median_ms']:>8}ms {row['p95_ms']:>6}ms {row['max_ms']:>8}ms")
    failed = [r["people"] for r in report if (args.max_p95_ms is not None and r["p95_ms"] > args.max_p95_ms)
              or (args.max_error_pct is not None and 100 * r["errors"] / max(1, r["requests"]) > args.max_error_pct)]
    if args.max_p95_ms is None and args.max_error_pct is None:
        print("Chưa kết luận: thêm --max-p95-ms và --max-error-pct theo ngưỡng trong hồ sơ kỹ thuật được duyệt.")
    else:
        print("ĐẠT ngưỡng đã nhập" if not failed else f"KHÔNG ĐẠT ở mức {failed} người")
    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump({"url": args.url, "seconds_per_level": args.seconds, "levels": report}, fh, indent=2)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
