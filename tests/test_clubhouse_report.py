#!/usr/bin/env python3
"""clubhouse_report + tokrun auto-report tests (mock clubhouse)."""
import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import clubhouse_report as cr

POSTS = []
SAVINGS_404 = [False]


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        POSTS.append((self.path, self.headers.get("Authorization"), body))
        code = 404 if (self.path == "/savings" and SAVINGS_404[0]) else 201
        self.send_response(code)
        self.end_headers()
        self.wfile.write(b"{}")


srv = HTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{srv.server_port}"
ENV = {"TOK_CLUBHOUSE_URL": URL, "TOK_CLUBHOUSE_TOKEN": "test-token"}
fails = []


def check(name, cond):
    print(("ok  " if cond else "FAIL"), name)
    if not cond:
        fails.append(name)


# off by default
check("disabled without env", not cr.enabled({}))
check("report no-op disabled", cr.report("tokpack", raw_chars=4000,
                                         out_chars=400, env={}) is False
      and not POSTS)
check("force off", not cr.enabled(dict(ENV, TOK_CLUBHOUSE_REPORT="0")))

# structured post
check("posts /savings", cr.report("tokpack", "pluto paths", raw_chars=123456,
                                   out_chars=2345, env=ENV) is True)
path, auth, body = POSTS[-1]
check("savings shape", path == "/savings" and auth == "Bearer test-token"
      and body["tool"] == "tokpack" and body["raw_tokens"] == 30864
      and body["saved_tokens"] == 30864 - 586 and body["estimate"] is True)
check("no content fields", set(body) <= {"tool", "task", "raw_tokens",
      "out_tokens", "saved_tokens", "saved_pct", "estimate", "agent"})

# 404 -> room message fallback in tokreport format
SAVINGS_404[0] = True
check("fallback posts", cr.report("tokdigest", "cargo log", raw_chars=40000,
                                   out_chars=4000, env=ENV) is True)
path, _, body = POSTS[-1]
check("fallback format", path == "/rooms/general/messages"
      and body["body"].startswith("tok-saved tokdigest | cargo log | raw ~10,000"))
SAVINGS_404[0] = False

# offline clubhouse: returns False, never raises
dead = {"TOK_CLUBHOUSE_URL": "http://127.0.0.1:9", "TOK_CLUBHOUSE_TOKEN": "x"}
check("offline safe", cr.report("tokpack", raw_chars=4000, out_chars=4,
                                 env=dead, log=lambda m: None) is False)

# tokrun: tool output/exit unchanged, auto-posts; offline still succeeds
log = ROOT / "tests" / "_report_fixture.log"
log.write_text("warning: repeated thing\n" * 2000 + "error: unique boom\n")
env = dict(os.environ, **ENV)
before = len(POSTS)
r = subprocess.run([sys.executable, str(ROOT / "tokrun.py"), "--task", "fixture",
                    "tokdigest", str(log)], capture_output=True, text=True,
                   env=env, stdin=subprocess.DEVNULL)
check("tokrun exit/output", r.returncode == 0 and "unique boom" in r.stdout)
check("tokrun auto-posted", len(POSTS) == before + 1
      and POSTS[-1][2]["tool"] == "tokdigest")
r2 = subprocess.run([sys.executable, str(ROOT / "tokrun.py"),
                     "tokdigest", str(log)], capture_output=True, text=True,
                    env=dict(os.environ, **dead), stdin=subprocess.DEVNULL)
check("tokrun offline still ok", r2.returncode == 0
      and "unique boom" in r2.stdout)
log.unlink()

print("FAILURES:", fails or "none")
sys.exit(1 if fails else 0)
