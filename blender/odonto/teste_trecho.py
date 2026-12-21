"""Renderiza um trecho curto para testar piscada: blender -b render/<id>.blend -P blender/odonto/teste_trecho.py -- pasta f0 f1 pct amostras [variante]
variantes: base | sem_sss (tira subsurface de dentina/polpa/raiz) | passo (corte com 0,01 entre camadas) | ambos"""
import bpy, sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from placa import ligar_gpu
ligar_gpu()
a = sys.argv[sys.argv.index('--') + 1:]
pasta, f0, f1, pct, amostras = os.path.abspath(a[0]), int(a[1]), int(a[2]), int(a[3]), int(a[4])
var = a[5] if len(a) > 5 else 'base'
if var in ('sem_sss', 'ambos'):
    for m in bpy.data.materials:
        if m.node_tree and (m.name.startswith('dentina') or m.name.startswith('polpa') or m.name.startswith('viz_')):
            for n in m.node_tree.nodes:
                if n.type == 'BSDF_PRINCIPLED' and 'Subsurface Weight' in n.inputs:
                    if not m.name.startswith('viz_') or n.inputs['Base Color'].default_value[0] < 0.86:  # raiz (cemento)
                        n.inputs['Subsurface Weight'].default_value = 0.0
if var in ('passo', 'ambos'):
    for o in bpy.data.objects:
        if o.name.startswith('corte_') and o.name.split('_')[-1].isdigit() and o.name.count('_') == 2:
            i = int(o.name.split('_')[-1])
            o.animation_data_clear()
            o.location = (0, -(10 + 0.01 * i), 0)    # aberto, camada de dentro 0,01 mais perto da câmera
sc = bpy.context.scene
sc.frame_start, sc.frame_end = f0, f1
sc.render.resolution_percentage = pct; sc.cycles.samples = amostras
sc.render.filepath = os.path.join(pasta, 'f_')
sc.render.use_overwrite = True
bpy.ops.render.render(animation=True)
