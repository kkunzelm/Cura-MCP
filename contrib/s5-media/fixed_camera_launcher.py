#!/usr/bin/python3
"""Fail-closed role mapping. Kernel video numbers never select a camera role."""
import os,sys,subprocess
from pathlib import Path
ROLE={'0':('28c7','3841','800x600',8080),'1':('046d','081b','640x480',8081)}
role=sys.argv[1]
assert role in ROLE
vendor,product,resolution,port=ROLE[role]
node=Path('/dev/s5camera'+role)
if not node.exists():
    print('Camera '+role+' unavailable: identity alias absent',flush=True);sys.exit(0)
device=Path('/sys/class/video4linux')/node.resolve().name/'device'
device=device.resolve()
usb=next((p for p in [device]+list(device.parents) if (p/'idVendor').exists()),None)
if not usb or (usb/'idVendor').read_text().strip()!=vendor or (usb/'idProduct').read_text().strip()!=product:
    print('Camera '+role+' unavailable: identity mismatch; refusing substitution',flush=True);sys.exit(0)
if role=='0':
    matches=[]
    for candidate in Path('/sys/class/video4linux').glob('video*'):
        try:
            if (candidate/'index').read_text().strip()!='0':continue
            dev=(candidate/'device').resolve()
            parent=next((p for p in [dev]+list(dev.parents) if (p/'idVendor').exists()),None)
            if parent and (parent/'idVendor').read_text().strip()==vendor and (parent/'idProduct').read_text().strip()==product:
                matches.append(candidate.name)
        except OSError:continue
    if matches != [node.resolve().name]:
        print('Camera 0 unavailable: built-in identity absent or ambiguous; refusing substitution',flush=True);sys.exit(0)
args='input_uvc.so -d '+str(node.resolve())+' -r '+resolution+(' -f 10' if role=='1' else '')
os.environ['LD_LIBRARY_PATH']='/usr/lib/mjpg-streamer'
os.execv('/usr/bin/mjpg-streamer',['mjpg-streamer','-i',args,'-o','output_http.so -p '+str(port)])
