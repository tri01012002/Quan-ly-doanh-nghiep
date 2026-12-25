"""The demo behind a public link: the same app without the interactive API pages."""

from spa.main import app

app.router.routes[:] = [r for r in app.router.routes
                        if getattr(r, "path", "") not in ("/docs", "/docs/oauth2-redirect", "/redoc", "/openapi.json")]
