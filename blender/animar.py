"""Renderiza um trecho da animação na GPU: blender -b render/X.blend -P blender/animar.py -- f0 f1 [amostras]"""
import bpy, sys, os, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from placa import ligar_gpu
ligar_gpu()
try:  # mantém o PC acordado enquanto este processo renderiza (sem mudar configurações)
    import ctypes
    ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)
except Exception:
    pass
a = sys.argv[sys.argv.index('--') + 1:]
sc = bpy.context.scene
sc.frame_start, sc.frame_end = int(a[0]), int(a[1])
if len(a) > 2:
    sc.cycles.samples = int(a[2])
# ajustes opcionais por vídeo: render/<id>.ajustes.json, ex.: {"adaptive_threshold": 0.05, "max_bounces": 6}
_aj = os.path.splitext(bpy.data.filepath)[0] + '.ajustes.json'
if os.path.exists(_aj):
    import json
    for _k, _v in json.load(open(_aj, encoding='utf-8')).items():
        setattr(sc.cycles if hasattr(sc.cycles, _k) else sc.render, _k, _v)
        print('AJUSTE', _k, _v)
sc.render.resolution_percentage = 100
sc.render.use_overwrite = False
sc.render.use_placeholder = True
t = time.time()
bpy.ops.render.render(animation=True)
print('FIM', a, round(time.time() - t, 1), 's')
