/* C310 on-demand audio. Camera button 2 = API camera 1. No capture at page load. */
(() => {
  'use strict';
  let closeCurrent;
  window.S5Microphone = {open() {
    if (closeCurrent) closeCurrent();
    const previous=document.activeElement, backdrop=document.createElement('div'), panel=document.createElement('section');
    backdrop.setAttribute('role','dialog');backdrop.setAttribute('aria-modal','true');backdrop.setAttribute('aria-label','Microphone — Camera 2 (C310)');
    Object.assign(backdrop.style,{position:'fixed',inset:'0',zIndex:100010,background:'rgba(0,0,0,.65)',display:'flex',alignItems:'center',justifyContent:'center'});
    Object.assign(panel.style,{background:'white',color:'#222',padding:'24px',borderRadius:'4px',width:'440px',maxWidth:'90vw',fontFamily:'sans-serif'});
    const title=document.createElement('h2');title.textContent='Microphone — Camera 2 (C310)';title.style.fontSize='18px';
    const status=document.createElement('p');status.setAttribute('role','status');status.textContent='Connecting…';
    const stop=document.createElement('button');stop.textContent='Stop and close';stop.type='button';
    const retry=document.createElement('button');retry.textContent='Retry audio';retry.type='button';retry.style.marginRight='12px';retry.hidden=true;
    const note=document.createElement('p');note.textContent='Live audio stops when you close this panel, leave the page, or hide this tab.';note.style.fontSize='13px';
    const link=document.createElement('a');link.href='/microphone/stream.wav';link.textContent='WAV stream endpoint';link.style.display='block';link.style.marginBottom='16px';
    let closed=false,controller,reader,context,processor,tail=new Uint8Array(0),run=0;
    const release=async()=>{run++;if(controller)controller.abort();if(reader){try{await reader.cancel();}catch(e){}}if(processor){processor.disconnect();processor.onaudioprocess=null;}if(context){try{await context.close();}catch(e){}}reader=null;context=null;processor=null;};
    const finish=()=>{if(closed)return;closed=true;release();document.removeEventListener('keydown',key);document.removeEventListener('visibilitychange',visibility);window.removeEventListener('pagehide',finish);backdrop.remove();closeCurrent=null;if(previous&&previous.isConnected)previous.focus();};
    const key=e=>{if(e.key==='Escape')finish();};
    const visibility=()=>{if(document.hidden)finish();};
    const start=async()=>{
      await release();const id=run;retry.hidden=true;status.textContent='Connecting…';
      try {
        const Audio=window.AudioContext||window.webkitAudioContext;
        context=new Audio({sampleRate:48000});await context.resume();if(closed||id!==run)return;
        if(context.state!=='running')throw new Error('Browser paused audio; use Retry audio.');
        controller=new AbortController();const response=await fetch('/microphone/stream.pcm',{signal:controller.signal,cache:'no-store'});
        if(!response.ok)throw new Error('Microphone unavailable (HTTP '+response.status+').');
        const rate=Number(response.headers.get('X-Audio-Sample-Rate')||48000);reader=response.body.getReader();tail=new Uint8Array(0);status.textContent='Listening live — C310 microphone';
        // A bounded jitter buffer plays on the audio clock. Network bursts may
        // drop old sound to regain low latency; they never disconnect capture.
        const ring=new Float32Array(Math.ceil(context.sampleRate*4));
        let readAt=0,writeAt=0,buffered=0,playing=false,phase=0,resampleTail=new Float32Array(0),lastStatus=0;
        const startAt=Math.ceil(context.sampleRate*.5),keep=Math.ceil(context.sampleRate*2),max=Math.ceil(context.sampleRate*3.5);
        processor=context.createScriptProcessor(2048,0,1);
        processor.onaudioprocess=event=>{
          const output=event.outputBuffer.getChannelData(0);output.fill(0);
          if(!playing&&buffered<startAt)return;
          playing=true;
          for(let i=0;i<output.length&&buffered;i++){output[i]=ring[readAt];readAt=(readAt+1)%ring.length;buffered--;}
          if(!buffered)playing=false;
          if(Date.now()-lastStatus>1000){status.textContent='Listening live — C310 microphone';lastStatus=Date.now();}
        };
        processor.connect(context.destination);
        while(!closed&&id===run){
          const part=await reader.read();if(part.done)throw new Error('Audio stream ended; use Retry audio.');
          const bytes=new Uint8Array(tail.length+part.value.length);bytes.set(tail);bytes.set(part.value,tail.length);
          const even=bytes.length-(bytes.length%2);tail=bytes.slice(even);if(!even)continue;
          const data=new DataView(bytes.buffer,0,even),floats=new Float32Array(even/2);
          for(let i=0;i<floats.length;i++)floats[i]=data.getInt16(i*2,true)/32768;
          let samples=floats;
          if(rate!==context.sampleRate){
            const joined=new Float32Array(resampleTail.length+floats.length);joined.set(resampleTail);joined.set(floats,resampleTail.length);
            const converted=[],step=rate/context.sampleRate;
            while(phase<joined.length-1){const j=Math.floor(phase),f=phase-j;converted.push(joined[j]*(1-f)+joined[j+1]*f);phase+=step;}
            phase-=Math.max(0,joined.length-1);resampleTail=joined.slice(-1);samples=converted;
          }
          for(const sample of samples){
            if(buffered===ring.length){readAt=(readAt+1)%ring.length;buffered--;}
            ring[writeAt]=sample;writeAt=(writeAt+1)%ring.length;buffered++;
          }
          if(buffered>max){const drop=buffered-keep;readAt=(readAt+drop)%ring.length;buffered=keep;}
        }
      } catch(e) {if(!closed&&id===run){status.textContent=e.message;retry.hidden=false;await release();}}
    };
    stop.onclick=finish;retry.onclick=start;backdrop.onclick=e=>{if(e.target===backdrop)finish();};
    panel.append(title,status,note,link,retry,stop);backdrop.append(panel);document.body.append(backdrop);
    document.addEventListener('keydown',key);document.addEventListener('visibilitychange',visibility);window.addEventListener('pagehide',finish);closeCurrent=finish;stop.focus();start();
  }};
})();
