"""On-demand C310 PCM/WAV HTTP source. One shared ALSA reader; zero capture at idle.

Python 3.7 compatible. Private ALSA library, fixed USB identity, bounded queues.
"""
import ctypes as C
import json,os,queue,socket,struct,threading,time
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import urlsplit

RATE=48000
ROOT=Path(__file__).resolve().parent

class Unavailable(Exception):pass

class Capture:
    def __init__(self):
        self.cv=threading.Condition();self.clients={};self.worker=None;self.stop=None
        self.active=False;self.error=None;self.card=None;self.sessions=0;self.samples=0;self.overruns=0

    def status(self):
        with self.cv:return {'source':'Logitech C310; camera button 2; API camera 1','usb_id':'046d:081b','capture_active':self.active,'listeners':len(self.clients),'state':'capturing' if self.active else ('starting' if self.worker else 'idle'),'sample_rate':RATE,'channels':1,'format':'S16_LE','sessions_started':self.sessions,'samples_captured':self.samples,'overruns':self.overruns,'last_error':self.error,'alsa_card':self.card}

    def subscribe(self):
        with self.cv:
            if self.worker and self.stop.is_set():
                self.cv.wait_for(lambda:self.worker is None,timeout=2)
                if self.worker:raise Unavailable('Microphone is stopping; retry shortly')
            if len(self.clients)>=4:raise Unavailable('Maximum four listeners reached')
            token=object();q=queue.Queue(maxsize=12);self.clients[token]=q
            if self.worker is None:
                self.stop=threading.Event();self.error=None
                self.worker=threading.Thread(target=self.run,args=(self.stop,),daemon=True)
                self.sessions+=1;self.worker.start()
            return token,q

    def unsubscribe(self,token):
        with self.cv:
            self.clients.pop(token,None)
            if not self.clients and self.stop:self.stop.set()

    def publish(self,data):
        with self.cv:
            for token,q in list(self.clients.items()):
                try:q.put_nowait(data)
                except queue.Full:
                    # Slow listeners are disconnected; never accumulate stale audio.
                    self.clients.pop(token,None)
                    while not q.empty():
                        try:q.get_nowait()
                        except queue.Empty:break
                    q.put_nowait(Unavailable('Listener could not keep up'))
            if not self.clients:self.stop.set()

    def run(self,stop):
        pcm=C.c_void_p();lib=None
        try:
            cards=[p.parent for p in Path('/proc/asound').glob('card*/usbid') if p.read_text().strip().lower()=='046d:081b']
            if len(cards)!=1:raise Unavailable('C310 microphone missing or ambiguous; no other microphone selected')
            number=int(cards[0].name[4:]);self.card=cards[0].name
            conf=Path(os.environ.get('S5_MIC_RUNTIME','/run/s5-microphone'))/'alsa.conf'
            conf.write_text('pcm.c310 { type hw card %d device 0 }\n'%number)
            os.environ['ALSA_CONFIG_PATH']=str(conf)
            lib=C.CDLL(str(ROOT/'libasound.so.2'))
            def bind(n,args,ret=C.c_int):
                f=getattr(lib,n);f.argtypes=args;f.restype=ret;return f
            P=C.c_void_p;I=C.c_int
            bind('snd_strerror',[I],C.c_char_p);bind('snd_pcm_open',[C.POINTER(P),C.c_char_p,I,I])
            bind('snd_pcm_set_params',[P,I,I,C.c_uint,C.c_uint,I,C.c_uint]);bind('snd_pcm_readi',[P,P,C.c_ulong],C.c_long)
            bind('snd_pcm_wait',[P,I]);bind('snd_pcm_prepare',[P]);bind('snd_pcm_start',[P]);bind('snd_pcm_close',[P])
            def check(n):
                if n<0:raise Unavailable(lib.snd_strerror(n).decode())
            check(lib.snd_pcm_open(C.byref(pcm),b'c310',1,1))
            check(lib.snd_pcm_set_params(pcm,2,3,1,RATE,0,500000));check(lib.snd_pcm_start(pcm))
            with self.cv:self.active=True
            buf=C.create_string_buffer(2048)
            while not stop.is_set():
                n=lib.snd_pcm_readi(pcm,buf,1024)
                if n==-11:check(lib.snd_pcm_wait(pcm,100));continue
                if n==-32:
                    self.overruns+=1
                    # Do not silently invent continuity for spectral analysis.
                    raise Unavailable('Audio overrun; stream ended. Reconnect to start a clean capture.')
                check(n)
                if n:self.samples+=n;self.publish(buf.raw[:n*2])
        except Exception as e:
            with self.cv:self.error=str(e)
            self.publish(Unavailable(str(e)))
        finally:
            if lib and pcm.value:lib.snd_pcm_close(pcm)
            with self.cv:
                self.active=False;self.worker=None;self.cv.notify_all()

CAPTURE=Capture()

def wav_header():
    # Unknown-length streaming WAV, accepted by ffmpeg and other stream readers.
    return struct.pack('<4sI4s4sIHHIIHH4sI',b'RIFF',0xffffffff,b'WAVE',b'fmt ',16,1,1,RATE,RATE*2,2,16,b'data',0xffffffff)

class Handler(BaseHTTPRequestHandler):
    protocol_version='HTTP/1.0'
    def log_message(self,*args):pass
    def do_GET(self):
        path=urlsplit(self.path).path
        if path=='/status':
            data=json.dumps(CAPTURE.status()).encode();self.send_response(200)
            self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(data)))
            self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(data);return
        if path not in ['/stream.pcm','/stream.wav']:self.send_error(404);return
        origin=self.headers.get('Origin')
        if (origin and urlsplit(origin).netloc!=self.headers.get('Host')) or self.headers.get('Sec-Fetch-Site')=='cross-site':self.send_error(403);return
        token=None
        try:
            token,q=CAPTURE.subscribe();first=q.get(timeout=3)
            if isinstance(first,Exception):raise first
        except (Unavailable,queue.Empty) as e:
            if token:CAPTURE.unsubscribe(token)
            self.send_error(503,str(e) or 'No microphone samples received');return
        try:
            self.connection.settimeout(3);self.connection.setsockopt(socket.SOL_SOCKET,socket.SO_SNDBUF,4096)
            self.connection.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
            self.send_response(200);self.send_header('Content-Type','audio/wav' if path.endswith('.wav') else 'application/octet-stream')
            self.send_header('Cache-Control','no-store');self.send_header('X-Accel-Buffering','no')
            self.send_header('X-Audio-Sample-Rate',str(RATE));self.send_header('X-Audio-Channels','1');self.send_header('X-Audio-Format','S16_LE')
            self.end_headers()
            if path.endswith('.wav'):self.wfile.write(wav_header())
            block=first
            while True:
                if isinstance(block,Exception):break
                self.wfile.write(block);self.wfile.flush()
                block=q.get(timeout=3)
        except (OSError,queue.Empty):pass
        finally:CAPTURE.unsubscribe(token);self.close_connection=True

class Server(ThreadingHTTPServer):
    daemon_threads=True
    allow_reuse_address=True
    def __init__(self,*args,**kwargs):self.slots=threading.BoundedSemaphore(12);super().__init__(*args,**kwargs)
    def process_request(self,request,address):
        if not self.slots.acquire(False):request.close();return
        try:super().process_request(request,address)
        except Exception:self.slots.release();raise
    def process_request_thread(self,*args):
        try:super().process_request_thread(*args)
        finally:self.slots.release()

if __name__=='__main__':Server(('127.0.0.1',18082),Handler).serve_forever()
