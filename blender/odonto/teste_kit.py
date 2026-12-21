"""Teste do kit: blender -b -P blender/odonto/teste_kit.py -- <cena: corte|implante|arcada> <saida.jpg> [amostras] [pct]"""
import bpy, sys, os, math
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from odonto import *
a = sys.argv[sys.argv.index('--') + 1:]
CENA, SAIDA = a[0], a[1]
AM = int(a[2]) if len(a) > 2 else 32
PCT = int(a[3]) if len(a) > 3 else 50
reset()
estudio()
cam = Cam('cam', lente=50, fstop=4.0)
if CENA == 'corte':
    d = dente('molar', 'molar')
    den, pol = camadas(d)
    secao([d, den, pol], normal=(0, -1, 0), pos=0.0, pai=d)
    d.rotation_euler = R(0, 0, 25)
    luzes_estudio((0, 0, 0))
    cam.chave(0, pos=(1.2, -4.6, 0.6), alvo=(0, 0, -0.25), lente=55)
elif CENA == 'implante':
    osso, gen = bloco_osso(larg=3.4)
    for x, tp in ((-1.05, 'premolar'), (1.15, 'molar')):
        dente(f'viz_{tp}', tp, pos=(x, 0, 0.05), rot=(0, 0, 90))
    imp = implante('imp', pos=(0, 0, 0.12))
    pilar('pilar', pos=(0, 0, 0.12))
    coroa_protese('coroa', 'molar', pos=(0, 0, 0.7), rot=(0, 0, 90), escala=0.92)
    secao([gen, osso], normal=(0, -1, 0), pos=0.0)
    luzes_estudio((0, 0, 0))
    cam.chave(0, pos=(1.6, -5.2, 1.0), alvo=(0, 0, -0.1), lente=45)
elif CENA == 'arcada':
    raiz, dentes, gen = arcada('arc')
    al = alinhador(dentes)
    al.location.z += 0.45
    luzes_estudio((0, 1.6, 0), escala=2.0)
    cam.chave(0, pos=(0, -7.5, 5.5), alvo=(0, 1.6, 0.2), lente=38)
bpy.context.scene.camera = cam.o
config_odonto(SAIDA, AM, desfoque=False)
sc = bpy.context.scene; sc.render.resolution_percentage = PCT; sc.render.filepath = SAIDA
sc.render.use_overwrite = True; sc.render.use_placeholder = False
bpy.ops.render.render(write_still=True)
