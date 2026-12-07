/** Guarded UltiTuner-derived SSH features. See THIRD_PARTY_NOTICES/UltiTuner-LICENSE. */
import {spawn} from 'node:child_process';
import crypto from 'node:crypto';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {printerBaseUrl} from './printer-config.mjs';
const operations=['set_leveling','set_safe_to_touch','set_cooldown','set_ssh_startup','enable_extra_webcams','restart_printer_service','reboot_printer','clear_bed','restore_backup'];
const values={type:'object',properties:{enabled:{type:'boolean'},temperature_c:{type:'integer',minimum:40,maximum:200},bed_is_clear:{type:'boolean'},backup_id:{type:'string',pattern:'^[a-f0-9]{32}$'}},additionalProperties:false};
const action={type:'string',enum:operations};
function tool(name,description,properties={},required=[],readOnly=true){return {name,description,inputSchema:{type:'object',properties,required,additionalProperties:false},annotations:{readOnlyHint:readOnly,destructiveHint:!readOnly,openWorldHint:false}};}
export const ultiTunerTools=[
 tool('ultituner_catalog','List supported UltiTuner-derived features and upstream/license links. No printer connection.'),
 tool('ultituner_inspect','Read firmware compatibility, leveling, cooldown/safe-to-touch, SSH-startup and webcam-rule settings over pinned credential-backed SSH. Never changes printer settings.'),
 tool('confirm_ultituner_operation','Prepare an exact one-use five-minute confirmation for an UltiTuner-derived action. Show the effect before execution. Configuration writes require idle; bed-clear requires cleanup and explicit physical bed-clear confirmation.',{action,values},['action','values'],false),
 tool('ultituner_operation','Execute a matching confirmed allowlisted UltiTuner-derived action. Rechecks printer/configuration before writing; creates a reversible backup for configuration edits. Never restarts automatically after a setting change.',{action,values,confirmation_token:{type:'string'}},['action','values','confirmation_token'],false),
 tool('printer_microphone_status','Read the on-demand C310 microphone endpoint state; does not open the microphone.'),
 tool('printer_audio_capture','Capture 1–30 seconds from the printer microphone HTTP endpoint as an inline WAV. Opening capture activates the mic; completion/disconnect releases this listener. Separate from video; no hardware AV synchronization.',{duration_seconds:{type:'integer',minimum:1,maximum:30,default:5}},[],false),
 tool('printer_av_capture','Separate combined C310 video-plus-audio recording, 1–60 seconds. Saves original WAV/JPEG frames, printer monotonic timestamps and an MP4 when ffmpeg is available. Shares the on-demand microphone with live listeners. Alignment is approximate, not hardware synchronized.',{duration_seconds:{type:'integer',minimum:1,maximum:60,default:10}},[],false)
];
const catalog={upstream:'https://github.com/SmithyAT/UltiTuner',license:'MIT; Copyright (c) 2022 Christian Schmied',notice:'THIRD_PARTY_NOTICES/UltiTuner-LICENSE',transport:'Pinned host key plus existing private credential transport; no embedded password or unknown-host acceptance',commands:{leveling:'Inspect; set_leveling enabled true/false',safetotouch:'Inspect; set_safe_to_touch temperature_c 40–200',cooldown:'Inspect; set_cooldown enabled true = 60 C, false = 200 C (bypasses normal cooling wait)',sshserver:'Inspect; set_ssh_startup enabled true/false (startup only, no daemon stop)',webcam:'Inspect; enable_extra_webcams changes persistent firewall rule to 8080–8083; not fixed camera identity mapping',clearbed:'clear_bed only in cleanup, with bed_is_clear true; may release the next queued job',restart:'restart_printer_service only while idle',reboot:'reboot_printer only while idle',restore:'restore_backup by returned backup_id; rejects externally changed files'},configuration_activation:'Setting changes may require a later explicit restart/reboot. Neither is automatic.',limits:'Firmware edits are not guaranteed compatible. Pattern checks reject unsupported layouts. No arbitrary SSH command tool.'};
export function invokeHelper(payload){
 return new Promise((resolve,reject)=>{
  const script=process.env.CURA_ULTITUNER_HELPER_PATH||path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../scripts/ultituner_bridge.py');
  const child=spawn(process.env.CURA_MCP_PYTHON||(process.platform==='win32'?'python':'python3'),[script],{windowsHide:true,stdio:['pipe','pipe','pipe']});let out='',err='',settled=false;
  const done=(error,value)=>{if(settled)return;settled=true;clearTimeout(timer);error?reject(error):resolve(value);};
  const timer=setTimeout(()=>{child.kill();done(Error('UltiTuner helper timed out; inspect state before retrying a write.'));},payload.operation==='capture_av'?180000:45000);
  child.stdout.on('data',b=>{out+=b;if(out.length>512*1024){child.kill();done(Error('UltiTuner response exceeds limit'));}});
  child.stderr.on('data',b=>{if(err.length<8192)err+=b;});child.on('error',e=>done(e));
  child.on('close',code=>{try{const data=JSON.parse(out);if(code||data.error)done(Error(data.error||'UltiTuner helper failed'));else done(null,data);}catch(e){done(Error('UltiTuner helper did not return valid JSON. '+err.slice(-300)));}});
  child.stdin.on('error',()=>{});child.stdin.end(JSON.stringify(payload));
 });
}
function validArgs(a){
 if(!operations.includes(a.action)||!a.values||typeof a.values!=='object'||Array.isArray(a.values))throw Error('Exact action and values are required');
 const fields={set_leveling:['enabled'],set_cooldown:['enabled'],set_safe_to_touch:['temperature_c'],set_ssh_startup:['enabled'],enable_extra_webcams:[],restart_printer_service:[],reboot_printer:[],clear_bed:['bed_is_clear'],restore_backup:['backup_id']}[a.action];
 if(JSON.stringify(Object.keys(a.values).sort())!==JSON.stringify([...fields].sort()))throw Error('Unexpected or missing action values');
 if(fields.includes('enabled')&&typeof a.values.enabled!=='boolean')throw Error('enabled must be boolean');
 if(a.action==='set_safe_to_touch'&&(!Number.isInteger(a.values.temperature_c)||a.values.temperature_c<40||a.values.temperature_c>200))throw Error('temperature_c must be 40–200');
 if(a.action==='clear_bed'&&a.values.bed_is_clear!==true)throw Error('Confirm the physical bed is clear');
 if(a.action==='restore_backup'&&!/^[a-f0-9]{32}$/.test(a.values.backup_id))throw Error('Invalid backup ID');
}
export function createUltiTunerHandler({invoke=invokeHelper,origin=printerBaseUrl,now=Date.now}={}){
 const pending=new Map();
 return async function handle(name,args={}){
  if(name==='ultituner_catalog')return catalog;
  const base=origin(),host=new URL(base).hostname;
  if(name==='ultituner_inspect')return invoke({operation:'inspect',host});
  if(name==='printer_av_capture'){
   const duration=args.duration_seconds??10;
   if(!Number.isInteger(duration)||duration<1||duration>60)throw Error('AV duration must be 1–60 seconds');
   return invoke({operation:'capture_av',host,duration_seconds:duration});
  }
  if(name==='printer_microphone_status'){
   const r=await fetch(base+'/microphone/status',{redirect:'error',signal:AbortSignal.timeout(5000)});
   if(!r.ok)throw Error('Microphone status HTTP '+r.status);return r.json();
  }
  if(name==='printer_audio_capture'){
   const seconds=args.duration_seconds??5;if(!Number.isInteger(seconds)||seconds<1||seconds>30)throw Error('Capture duration must be 1–30 seconds');
   const abort=new AbortController(),timer=setTimeout(()=>abort.abort(),(seconds+8)*1000);let reader;
   try{
    const r=await fetch(base+'/microphone/stream.pcm',{redirect:'error',signal:abort.signal});if(!r.ok)throw Error('Microphone capture HTTP '+r.status);
    if(r.headers.get('x-audio-sample-rate')!=='48000'||r.headers.get('x-audio-channels')!=='1'||r.headers.get('x-audio-format')!=='S16_LE')throw Error('Unexpected PCM format');
    reader=r.body.getReader();const target=seconds*48000*2,chunks=[];let count=0;
    while(count<target){const {done,value}=await reader.read();if(done)throw Error('Microphone stream ended early');const b=Buffer.from(value).subarray(0,target-count);chunks.push(b);count+=b.length;}
    const pcm=Buffer.concat(chunks),wav=Buffer.alloc(44+pcm.length);wav.write('RIFF');wav.writeUInt32LE(36+pcm.length,4);wav.write('WAVEfmt ',8);wav.writeUInt32LE(16,16);wav.writeUInt16LE(1,20);wav.writeUInt16LE(1,22);wav.writeUInt32LE(48000,24);wav.writeUInt32LE(96000,28);wav.writeUInt16LE(2,32);wav.writeUInt16LE(16,34);wav.write('data',36);wav.writeUInt32LE(pcm.length,40);pcm.copy(wav,44);
    return {audio_wav_base64:wav.toString('base64'),duration_seconds:seconds,sample_rate:48000,channels:1,source:'Camera 2 / C310 microphone',video_included:false};
   }finally{if(reader)await reader.cancel().catch(()=>{});abort.abort();clearTimeout(timer);}
  }
  validArgs(args);const canonical=JSON.stringify({host,action:args.action,values:args.values});
  for(const [key,value]of pending)if(value.expires<=now())pending.delete(key);
  if(name==='confirm_ultituner_operation'){
   const plan=await invoke({operation:'plan',host,action:args.action,values:args.values});
   const token=crypto.randomUUID();pending.set(token,{canonical,fingerprint:plan.fingerprint,expires:now()+300000});
   return {...plan,confirmation_token:token,expires_in_seconds:300,effects:catalog.commands,automatic_restart:false};
  }
  if(name!=='ultituner_operation')throw Error('Unknown UltiTuner tool');
  const approved=pending.get(args.confirmation_token);pending.delete(args.confirmation_token);
  if(!approved||approved.expires<=now()||approved.canonical!==canonical)throw Error('Confirmation expired or does not match the exact action');
  return invoke({operation:'apply',host,action:args.action,values:args.values,fingerprint:approved.fingerprint});
 };
}
export const handleUltiTuner=createUltiTunerHandler();
