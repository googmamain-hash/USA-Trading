"""Foreground parent. Only restart a monitor we started and own."""
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parent

def environment():
    return {k:v for k,v in os.environ.items() if not k.upper().startswith(
        ('OPENAI_', 'CHATGPT_', 'HERMES_', 'ANTHROPIC_', 'OPENROUTER_', 'PAPER_WATCH_BEAT'))}


def supervise():
    beat=ROOT/'.monitor.beat'
    def stamp():
        try:return beat.stat().st_mtime_ns
        except OSError:return None
    previous=stamp()
    last=time.monotonic()
    proc=subprocess.Popen([sys.executable,'-B','monitor.py','--daily'],cwd=ROOT,
                          env=dict(environment(),WATCH_HEARTBEAT='1'))
    try:
        while True:
            try:return proc.wait(timeout=5)
            except subprocess.TimeoutExpired:pass
            current=stamp()
            if current is not None and current!=previous:
                last=time.monotonic()
                previous=current
            if time.monotonic()-last>=360:
                print('No board refresh for 360 seconds. Restarting owned monitor.',flush=True)
                return 74
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=10)

def main():
    delay = 15
    while True:
        start = time.monotonic()
        try:
            rc = supervise()
        except KeyboardInterrupt:
            return 0
        if rc in (0,73,130,3221225786,-1073741510):
            if rc == 73:
                print('Monitor already active or folder lock unavailable.')
            return rc
        if time.monotonic()-start > 900:
            delay = 15
        print(f'Monitor exited {rc}. Restart in {delay}s. Ctrl+C to stop.',flush=True)
        for _ in range(delay):
            if (ROOT/'stop.request').exists():return 0
            time.sleep(1)
        delay = min(300,delay*2)

if __name__ == '__main__':
    import msvcrt
    with (ROOT/'.watchdog.lock').open('a+b') as guard:
        try:msvcrt.locking(guard.fileno(),msvcrt.LK_NBLCK,1)
        except OSError:raise SystemExit(73)
        (ROOT/'stop.request').unlink(missing_ok=True)
        raise SystemExit(main())
