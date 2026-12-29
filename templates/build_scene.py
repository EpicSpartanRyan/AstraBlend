"""Plantilla bpy headless: importa GLB de la iteracion, Cycles + OptiX + OSL.
Uso: blender -b --factory-startup --python build_scene.py -- <glb> <salida.blend>
"""
import sys
import bpy

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
glb = argv[0] if len(argv) > 0 else ""
out = argv[1] if len(argv) > 1 else "scene.blend"

bpy.ops.wm.read_factory_settings(use_empty=True)
if glb:
    bpy.ops.import_scene.gltf(filepath=glb)

# Pixel-art: Closest + Alpha Clip en todo material con textura
for mat in bpy.data.materials:
    if not mat.use_nodes:
        continue
    for node in mat.node_tree.nodes:
        if node.type == "TEX_IMAGE":
            node.interpolation = "Closest"
    if hasattr(mat, "blend_method"):
        mat.blend_method = "CLIP"

scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.device = "GPU"
scene.cycles.shading_system = True  # OSL (OptiX en GPU)
scene.render.resolution_x = 1920
scene.render.resolution_y = 1080
scene.render.fps = 24

bpy.ops.wm.save_as_mainfile(filepath=out)
print(f"Escena guardada: {out}")
