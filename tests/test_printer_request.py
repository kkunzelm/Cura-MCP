import importlib.util,sys,unittest
from pathlib import Path
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('printer_request',ROOT/'src/printer_request.py')
transport=importlib.util.module_from_spec(spec);spec.loader.exec_module(transport)

class CredentialStoreTest(unittest.TestCase):
    def test_each_desktop_platform_has_a_named_secure_store(self):
        self.assertEqual(set(transport.STORES),{'win32','darwin','linux'})
        self.assertEqual(transport.STORES['linux'],('Secret Service keyring',transport.secret_service))
    def test_linux_reads_and_writes_use_the_secret_service(self):
        calls=[]
        with patch.object(sys,'platform','linux'),patch.dict(transport.STORES,{'linux':('fixture',lambda host,value=None:calls.append((host,value)))}):
            transport.keychain('printer.invalid');transport.keychain('printer.invalid',{'id':'dummy','key':'dummy'})
        self.assertEqual(calls,[('printer.invalid',None),('printer.invalid',{'id':'dummy','key':'dummy'})])
    def test_missing_libsecret_fails_closed_without_a_plaintext_fallback(self):
        with patch.object(transport.C,'CDLL',side_effect=OSError('fixture')):
            for value in (None,{'id':'dummy','key':'dummy'}):
                with self.assertRaisesRegex(RuntimeError,'libsecret'):transport.secret_service('printer.invalid',value)
    def test_unknown_platform_reads_nothing_and_refuses_to_store(self):
        with patch.object(sys,'platform','fixture-os'):
            self.assertIsNone(transport.keychain('printer.invalid'))
            with self.assertRaises(RuntimeError):transport.keychain('printer.invalid',{'id':'dummy','key':'dummy'})

if __name__=='__main__':unittest.main()
