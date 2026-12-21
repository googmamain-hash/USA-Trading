#!/usr/bin/env python3
"""Choke-point Discord webhook sender for USA Trading. Every post goes through here.
- Reads USA_DISCORD_WEBHOOK from C:\\USA Trading\\.env (explicit path, no shell).
- Hard cap 1900 chars: splits on newlines, truncates with marker as backstop.
- Prints HTTP status + body on any non-204. Returns True only on 204.
Usage: echo text | python jobs/discord_send.py [--username NAME]
"""
from __future__ import annotations

import sys
import time
import urllib.request
from pathlib import Path

ENV_PATH = Path(__file__).resolve().parents[1] / ".env"
MAX_CONTENT = 1900


def webhook_url() -> str:
    for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line.startswith("USA_DISCORD_WEBHOOK="):
            return line.split("=", 1)[1].strip()
    raise RuntimeError("USA_DISCORD_WEBHOOK missing from .env")


def chunks(text: str) -> list[str]:
    import json as _j
    if len(text) <= MAX_CONTENT:
        return [text]
    out, cur = [], ""
    for ln in text.split("\n"):
        if len(cur) + len(ln) + 1 > MAX_CONTENT:
            out.append(cur)
            cur = ln
        else:
            cur = cur + "\n" + ln if cur else ln
    if cur:
        out.append(cur)
    fixed = []
    for c in out:
        if len(c) > MAX_CONTENT:
            c = c[:MAX_CONTENT - len(" …[truncated]")] + " …[truncated]"
        fixed.append(c)
    return fixed


def post(text: str, username: str = "USA-Monitor") -> bool:
    import json as _j
    url = webhook_url()
    ok = True
    for part in chunks(text):
        data = _j.dumps({"username": username, "content": part}).encode("utf-8")
        for attempt in range(3):
            try:
                req = urllib.request.Request(
                    url, data=data, method="POST",
                    headers={"Content-Type": "application/json",
                             "User-Agent": "HermesBot/1.0"})
                with urllib.request.urlopen(req, timeout=20) as resp:
                    code = resp.status
                    body = resp.read().decode("utf-8", "replace")
            except Exception as e:
                print(f"  Discord send: no HTTP response ({type(e).__name__}: {str(e)[:120]})")
                time.sleep(2 * (attempt + 1))
                continue
            if code == 204:
                print(f"  Discord send: HTTP 204 ({len(part)} chars)")
                break
            print(f"  Discord send FAILED: HTTP {code} {(body or '')[:300]}")
            ok = False
            break
        else:
            ok = False
    return ok


def main() -> int:
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--username", default="USA-Monitor")
    ap.add_argument("--test-delete", action="store_true",
                    help="post then delete own message (connectivity check, leaves no residue)")
    a = ap.parse_args()
    text = sys.stdin.read()
    if not text.strip():
        print("empty message, nothing sent")
        return 1
    if a.test_delete:
        import json as _j
        url = webhook_url()
        data = _j.dumps({"username": a.username, "content": text}).encode("utf-8")
        req = urllib.request.Request(url, data=data, method="POST",
                                     headers={"Content-Type": "application/json",
                                              "User-Agent": "HermesBot/1.0"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            assert resp.status == 204, f"test post: HTTP {resp.status}"
        # webhook POST with ?wait=true returns the message object incl. id
        req2 = urllib.request.Request(url + "?wait=true", data=data, method="POST",
                                      headers={"Content-Type": "application/json",
                                               "User-Agent": "HermesBot/1.0"})
        with urllib.request.urlopen(req2, timeout=20) as resp2:
            mid = _j.loads(resp2.read().decode())["id"]
        delreq = urllib.request.Request(f"{url}/messages/{mid}", method="DELETE",
                                        headers={"User-Agent": "HermesBot/1.0"})
        with urllib.request.urlopen(delreq, timeout=20) as delresp:
            assert delresp.status == 204, f"test delete: HTTP {delresp.status}"
        print(f"test post+delete ok (message {mid} removed, channel clean)")
        return 0
    return 0 if post(text, a.username) else 1


if __name__ == "__main__":
    raise SystemExit(main())
