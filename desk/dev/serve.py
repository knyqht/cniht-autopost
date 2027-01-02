"""The desk on this PC only, for testing: python desk/dev/serve.py, then open http://localhost:8787/_bridge and http://localhost:8787/
The real worker.js runs inside the bridge tab, with a store that lives in that tab's memory. Nothing is saved and nothing goes online.
To watch the sending: python desk/dev/serve.py 2 takes files in at 2 MB a second. Then open the page as http://127.0.0.1:8787/, so the bridge does not use up its connections."""
import json
import os
import queue
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
DATA = Path(os.environ.get("DESK_DATA", ROOT / "data")).resolve()
WAITING, ANSWERS, COUNT, NEWEST = queue.Queue(), {}, iter(range(1, 1 << 40)), [""]
WAKES = {"n": 0, "refuse": False}
SPEED, LINE = float(sys.argv[1]) * 1e6 if len(sys.argv) > 1 else 0, threading.Lock()


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def reply(self, status, headers, body):
        self.send_response(status)
        for k, v in headers.items():
            self.send_header(k, v)
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def take(self, size):
        if not SPEED or not self.path.startswith("/api/"):
            return self.rfile.read(size)
        got = bytearray()
        while len(got) < size:
            bit = self.rfile.read(min(65536, size - len(got)))
            if not bit:
                break
            got += bit
            with LINE:  # all uploads share one line, as they do at home
                time.sleep(len(bit) / SPEED)
        return bytes(got)

    def handle_all(self):
        body = self.take(int(self.headers.get("content-length") or 0))
        path = self.path.split("?")[0]
        if path == "/_bridge":
            return self.reply(200, {"content-type": "text/html"}, (HERE / "bridge.html").read_bytes())
        if path == "/_page":
            return self.reply(200, {"content-type": "text/plain; charset=utf-8", "cache-control": "no-store"}, (HERE.parent / "index.html").read_bytes())
        if path == "/_font":
            return self.reply(200, {}, (ROOT / "intel" / "fonts" / "ChakraPetch-Bold.ttf").read_bytes())
        if path == "/_worker.js":
            code = (HERE.parent / "worker.js").read_text("utf8").replace('import PAGE from "./index.html";', 'const PAGE = await (await fetch("/_page")).text();')
            code = code.replace('import FONT from "../intel/fonts/ChakraPetch-Bold.ttf";', 'const FONT = await (await fetch("/_font")).arrayBuffer();')
            code = code.replace('import SITUATION from "./situation.html";', 'const SITUATION = await (await fetch("/_situation")).text();')
            return self.reply(200, {"content-type": "text/javascript", "cache-control": "no-store"}, code.encode())
        if path == "/_situation":
            return self.reply(200, {"content-type": "text/plain; charset=utf-8", "cache-control": "no-store"}, (HERE.parent / "situation.html").read_bytes())
        if path in ("/situation.js", "/rules.json", "/steps.json"):
            return self.reply(200, {"content-type": "text/javascript" if path.endswith(".js") else "application/json", "cache-control": "no-store"}, (HERE.parent / path[1:]).read_bytes())
        if path.startswith("/_readings/"):
            f = ROOT / "data" / "signals" / Path(path).name
            return self.reply(200, {}, f.read_bytes()) if f.exists() else self.reply(404, {}, b"")
        if path.startswith("/_data/"):  # what the robot wrote down, from this folder or from the one in DESK_DATA
            f = DATA / path.removeprefix("/_data/")
            return self.reply(200, {}, f.read_bytes()) if f.is_file() and f.resolve().is_relative_to(DATA) else self.reply(404, {}, b"")
        if path == "/_runs":  # stands in for GitHub's list of runs
            at = lambda ago: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - ago * 60))
            return self.reply(200, {}, json.dumps({"workflow_runs": [{"run_started_at": at(2), "updated_at": at(1), "status": "in_progress", "conclusion": None, "actor": {"login": "never passed on"}},
                                                                     {"run_started_at": at(60), "updated_at": at(57), "status": "completed", "conclusion": "success"}]}).encode())
        if path == "/_wake":  # stands in for GitHub: counts the wake-ups, and refuses while check_worker.py asks it to
            if self.command == "PUT":
                WAKES.update(n=0, refuse=body == b"refuse")
            elif self.command == "POST":
                WAKES["n"] += self.headers.get("authorization") == "Bearer test-wake" and json.loads(body) == {"ref": "main"}
                return self.reply(403 if WAKES["refuse"] else 204, {}, b"")
            return self.reply(200, {}, json.dumps(WAKES).encode())
        if path == "/_next":
            me = self.path.split("?")[-1]
            NEWEST[0] = max(NEWEST[0], me)
            for _ in range(40):  # a bridge tab that was reloaded must not take requests any more
                try:
                    if me != NEWEST[0]:
                        return self.reply(204, {}, b"")
                    n, head, b = WAITING.get(timeout=.25)
                    break
                except queue.Empty:
                    pass
            else:
                return self.reply(204, {}, b"")
            return self.reply(200, {"x-n": str(n), "x-head": json.dumps(head)}, b)
        if path.startswith("/_answer/"):
            slot = ANSWERS[int(path.split("/")[-1])]
            slot[1] = (json.loads(self.headers["x-head"]), body)
            slot[0].set()
            return self.reply(200, {}, b"")
        n, slot = next(COUNT), [threading.Event(), None]
        ANSWERS[n] = slot
        WAITING.put((n, {"method": self.command, "url": f"http://localhost:8787{self.path}", "headers": {k.lower(): v for k, v in self.headers.items()}}, body))
        ok = slot[0].wait(60)
        del ANSWERS[n]
        if not ok:
            return self.reply(504, {}, b"Open /_bridge in another tab first.")
        head, body = slot[1]
        self.reply(head["status"], head["headers"], body)

    do_GET = do_PUT = do_POST = do_DELETE = handle_all


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", 8787), Handler).serve_forever()
