"""No network or real market-data workers."""
import unittest
from unittest.mock import patch
from pathlib import Path
from tempfile import TemporaryDirectory
from datetime import datetime,timedelta
import time,subprocess
from books import close,ET
from supervisor import active,Supervisor,Worker
class MockChild:
 def __init__(self,*args,**kwargs):
  self.stdin=None
  self.returncode=None
 def poll(self):return self.returncode
 def wait(self,timeout=None):
  if self.returncode is None:raise subprocess.TimeoutExpired('mock',timeout)
  return self.returncode
 def terminate(self):self.returncode=0
 def kill(self):self.returncode=-1

class GuardTest(unittest.TestCase):
 def setUp(self):
  tmp=TemporaryDirectory()
  self.addCleanup(tmp.cleanup)
  self.root=Path(tmp.name)
  self.t=datetime(2026,12,21,9,10,tzinfo=ET)
 def test_calendar(self):
  for minutes,expected in [(0,False),(479,False),(480,True),(959,True),(960,False)]:
   t=self.t.replace(hour=minutes//60,minute=minutes%60)
   self.assertEqual(active(t,'daily',close(t.date())),expected)
  t=self.t.replace(day=24,hour=13)
  self.assertFalse(active(t,'daily',close(t.date())))
  t=self.t.replace(day=25)
  self.assertFalse(active(t,'daily',close(t.date())))
 def test_once_does_not_start(self):
  with patch('supervisor.subprocess.Popen') as launch:
   status=Supervisor(self.root,'once').check(self.t,960)
   self.assertEqual(status['state'],'ONCE')
   launch.assert_not_called()
 def test_deadline(self):
  with patch('supervisor.subprocess.Popen',MockChild):
   w=Worker(self.root,'collector')
   w.check(0)
   w.path.touch()
   w.check(60)
   self.assertEqual(w.state,'RUNNING')
   child=w.proc
   w.check(240)
   self.assertEqual(w.state,'BACKOFF')
   self.assertIsNotNone(child.poll())
   w.check(269)
   self.assertIsNone(w.proc)
   w.check(270)
   self.assertEqual(w.starts,2)
   w.stop()
 def test_budget(self):
  with patch('supervisor.subprocess.Popen',MockChild):
   s=Supervisor(self.root,'daily')
   t=self.t
   s.check(t,960,0)
   w=s.workers['collector']
   for tick in [1,32,153,454]:
    w.proc.returncode=1
    w.check(tick)
    w.check(tick+[30,120,300,300][w.starts-1])
   self.assertEqual(w.starts,4)
   self.assertEqual(w.state,'EXHAUSTED')
   s.check(t,960,2000)
   self.assertEqual(w.starts,4)
   s.check(t+timedelta(days=1),960,3000)
   self.assertEqual(s.workers['collector'].starts,1)
   s.check(t.replace(day=22,hour=16),960,5000)
   self.assertTrue(all(x.proc is None for x in s.workers.values()))
 def test_spawn_failure(self):
  with patch('supervisor.subprocess.Popen',side_effect=OSError()):
   w=Worker(self.root,'volatility')
   w.check(0)
   self.assertEqual(w.state,'BACKOFF')
 def test_pipe_guard(self):
  # A local, isolated stub proves the EOF hook without calling any provider.
  code="import sys;sys.path.insert(0,"+repr(str(Path(__file__).resolve().parent))+");import supervisor,time;supervisor.child_guard();supervisor.beat();time.sleep(20)"
  (self.root/'collector.py').write_text(code)
  w=Worker(self.root,'collector')
  try:
   w.check(0)
   limit=time.monotonic()+5
   while not w.path.exists() and time.monotonic()<limit:time.sleep(.05)
   self.assertTrue(w.path.exists())
   w.proc.stdin.close()
   self.assertEqual(w.proc.wait(timeout=4),0)
  finally:w.stop()
if __name__=='__main__':unittest.main()
