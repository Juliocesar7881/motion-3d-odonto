"""Ensaio de piscadas: renderiza o vídeo inteiro em 25% e poucas amostras (com OIDN) para o tools/checar_piscar.py achar
o que pisca ANTES do render caro. blender -b render/<id>.blend -P blender/odonto/ensaio.py -- <pasta_saida> [pct] [amostras]"""
import bpy, sys, os, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from placa import ligar_gpu
ligar_gpu()
a = sys.argv[sys.argv.index('--') + 1:]
saida = os.path.abspath(a[0]); pct = int(a[1]) if len(a) > 1 else 25; amostras = int(a[2]) if len(a) > 2 else 16
sc = bpy.context.scene
sc.render.resolution_percentage = pct
sc.cycles.samples = amostras
sc.cycles.adaptive_threshold = 0.03
sc.render.filepath = os.path.join(saida, 'f_')
sc.render.image_settings.file_format = 'JPEG'
sc.render.use_overwrite = True
sc.render.use_placeholder = False
os.makedirs(saida, exist_ok=True)
t = time.time()
bpy.ops.render.render(animation=True)
print('ENSAIO_RENDER', round(time.time() - t, 1), 's')
