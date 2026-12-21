"""Fila de tipos de dente (frente e lado) + corte do molar sem e com camadas, para conferir formas."""
import bpy, sys, os, math, bmesh
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from odonto import *
a = sys.argv[sys.argv.index('--') + 1:]
SAIDA = a[0]
reset(); estudio()
cam = Cam('cam', lente=50, fstop=8.0)
x = -3.0
for tp in ('molar', 'premolar', 'canino', 'incisivo', 'incisivo_lat'):
    d = dente(tp, tp, pos=(x, 0, 0.6))
    d2 = dente(tp + '_lado', tp, pos=(x, 0, -2.4), rot=(0, 0, 90))
    x += 1.5
d = dente('m_corte', 'molar', pos=(4.6, 0, 0.6))
den, pol = camadas(d)
cs = secao([d, den, pol], normal=(0, -1, 0), pos=0.0)
for o in (d, den, pol):
    dg = bpy.context.evaluated_depsgraph_get(); ev = o.evaluated_get(dg)
    print('MALHA', o.name, len(o.data.polygons), '->', len(ev.data.polygons))
luzes_estudio((0.5, 0, -0.8), escala=2.2)
cam.chave(0, pos=(0.8, -17, -0.4), alvo=(0.8, 0, -0.9), lente=46)
bpy.context.scene.camera = cam.o
config_odonto(SAIDA, 24, desfoque=False)
sc = bpy.context.scene; sc.render.resolution_x, sc.render.resolution_y = 1600, 1000; sc.render.resolution_percentage = 100
sc.render.filepath = SAIDA; sc.render.use_overwrite = True; sc.render.use_placeholder = False
bpy.ops.render.render(write_still=True)
