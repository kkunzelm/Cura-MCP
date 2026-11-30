"""Lifecycle tests use fake PCM, never a real local/printer microphone."""
import importlib.util,json,threading,time,unittest,urllib.request,urllib.error
from pathlib import Path
spec=importlib.util.spec_from_file_location('mic',Path(__file__).with_name('microphone_service.py'));mic=importlib.util.module_from_spec(spec);spec.loader.exec_module(mic)

class Lifecycle(unittest.TestCase):
 def setUp(self):
  self.original=mic.Capture.run;mic.CAPTURE=mic.Capture()
  def fake(owner,stop):
   try:
    with owner.cv:owner.active=True
    while not stop.is_set():owner.publish(b'\x01\x00'*1024);time.sleep(.01)
   finally:
    with owner.cv:owner.active=False;owner.worker=None;owner.cv.notify_all()
  mic.Capture.run=fake
  self.server=mic.Server(('127.0.0.1',0),mic.Handler);self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
  self.url='http://127.0.0.1:'+str(self.server.server_port)
 def tearDown(self):
  if mic.CAPTURE.stop:mic.CAPTURE.stop.set()
  self.server.shutdown();self.server.server_close();mic.Capture.run=self.original
 def status(self):
  with urllib.request.urlopen(self.url+'/status') as r:return json.load(r)
 def wait_idle(self):
  for _ in range(60):
   s=self.status()
   if not s['capture_active'] and s['listeners']==0:return s
   time.sleep(.05)
  self.fail('Capture did not stop after final disconnect: '+str(s))
 def test_shared_pcm_wav_and_idle(self):
  self.assertFalse(self.status()['capture_active']);self.assertEqual(self.status()['sessions_started'],0)
  a=urllib.request.urlopen(self.url+'/stream.pcm');self.assertEqual(len(a.read(2048)),2048)
  b=urllib.request.urlopen(self.url+'/stream.wav');head=b.read(44);self.assertEqual(head[:4],b'RIFF');self.assertEqual(head[8:12],b'WAVE')
  s=self.status();self.assertEqual(s['listeners'],2);self.assertEqual(s['sessions_started'],1)
  a.close();b.read(8192);self.assertTrue(self.status()['capture_active']);b.close();self.wait_idle()
 def test_origin_rejected_without_capture(self):
  req=urllib.request.Request(self.url+'/stream.pcm',headers={'Origin':'http://unrelated.invalid'})
  with self.assertRaises(urllib.error.HTTPError) as c:urllib.request.urlopen(req)
  self.assertEqual(c.exception.code,403);self.assertEqual(self.status()['sessions_started'],0)
 def test_missing_source_is_503_and_stops(self):
  def missing(owner,stop):
   owner.error='C310 missing';owner.publish(mic.Unavailable(owner.error))
   with owner.cv:owner.worker=None;owner.cv.notify_all()
  mic.Capture.run=missing
  with self.assertRaises(urllib.error.HTTPError) as c:urllib.request.urlopen(self.url+'/stream.pcm')
  self.assertEqual(c.exception.code,503);self.wait_idle()
 def test_slow_client_queue_is_bounded(self):
  owner=mic.Capture();owner.worker=object();owner.stop=threading.Event();token=object();q=mic.queue.Queue(maxsize=2);owner.clients[token]=q
  owner.publish(b'a');owner.publish(b'b');owner.publish(b'c')
  self.assertEqual(len(owner.clients),0);self.assertTrue(owner.stop.is_set());self.assertIsInstance(q.get(),mic.Unavailable)

if __name__=='__main__':unittest.main()
