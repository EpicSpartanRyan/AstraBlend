"""Plantilla bpy headless: importa GLB de la iteracion y prepara Cycles.
Uso: blender -b --python-exit-code 1 --python build_scene.py -- <glb> <salida.blend>
"""
import json
from pathlib import Path
import sys
import bpy

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
if not argv:
    raise ValueError("Falta el GLB aprobado de la iteración")
glb = argv[0]
out = argv[1] if len(argv) > 1 else "scene.blend"

settings_file = Path(__file__).with_name("render_settings.json")
settings = json.loads(settings_file.read_text("utf-8")) if settings_file.is_file() else {
    "width": 1920, "height": 1080, "fps": 24,
    "view_transform": "AgX", "look": "AgX - Very Low Contrast",
}


def configure_output(scene):
    render = scene.render
    render.engine = "CYCLES"
    render.resolution_x = settings["width"]
    render.resolution_y = settings["height"]
    render.resolution_percentage = 100
    render.pixel_aspect_x = render.pixel_aspect_y = 1.0
    render.fps = settings["fps"]
    render.fps_base = 1.0
    render.image_settings.file_format = "PNG"
    render.image_settings.color_mode = "RGB"
    render.image_settings.color_depth = "16"
    scene.display_settings.display_device = "sRGB"
    view = scene.view_settings
    view.view_transform = settings["view_transform"]
    view.look = settings["look"]
    view.exposure = 0.0
    view.gamma = 1.0
    view.use_curve_mapping = False


bpy.ops.wm.read_factory_settings(use_empty=True)
# El importador convierte los tiempos del GLB en fotogramas según los fps de la escena.
configure_output(bpy.context.scene)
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
configure_output(scene)
# Activa OSL solo al incorporar un shader que lo requiera.
prefs = bpy.context.preferences.addons["cycles"].preferences
scene.cycles.device = "GPU" if prefs.compute_device_type == "OPTIX" else "CPU"
# Ajusta el intervalo al montaje aprobado al refinar la animación.
if bpy.data.actions:
    import math
    scene.frame_start = math.floor(min(a.frame_range[0] for a in bpy.data.actions))
    scene.frame_end = math.ceil(max(a.frame_range[1] for a in bpy.data.actions))
if settings.get("frames"):
    scene.frame_end = scene.frame_start + settings["frames"] - 1

bpy.ops.wm.save_as_mainfile(filepath=out)
print(f"Escena guardada: {out}")
