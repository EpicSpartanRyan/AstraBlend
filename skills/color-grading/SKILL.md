# Skill: color grading

Pipeline en log: trabajar la correccion en espacio log, exportar a sRGB al final.
Orden: balance de blancos -> exposicion -> contraste (S suave) -> saturacion
selectiva -> split toning (sombras/luces) -> LUT .cube -> grano/vineta si aplica.
Verifica con histograma y frames antes/despues; nunca recortes highlights sin querer.
Scripts utiles: scripts/color_grade.py (aplica grade + LUT a frames/video,
genera contact sheet antes/despues e histograma).
