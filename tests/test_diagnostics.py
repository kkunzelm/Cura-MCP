import importlib.util,os,sys,tempfile,types,unittest,zipfile
from enum import Enum
from pathlib import Path
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('diagnostics',ROOT/'cura_plugin/CuraMcpBridge/diagnostics.py')
diagnostics=importlib.util.module_from_spec(spec);spec.loader.exec_module(diagnostics)

class State(Enum):
    Valid='Valid';MinimumError='MinimumError';MaximumWarning='MaximumWarning'

class Stack:
    def __init__(self,settings,enabled=True,extruders=()):
        self.settings=settings;self.isEnabled=enabled;self.extruderList=list(extruders)
    def getProperty(self,key,name):return self.settings[key].get(name)
    def getErrorKeys(self):return [k for k,v in self.settings.items() if v.get('validationState') is State.MinimumError]

def setting(value,state,per_extruder=False,**limits):
    return {'value':value,'validationState':state,'enabled':True,'label':'Label','settable_per_extruder':per_extruder,**limits}

class Node:
    def __init__(self,name,outside=False,sliceable=True):self.name=name;self.outside=outside;self.sliceable=sliceable
    def getName(self):return self.name
    def getMeshData(self):return object()
    def callDecoration(self,name):return self.sliceable if name=='isSliceable' else None
    def isOutsideBuildArea(self):return self.outside

class Message:
    def getMessageType(self):return types.SimpleNamespace(name='ERROR')
    def getTitle(self):return 'Unable to slice'
    def getText(self):return 'Check <b>Layer   Height</b>'

class App:
    def __init__(self,state='Error'):self.state=types.SimpleNamespace(name=state)
    def getVisibleMessages(self):return [Message()]
    def getBackend(self):return types.SimpleNamespace(_backend_state=self.state)

class DiagnosticsTest(unittest.TestCase):
    def test_changed_settings_split_into_errors_and_warnings_with_limits(self):
        stack=Stack({'layer_height':setting(0,State.MinimumError,minimum_value=0.001),
                     'speed_print':setting(400,State.MaximumWarning,maximum_value_warning=150),
                     'wall_line_count':setting(3,State.Valid),
                     'disabled':{**setting(0,State.MinimumError),'enabled':False}})
        errors,warnings=diagnostics.validate_changes(stack,['layer_height','speed_print','wall_line_count','disabled'])
        self.assertEqual([(r['key'],r['state'],r['minimum_value']) for r in errors],[('layer_height','MinimumError',0.001)])
        self.assertEqual([(r['key'],r['maximum_value_warning']) for r in warnings],[('speed_print',150)])
    def test_errors_are_reported_once_on_the_stack_that_owns_the_setting(self):
        shared={'layer_height':setting(0,State.MinimumError),'material_print_temperature':setting(0,State.MinimumError,True)}
        stack=Stack(shared,extruders=[Stack(shared),Stack(shared,enabled=False)])
        self.assertEqual([(r['stack'],r['key']) for r in diagnostics.setting_errors(stack)],
                         [('global','layer_height'),('extruder 0','material_print_temperature')])
    def test_inspect_explains_blocked_slice_without_markup(self):
        stack=Stack({'layer_height':setting(0,State.MinimumError)})
        result=diagnostics.inspect(App(),stack,[Node('inside'),Node('outside',True),Node('helper',sliceable=False)])
        self.assertFalse(result['can_slice']);self.assertEqual(result['backend_state'],'Error')
        self.assertEqual(result['sliceable_object_count'],2)
        self.assertEqual([o['name'] for o in result['objects_outside_build_area']],['outside'])
        self.assertEqual(result['cura_messages'],[{'type':'ERROR','title':'Unable to slice','text':'Check Layer Height'}])
    def test_layer_selection_is_bounded_by_the_sliced_layer_count(self):
        class View:
            top=5;bottom=0
            def getMaxLayers(self):return 59
            def setLayer(self,value):self.top=value
            def setMinimumLayer(self,value):self.bottom=value
            def getCurrentLayer(self):return self.top
            def getMinimumLayer(self):return self.bottom
        view=View();controller=types.SimpleNamespace(getActiveView=lambda:view)
        self.assertEqual(diagnostics.show_layers(controller,20,3),{'layer':20,'minimum_layer':3,'max_layer':59})
        for top,bottom in ((60,None),(10,11),(True,None),(-1,None)):
            with self.assertRaises(ValueError):diagnostics.show_layers(controller,top,bottom)
        self.assertEqual((view.top,view.bottom),(20,3))
        with self.assertRaises(ValueError):diagnostics.show_layers(types.SimpleNamespace(getActiveView=lambda:object()),1,None)
        view.getMaxLayers=lambda:0
        with self.assertRaisesRegex(ValueError,'repeat'):diagnostics.show_layers(controller,1,None)

class UfpExportTest(unittest.TestCase):
    def setUp(self):
        self.directory=tempfile.TemporaryDirectory();self.addCleanup(self.directory.cleanup)
        self.target=os.path.join(os.path.realpath(self.directory.name),'part.ufp')
        done=object();self.done=done
        modules={'UM':types.ModuleType('UM'),'UM.Backend':types.ModuleType('UM.Backend'),'UM.Mesh':types.ModuleType('UM.Mesh'),
                 'UM.Backend.Backend':types.SimpleNamespace(BackendState=types.SimpleNamespace(Done=done)),
                 'UM.Mesh.MeshWriter':types.SimpleNamespace(MeshWriter=types.SimpleNamespace(OutputMode=types.SimpleNamespace(BinaryMode=1)))}
        patcher=patch.dict(sys.modules,modules);patcher.start();self.addCleanup(patcher.stop)
    def app(self,state=None,gcode=('G1',),members=('/3D/model.gcode','/Metadata/thumbnail.png','/Materials/a.xml.fdm_material'),ok=True):
        class Writer:
            def write(self,stream,nodes,mode):
                with zipfile.ZipFile(stream,'w') as archive:
                    for name in members:archive.writestr(name,'fixture')
                return ok
            def getInformation(self):return 'fixture failure'
        scene=types.SimpleNamespace(gcode_dict={0:list(gcode)} if gcode else {},getRoot=lambda:object())
        return types.SimpleNamespace(getController=lambda:types.SimpleNamespace(getScene=lambda:scene),
            getMultiBuildPlateModel=lambda:types.SimpleNamespace(activeBuildPlate=0),
            getBackend=lambda:types.SimpleNamespace(_backend_state=self.done if state is None else state),
            getMeshFileHandler=lambda:types.SimpleNamespace(getWriter=lambda name:Writer() if name=='UFPWriter' else None))
    def test_finished_slice_is_written_as_a_validated_new_package(self):
        result=diagnostics.export_ufp(self.app(),None,self.target)
        self.assertTrue(result['exported'] and result['has_thumbnail'] and result['has_materials'])
        self.assertEqual(result['bytes'],os.path.getsize(self.target));self.assertEqual(os.listdir(self.directory.name),['part.ufp'])
    def test_refusals_leave_no_file(self):
        scripts=types.SimpleNamespace(scriptList=['PauseAtHeight'])
        cases=[(self.app(state='processing'),None,self.target,'not finished'),(self.app(gcode=None),None,self.target,'not finished'),
               (self.app(),scripts,self.target,'Post-processing'),(self.app(ok=False),None,self.target,'could not write'),
               (self.app(members=('/Metadata/thumbnail.png',)),None,self.target,'incomplete'),
               (self.app(),None,'relative.ufp','absolute'),(self.app(),None,self.target[:-4]+'.gcode','absolute')]
        for app,processor,target,message in cases:
            with self.assertRaisesRegex(ValueError,message):diagnostics.export_ufp(app,processor,target)
        self.assertEqual(os.listdir(self.directory.name),[])
    def test_existing_file_is_never_replaced(self):
        Path(self.target).write_text('keep')
        with self.assertRaisesRegex(ValueError,'new file'):diagnostics.export_ufp(self.app(),None,self.target)
        self.assertEqual(Path(self.target).read_text(),'keep')

if __name__=='__main__':unittest.main()
