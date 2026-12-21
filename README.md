# Motion 3D de odontologia (Blender)

Motor para animações 3D odontológicas verticais (1080×1920, 30 fps, 25–40 s): modelos gerados por código, corte em
camadas, câmera de cinema, trilha e efeitos sintetizados, e conferência automática que barra qualquer coisa piscando
antes e depois do render.

- `SKILL.md` — a skill (para Claude Code: copie a pasta para `~/.claude/skills/motion-3d-odonto/`).
- `blender/odonto.py` — kit de modelos e animação; `blender/kit.py` — base (materiais, câmera, render).
- `blender/cenas_odonto/` — onde ficam as suas cenas (exemplo completo: `implante_unitario` em `blender/odonto_cenas.py`).
- `roteiros/odonto/exemplo-implante.json` — roteiro de exemplo.
- `tools/fazer_odonto.py` — prévia, render, som, montagem e conferência; `tools/fila_odonto.py` — fila de render.

Requisitos: Blender 5.2 (`BLENDER=...` se não estiver no caminho padrão), Python 3.12 com numpy, scipy e Pillow,
ffmpeg, e as fontes Montserrat 700/800 em `fonts/`.

```
python tools/fazer_odonto.py exemplo-implante            # prévia em qa/
python tools/fazer_odonto.py exemplo-implante --render   # MP4 em saida/
```
