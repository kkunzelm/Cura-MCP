"""UltiTuner-derived, allowlisted S5 operations through the existing pinned SSH.

Original command semantics: https://github.com/SmithyAT/UltiTuner
Copyright (c) 2022 Christian Schmied. MIT license; see third-party notice.
No upstream hard-coded password or unknown-host acceptance is used here.
"""
import base64,hashlib,importlib.util,json,os,sys
from pathlib import Path

REMOTE=r'''
import base64,datetime,hashlib,json,os,re,subprocess,urllib.request,uuid
from pathlib import Path
FILES={
 'leveling':'/usr/share/griffin/griffin/printer/procedures/pre_and_post_print/auto_bed_level_adjust/alignZAxisProcedure.py',
 'progress':'/usr/share/okuda/components/progress/PrintProgress.qml',
 'defines':'/usr/share/okuda/Okuda/QmlPlugin/Okuda/Defines.qml',
 'firewall':'/usr/share/griffin/griffin/network/firewall/nftables_firewall_off.conf'}
def cmd(args):
 p=subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.PIPE,universal_newlines=True,timeout=12)
 if p.returncode:raise RuntimeError('Command failed: '+args[0]+': '+p.stderr.strip()[:240])
 return p.stdout.strip()
def api(path):
 try:
  with urllib.request.urlopen('http://127.0.0.1'+path,timeout=3) as r:return json.load(r)
 except Exception:return None
def inspect():
 texts={};hashes={}
 for key,path in FILES.items():
  p=Path(path)
  if p.exists():
   raw=p.read_bytes();texts[key]=raw.decode();hashes[key]=hashlib.sha256(raw).hexdigest()
 firmware=Path('/etc/ultimaker_firmware').read_text()
 model=re.search(r'article_numbers:\s*(.+)',firmware)
 model=model.group(1).strip() if model else 'unknown'
 supported=model not in ['unknown','9066','9511']
 level=re.search(r'self\.__probing_mode\s*=\s*ProbeMode\.(DETAILED|NEVER)',texts.get('leveling',''))
 newer='property var safeToTouch: Okuda.SystemStateProxy.printBed.temperature < Okuda.Defines.safeToTouchTemperature' in texts.get('progress','')
 temp=re.search(r'property int safeToTouchTemperature:\s*(\d+)',texts.get('defines','')) if newer else re.search(r'property var safeToTouch:\s*Okuda.SystemStateProxy.printBed.temperature\s*<\s*(\d+)',texts.get('progress',''))
 daemon='dropbear' if Path('/lib/systemd/system/dropbear.service').exists() else 'ssh'
 p=subprocess.run(['systemctl','is-enabled',daemon],stdout=subprocess.PIPE,stderr=subprocess.PIPE,universal_newlines=True)
 state=api('/api/v1/printer/status');job=api('/api/v1/print_job')
 data={'model':model,'firmware':firmware.strip(),'printer_state':state,'job_state':job.get('state') if isinstance(job,dict) else None,'leveling':level.group(1)=='DETAILED' if level else None,'safe_to_touch_c':int(temp.group(1)) if temp else None,'temperature_layout':'defines' if newer else 'progress','ssh_daemon':daemon,'ssh_startup':p.stdout.strip(),'additional_webcam_rule_present':'8080-8083' in texts.get('firewall',''),'existing_camera1_exception':('8081' in texts.get('firewall','')),'file_hashes':hashes,'firmware_family_supported':supported}
 data['fingerprint']=hashlib.sha256(json.dumps({'model':model,'firmware':firmware,'hashes':hashes,'ssh_startup':data['ssh_startup'],'printer_state':state,'job_state':data['job_state'],'job_uuid':job.get('uuid') if isinstance(job,dict) else None},sort_keys=True).encode()).hexdigest()
 return data,texts
def validate(action,values):
 allowed={'set_leveling':{'enabled'},'set_cooldown':{'enabled'},'set_safe_to_touch':{'temperature_c'},'set_ssh_startup':{'enabled'},'enable_extra_webcams':set(),'restart_printer_service':set(),'reboot_printer':set(),'clear_bed':{'bed_is_clear'},'restore_backup':{'backup_id'}}
 if action not in allowed or set(values)!=allowed[action]:raise ValueError('Unexpected action or values')
 if action in ['set_leveling','set_cooldown','set_ssh_startup'] and type(values['enabled']) is not bool:raise ValueError('enabled must be boolean')
 if action=='set_safe_to_touch' and (type(values['temperature_c']) is not int or not 40<=values['temperature_c']<=200):raise ValueError('temperature_c must be an integer from 40 to 200')
 if action=='clear_bed' and values['bed_is_clear'] is not True:raise ValueError('Physical bed-clear confirmation is required')
 if action=='restore_backup' and not re.fullmatch(r'[a-f0-9]{32}',values['backup_id']):raise ValueError('Invalid backup ID')
def guard(state,action):
 if action=='clear_bed':
  if state['job_state'] not in ['wait_cleanup','post_print']:raise ValueError('Bed-clear acknowledgement is only available after printing has stopped in cleanup')
 else:
  if state['printer_state']!='idle' or state['job_state'] not in [None,'none']:raise ValueError('Printer must be idle with no active job before an UltiTuner write')
 if not state['firmware_family_supported']:raise ValueError('Firmware model is unsupported or unknown')
def plan(state,texts,action,values):
 validate(action,values);guard(state,action)
 changes={};service=None;temp=None
 if action=='set_leveling':
  if state['leveling'] is None:raise ValueError('Leveling pattern not supported by this firmware')
  changes['leveling']=re.sub(r'self\.__probing_mode\s*=\s*ProbeMode\.(DETAILED|NEVER)','self.__probing_mode = ProbeMode.'+('DETAILED' if values['enabled'] else 'NEVER'),texts['leveling'])
 if action in ['set_safe_to_touch','set_cooldown']:
  if state['safe_to_touch_c'] is None:raise ValueError('Temperature pattern not supported by this firmware')
  temp=values['temperature_c'] if action=='set_safe_to_touch' else (60 if values['enabled'] else 200)
  key=state['temperature_layout'];pattern=r'(property int safeToTouchTemperature:\s*)\d+' if key=='defines' else r'(property var safeToTouch:\s*Okuda.SystemStateProxy.printBed.temperature\s*<\s*)\d+'
  changes[key],n=re.subn(pattern,lambda m:m.group(1)+str(temp),texts[key]);assert n==1
 if action=='enable_extra_webcams':
  needle='add rule ip filter INPUT ip protocol 6 ct state new tcp dport 8080 accept'
  if texts.get('firewall','').count(needle)!=1:raise ValueError('Firewall pattern does not match; no edit performed')
  changes['firewall']=texts['firewall'].replace(needle,'add rule ip filter INPUT ip protocol 6 ct state new tcp dport { 8080-8083 } accept')
 if action=='set_ssh_startup':
  if state['ssh_startup'] not in ['enabled','disabled']:raise ValueError('SSH unit state not safely reversible')
  service={'unit':state['ssh_daemon'],'before':state['ssh_startup'],'after':'enabled' if values['enabled'] else 'disabled'}
 return changes,service,temp

state,texts=inspect();op=request.get('operation','inspect')
if op=='inspect':print(json.dumps(state));raise SystemExit
action=request['action'];values=request.get('values',{});changes,service,temp=plan(state,texts,action,values)
if op=='plan':print(json.dumps({'allowed':True,'fingerprint':state['fingerprint'],'action':action,'values':values,'changed_files':[FILES[k] for k,v in changes.items() if v!=texts[k]],'service_startup_change':service,'effective_temperature_c':temp,'restart_required':bool(changes),'automatic_restart':False}));raise SystemExit
if op!='apply' or request.get('fingerprint')!=state['fingerprint']:raise ValueError('Printer or configuration changed after confirmation')
# Check idle/cleanup again immediately before the requested write.
latest,_=inspect();guard(latest,action)
if latest['fingerprint']!=state['fingerprint']:raise ValueError('State changed immediately before write')
backup=Path('/root/ultituner-mcp-backups')/uuid.uuid4().hex;backup.mkdir(parents=True,mode=0o700)
manifest={'action':action,'created_utc':datetime.datetime.utcnow().isoformat()+'Z','files':{},'service':service,'before_fingerprint':state['fingerprint']}
for key,text in changes.items():
 p=Path(FILES[key]);raw=p.read_bytes();new=text.encode();manifest['files'][str(p)]={'before_b64':base64.b64encode(raw).decode(),'mode':p.stat().st_mode&0o777,'installed_sha256':hashlib.sha256(new).hexdigest()}
(backup/'manifest.json').write_text(json.dumps(manifest,indent=2))
for key,text in changes.items():
 p=Path(FILES[key]);tmp=p.with_name(p.name+'.ultituner-mcp-new');tmp.write_text(text);tmp.chmod(manifest['files'][str(p)]['mode']);os.replace(str(tmp),str(p))
if service:cmd(['systemctl','enable' if values['enabled'] else 'disable',service['unit']])
if action=='restore_backup':
 source=Path('/root/ultituner-mcp-backups')/values['backup_id'];old=json.loads((source/'manifest.json').read_text())
 for path,row in old['files'].items():
  if path not in FILES.values():raise ValueError('Backup contains a non-allowlisted path')
  p=Path(path)
  if hashlib.sha256(p.read_bytes()).hexdigest()!=row['installed_sha256']:raise ValueError('File changed since that backup; refusing restore')
  manifest['files'][path]={'before_b64':base64.b64encode(p.read_bytes()).decode(),'mode':p.stat().st_mode&0o777,'installed_sha256':hashlib.sha256(base64.b64decode(row['before_b64'])).hexdigest()}
 (backup/'manifest.json').write_text(json.dumps(manifest,indent=2))
 for path,row in old['files'].items():Path(path).write_bytes(base64.b64decode(row['before_b64']));Path(path).chmod(row['mode'])
 if old.get('service'):cmd(['systemctl','enable' if old['service']['before']=='enabled' else 'disable',old['service']['unit']])
if action=='clear_bed':
 prefix=['dbus-send','--system','--dest=nl.ultimaker.printer','--type=method_call','--print-reply','/nl/ultimaker/printer','nl.ultimaker.messageProcedure']
 result=cmd(prefix+['string:REPRINT_AFTER_ABORT','string:ABORT'])
 if 'boolean true' not in result:result=cmd(prefix+['string:PRINT','string:PRINTER_CLEANED'])
 if 'boolean true' not in result:raise ValueError('Printer did not accept cleanup acknowledgement')
if action=='restart_printer_service':cmd(['systemctl','restart','griffin.printer'])
if action=='reboot_printer':subprocess.Popen(['systemctl','reboot'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
print(json.dumps({'requested':True,'action':action,'backup_id':backup.name,'backup_manifest':str(backup/'manifest.json'),'restart_required':bool(changes) or action=='restore_backup','automatic_restart':False,'verification':'Configuration request completed; reboot/service readiness and physical effects need separate verification.' if action in ['reboot_printer','restart_printer_service'] else 'Allowlisted operation completed'}))
'''

def main():
 request=json.load(sys.stdin)
 config_path=os.environ.get('CURA_ULTITUNER_CONFIG')
 if not config_path:
  # Windows-only discovery; elsewhere APPDATA is unset and CURA_ULTITUNER_CONFIG is required.
  paths=[Path(os.environ['APPDATA'])/'cura'/v/'ultituner-mcp.json' for v in ['5.14','5.13']] if os.environ.get('APPDATA') else []
  config_path=next((p for p in paths if p.exists()),None)
 if not config_path:raise RuntimeError('UltiTuner private transport configuration is not installed')
 config=json.loads(Path(config_path).read_text(encoding='utf-8-sig'))
 if request.get('operation')=='capture_av':
  import datetime,uuid
  seconds=request.get('duration_seconds',10)
  if type(seconds) is not int or not 1<=seconds<=60:raise ValueError('AV duration must be 1–60 seconds')
  script=Path(config['capture_script']);cap_spec=importlib.util.spec_from_file_location('s5_av_capture',script);cap=importlib.util.module_from_spec(cap_spec);cap_spec.loader.exec_module(cap)
  os.environ['S5_TRANSPORT_MODULE']=config['transport_module'];cap.host=lambda:request['host']
  out=Path(config['capture_root'])/(datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:8])
  meta=cap.record(out,seconds,48000,'av')
  print(json.dumps({'output_directory':str(out),'manifest':meta,'audio_wav':str(out/'audio.wav'),'video_frames':str(out/'frames'),'combined_mp4':str(out/'motion_audio.mp4') if (out/'motion_audio.mp4').exists() else None,'alignment':'Shared printer monotonic timestamps; approximate, not hardware synchronized'}));return
 p=Path(config['transport_module']);spec=importlib.util.spec_from_file_location('private_pinned_s5_transport',p);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 host=request.pop('host')
 data=base64.b64encode(json.dumps(request).encode()).decode()
 code='import json,base64\nrequest=json.loads(base64.b64decode('+repr(data)+'))\n'+REMOTE
 with m.printer_connection(host) as c:
  i,o,e=c.exec_command('python3 -',timeout=35);i.write(code);i.channel.shutdown_write();out=o.read(512*1024).decode();err=e.read(8192).decode();status=o.channel.recv_exit_status()
  if status:raise RuntimeError(err.strip().splitlines()[-1] if err.strip() else 'Printer-side operation failed')
 print(out.strip())
if __name__=='__main__':
 try:main()
 except Exception as e:print(json.dumps({'error':str(e)}));sys.exit(1)
