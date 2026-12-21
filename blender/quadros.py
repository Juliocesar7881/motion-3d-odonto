"""Renderiza quadros soltos do .blend: blender -b render/X.blend -P blender/quadros.py -- saida_dir pct amostras t1,t2,... | meio"""
import bpy, sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from placa import ligar_gpu
ligar_gpu()
a = sys.argv[sys.argv.index('--') + 1:]
saida, pct, amostras, ts = os.path.abspath(a[0]), int(a[1]), int(a[2]), a[3]
sc = bpy.context.scene
sc.render.resolution_percentage = pct
sc.cycles.samples = amostras
sc.render.use_overwrite = True
sc.render.use_placeholder = False
sc.render.use_persistent_data = False
os.makedirs(saida, exist_ok=True)
if ts == 'meio':
    tom = json.load(open(bpy.data.filepath.replace('.blend', '_tomadas.json'), encoding='utf-8'))['tomadas']
    ts = [(t['t0'] + t['t1']) / 2 for t in tom]
else:
    ts = [float(x) for x in ts.split(',')]
for i, t in enumerate(ts):
    f = int(round(t * 30))
    sc.frame_set(f)
    sc.render.filepath = os.path.join(saida, f'q_{i:02d}_{f:05d}.jpg')
    bpy.ops.render.render(write_still=True)
    print('QUADRO', i, f)
