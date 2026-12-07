"""Slice diagnostics, setting validation, window capture and UFP export (Cura main thread)."""
import base64
import os
import re
import tempfile
import zipfile

ERROR_STATES = {"Exception", "Invalid", "MinimumError", "MaximumError"}
WARNING_STATES = {"MinimumWarning", "MaximumWarning"}
LIMITS = ("minimum_value", "maximum_value", "minimum_value_warning", "maximum_value_warning")


def describe_setting(stack, key, state=None):
    """One setting with the limits Cura validated it against."""
    name = getattr(stack.getProperty(key, "validationState"), "name", None) if state is None else state
    row = {"key": key, "label": stack.getProperty(key, "label"),
           "value": stack.getProperty(key, "value"), "state": name or "Invalid"}
    for limit in LIMITS:
        value = stack.getProperty(key, limit)
        if value is not None:
            row[limit] = value
    return row


def validate_changes(stack, keys):
    """Split freshly written settings into Cura validation errors and warnings."""
    errors, warnings = [], []
    for key in keys:
        if not stack.getProperty(key, "enabled"):
            continue
        row = describe_setting(stack, key)
        if row["state"] in ERROR_STATES:
            errors.append(row)
        elif row["state"] in WARNING_STATES:
            warnings.append(row)
    return errors, warnings


def setting_errors(stack, limit=50):
    """Error-state settings, each reported once on the stack that owns it."""
    rows = []
    stacks = [("global", stack, False)] + [
        ("extruder %d" % index, extruder, True)
        for index, extruder in enumerate(stack.extruderList) if extruder.isEnabled]
    for name, current, per_extruder in stacks:
        for key in current.getErrorKeys():
            if bool(current.getProperty(key, "settable_per_extruder")) != per_extruder:
                continue
            if len(rows) < limit:
                rows.append({"stack": name, **describe_setting(current, key)})
    return rows


def plain(text, limit=600):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", str(text or ""))).strip()[:limit]


def inspect(app, stack, nodes):
    """Explain why Cura cannot slice or flags the current workspace; changes nothing."""
    errors = setting_errors(stack)
    outside = [{"id": str(id(node)), "name": node.getName()} for node in nodes
               if node.callDecoration("isSliceable") and node.getMeshData() is not None
               and getattr(node, "isOutsideBuildArea", lambda: False)()]
    sliceable = sum(1 for node in nodes
                    if node.callDecoration("isSliceable") and node.getMeshData() is not None)
    messages = [{"type": getattr(message.getMessageType(), "name", "UNKNOWN"),
                 "title": plain(message.getTitle(), 200), "text": plain(message.getText())}
                for message in list(app.getVisibleMessages())[:20]]
    state = getattr(app.getBackend(), "_backend_state", None)
    return {"backend_state": getattr(state, "name", str(state)),
            "sliceable_object_count": sliceable,
            "setting_errors": errors, "objects_outside_build_area": outside,
            "cura_messages": messages,
            "can_slice": bool(sliceable) and not errors and len(outside) < sliceable,
            "note": "Messages are those currently visible in Cura; dismissed ones are not kept."}


def show_layers(controller, top, bottom):
    """Move the layer-view sliders; affects only what Cura displays."""
    view = controller.getActiveView()
    if view is None or not callable(getattr(view, "setLayer", None)):
        raise ValueError("The layer view is not active; navigate to preview after slicing")
    maximum = int(view.getMaxLayers())
    if maximum <= 0:
        raise ValueError("The layer view has no layers yet; it loads them after switching to preview, so repeat this call")
    for value in (top, bottom):
        if value is not None and (type(value) is not int or not 0 <= value <= maximum):
            raise ValueError("Layers must be integers from 0 to %d" % maximum)
    if top is not None and bottom is not None and bottom > top:
        raise ValueError("minimum_layer must not exceed layer")
    if bottom is not None:
        view.setMinimumLayer(bottom)
    if top is not None:
        view.setLayer(top)
    return {"layer": int(view.getCurrentLayer()), "minimum_layer": int(view.getMinimumLayer()),
            "max_layer": maximum}


def encode_png(image):
    from PyQt6.QtCore import QByteArray, QBuffer, QIODevice
    data = QByteArray()
    buffer = QBuffer(data)
    if not buffer.open(QIODevice.OpenModeFlag.WriteOnly) or not image.save(buffer, "PNG"):
        raise ValueError("Cura could not encode the image")
    return base64.b64encode(bytes(data)).decode("ascii")


def screenshot(app, payload):
    """The Cura main window exactly as displayed, e.g. the layer preview. Read-only."""
    from PyQt6.QtCore import Qt
    width = payload.get("max_width", 1280)
    if type(width) is not int or not 320 <= width <= 2560:
        raise ValueError("max_width must be an integer from 320 to 2560")
    window = app.getMainWindow()
    if window is None or not window.isVisible():
        raise ValueError("The Cura main window is not visible")
    image = window.grabWindow()
    if image is None or image.isNull():
        raise ValueError("Cura returned no window image; restore the window if it is minimized")
    if image.width() > width:
        image = image.scaledToWidth(width, Qt.TransformationMode.SmoothTransformation)
    stage = app.getController().getActiveStage()
    return {"image_png": encode_png(image), "width": image.width(), "height": image.height(),
            "active_stage": stage.getId() if stage else None}


def export_ufp(app, processor, filename):
    """Write the active plate's finished slice as an UltiMaker Format Package."""
    from UM.Backend.Backend import BackendState
    from UM.Mesh.MeshWriter import MeshWriter

    if not isinstance(filename, str) or not os.path.isabs(filename) or not filename.lower().endswith(".ufp"):
        raise ValueError("Provide an absolute .ufp output path")
    if os.path.lexists(filename):
        raise ValueError("UFP export requires a new file")
    scene = app.getController().getScene()
    plate = app.getMultiBuildPlateModel().activeBuildPlate
    if app.getBackend()._backend_state != BackendState.Done or not getattr(scene, "gcode_dict", {}).get(plate):
        raise ValueError("Slicing has not finished for the active build plate; refusing stale export")
    if processor is not None and list(processor.scriptList):
        # Cura applies scripts when its own output devices write; this direct writer would skip them.
        raise ValueError("Post-processing scripts are active; export .gcode or use Cura's UI for this slice")
    writer = app.getMeshFileHandler().getWriter("UFPWriter")
    if writer is None:
        raise ValueError("Cura UFP writer is unavailable")
    with tempfile.TemporaryDirectory(dir=os.path.dirname(filename)) as temporary:
        staged = os.path.join(temporary, "print.ufp")
        with open(staged, "w+b") as output:
            if writer.write(output, [scene.getRoot()], MeshWriter.OutputMode.BinaryMode) is not True:
                raise ValueError("Cura could not write the UFP: " + plain(writer.getInformation(), 200))
        with zipfile.ZipFile(staged) as archive:
            names = {name.lstrip("/") for name in archive.namelist()}
            if "3D/model.gcode" not in names or archive.testzip() is not None:
                raise ValueError("Cura produced an incomplete UFP")
        os.link(staged, filename)
    return {"exported": True, "file_path": filename, "bytes": os.path.getsize(filename),
            "build_plate": plate, "has_thumbnail": "Metadata/thumbnail.png" in names,
            "has_materials": any(name.endswith(".xml.fdm_material") for name in names)}
