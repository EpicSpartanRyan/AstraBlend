# Skill: color grading (indice)

No reinventes teoria: correlaciona las skills de referencia instaladas.

- **color-expert** (meodai): teoria y ciencia del color. Consultala para
  espacios de color, armonia, contraste y por que un look funciona.
- **scenario-video-color-grade** (scenario-labs): ejecucion del grade en
  video con codigo determinista, looks, log->Rec.709, LUT .cube, match.
- **better-colors** (jakubkrehel): sistema de color y contraste medido,
  util para paletas y legibilidad de captions/UI sobre el video.

Flujo PostFX: teoria (color-expert) -> grade (scenario) -> verificacion
de contraste/paleta (better-colors) -> export con scripts/color_grade.py.
