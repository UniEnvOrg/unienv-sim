"""Turn an isolated library export into a normal Blender project file."""
import sys

import bpy


# Invoked in a fresh process; never replace the caller's active Blender file.
source, destination = sys.argv[-2:]
bpy.ops.wm.open_mainfile(filepath=source, load_ui=False, use_scripts=False)
scene, = [scene for scene in bpy.data.scenes if scene.get('unienv_recording')]
bpy.context.window.scene = scene
if 'FINISHED' not in bpy.ops.wm.save_as_mainfile(filepath=destination, compress=True, relative_remap=False):
    raise RuntimeError('Blender could not save the recording project')
