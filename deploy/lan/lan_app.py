"""The demo app for people on the office network (plain http, no certificate).

Browsers offer crypto.randomUUID only on https or localhost, and the web app needs it for bookings and payments. Here
every web page loads a small stand-in first. Mounted over /demo/demo_app.py by docker-compose.lan.yml.
"""

import os

from fastapi import Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response

from spa.main import WEB_DIST, app

SCRIPT = """if (!crypto.randomUUID) {
  crypto.randomUUID = function () {
    const b = crypto.getRandomValues(new Uint8Array(16));
    b[6] = (b[6] & 15) | 64; b[8] = (b[8] & 63) | 128;
    const h = Array.from(b, (x) => x.toString(16).padStart(2, '0')).join('');
    return [h.slice(0, 8), h.slice(8, 12), h.slice(12, 16), h.slice(16, 20), h.slice(20)].join('-');
  };
}
"""


def page(name: str) -> HTMLResponse:
    html = (WEB_DIST / name).read_text(encoding="utf-8")
    return HTMLResponse(html.replace("<head>", '<head>\n    <script src="/lan-uuid.js"></script>', 1),
                        headers={"Cache-Control": "no-cache"})


# As in demo_app.py: no interactive API pages.
kept = [r for r in app.router.routes
        if getattr(r, "path", "") not in ("/docs", "/docs/oauth2-redirect", "/redoc", "/openapi.json")]
app.router.routes[:] = []
app.add_api_route("/lan-uuid.js", lambda: Response(SCRIPT, media_type="text/javascript"), include_in_schema=False)
app.add_api_route("/", lambda: page("index.html"), include_in_schema=False)
app.add_api_route("/index.html", lambda: page("index.html"), include_in_schema=False)
app.add_api_route("/app.html", lambda: page("app.html"), include_in_schema=False)
app.router.routes.extend(kept)  # the web app's own files are mounted at "/", so these pages must come first

MOVED_TO = os.environ.get("LAN_MOVED_TO", "").strip()


@app.middleware("http")
async def moved(request: Request, call_next):
    """Once everybody works in the real system: the old address leads there, and nothing more is typed into the demo."""
    if not MOVED_TO or request.url.path == "/health":
        return await call_next(request)
    if request.method in ("GET", "HEAD") and not request.url.path.startswith("/api/"):
        return RedirectResponse(f"http://{request.url.hostname}:{MOVED_TO}/", 307, {"Cache-Control": "no-store"})
    return JSONResponse({"error": {"code": "demo_closed", "message": "Bản dùng thử đã đóng, tải lại trang để sang bản dùng thật",
                                   "details": {}}}, 410)
