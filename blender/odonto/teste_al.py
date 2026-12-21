import bpy, sys, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from odonto import *
SAIDA = sys.argv[sys.argv.index('--') + 1]
reset(); estudio()
raiz, dentes, gen = arcada('arc')
al = alinhador(dentes)
print('AL', len(al.data.vertices), [round(v, 2) for v in al.dimensions])
al.location.z += 0.5
luzes_estudio((0, 1.6, 0), escala=2.0)
cam = Cam('cam', lente=40, fstop=8)
cam.chave(0, pos=(0, 1.3, 9.0), alvo=(0, 1.4, 0), lente=38)
bpy.context.scene.camera = cam.o
config_odonto(SAIDA, 24, desfoque=False)
sc = bpy.context.scene; sc.render.resolution_percentage = 50; sc.render.filepath = SAIDA; sc.render.use_overwrite = True; sc.render.use_placeholder = False
bpy.ops.render.render(write_still=True)
