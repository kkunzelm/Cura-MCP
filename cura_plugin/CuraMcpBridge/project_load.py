"""Confirmed native workspace loading, without opening the project summary UI.

Keep Cura's native parser/conflict handling. Scope the explicit MCP policy to
one read job; never change preferences or permanently patch a Cura reader.
"""
import os
import uuid


class ConfirmedProjectPolicy:
    def __init__(self, dialog, machine_id):
        self.dialog = dialog
        self.machine_id = machine_id

    def __getattr__(self, name):
        return getattr(self.dialog, name)

    def show(self):
        pass

    def waitForClose(self):
        pass

    def getResult(self):
        return dict.fromkeys(('machine', 'quality_changes', 'definition_changes', 'material'), 'override')

    def setMachineToOverride(self, _machine_id):
        self.dialog.setMachineToOverride(self.machine_id)

    def getMachineToOverride(self):
        return self.machine_id


class FactoryProjectPolicy:
    """Pure-data replacement for Cura 5.14's lazily created summary dialog."""
    def __init__(self, machine_id):
        self.machine_id = machine_id
        self.machines = []
        self.updatableMachinesModel = self
        self.currentMachinePositionIndex = 0
        self.missingPackages = []  # No automatic installation of missing plugins.

    @property
    def count(self):
        return len(self.machines)

    def getItem(self, _index):
        machine = next(m for m in self.machines if m.getId() == self.machine_id)
        return {"id": self.machine_id, "name": machine.getName(),
                "isNetworked": machine.hasNetworkedConnection(),
                "isAbstractMachine": False}

    def setUpdatableMachines(self, machines):
        self.machines = list(machines or [])
        if not any(m.getId() == self.machine_id for m in self.machines):
            raise ValueError('Active printer is unavailable for native project restoration')

    def setMachineToOverride(self, _machine_id):
        pass

    def getMachineToOverride(self):
        return self.machine_id

    def getResult(self):
        return dict.fromkeys(('machine', 'quality_changes', 'definition_changes', 'material'), 'override')

    def __getattr__(self, name):
        if name.startswith('set') or name == 'updateCompatibleMachine':
            return lambda *args, **kwargs: None
        raise AttributeError(name)


def read_confirmed(reader, handler, filename, stack, accepted):
    """Only restore a native full project onto the same machine definition."""
    if type(reader).__name__ != 'ThreeMFWorkspaceReader':
        raise ValueError('Native confirmed project loading is unsupported by this workspace reader')
    if hasattr(reader, '_dialog'):
        original = reader._dialog
        policy = ConfirmedProjectPolicy(original, stack.getId())
        reader._dialog = policy
        restore = lambda: setattr(reader, '_dialog', original)
    elif callable(getattr(reader, 'makePreReadDialog', None)):
        original = reader.makePreReadDialog
        had_instance_factory = 'makePreReadDialog' in reader.__dict__
        policy = FactoryProjectPolicy(stack.getId())
        def make_dialog(closed_event):
            closed_event.set()
            return policy
        reader.makePreReadDialog = make_dialog
        def restore():
            if had_instance_factory:
                reader.makePreReadDialog = original
            else:
                del reader.makePreReadDialog
    else:
        raise ValueError('Native confirmed project loading is unsupported by this workspace reader')
    try:
        if reader.preRead(filename) != accepted:
            raise ValueError('Project pre-read failed or was cancelled')
        if getattr(reader, '_is_ucp', False):
            raise ValueError('Selective UCP settings import requires a separate explicit policy')
        machine_info = getattr(reader, '_machine_info', None)
        if getattr(machine_info, 'definition_id', None) != stack.definition.getId():
            raise ValueError('Project machine definition differs from the active printer; choose it explicitly first')
        if policy.updatableMachinesModel.count == 0:
            raise ValueError('Active printer is unavailable for native project restoration')
        return handler.readerRead(reader, filename)
    finally:
        restore()


def start(app, filename, jobs):
    from PyQt6.QtCore import QTimer
    from UM.FileHandler.ReadFileJob import ReadFileJob
    from UM.Workspace.WorkspaceReader import WorkspaceReader

    if app.getloadingWorkspace() or getattr(app, '_currently_loading_files', None):
        raise ValueError('Another file is loading; poll cura_status project_loads first')
    handler = app.getWorkspaceFileHandler()
    reader = handler.getReaderForFile(filename)
    stack = app.getGlobalContainerStack()
    if reader is None or stack is None:
        raise ValueError('A native workspace reader and active printer are required')
    operation_id = str(uuid.uuid4())
    state = {'operation_id': operation_id, 'status': 'running',
             'phase': 'native_read',
             'file_path': os.path.realpath(filename), 'project_mode': 'open_as_project',
             'dialog_required': False, 'machine_id': stack.getId()}
    jobs[operation_id] = state

    class ConfirmedReadJob(ReadFileJob):
        def run(self):
            try:
                self.setResult(read_confirmed(reader, handler, filename, stack, WorkspaceReader.PreReadResult.accepted))
                if not self.getResult():
                    raise ValueError('Project did not return models or settings')
            except Exception as error:
                state.update(status='failed', detail=str(error))
                self.setResult(None)

    job = ConfirmedReadJob(filename, handler=handler, add_to_recent_files=False)

    def finished(completed):
        try:
            if state['status'] != 'failed':
                handler._readWorkspaceFinished(completed)
                state['phase'] = 'finalizing'
                # Cura defers machine activation and mesh insertion. A finished
                # ReadFileJob alone is not proof that those callbacks finished.
                QTimer.singleShot(0, settle)
        except Exception as error:
            state.update(status='failed', detail=str(error))
        finally:
            if state['status'] == 'failed':
                app.setloadingWorkspace(False)
                state.pop('job', None)
                state.pop('callback', None)

    def settle():
        if getattr(reader, '_deferred_node_file_name', None):
            QTimer.singleShot(100, settle)
            return
        nodes = app.getController().getScene().getRoot().getChildren()
        state.update(status='completed', phase='complete',
                     loaded_top_level_nodes=sum(bool(n.callDecoration('isSliceable') or n.callDecoration('isGroup')) for n in nodes))
        app.setloadingWorkspace(False)
        state.pop('job', None)
        state.pop('callback', None)

    state.update(job=job, callback=finished)
    app.setloadingWorkspace(True)
    job.finished.connect(finished)
    job.start()
    return report(state)


def report(state):
    return {k: v for k, v in dict(state).items() if k not in ('job', 'callback')}
