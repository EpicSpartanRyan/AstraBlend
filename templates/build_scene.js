// Psychoscript de Baku. Ejecutar sobre el GLB recién importado, con --root en work/.
const settings = JSON.parse(fs.read("render_settings.json"));
const scene = C.scene;
const render = scene.render;
if (render.fps !== settings.fps || render.fps_base !== 1) {
    throw new Error("Configura los fps con session.reset antes de importar el GLB.");
}
render.engine = "CYCLES";
render.resolution_x = settings.width;
render.resolution_y = settings.height;
render.resolution_percentage = 100;
render.pixel_aspect_x = 1;
render.pixel_aspect_y = 1;
render.image_settings.file_format = "PNG";
render.image_settings.color_mode = "RGB";
render.image_settings.color_depth = "16";
scene.display_settings.display_device = "sRGB";
const view = scene.view_settings;
view.view_transform = settings.view_transform;
view.look = settings.look;
view.exposure = 0;
view.gamma = 1;
view.use_curve_mapping = false;

for (const material of D.materials) {
    const tree = material.node_tree;
    if (!tree) continue;
    const nodes = Array.from(tree.nodes);
    if (!nodes.some(node => node.type === "TEX_IMAGE")) continue;
    for (const node of nodes) {
        if (node.type === "TEX_IMAGE") node.interpolation = "Closest";
        if (node.type !== "BSDF_PRINCIPLED") continue;
        const roughness = node.inputs["Roughness"];
        for (const link of Array.from(roughness.links)) tree.links.remove(link);
        roughness.default_value = 1;
        const alpha = node.inputs["Alpha"];
        if (alpha.is_linked) {
            const source = alpha.links[0].from_socket;
            const clip = tree.nodes.new("ShaderNodeMath");
            clip.operation = "GREATER_THAN";
            clip.inputs[1].default_value = 0.5;
            clip.location = [node.location[0] - 200, node.location[1] - 320];
            tree.links.new(source, clip.inputs[0]);
            tree.links.new(clip.outputs[0], alpha);
        }
    }
}

if (D.actions.length) {
    scene.frame_start = Math.floor(Math.min(...Array.from(D.actions, a => a.frame_range[0])));
    scene.frame_end = Math.ceil(Math.max(...Array.from(D.actions, a => a.frame_range[1])));
}
if (settings.frames) scene.frame_end = scene.frame_start + settings.frames - 1;
scene.frame_set(scene.frame_start);
return {objects: D.objects.length, actions: D.actions.length, start: scene.frame_start, end: scene.frame_end};
