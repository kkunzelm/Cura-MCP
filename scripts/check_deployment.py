"""Report local deployment checks without printing paths, tokens or the printer origin."""
from pathlib import Path
import argparse,json,os,shutil,socket,subprocess,sys,hashlib
from urllib.parse import urlsplit

def cura_version():return os.environ.get('CURA_MCP_CURA_VERSION','5.14')

def connection_default():
    configured=os.environ.get('CURA_MCP_BRIDGE_CONNECTION_PATH')
    if configured:return Path(configured).expanduser()
    if sys.platform=='darwin':root=Path.home()/'Library/Application Support'
    elif sys.platform=='win32':root=Path(os.environ.get('APPDATA',str(Path.home()/'AppData/Roaming')))
    else:root=Path(os.environ.get('XDG_CONFIG_HOME') or Path.home()/'.config')
    return root/'cura'/cura_version()/'cura-mcp-bridge.json'

def plugin_default(connection):
    """Windows/macOS keep plugins beside the connection file; Linux keeps them in the XDG data folder."""
    if sys.platform in ('darwin','win32'):return connection.parent/'plugins/CuraMcpBridge'
    return Path(os.environ.get('XDG_DATA_HOME') or Path.home()/'.local/share')/'cura'/cura_version()/'plugins/CuraMcpBridge'

def inspect(connection,check_listener=False,plugin_dir=None):
    result={'platform':sys.platform,'python_compatible':sys.version_info>=(3,10),'connection_file_exists':connection.is_file(),'connection_parseable':False,'token_present':False,'connection_is_loopback':False,'port_valid':False,'listener_checked':check_listener,'printer_origin_configured':bool(os.environ.get('CURA_PRINTER_BASE_URL'))}
    node=os.environ.get('CURA_MCP_NODE') or shutil.which('node')
    if not node:
        node=next((p for p in ['/opt/homebrew/bin/node','/usr/local/bin/node','/usr/bin/node'] if Path(p).is_file()),None)
    result['node_found']=bool(node);result['node_compatible']=False
    if node:
        try:
            version=subprocess.run([node,'--version'],capture_output=True,text=True,timeout=5)
            result['node_compatible']=version.returncode==0 and int(version.stdout.strip().lstrip('v').split('.')[0])>=20
        except (OSError,ValueError,subprocess.SubprocessError):pass
    try:
        if connection.stat().st_size>65536:raise ValueError('oversize connection file')
        data=json.loads(connection.read_text(encoding='utf-8'))
        result['connection_parseable']=isinstance(data,dict)
        result['token_present']=isinstance(data.get('token'),str) and bool(data['token'])
        result['connection_is_loopback']=data.get('host') in {'127.0.0.1','localhost','::1'}
        result['port_valid']=type(data.get('port')) is int and 1<=data['port']<=65535
        if check_listener and result['connection_is_loopback'] and result['port_valid']:
            try:
                with socket.create_connection((data['host'],data['port']),timeout=1):result['listener_accepts_tcp']=True
            except OSError:result['listener_accepts_tcp']=False
    except (OSError,ValueError,TypeError,AttributeError):pass
    configured=os.environ.get('CURA_PRINTER_BASE_URL','')
    try:
        origin=urlsplit(configured)
        result['printer_origin_valid']=bool(configured and origin.scheme in {'http','https'} and origin.hostname and not origin.username and not origin.password and not origin.query and not origin.fragment and origin.path in {'','/'})
    except ValueError:result['printer_origin_valid']=False
    result['printer_contacted']=False;result['os_credential_store_read']=False
    source=Path(__file__).resolve().parents[1]/'cura_plugin/CuraMcpBridge'
    installed=Path(plugin_dir) if plugin_dir else plugin_default(connection)
    expected=[p for p in source.iterdir() if p.suffix in {'.py','.json'}]
    missing=[p.name for p in expected if not (installed/p.name).is_file()]
    changed=[p.name for p in expected if (installed/p.name).is_file() and
             hashlib.sha256(p.read_bytes()).digest()!=hashlib.sha256((installed/p.name).read_bytes()).digest()]
    result['plugin_files_missing']=missing;result['plugin_files_differ']=changed
    result['installed_plugin_matches_checkout']=bool(expected) and not missing and not changed
    result['note']='TCP reachability does not prove Cura readiness or a running MCP client; this tool never contacts the printer.'
    return result

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--connection-file',type=Path)
    parser.add_argument('--check-listener',action='store_true',help='Open/close one loopback TCP connection without sending a command.')
    parser.add_argument('--plugin-dir',type=Path,help='Installed CuraMcpBridge folder, if not in the platform default location.')
    args=parser.parse_args();result=inspect(args.connection_file or connection_default(),args.check_listener,args.plugin_dir)
    print(json.dumps(result,indent=2))
