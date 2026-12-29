"""Plantilla bpy headless: importa GLB de la iteracion y prepara Cycles.
Uso: blender -b --python-exit-code 1 --python build_scene.py -- <glb> <salida.blend>
"""
import sys
import bpy

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
if not argv:
    raise ValueError("Falta el GLB aprobado de la iteración")
glb = argv[0]
out = argv[1] if len(argv) > 1 else "scene.blend"

bpy.ops.wm.read_factory_settings(use_empty=True)
if "FINISHED" not in bpy.ops.import_scene.gltf(filepath=glb):
    raise RuntimeError(f"No se pudo importar {glb}")

# Pixel-art: Closest + Alpha Clip en todo material con textura
for mat in bpy.data.materials:
    tree = mat.node_tree
    if not tree or not any(n.type == "TEX_IMAGE" for n in tree.nodes):
        continue
    for node in list(tree.nodes):
        if node.type == "TEX_IMAGE":
            node.interpolation = "Closest"
        if node.type != "BSDF_PRINCIPLED":
            continue
        roughness = node.inputs["Roughness"]
        for link in list(roughness.links):
            tree.links.remove(link)
        roughness.default_value = 1.0
        # En Blender reciente blend_method='CLIP' se convierte a HASHED.
        alpha = node.inputs["Alpha"]
        if alpha.is_linked:
            source = alpha.links[0].from_socket
            clip = tree.nodes.new("ShaderNodeMath")
            clip.operation = "GREATER_THAN"
            clip.inputs[1].default_value = 0.5
            clip.location = (node.location.x - 200, node.location.y - 320)
            tree.links.new(source, clip.inputs[0])
            tree.links.new(clip.outputs[0], alpha)

scene = bpy.context.scene
scene.render.engine = "CYCLES"
# Activa OSL solo al incorporar un shader que lo requiera.
prefs = bpy.context.preferences.addons["cycles"].preferences
scene.cycles.device = "GPU" if prefs.compute_device_type == "OPTIX" else "CPU"
scene.render.resolution_x = 1920
scene.render.resolution_y = 1080
scene.render.fps = 24

bpy.ops.wm.save_as_mainfile(filepath=out)
print(f"Escena guardada: {out}")
