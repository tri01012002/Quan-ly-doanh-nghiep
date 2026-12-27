"""Xuất video giới thiệu Danama từ websites/video/index.html (macOS, cần Google Chrome).

    python websites/video/render.py                    # websites/video/danama-gioi-thieu.mp4
    python websites/video/render.py --lang en          # bản tiếng Anh: danama-introduction.mp4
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
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"


class Server(http.server.ThreadingHTTPServer):
    request_queue_size = 128  # several browsers load the pictures at once


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


async def worker(port: int, address: str, jobs: list[tuple[float, Path]]) -> None:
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
        for at, path in jobs:
            await call("Runtime.evaluate", expression=f"seek({at})")
            shot = await call("Page.captureScreenshot", format="jpeg", quality=95)
            path.write_bytes(base64.b64decode(shot["data"]))


def shoot(work: Path, address: str, jobs: list[tuple[float, Path]], workers: int) -> None:
    """One Chrome per worker: Chrome stops drawing tabs that are not in front."""
    size, browsers = -(-len(jobs) // workers), []

    async def run() -> None:
        parts = [jobs[i:i + size] for i in range(0, len(jobs), size)]
        for n in range(len(parts)):
            home = work / f"chrome{n}"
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
    args.add_argument("--lang", choices=("vi", "en"), default="vi")
    args.add_argument("--out")
    args.add_argument("--fps", type=int, default=30)
    args.add_argument("--seconds", type=float, default=34)
    a = args.parse_args()
    names = {"vi": ("danama-gioi-thieu", "gioi-thieu", "poster"), "en": ("danama-introduction", "danama-en", "poster-en")}[a.lang]
    a.out = a.out or str(ROOT / "video" / f"{names[0]}.mp4")
    server = Server(("127.0.0.1", 0), functools.partial(Quiet, directory=str(ROOT)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    address = f"http://127.0.0.1:{server.server_port}/video/index.html?lang={a.lang}"
    work = Path(tempfile.mkdtemp(prefix="danama-video-"))
    try:
        if a.at:
            out = Path(a.out)
            out.mkdir(parents=True, exist_ok=True)
            shoot(work, address, [(float(t), out / f"{float(t):05.1f}.jpg") for t in a.at.split(",")], 1)
            return
        frames = work / "frames"
        frames.mkdir()
        shoot(work, address, [(n / a.fps, frames / f"{n:05d}.jpg") for n in range(round(a.seconds * a.fps))], 6)
        subprocess.run(["swiftc", "-O", "-suppress-warnings", "-o", work / "encode", ROOT / "video" / "encode.swift"], check=True)
        subprocess.run([work / "encode", frames, str(a.fps), a.out], check=True)
        web = ROOT / "danama-v2" / "video"  # the light copy the website plays, and the picture shown before it starts
        web.mkdir(exist_ok=True)
        subprocess.run([work / "encode", frames, str(a.fps), web / f"{names[1]}.mp4", "1280", "2000000"], check=True)
        shutil.copy(frames / f"{round(3.4 * a.fps):05d}.jpg", web / f"{names[2]}.jpg")
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
