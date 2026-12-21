"""Instabilidade do render (o que 'ferve' entre quadros): renderiza os mesmos quadros com 2 sementes e grava as duas.
blender -b render/<id>.blend -P blender/odonto/teste_ruido.py -- <pasta ABSOLUTA> <config> q1,q2,...
config: atual | a64 | a128 | oidn24 | oidn64 | oidn128  (aNN = OptiX com NN amostras e limiar 0,01; oidnNN = OpenImageDenoise)"""
import bpy, sys, os, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from placa import ligar_gpu
ligar_gpu()
a = sys.argv[sys.argv.index('--') + 1:]
pasta, cfg, qs = os.path.abspath(a[0]), a[1], [int(x) for x in a[2].split(',')]
sc = bpy.context.scene; c = sc.cycles
for tok in cfg.split('+'):
    if tok == 'atual':
        continue
    if tok[0] == 'a' and tok[1:].isdigit() or tok.startswith('oidn'):
        n = int(''.join(ch for ch in tok if ch.isdigit()))
        c.samples = n; c.adaptive_threshold = 0.01; c.adaptive_min_samples = 0
        if tok.startswith('oidn'):
            c.denoiser = 'OPENIMAGEDENOISE'; c.denoising_use_gpu = True
            c.denoising_prefilter = 'ACCURATE'; c.denoising_quality = 'HIGH'
    elif tok == 'mat':          # metal sem anisotropia e sem relevo fino
        for m in bpy.data.materials:
            if not m.node_tree:
                continue
            for n in m.node_tree.nodes:
                if n.type == 'BSDF_PRINCIPLED' and n.inputs['Metallic'].default_value > 0.5:
                    n.inputs['Anisotropic'].default_value = 0.0
                    if n.inputs['Normal'].is_linked:
                        m.node_tree.links.remove(n.inputs['Normal'].links[0])
                    n.inputs['Roughness'].default_value = max(n.inputs['Roughness'].default_value, 0.28)
    elif tok.startswith('gl'):
        c.blur_glossy = float(tok[2:])
    elif tok.startswith('cl'):
        c.sample_clamp_indirect = float(tok[2:])
    elif tok == 'mb0':
        sc.render.use_motion_blur = False
    elif tok == 'sss':
        for m in bpy.data.materials:
            if m.node_tree:
                for n in m.node_tree.nodes:
                    if n.type == 'BSDF_PRINCIPLED':
                        n.inputs['Subsurface Weight'].default_value *= 0.5
t0 = time.time()
for q in qs:
    sc.frame_set(q)
    for s in (0, 7):
        c.seed = s
        sc.render.filepath = os.path.join(pasta, f'{cfg.replace("+", "_")}_{q:04d}_s{s}.png')
        bpy.ops.render.render(write_still=True)
print('TEMPO', cfg, round((time.time() - t0) / (2 * len(qs)), 1), 's/quadro')
