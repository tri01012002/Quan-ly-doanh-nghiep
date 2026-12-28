"""Xuất video giới thiệu từ websites/video/index.html (Danama) và apec.html (APEC). Cần Google Chrome, pip install websockets.

    python websites/video/render.py                    # websites/video/danama-gioi-thieu.mp4
    python websites/video/render.py --lang en          # bản tiếng Anh: danama-introduction.mp4
    python websites/video/render.py --site apec        # websites/video/apec-gioi-thieu.mp4
    python websites/video/render.py --at 2,6,15 --out thu_muc   # chỉ chụp vài giây để xem trước
"""

import argparse
import asyncio
import base64
import functools
import http.server
import json
import shutil
import subprocess
import tempfile
import threading
import urllib.request
from pathlib import Path

import websockets

ROOT = Path(__file__).resolve().parents[1]
CHROME = next((p for p in ("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                           r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe") if Path(p).is_file()), "google-chrome")


class Server(http.server.ThreadingHTTPServer):
    request_queue_size = 128  # several browsers load the pictures at once


class Quiet(http.server.SimpleHTTPRequestHandler):
    work: Path  # /_frames/ and /_out/ are in here, everything else is the websites folder

    def log_message(self, *_):
        pass

    def translate_path(self, path):
        return str(self.work / "frames" / Path(path).name) if path.startswith("/_frames/") else super().translate_path(path)

    def do_POST(self):
        (self.work / Path(self.path).name).write_bytes(self.rfile.read(int(self.headers["Content-Length"])))
        self.send_response(204)
        self.end_headers()


async def worker(port: int, address: str, jobs: list[tuple[float, Path] | str]) -> None:
    """Each job is a second to photograph and its file, or a line of JavaScript to run."""
    target = json.load(urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}/json/new?{address}", method="PUT")))
    async with websockets.connect(target["webSocketDebuggerUrl"], max_size=None) as ws:
        count = 0

        async def call(method: str, **params):
            nonlocal count
            count += 1
            await ws.send(json.dumps({"id": count, "method": method, "params": params}))
            while True:
                reply = json.loads(await ws.recv())
                if reply.get("id") == count:
                    if "error" in reply or reply["result"].get("exceptionDetails"):
                        raise RuntimeError(reply)
                    return reply["result"]

        await call("Emulation.setDeviceMetricsOverride", width=1920, height=1080, deviceScaleFactor=1, mobile=False)
        for _ in range(100):
            if (await call("Runtime.evaluate", expression="!!window.ready", returnByValue=True))["result"].get("value"):
                break
            await asyncio.sleep(.1)
        await call("Runtime.evaluate", expression="window.ready", awaitPromise=True)
        for job in jobs:
            if isinstance(job, str):
                print((await call("Runtime.evaluate", expression=job, awaitPromise=True, returnByValue=True))["result"].get("value"))
                continue
            at, path = job
            await call("Runtime.evaluate", expression=f"seek({at})")
            shot = await call("Page.captureScreenshot", format="jpeg", quality=95)
            path.write_bytes(base64.b64decode(shot["data"]))


def shoot(work: Path, address: str, jobs: list[tuple[float, Path] | str], workers: int) -> None:
    """One Chrome per worker: Chrome stops drawing tabs that are not in front."""
    size, browsers = -(-len(jobs) // workers), []

    async def run() -> None:
        parts = [jobs[i:i + size] for i in range(0, len(jobs), size)]
        for n in range(len(parts)):
            home = work / f"chrome{n}"
            shutil.rmtree(home, ignore_errors=True)
            browsers.append(subprocess.Popen([CHROME, "--headless=new", "--remote-debugging-port=0", f"--user-data-dir={home}",
                                              "--hide-scrollbars", "--no-first-run", "--force-color-profile=srgb", "about:blank"],
                                             stderr=subprocess.DEVNULL))
        ports = []
        for n in range(len(parts)):
            note = work / f"chrome{n}" / "DevToolsActivePort"
            for _ in range(200):
                if note.is_file() and note.read_text().strip():
                    break
                await asyncio.sleep(.1)
            ports.append(int(note.read_text().split()[0]))
        await asyncio.wait_for(asyncio.gather(*(worker(p, address, part) for p, part in zip(ports, parts, strict=True))), 300)

    try:
        asyncio.run(run())
    finally:
        for b in browsers:
            b.terminate()
        for b in browsers:
            b.wait()


def main() -> None:
    args = argparse.ArgumentParser()
    args.add_argument("--at")
    args.add_argument("--site", choices=("danama", "apec"), default="danama")
    args.add_argument("--lang", choices=("vi", "en"), default="vi")
    args.add_argument("--out")
    args.add_argument("--fps", type=int, default=30)
    args.add_argument("--seconds", type=float)
    a = args.parse_args()
    names = {"vi": ("danama-gioi-thieu", "gioi-thieu", "poster"), "en": ("danama-introduction", "danama-en", "poster-en")}[a.lang]
    page, folder, seconds, cover = "index.html", "danama-v2", a.seconds or 34, 3.4
    if a.site == "apec":
        names, page, folder, seconds, cover = ("apec-gioi-thieu", "gioi-thieu", "poster"), "apec.html", "apec-v2", a.seconds or 28.4, 3.3
    a.out = a.out or str(ROOT / "video" / f"{names[0]}.mp4")
    work = Quiet.work = Path(tempfile.mkdtemp(prefix="danama-video-"))
    server = Server(("127.0.0.1", 0), functools.partial(Quiet, directory=str(ROOT)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    address = f"http://127.0.0.1:{server.server_port}/video/{page}?lang={a.lang}"
    try:
        if a.at:
            out = Path(a.out)
            out.mkdir(parents=True, exist_ok=True)
            shoot(work, address, [(float(t), out / f"{float(t):05.1f}.jpg") for t in a.at.split(",")], 1)
            return
        frames = work / "frames"
        frames.mkdir()
        shoot(work, address, [(n / a.fps, frames / f"{n:05d}.jpg") for n in range(round(seconds * a.fps))], 6)
        web = ROOT / folder / "video"  # the light copy the website plays, and the picture shown before it starts
        web.mkdir(exist_ok=True)
        light = web / f"{names[1]}.mp4"
        if shutil.which("swiftc"):
            subprocess.run(["swiftc", "-O", "-suppress-warnings", "-o", work / "encode", ROOT / "video" / "encode.swift"], check=True)
            subprocess.run([work / "encode", frames, str(a.fps), a.out], check=True)
            subprocess.run([work / "encode", frames, str(a.fps), light, "1280", "2000000"], check=True)
        else:
            count = round(seconds * a.fps)
            shoot(work, f"http://127.0.0.1:{server.server_port}/video/encode.html",
                  [f"encode({count}, {a.fps}, 1920, 8000000, 'full.mp4')", f"encode({count}, {a.fps}, 1280, 2000000, 'light.mp4')"], 1)
            shutil.copy(work / "full.mp4", a.out)
            shutil.copy(work / "light.mp4", light)
        shutil.copy(frames / f"{round(cover * a.fps):05d}.jpg", web / f"{names[2]}.jpg")
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
