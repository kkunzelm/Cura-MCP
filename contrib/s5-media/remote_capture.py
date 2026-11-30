"""Bounded C310 audio/video capture. Emits framed packets, never printer commands."""
import ctypes as C,json,os,sys,time,threading,struct,urllib.request
from pathlib import Path
seconds=float(sys.argv[1]);rate=int(sys.argv[2]);mode=sys.argv[3]
assert 1<=seconds<=300 and rate in [16000,24000,32000,48000] and mode in ['audio','video','av']
root=Path(__file__).resolve().parent
lock=threading.Lock();stop=threading.Event();deadline=time.monotonic()+seconds
result={'mode':mode,'sample_rate':rate,'errors':[],'clock':'printer CLOCK_MONOTONIC','audio_timestamp':'read completion minus block duration; includes unknown hardware/buffer latency','video_timestamp':'JPEG received from local streamer; not exposure timestamp'}
def emit(kind,index,stamp,data):
    with lock:
        sys.stdout.buffer.write(struct.pack('!4sQQI',kind,index,stamp,len(data)));sys.stdout.buffer.write(data);sys.stdout.buffer.flush()
def audio():
    pcm=C.c_void_p();lib=None;frames=0
    try:
        # Reuse the installed on-demand microphone if present. This permits
        # simultaneous listening and AV recording with one hardware capture.
        shared=None
        try:
            with urllib.request.urlopen('http://127.0.0.1:18082/status',timeout=1) as response:shared=json.load(response)
        except (OSError,ValueError):pass
        if shared is not None:
            if shared.get('usb_id')!='046d:081b' or shared.get('format')!='S16_LE':raise RuntimeError('Unexpected shared microphone source/format')
            if rate!=48000:raise RuntimeError('Shared microphone endpoint requires 48000 Hz')
            result['audio_transport']='shared on-demand HTTP PCM; hardware capture reused'
            with urllib.request.urlopen('http://127.0.0.1:18082/stream.pcm',timeout=3) as response:
                while not stop.is_set() and time.monotonic()<deadline:
                    block=response.read(2048)
                    if not block:raise RuntimeError('Shared microphone stream ended')
                    n=len(block)//2
                    stamp=time.monotonic_ns()-round(n/rate*1e9)
                    emit(b'S5A1',frames,stamp,block[:n*2]);frames+=n
            return
        cards=[p.parent for p in Path('/proc/asound').glob('card*/usbid') if p.read_text().strip().lower()=='046d:081b']
        if len(cards)!=1:raise RuntimeError('C310 microphone absent or ambiguous; no substitute used')
        card=cards[0];number=int(card.name[4:])
        (root/'alsa.conf').write_text('pcm.c310 { type hw card %d device 0 }\n'%number)
        result['audio_card']=card.name
        os.environ['ALSA_CONFIG_PATH']=str(root/'alsa.conf')
        lib=C.CDLL(str(root/'libasound.so.2'))
        def bind(n,args,ret=C.c_int):f=getattr(lib,n);f.argtypes=args;f.restype=ret;return f
        P=C.c_void_p;I=C.c_int;U=C.c_uint
        bind('snd_strerror',[I],C.c_char_p)
        bind('snd_pcm_open',[C.POINTER(P),C.c_char_p,I,I]);bind('snd_pcm_set_params',[P,I,I,U,U,I,U])
        bind('snd_pcm_readi',[P,P,C.c_ulong],C.c_long);bind('snd_pcm_wait',[P,I]);bind('snd_pcm_prepare',[P]);bind('snd_pcm_start',[P]);bind('snd_pcm_close',[P])
        def check(n):
            if n<0:raise RuntimeError(lib.snd_strerror(n).decode())
        check(lib.snd_pcm_open(C.byref(pcm),b'c310',1,1))
        check(lib.snd_pcm_set_params(pcm,2,3,1,rate,0,500000))
        check(lib.snd_pcm_start(pcm))
        params=card/'pcm0c/sub0/hw_params'
        result['audio_hw_params']=params.read_text() if params.exists() else 'Verbose PCM procfs unavailable; ALSA set_params accepted S16_LE mono at requested rate.'
        data=C.create_string_buffer(2048)
        while not stop.is_set() and time.monotonic()<deadline:
            n=lib.snd_pcm_readi(pcm,data,1024)
            if n==-11:check(lib.snd_pcm_wait(pcm,500));continue
            if n==-32:
                result.setdefault('audio_discontinuities',[]).append({'sample_offset':frames,'remote_monotonic_ns':time.monotonic_ns(),'reason':'ALSA capture overrun; missing duration unknown'})
                check(lib.snd_pcm_prepare(pcm));check(lib.snd_pcm_start(pcm));continue
            check(n)
            if n:
                stamp=time.monotonic_ns()-round(n/rate*1e9)
                emit(b'S5A1',frames,stamp,data.raw[:n*2]);frames+=n
        result['audio_samples']=frames
    except Exception as e:result['errors'].append('audio: '+str(e))
    finally:
        result['audio_samples']=frames
        if lib and pcm.value:lib.snd_pcm_close(pcm)
def video():
    count=0;buffer=b''
    try:
        with urllib.request.urlopen('http://127.0.0.1:8081/?action=stream',timeout=5) as response:
            while not stop.is_set() and time.monotonic()<deadline:
                block=response.read(4096)
                if not block:break
                buffer+=block
                while True:
                    start=buffer.find(b'\xff\xd8');end=buffer.find(b'\xff\xd9',start+2) if start>=0 else -1
                    if end<0:break
                    jpeg=buffer[start:end+2];buffer=buffer[end+2:]
                    emit(b'S5V1',count,time.monotonic_ns(),jpeg);count+=1
                if len(buffer)>5*1024*1024:raise RuntimeError('JPEG packet limit exceeded')
        result['video_frames']=count
    except Exception as e:result['errors'].append('video: '+str(e))
threads=[]
for fn in ([audio] if mode=='audio' else [video] if mode=='video' else [audio,video]):
    t=threading.Thread(target=fn);threads.append(t);t.start()
for t in threads:t.join(seconds+8)
stop.set()
for t in threads:t.join(6)
emit(b'S5E1',0,time.monotonic_ns(),json.dumps(result).encode())
