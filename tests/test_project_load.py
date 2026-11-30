import importlib.util
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import TestCase, main
from unittest.mock import patch
import sys

spec=importlib.util.spec_from_file_location('project_load',Path(__file__).resolve().parents[1]/'cura_plugin/CuraMcpBridge/project_load.py')
mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)

class Dialog:
    updatableMachinesModel=NS(count=1)
    def show(self):raise AssertionError('GUI must never open')
    def waitForClose(self):raise AssertionError('GUI must never block')
    def setMachineToOverride(self,value):self.target=value

class ThreeMFWorkspaceReader:
    def __init__(self):self._dialog=Dialog();self._machine_info=NS(definition_id='s5');self._is_ucp=False
    def preRead(self,filename):
        self._dialog.show();self._dialog.setMachineToOverride('project-printer');self._dialog.waitForClose()
        self.strategies=self._dialog.getResult();return 'accepted'

class ProjectLoadTest(TestCase):
    def setUp(self):
        self.reader=ThreeMFWorkspaceReader();self.original=self.reader._dialog
        self.stack=NS(getId=lambda:'active-printer',definition=NS(getId=lambda:'s5'))
        self.calls=[]
        def read(reader,filename):
            self.calls.append(filename);self.assertEqual(reader._dialog.getMachineToOverride(),'active-printer');return ['model']
        self.handler=NS(readerRead=read)
    def run_read(self):return mod.read_confirmed(self.reader,self.handler,'fixture.3mf',self.stack,'accepted')
    def test_native_parser_runs_without_ui_and_targets_active_printer(self):
        self.assertEqual(self.run_read(),['model']);self.assertIs(self.reader._dialog,self.original)
        self.assertEqual(self.reader.strategies['machine'],'override');self.assertEqual(self.original.target,'active-printer')
    def test_definition_mismatch_refuses_before_workspace_read_and_restores_dialog(self):
        self.reader._machine_info.definition_id='another-printer'
        with self.assertRaisesRegex(ValueError,'definition differs'):self.run_read()
        self.assertFalse(self.calls);self.assertIs(self.reader._dialog,self.original)
    def test_read_failure_restores_dialog(self):
        def fail(*a):raise RuntimeError('read failure')
        self.handler.readerRead=fail
        with self.assertRaisesRegex(RuntimeError,'read failure'):self.run_read()
        self.assertIs(self.reader._dialog,self.original)
    def test_selective_ucp_is_not_silently_imported(self):
        self.reader._is_ucp=True
        with self.assertRaisesRegex(ValueError,'UCP'):self.run_read()
        self.assertFalse(self.calls);self.assertIs(self.reader._dialog,self.original)
    def test_unsupported_reader_is_explicit(self):
        with self.assertRaisesRegex(ValueError,'unsupported'):
            mod.read_confirmed(NS(),self.handler,'fixture',self.stack,'accepted')
    def test_completion_waits_for_deferred_mesh_insertion(self):
        timers=[]
        class Signal:
            def connect(self,callback):self.callback=callback
        class Job:
            def __init__(self,*a,**k):self.finished=Signal()
            def setResult(self,result):self.result=result
            def getResult(self):return self.result
            def start(self):self.run();self.finished.callback(self)
        self.reader._deferred_node_file_name='fixture.3mf'
        self.handler.getReaderForFile=lambda _:self.reader
        self.handler._readWorkspaceFinished=lambda _:None
        loading=[]
        app=NS(getloadingWorkspace=lambda:False,_currently_loading_files=[],
               getWorkspaceFileHandler=lambda:self.handler,getGlobalContainerStack=lambda:self.stack,
               setloadingWorkspace=loading.append,
               getController=lambda:NS(getScene=lambda:NS(getRoot=lambda:NS(getChildren=lambda:[NS(callDecoration=lambda name:name=='isSliceable')]))))
        modules={'PyQt6.QtCore':NS(QTimer=NS(singleShot=lambda delay,callback:timers.append(callback))),
                 'UM.FileHandler.ReadFileJob':NS(ReadFileJob=Job),
                 'UM.Workspace.WorkspaceReader':NS(WorkspaceReader=NS(PreReadResult=NS(accepted='accepted')))}
        jobs={}
        with patch.dict(sys.modules,modules),patch.object(mod,'read_confirmed',return_value=([],{})):
            state=mod.start(app,'fixture.3mf',jobs)
        self.assertEqual(state['status'],'running');self.assertEqual(state['phase'],'finalizing')
        timers.pop(0)();self.assertEqual(jobs[state['operation_id']]['status'],'running')
        self.reader._deferred_node_file_name=None;timers.pop(0)()
        final=mod.report(jobs[state['operation_id']]);self.assertEqual(final['status'],'completed')
        self.assertEqual(final['loaded_top_level_nodes'],1);self.assertNotIn('job',final)

class FactoryProjectLoadTest(TestCase):
    def make_reader(self, definition='s5', active=True):
        import threading
        machine=NS(getId=lambda:'active-printer',getName=lambda:'Printer',hasNetworkedConnection=lambda:False)
        class FactoryReader:
            _machine_info=NS(definition_id=definition)
            _is_ucp=False
            def makePreReadDialog(self,event):raise AssertionError('Native dialog must not open')
            def preRead(self,filename):
                event=threading.Event();policy=self.makePreReadDialog(event)
                policy.setUpdatableMachines([machine] if active else [])
                policy.setMachineConflict(True);policy.updateCompatibleMachine()
                if not event.wait(.01):raise AssertionError('Factory must not block on UI')
                self.target=policy.getMachineToOverride();self.strategies=policy.getResult()
                return 'accepted'
        FactoryReader.__name__='ThreeMFWorkspaceReader'
        return FactoryReader()
    def test_factory_path_uses_confirmed_active_machine_and_restores_method(self):
        reader=self.make_reader();original=reader.makePreReadDialog
        stack=NS(getId=lambda:'active-printer',definition=NS(getId=lambda:'s5'))
        result=mod.read_confirmed(reader,NS(readerRead=lambda *a:['model']),'fixture',stack,'accepted')
        self.assertEqual(result,['model']);self.assertEqual(reader.target,'active-printer')
        self.assertEqual(reader.strategies['machine'],'override')
        self.assertEqual(reader.makePreReadDialog,original);self.assertNotIn('makePreReadDialog',reader.__dict__)
    def test_factory_definition_mismatch_refuses_and_restores(self):
        reader=self.make_reader(definition='other');stack=NS(getId=lambda:'active-printer',definition=NS(getId=lambda:'s5'))
        with self.assertRaisesRegex(ValueError,'definition differs'):
            mod.read_confirmed(reader,NS(readerRead=lambda *a:self.fail('Must not read')),'fixture',stack,'accepted')
        self.assertNotIn('makePreReadDialog',reader.__dict__)
    def test_factory_refuses_missing_active_machine(self):
        reader=self.make_reader(active=False);stack=NS(getId=lambda:'active-printer',definition=NS(getId=lambda:'s5'))
        with self.assertRaisesRegex(ValueError,'Active printer'):
            mod.read_confirmed(reader,NS(readerRead=lambda *a:self.fail('Must not read')),'fixture',stack,'accepted')
        self.assertNotIn('makePreReadDialog',reader.__dict__)

if __name__=='__main__':main()
