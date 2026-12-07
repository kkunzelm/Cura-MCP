"""Exercise the actual plugin listener class without importing Cura/Qt."""
import ast,os,socket,threading,unittest,urllib.request
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer

def listener_class():
    source=Path(__file__).resolve().parents[1]/'cura_plugin/CuraMcpBridge/CuraMcpBridge.py'
    tree=ast.parse(source.read_text())
    declaration=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='ExclusiveLoopbackServer')
    namespace=dict(os=os,socket=socket,ThreadingHTTPServer=ThreadingHTTPServer)
    exec(compile(ast.Module(body=[declaration],type_ignores=[]),str(source),'exec'),namespace)
    return namespace['ExclusiveLoopbackServer']

class Reply(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200);self.send_header('Content-Length','0');self.end_headers()
    def log_message(self,*_args):pass

class ListenerTest(unittest.TestCase):
    @unittest.skipIf(os.name=='nt','Windows keeps exclusive binding without address reuse')
    def test_restarted_instance_can_rebind_after_serving_connections(self):
        server=listener_class()(('127.0.0.1',0),Reply);address=server.server_address
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            # The server closes first, leaving its end of the connection in TIME_WAIT.
            with urllib.request.urlopen('http://127.0.0.1:%d/'%address[1],timeout=5) as response:response.read()
        finally:server.shutdown();server.server_close();thread.join(5)
        listener_class()(address,Reply).server_close()
    def test_second_instance_cannot_bind(self):
        namespace={'ExclusiveLoopbackServer':listener_class()}
        server=namespace['ExclusiveLoopbackServer'](('127.0.0.1',0),object)
        try:
            self.assertEqual(server.server_address[0],'127.0.0.1')
            with self.assertRaises(OSError):
                namespace['ExclusiveLoopbackServer'](server.server_address,object)
        finally:server.server_close()

if __name__=='__main__':unittest.main()
