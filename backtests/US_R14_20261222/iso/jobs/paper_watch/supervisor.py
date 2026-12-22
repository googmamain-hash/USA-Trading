"""Foreground-only supervision of the three V6 data workers."""
import os, subprocess, sys, threading, time, uuid
from pathlib import Path

# Volatility sleeps five minutes between pre-open reads.
LIMITS = {'collector': 180, 'stock_worker': 180, 'volatility': 420}
BACKOFF = (30, 120, 300)

def active(t, mode, close_minute):
    m=t.hour*60+t.minute
    return bool(close_minute and m<close_minute and (mode=='watch' or (mode=='daily' and m>=480)))

def child_guard():
    """Exit the managed child on parent death, including abrupt console closure."""
    if not os.environ.get('PAPER_WATCH_BEAT'):
        return
    def wait_for_eof():
        try:
            os.read(sys.stdin.fileno(),1)
        finally:
            os._exit(0)
    threading.Thread(target=wait_for_eof,daemon=True).start()

def beat():
    path=os.environ.get('PAPER_WATCH_BEAT')
    if path:
        Path(path).touch()

class Worker:
    def __init__(self, root, name):
        self.name=name
        self.root=root
        self.proc=None
        self.starts=0
        self.retry_at=0
        self.reason=None
        self.path=None
        self.age=None
        self.state='STOPPED'

    def stop(self):
        # No process enumeration or PID files. Only use the Popen handle we own.
        w=self.proc
        if w is not None:
            if w.stdin:w.stdin.close()
            if w.poll() is None:
                try:w.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    w.terminate()
                    try:w.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        w.kill()
                        w.wait(timeout=3)
            self.proc=None
        if self.path:
            try:self.path.unlink(missing_ok=True)
            except OSError:pass
        self.state='STOPPED'
        self.age=None

    def failed(self,tick,reason):
        self.stop()
        self.reason=reason
        if self.starts>len(BACKOFF):
            self.state='EXHAUSTED'
            self.retry_at=tick+1800
        else:
            self.state='BACKOFF'
            self.retry_at=tick+BACKOFF[self.starts-1]

    def check(self,tick):
        if tick<self.retry_at:return
        if self.proc is None:
            self.starts+=1
            self.path=self.root/'.runtime'/f'{self.name}-{uuid.uuid4().hex}.beat'
            try:
                self.path.parent.mkdir(exist_ok=True)
                env={**os.environ,'PAPER_WATCH_BEAT':str(self.path)}
                self.proc=subprocess.Popen([sys.executable,'-B',str(self.root/(self.name+'.py')),'--watch'],
                    env=env,stdin=subprocess.PIPE)
            except OSError as exc:
                self.failed(tick,type(exc).__name__)
                return
            self.state='STARTING'
            self.last_tick=tick
            self.mtime=None
            return
        code=self.proc.poll()
        if code is not None:
            self.failed(tick,f'Exit {code}')
            return
        try:stamp=self.path.stat().st_mtime_ns
        except OSError:stamp=None
        if stamp is not None and stamp!=self.mtime:
            self.mtime=stamp
            self.last_tick=tick
            self.state='RUNNING'
            self.reason=None
        self.age=int(tick-self.last_tick)
        if self.age>=LIMITS[self.name]:
            self.failed(tick,'Heartbeat timeout')

    def snapshot(self):
        return dict(state=self.state,restarts=max(self.starts-1,0),age_seconds=self.age,reason=self.reason)

class Supervisor:
    def __init__(self,root,mode):
        self.mode=mode
        self.root=root
        self.day=None
        self.workers={}

    def stop(self):
        failures=[]
        for worker in self.workers.values():
            try:worker.stop()
            except (OSError,subprocess.TimeoutExpired) as exc:failures.append(str(exc))
        if failures:raise RuntimeError('Child shutdown failed: '+' '.join(failures))

    def check(self,t,end,tick=None):
        if self.mode=='once':
            return dict(mode='once',state='ONCE',workers={})
        if t.date()!=self.day:
            self.stop()
            self.workers={n:Worker(self.root,n) for n in LIMITS}
            self.day=t.date()
        if not active(t,self.mode,end):
            self.stop()
            state='WAITING' if self.mode=='daily' else 'STOPPED'
        else:
            if tick is None:tick=time.monotonic()
            for w in self.workers.values():w.check(tick)
            state='DEGRADED' if any(w.state in ('BACKOFF','EXHAUSTED') for w in self.workers.values()) else 'RUNNING'
        return dict(mode=self.mode,state=state,workers={n:w.snapshot() for n,w in self.workers.items()})

