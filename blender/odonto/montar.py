"""Monta o .blend de um vídeo: blender -b -P blender/odonto/montar.py -- <id>
Lê roteiros/odonto/<id>.json ({"cena": nome em odonto_cenas.CENAS, "dur": s, "rotulos"?: [...]}), monta a cena,
configura o render (render/<id>/f_####.jpg) e grava render/<id>.blend + render/<id>_odonto.json (eventos e rótulos)."""
import bpy, sys, os, json
AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(AQUI))
from odonto import reset, config_odonto, checar_cena, FPS, definir_lingua
import time
import odonto_cenas
RAIZ = os.path.dirname(os.path.dirname(AQUI))
ID = sys.argv[sys.argv.index('--') + 1]
r = json.load(open(os.path.join(RAIZ, 'roteiros', 'odonto', ID + '.json'), encoding='utf-8'))
reset()
definir_lingua(r.get('lingua', 'pt'))
info = odonto_cenas.CENAS[r['cena']](float(r.get('dur', 32)), **r.get('params', {}))
if r.get('rotulos') is not None:
    info['rotulos'] = r['rotulos']
sc = bpy.context.scene
sc.frame_start, sc.frame_end = 0, int(round(info['dur'] * FPS)) - 1
config_odonto(f'//{ID}/f_', int(r.get('amostras', 24)))
for _k, _v in (info.get('ajustes_render') or {}).items():      # a cena pode pedir, ex.: {'transparent_max_bounces': 16}
    setattr(sc.cycles if hasattr(sc.cycles, _k) else sc.render, _k, _v)
    print('AJUSTE', _k, _v)
os.makedirs(os.path.join(RAIZ, 'render'), exist_ok=True)
# conferência anti-piscada antes de salvar (regras no topo de odonto.py)
t = time.time()
RAPIDO = os.environ.get('ODONTO_RAPIDO') == '1'     # autoria: confere a cada 2 quadros (a fila confere todos)
probs = checar_cena(passo=2 if RAPIDO else 1)
info['conferencia'] = 'rapida' if RAPIDO else 'completa'
info['problemas_cena'] = [f'q{f} {n}: {m}' for f, n, m in probs]
print('CENA', 'OK' if not probs else f'PROBLEMA {len(probs)}', f'({time.time() - t:.0f} s)')
for linha in info['problemas_cena'][:40]:
    print('  ', linha)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(RAIZ, 'render', ID + '.blend'))
json.dump(info, open(os.path.join(RAIZ, 'render', ID + '_odonto.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('MONTADO', ID, info['dur'], 's', len(info['eventos']), 'eventos', len(info['rotulos']), 'rótulos')
