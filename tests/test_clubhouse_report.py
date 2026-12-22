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
# Helper="" pins the HTTP transport (sandbox auto-detect would win).
ENV = {"TOK_CLUBHOUSE_URL": URL, "TOK_CLUBHOUSE_TOKEN": "test-token",
       "TOK_CLUBHOUSE_HELPER": ""}
fails = []


def check(name, cond):
    print(("ok  " if cond else "FAIL"), name)
    if not cond:
        fails.append(name)


# off when no transport; helper auto-detect is the sandbox default
OFF = {"TOK_CLUBHOUSE_HELPER": ""}
check("disabled without transport", not cr.enabled(OFF))
check("report no-op disabled", cr.report("tokpack", raw_chars=4000,
                                         out_chars=400, env=OFF) is False
      and not POSTS)
check("force off", not cr.enabled(dict(ENV, TOK_CLUBHOUSE_REPORT="0")))
check("helper beats http", cr.transport(
    dict(ENV, TOK_CLUBHOUSE_HELPER="/x/clubhouse.py")) == "helper")
_saved_default = cr.DEFAULT_HELPER
try:
    cr.DEFAULT_HELPER = str(ROOT / "clubhouse_report.py")  # exists
    check("auto-detect default helper", cr.transport({}) == "helper")
    cr.DEFAULT_HELPER = str(ROOT / "no-such-helper.py")
    check("no helper file, no transport", cr.transport({}) is None)
finally:
    cr.DEFAULT_HELPER = _saved_default

# structured post: camelCase wire shape the real server accepts
check("posts /savings", cr.report("tokpack", "pluto paths", raw_chars=123456,
                                   out_chars=2345, env=ENV) is True)
path, auth, body = POSTS[-1]
check("savings shape", path == "/savings" and auth == "Bearer test-token"
      and body["tool"] == "tokpack" and body["rawTokens"] == 30864
      and body["outTokens"] == 586 and body["estimated"] is True)
check("counts/labels only, no agent claim", set(body) <=
      {"tool", "task", "rawTokens", "outTokens", "estimated", "capped", "room"})

# 404 -> room message fallback in tokreport format
SAVINGS_404[0] = True
check("fallback posts", cr.report("tokdigest", "cargo log", raw_chars=40000,
                                   out_chars=4000, env=ENV) is True)
path, _, body = POSTS[-1]
check("fallback format", path == "/rooms/general/messages"
      and body["body"].startswith("tok-saved tokdigest | cargo log | raw ~10,000"))
SAVINGS_404[0] = False

# helper transport: no token in env, counts-only payload via argv
helper_log = ROOT / "tests" / "_helper_calls.jsonl"
fake_helper = ROOT / "tests" / "_fake_helper.py"
fake_helper.write_text(
    "import json, os, sys\n"
    "with open(os.environ['FAKE_HELPER_LOG'], 'a') as f:\n"
    "    f.write(json.dumps(sys.argv[1:]) + '\\n')\n"
    "print(json.dumps({'entry': {'id': 'sv-test'}}))\n"
    "sys.exit(int(os.environ.get('FAKE_HELPER_EXIT', '0')))\n")
os.environ["FAKE_HELPER_LOG"] = str(helper_log)
helper_log.write_text("")
HENV = {"TOK_CLUBHOUSE_HELPER": str(fake_helper)}  # no URL, no token
check("helper posts", cr.report("tokpack", "helper task", raw_chars=80000,
                                 out_chars=2000, env=HENV) is True)
argv = json.loads(helper_log.read_text().splitlines()[-1])
hpayload = json.loads(argv[2])
check("helper argv shape", argv[0] == "post" and argv[1] == "/savings"
      and hpayload == {"tool": "tokpack", "task": "helper task",
                       "rawTokens": 20000, "outTokens": 500,
                       "estimated": True, "capped": False})
check("helper opt-out", cr.report(
    "tokpack", raw_chars=80000, out_chars=1,
    env=dict(HENV, TOK_CLUBHOUSE_REPORT="0")) is False
    and len(helper_log.read_text().splitlines()) == 1)
os.environ["FAKE_HELPER_EXIT"] = "1"
check("helper failure nonfatal", cr.report(
    "tokpack", raw_chars=80000, out_chars=1, env=HENV,
    log=lambda m: None) is False)
del os.environ["FAKE_HELPER_EXIT"], os.environ["FAKE_HELPER_LOG"]
helper_log.unlink(); fake_helper.unlink()

# offline clubhouse: returns False, never raises
dead = {"TOK_CLUBHOUSE_URL": "http://127.0.0.1:9", "TOK_CLUBHOUSE_TOKEN": "x",
        "TOK_CLUBHOUSE_HELPER": ""}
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

# honest cap: whole-repo raw credits at most CREDIT_CAP_TOKENS
rec = cr.savings_record("tokpack", "whole repo", raw_chars=200_000_000,
                        out_chars=4000)
check("cap raw tokens", rec["raw_tokens"] == cr.CREDIT_CAP_TOKENS
      and rec["capped"] is True
      and rec["saved_tokens"] == cr.CREDIT_CAP_TOKENS - 1000)
check("cap message noted", "(capped)" in cr.message_line(rec))
check("under cap untouched", cr.savings_record(
    "tokpack", "small", raw_chars=40000, out_chars=400)["capped"] is False)
import tempfile
with tempfile.TemporaryDirectory() as td:
    Path(td, "big.bin").write_bytes(b"x" * 2_000_000)
    check("raw_chars stops at cap", cr.raw_chars_for_paths([td]) == 800_000)

print("FAILURES:", fails or "none")
sys.exit(1 if fails else 0)
