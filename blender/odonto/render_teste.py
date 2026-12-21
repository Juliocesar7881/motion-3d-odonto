"""Render rápido de teste (baixa resolução): blender -b render/<id>.blend -P blender/odonto/render_teste.py -- pct amostras"""
import bpy, sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from placa import ligar_gpu
ligar_gpu()
a = sys.argv[sys.argv.index('--') + 1:]
sc = bpy.context.scene
sc.render.resolution_percentage = int(a[0]); sc.cycles.samples = int(a[1])
sc.render.use_overwrite = False; sc.render.use_placeholder = True
bpy.ops.render.render(animation=True)
