"""Kit de odontologia 3D (motion de produtora). Rodar dentro do Blender 5.2, junto do kit.py.

Escala: 1 unidade = 1 cm (coroa de molar ~1,0 de largura, implante 0,4 x 1,0). Z para cima, a coroa olha para +Z
(arcada inferior). Tudo é feito por código: nenhum modelo de terceiros.

Materiais: m_esmalte, m_dente (esmalte + raiz no mesmo objeto, divisa na junção), m_dentina, m_polpa, m_gengiva,
m_osso, m_titanio, m_ouro, m_zirconia, m_alinhador, m_holo.
Modelos: dente(tipo), camadas(dente) -> dentina e polpa, implante(), pilar(), coroa_protese(), bloco_osso(),
arcada(), alinhador(), faceta(), broca().
Cena: estudio(), luzes_estudio(), Cam do kit + orbita()/aproximar(), secao() (corte em camadas), surgir(),
parafusar(), anel_scan(), config_odonto().
"""
import bpy, bmesh, math, os, sys
from mathutils import Vector, Matrix, Euler
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kit import *  # noqa: F401,F403  (reset, mat helpers, Cam, kf, keys, semente, luz_area, config_render, FPS...)

# ------------------------------------------------------------------ idioma do vídeo (roteiro: "lingua": "pt" | "en")
LINGUA = 'pt'


def definir_lingua(l):
    global LINGUA
    LINGUA = 'en' if str(l).lower().startswith('en') else 'pt'


def T(pt, en):
    """Texto no idioma do vídeo: rot.append(dict(t0=.., t1=.., texto=T('Perfuração guiada', 'Guided drilling')))."""
    return en if LINGUA == 'en' else pt


PALETA = {
    'noite': '#03081A', 'petroleo': '#0A2440', 'ciano': '#33D9FF', 'ouro': '#F2BD6E', 'esmalte': '#EDE9E0',
}


# ------------------------------------------------------------------ utilidades
def _nos(nome):
    m = bpy.data.materials.new(nome)
    try:
        m.use_nodes = True
    except Exception:
        pass
    nt = m.node_tree
    b = nt.nodes.get('Principled BSDF')
    return m, nt, b


def _set(b, **kw):
    for k, v in kw.items():
        k = k.replace('_', ' ')
        if isinstance(v, str):
            v = (*hx(v), 1)
        b.inputs[k].default_value = v


def _bump(nt, b, escala=40.0, forca=0.08, dist=0.004, detalhe=4.0, tipo='noise'):
    tc = nt.nodes.new('ShaderNodeTexCoord')
    if tipo == 'voronoi':
        tx = nt.nodes.new('ShaderNodeTexVoronoi'); tx.inputs['Scale'].default_value = escala
        saida = tx.outputs['Distance']
    else:
        tx = nt.nodes.new('ShaderNodeTexNoise'); tx.inputs['Scale'].default_value = escala
        tx.inputs['Detail'].default_value = detalhe
        saida = tx.outputs['Fac']
    nt.links.new(tc.outputs['Object'], tx.inputs['Vector'])
    bp = nt.nodes.new('ShaderNodeBump'); bp.inputs['Strength'].default_value = forca; bp.inputs['Distance'].default_value = dist
    nt.links.new(saida, bp.inputs['Height'])
    nt.links.new(bp.outputs['Normal'], b.inputs['Normal'])
    return bp


def _esmalte_bsdf(b):
    _set(b, Base_Color=PALETA['esmalte'], Roughness=0.14, Subsurface_Weight=0.45, Subsurface_Scale=0.06,
         Coat_Weight=0.75, Coat_Roughness=0.04, Specular_IOR_Level=0.55)
    b.inputs['Subsurface Radius'].default_value = (1.0, 0.72, 0.5)


def m_esmalte(nome='esmalte'):
    m, nt, b = _nos(nome); _esmalte_bsdf(b); _bump(nt, b, 60, 0.05, 0.002)
    return m


def m_dente(cej=0.0, nome='dente'):
    """Esmalte acima da junção (z local > cej) e raiz (cemento, mais amarelada e fosca) abaixo, com divisa suave."""
    m, nt, b = _nos(nome); _esmalte_bsdf(b)
    out = nt.nodes['Material Output']
    r = nt.nodes.new('ShaderNodeBsdfPrincipled')
    _set(r, Base_Color='#D9C29A', Roughness=0.48, Subsurface_Weight=0.3, Subsurface_Scale=0.05)
    r.inputs['Subsurface Radius'].default_value = (1.0, 0.6, 0.35)
    tc = nt.nodes.new('ShaderNodeTexCoord'); sep = nt.nodes.new('ShaderNodeSeparateXYZ')
    nt.links.new(tc.outputs['Object'], sep.inputs[0])
    mr = nt.nodes.new('ShaderNodeMapRange'); mr.inputs['From Min'].default_value = cej - 0.05
    mr.inputs['From Max'].default_value = cej + 0.05
    nt.links.new(sep.outputs['Z'], mr.inputs['Value'])
    mx = nt.nodes.new('ShaderNodeMixShader')
    nt.links.new(mr.outputs['Result'], mx.inputs['Fac'])
    nt.links.new(r.outputs[0], mx.inputs[1]); nt.links.new(b.outputs[0], mx.inputs[2])
    nt.links.new(mx.outputs[0], out.inputs['Surface'])
    _bump(nt, b, 60, 0.05, 0.002); _bump(nt, r, 25, 0.12, 0.004)
    return m


def m_dentina():
    m, nt, b = _nos('dentina'); _set(b, Base_Color='#E8CF9C', Roughness=0.5, Subsurface_Weight=0.25, Subsurface_Scale=0.04)
    _bump(nt, b, 90, 0.06, 0.002)
    return m


def m_polpa():
    m, nt, b = _nos('polpa'); _set(b, Base_Color='#C2384E', Roughness=0.32, Subsurface_Weight=0.6, Subsurface_Scale=0.05,
                                   Coat_Weight=0.4, Emission_Color='#FF3355', Emission_Strength=0.15)
    b.inputs['Subsurface Radius'].default_value = (1.0, 0.25, 0.2)
    return m


def m_gengiva():
    m, nt, b = _nos('gengiva'); _set(b, Base_Color='#D96B78', Roughness=0.3, Subsurface_Weight=0.55, Subsurface_Scale=0.08,
                                     Coat_Weight=0.45, Coat_Roughness=0.08)
    b.inputs['Subsurface Radius'].default_value = (1.0, 0.3, 0.22)
    _bump(nt, b, 35, 0.12, 0.003)
    return m


def m_osso():
    """Osso trabecular (rede de traves claras com poros rosados, voronoi 'distância até a borda') em coordenadas do
    objeto: aparece em qualquer corte. Por fora, levemente mais liso (cortical) pelo bump menor."""
    m, nt, b = _nos('osso'); _set(b, Roughness=0.58, Subsurface_Weight=0.2, Subsurface_Scale=0.05)
    tc = nt.nodes.new('ShaderNodeTexCoord')
    ns = nt.nodes.new('ShaderNodeTexNoise'); ns.inputs['Scale'].default_value = 3.0; ns.inputs['Detail'].default_value = 2.0
    nt.links.new(tc.outputs['Object'], ns.inputs['Vector'])
    mixv = nt.nodes.new('ShaderNodeVectorMath'); mixv.operation = 'MULTIPLY_ADD'
    mixv.inputs[1].default_value = (0.12, 0.12, 0.12)
    nt.links.new(ns.outputs['Color'], mixv.inputs[0]); nt.links.new(tc.outputs['Object'], mixv.inputs[2])
    vo = nt.nodes.new('ShaderNodeTexVoronoi'); vo.feature = 'DISTANCE_TO_EDGE'; vo.inputs['Scale'].default_value = 7.5
    nt.links.new(mixv.outputs[0], vo.inputs['Vector'])
    cr = nt.nodes.new('ShaderNodeValToRGB'); e = cr.color_ramp.elements
    e[0].position = 0.03; e[0].color = (*hx('#F1E7D3'), 1)
    e[1].position = 0.11; e[1].color = (*hx('#B07B66'), 1)
    el = cr.color_ramp.elements.new(0.3); el.color = (*hx('#8E5A4C'), 1)
    nt.links.new(vo.outputs['Distance'], cr.inputs['Fac'])
    nt.links.new(cr.outputs['Color'], b.inputs['Base Color'])
    bp = nt.nodes.new('ShaderNodeBump'); bp.inputs['Strength'].default_value = 0.5; bp.inputs['Distance'].default_value = 0.03
    bp.invert = True
    nt.links.new(vo.outputs['Distance'], bp.inputs['Height']); nt.links.new(bp.outputs['Normal'], b.inputs['Normal'])
    return m


def m_titanio():
    # sem anisotropia e sem relevo fino: os dois fazem o reflexo 'ferver' nas partes escuras da rosca (teste de 16/12)
    m, nt, b = _nos('titanio'); _set(b, Base_Color='#B9BEC7', Metallic=1.0, Roughness=0.28)
    return m


def m_ouro():
    m, nt, b = _nos('ouro'); _set(b, Base_Color=PALETA['ouro'], Metallic=1.0, Roughness=0.18)
    return m


def m_zirconia():
    m, nt, b = _nos('zirconia'); _set(b, Base_Color='#F4F0E7', Roughness=0.1, Subsurface_Weight=0.35, Subsurface_Scale=0.05,
                                      Coat_Weight=0.9, Coat_Roughness=0.02)
    return m


def m_alinhador():
    """Plástico do alinhador: transparente mas fosco e levemente azulado (vidro puro some em cima do dente branco)."""
    m, nt, b = _nos('alinhador'); _set(b, Base_Color='#DCEEFF', Roughness=0.2, Transmission_Weight=0.82, IOR=1.49,
                                       Coat_Weight=1.0, Coat_Roughness=0.03, Subsurface_Weight=0.15, Subsurface_Scale=0.03,
                                       Emission_Color='#9FDCFF', Emission_Strength=0.04)
    return m


def m_holo(cor=PALETA['ciano'], forca=6.0, nome='holo'):
    """Holograma: borda brilhante (fresnel) e miolo transparente. Bom para 'scanner', planejamento e guias."""
    m = bpy.data.materials.new(nome)
    try:
        m.use_nodes = True
    except Exception:
        pass
    nt = m.node_tree; nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    lw = nt.nodes.new('ShaderNodeLayerWeight'); lw.inputs['Blend'].default_value = 0.35
    em = nt.nodes.new('ShaderNodeEmission'); em.inputs['Color'].default_value = (*hx(cor), 1); em.inputs['Strength'].default_value = forca
    tr = nt.nodes.new('ShaderNodeBsdfTransparent')
    mx = nt.nodes.new('ShaderNodeMixShader')
    nt.links.new(lw.outputs['Facing'], mx.inputs['Fac'])
    nt.links.new(tr.outputs[0], mx.inputs[1]); nt.links.new(em.outputs[0], mx.inputs[2])
    nt.links.new(mx.outputs[0], out.inputs['Surface'])
    return m


def m_emissao(cor, forca, nome='luz'):
    """Luz pura. Misturada com transparente ('vis'): com brilho 0 ela SOME (emissão 0 sozinha renderiza preto)."""
    m = bpy.data.materials.new(nome)
    try:
        m.use_nodes = True
    except Exception:
        pass
    nt = m.node_tree; nt.nodes.clear()
    em = nt.nodes.new('ShaderNodeEmission'); em.inputs['Color'].default_value = (*hx(cor), 1); em.inputs['Strength'].default_value = forca
    tr = nt.nodes.new('ShaderNodeBsdfTransparent')
    mx = nt.nodes.new('ShaderNodeMixShader'); mx.name = 'vis'; mx.inputs['Fac'].default_value = 1.0 if forca > 0 else 0.0
    nt.links.new(tr.outputs[0], mx.inputs[1]); nt.links.new(em.outputs[0], mx.inputs[2])
    o = nt.nodes.new('ShaderNodeOutputMaterial'); nt.links.new(mx.outputs[0], o.inputs[0])
    return m


# ------------------------------------------------------------------ malhas
def _obj(nome, me, material=None, pai=None):
    o = bpy.data.objects.new(nome, me)
    colecao().objects.link(o)
    if material:
        o.data.materials.append(material)
    if pai:
        o.parent = pai
    return o


def assar(o):
    """Aplica todos os modificadores (malha avaliada vira a malha do objeto)."""
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
    o.modifiers.clear()
    velho = o.data
    o.data = me
    if velho.users == 0:
        bpy.data.meshes.remove(velho)
    return o


def suavizar(o):
    for p in o.data.polygons:
        p.use_smooth = True
    return o


def remesh(o, voxel=0.015, suave=8, fator=0.6):
    r = o.modifiers.new('remesh', 'REMESH'); r.mode = 'VOXEL'; r.voxel_size = voxel; r.adaptivity = 0.0
    if suave:
        s = o.modifiers.new('suave', 'SMOOTH'); s.factor = fator; s.iterations = suave
    assar(o)
    return suavizar(o)


def _esfera_deformada(fn, u=160, v=96):
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=u, v_segments=v, radius=1.0)
    for vt in bm.verts:
        vt.co = Vector(fn(*vt.co))
    return bm


def _tubo_bm(bm, pontos, raios, seg=28, elipse=(1.0, 1.0)):
    """Tubo fechado ao longo de pontos (lista de Vector). raios: número ou (rx, ry) por ponto (rx ao longo de X)."""
    aneis = []
    n = len(pontos)
    for i, p in enumerate(pontos):
        d = (pontos[min(i + 1, n - 1)] - pontos[max(i - 1, 0)]).normalized()
        a = Vector((1, 0, 0)) - d * d.x
        a = a.normalized() if a.length > 1e-6 else Vector((0, 1, 0))
        b = d.cross(a).normalized()
        r = raios[i]
        rx, ry = (r * elipse[0], r * elipse[1]) if not isinstance(r, (tuple, list)) else r
        anel = []
        for k in range(seg):
            t = 2 * math.pi * k / seg
            anel.append(bm.verts.new(p + math.cos(t) * rx * a + math.sin(t) * ry * b))
        aneis.append(anel)
    for i in range(n - 1):
        for k in range(seg):
            bm.faces.new((aneis[i][k], aneis[i][(k + 1) % seg], aneis[i + 1][(k + 1) % seg], aneis[i + 1][k]))
    bm.faces.new(list(reversed(aneis[0]))); bm.faces.new(aneis[-1])


def _perfil_raiz(t):
    """Raiz larga no colo, afinando devagar, ápice arredondado (fator 0..1)."""
    f = 1 - 0.55 * t ** 1.3
    if t > 0.86:
        u = (t - 0.86) / 0.14
        f *= math.sqrt(max(0.0, 1 - u * u)) * 0.85 + 0.15 * (1 - u)
    return max(f, 0.02)


# ------------------------------------------------------------------ dentes
# coroa: semi-eixos (sx, sy), altura acima da junção, cúspides (cx, cy, altura, largura) em coordenadas da esfera
TIPOS = {
    # raizes: ((x, y) no colo, comprimento, (rx, ry) no colo, (desvio x, desvio y) no ápice)
    'molar': dict(sx=0.56, sy=0.5, h=0.62, colo=0.3,
                  cusp=[(-.42, -.38, .3, .1), (.42, -.38, .3, .1), (-.42, .38, .28, .1), (.42, .38, .28, .1), (0, -.5, .12, .06)], sulco=0.10,
                  raizes=[((-0.17, 0), 1.25, (0.17, 0.27), (-0.12, 0)), ((0.18, 0), 1.3, (0.17, 0.27), (0.08, 0))]),
    'molar_sup': dict(sx=0.55, sy=0.55, h=0.6, colo=0.3,
                      cusp=[(-.42, -.4, .3, .1), (.42, -.4, .3, .1), (-.4, .4, .3, .1), (.4, .4, .26, .1)], sulco=0.1,
                      raizes=[((-0.17, -0.14), 1.1, (0.13, 0.15), (-0.12, -0.08)), ((0.17, -0.14), 1.1, (0.13, 0.15), (0.12, -0.08)),
                              ((0, 0.17), 1.25, (0.2, 0.15), (0, 0.14))]),
    'premolar': dict(sx=0.38, sy=0.46, h=0.72, colo=0.3, cusp=[(0, -.45, .42, .14), (0, .45, .3, .14)], sulco=0.08,
                     raizes=[((0, 0), 1.45, (0.2, 0.27), (0.03, 0))]),
    'canino': dict(sx=0.42, sy=0.42, h=0.95, colo=0.3, cusp=[(0, -.15, .32, .25)], sulco=0.0, ponta=0.12,
                   raizes=[((0, 0), 1.75, (0.22, 0.27), (0.04, 0))]),
    'incisivo': dict(sx=0.44, sy=0.32, h=1.0, colo=0.32, cusp=[], sulco=0.0, lamina=True,
                     raizes=[((0, 0), 1.4, (0.2, 0.2), (0, 0.04))]),
    'incisivo_lat': dict(sx=0.36, sy=0.29, h=0.9, colo=0.32, cusp=[], sulco=0.0, lamina=True,
                         raizes=[((0, 0), 1.3, (0.16, 0.18), (0, 0.04))]),
}


def _coroa_fn(P):
    sx, sy, h, colo = P['sx'], P['sy'], P['h'], P['colo']

    def fn(x, y, z):
        if z > 0:
            if P.get('lamina'):   # incisivo: face lisa, borda incisal reta e fina (cunha vista de lado)
                zz = z ** 0.42
                ky = max(0.12, 1 - 0.88 * z)
                yy = y * sy * ky - 0.05 * z * z
                return (x * sx * (1 + 0.1 * z), yy, h * (0.42 + 0.58 * zz))
            bump = sum(a * math.exp(-((x - cx) ** 2 + (y - cy) ** 2) / w) for cx, cy, a, w in P['cusp'])
            sul = P['sulco'] * (math.exp(-y * y / 0.012) * (1 - x * x) + math.exp(-x * x / 0.012) * (1 - y * y)) if P['sulco'] else 0
            w = z ** 1.5
            zz = 0.55 * z + w * (bump - sul) + P.get('ponta', 0) * z ** 3
            return (x * sx, y * sy, h * 0.42 + zz * h * 0.6)
        k = 1 - colo * (-z) ** 1.25
        return (x * sx * k, y * sy * k, h * 0.42 * (1 + z))   # z=-1 -> 0 (junção esmalte-cemento)
    return fn


def _malha_dente(P, raiz=1.0, fc=1.0, fr=1.0, fh=1.0):
    """bmesh do dente: coroa (fator fc na largura, fh na altura) + raízes (fator fr no raio)."""
    Q = dict(P); Q['sx'] = P['sx'] * fc; Q['sy'] = P['sy'] * fc; Q['h'] = P['h'] * fh
    bm = _esfera_deformada(_coroa_fn(Q))
    for (rx, ry), L, (ax, ay), (cx, cy) in P['raizes']:
        if len(P['raizes']) == 1:   # raiz única: nasce com a largura do colo (sem degrau)
            ax, ay = P['sx'] * (1 - P['colo']) * 0.97, P['sy'] * (1 - P['colo']) * 0.97
        ax, ay = ax * fr, ay * fr
        pts, rs = [], []
        L = L * raiz - (1 - fr) * 0.25
        for i in range(18):
            t = i / 17
            pts.append(Vector((rx + cx * t ** 1.6, ry + cy * t ** 1.6, 0.14 - (L + 0.14) * t)))
            f = _perfil_raiz(t)
            rs.append((ax * f, ay * f))
        _tubo_bm(bm, pts, rs, seg=32)
    return bm


def dente(nome='dente', tipo='molar', pos=(0, 0, 0), rot=(0, 0, 0), escala=1.0, material=None, pai=None, voxel=0.014, raiz=1.0):
    """Dente inteiro (coroa + raízes) numa malha só. Junção esmalte-cemento em z=0 local; coroa para +Z."""
    P = TIPOS[tipo]
    bm = _malha_dente(P, raiz)
    me = bpy.data.meshes.new(nome); bm.to_mesh(me); bm.free()
    o = _obj(nome, me, material or m_dente(0.0), pai)
    remesh(o, voxel)
    o.location, o.rotation_euler, o.scale = pos, R(*rot), (escala,) * 3
    o['tipo'] = tipo
    o['raiz'] = raiz
    return o


def camadas(d, esmalte=0.075):
    """Dentina (dente menor gerado pela mesma receita, sem auto-interseção) e polpa (câmara + canais) para cortes.
    Devolve (dentina, polpa), filhas do dente."""
    P = TIPOS[d['tipo']]; raiz = d.get('raiz', 1.0)
    fc = 1 - esmalte / max(P['sx'], P['sy']) * 1.4
    bm = _malha_dente(P, raiz, fc=fc, fr=0.86, fh=1 - esmalte / P['h'] * 1.2)
    me = bpy.data.meshes.new(d.name + '_dentina'); bm.to_mesh(me); bm.free()
    den = _obj(d.name + '_dentina', me, m_dentina(), d)
    remesh(den, 0.014, 6)
    bm = bmesh.new()
    camara = bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=16, radius=1.0)
    for vt in camara['verts']:
        x, y, z = vt.co
        vt.co = Vector((x * P['sx'] * 0.45, y * P['sy'] * 0.4, P['h'] * 0.28 + z * P['h'] * 0.17 + 0.08 * max(z, 0) ** 3))
    for (rx, ry), L, (ax, ay), (cx, cy) in P['raizes']:
        pts, rs = [], []
        L = L * raiz
        for i in range(14):
            t = i / 13
            pts.append(Vector((rx + cx * t ** 1.6, ry + cy * t ** 1.6, P['h'] * 0.28 - (L * 0.95 + P['h'] * 0.28) * t)))
            rs.append(max(0.022, 0.075 * (1 - t) ** 0.55))
        _tubo_bm(bm, pts, rs, seg=16)
    me = bpy.data.meshes.new(d.name + '_polpa'); bm.to_mesh(me); bm.free()
    pol = _obj(d.name + '_polpa', me, m_polpa(), d)
    remesh(pol, 0.008, 2, 0.4)
    return den, pol


# ------------------------------------------------------------------ implante e prótese
def implante(nome='implante', comp=1.0, diam=0.42, passo=0.085, material=None, pai=None, pos=(0, 0, 0), rot=(0, 0, 0)):
    """Implante cônico com rosca helicoidal de verdade (malha gerada), ápice arredondado e conexão hexagonal no topo.
    Topo (plataforma) em z=0, corpo para -Z. Devolve o objeto raiz (vazio) com as peças como filhos."""
    mt = material or m_titanio()
    raiz = vazio(nome, pos=pos, rot=R(*rot), pai=pai)
    rc, prof = diam * 0.36, diam * 0.14

    def r_nucleo(z):  # z de 0 (topo) a -comp
        t = -z / comp
        return rc * (1 - 0.28 * max(0, (t - 0.55) / 0.45) ** 1.3)

    bm = bmesh.new()
    nucleo = []
    N = 64
    for i in range(N + 1):
        z = -comp * i / N
        nucleo.append([bm.verts.new((r_nucleo(z) * math.cos(2 * math.pi * k / 48), r_nucleo(z) * math.sin(2 * math.pi * k / 48), z)) for k in range(48)])
    for i in range(N):
        for k in range(48):
            bm.faces.new((nucleo[i][k], nucleo[i][(k + 1) % 48], nucleo[i + 1][(k + 1) % 48], nucleo[i + 1][k]))
    # sem tampa no topo: ela ficava colada na face de cima do colar (z=0) e a plataforma piscava (16/12)
    me = bpy.data.meshes.new(nome + '_nucleo'); bm.to_mesh(me); bm.free()
    nuc = suavizar(_obj(nome + '_nucleo', me, mt, raiz))
    # rosca: perfil trapezoidal varrido em hélice, profundidade cai perto do ápice e some no topo (colar liso)
    bm = bmesh.new(); passos = 40
    voltas = (comp - 0.16) / passo
    tot = int(voltas * passos)
    aneis = []
    for i in range(tot + 1):
        th = 2 * math.pi * i / passos
        z = -0.14 - passo * i / passos
        t = -z / comp
        # entrada/saída da rosca em 0,05 volta: rampa longa deixava a face da rosca quase colada no núcleo (pisca)
        fade = min(1.0, i / (passos * 0.05)) * min(1.0, (tot - i) / (passos * 0.05))
        rcz = r_nucleo(z) * 0.98
        ro = rcz + prof * fade * (1 - 0.35 * max(0, (t - 0.6) / 0.4))
        perfil = [(rcz, -passo * 0.36), (ro, -passo * 0.07), (ro, passo * 0.07), (rcz, passo * 0.36)]
        aneis.append([bm.verts.new((r * math.cos(th), r * math.sin(th), z + dz)) for r, dz in perfil])
    for i in range(tot):
        for k in range(3):
            bm.faces.new((aneis[i][k], aneis[i][k + 1], aneis[i + 1][k + 1], aneis[i + 1][k]))
    me = bpy.data.meshes.new(nome + '_rosca'); bm.to_mesh(me); bm.free()
    ros = suavizar(_obj(nome + '_rosca', me, mt, raiz))
    s = ros.modifiers.new('sub', 'SUBSURF'); s.levels = 1; s.render_levels = 2
    # ápice arredondado
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=48, v_segments=16, radius=1.0)
    rz = r_nucleo(-comp)
    for vt in bm.verts:
        x, y, z = vt.co
        vt.co = Vector((x * rz, y * rz, -comp + min(z, 0) * rz * 0.9))
    me = bpy.data.meshes.new(nome + '_apice'); bm.to_mesh(me); bm.free()
    suavizar(_obj(nome + '_apice', me, mt, raiz))
    # colar polido + hexágono interno (tampinha mais escura)
    cil(nome + '_colar', rc * 1.08, 0.12, mt, pos=(0, 0, -0.06), pai=raiz, raio=0.01, seg=64)
    cil(nome + '_hex', rc * 0.55, 0.012, mat('#5D636D', 0.35, 1.0), pos=(0, 0, 0.001), pai=raiz, seg=6, raio=0.0)
    raiz['comp'] = comp
    return raiz


def pilar(nome='pilar', alt=0.42, r_base=0.17, r_topo=0.12, material=None, pai=None, pos=(0, 0, 0)):
    """Pilar (abutment) cônico com chanfro. Base em z=0."""
    o = cil(nome, r_base, alt, material or m_titanio(), pos=(pos[0], pos[1], pos[2] + alt / 2), pai=pai, r2=r_topo, seg=64, raio=0.02)
    return o


def coroa_protese(nome='coroa', tipo='molar', material=None, pai=None, pos=(0, 0, 0), rot=(0, 0, 0), escala=1.0):
    """Coroa de prótese (só a parte acima da junção, com o fundo fechado)."""
    P = TIPOS[tipo]
    bm = _esfera_deformada(_coroa_fn(P))
    me = bpy.data.meshes.new(nome); bm.to_mesh(me); bm.free()
    o = _obj(nome, me, material or m_zirconia(), pai)
    remesh(o, 0.012, 6)
    o.location, o.rotation_euler, o.scale = pos, R(*rot), (escala,) * 3
    return o


def broca(nome='broca', comp=1.3, diam=0.3, material=None, pai=None, pos=(0, 0, 0)):
    """Broca cirúrgica (fresa) helicoidal com 2 canais. Ponta em z=0, haste para +Z."""
    mt = material or m_titanio()
    raiz = vazio(nome, pos=pos, pai=pai)
    bm = bmesh.new(); N, S = 90, 48
    aneis = []
    for i in range(N + 1):
        z = comp * i / N
        tw = z * 9.0
        anel = []
        for k in range(S):
            th = 2 * math.pi * k / S
            r = diam / 2 * (0.78 + 0.22 * abs(math.cos(th + tw))) * min(1.0, 0.25 + z / 0.18)
            anel.append(bm.verts.new((r * math.cos(th), r * math.sin(th), z)))
        aneis.append(anel)
    for i in range(N):
        for k in range(S):
            bm.faces.new((aneis[i][k], aneis[i][(k + 1) % S], aneis[i + 1][(k + 1) % S], aneis[i + 1][k]))
    bm.faces.new(list(reversed(aneis[0]))); bm.faces.new(aneis[-1])
    me = bpy.data.meshes.new(nome + '_corpo'); bm.to_mesh(me); bm.free()
    suavizar(_obj(nome + '_corpo', me, mt, raiz))
    cil(nome + '_haste', diam * 0.42, 1.4, mt, pos=(0, 0, comp + 0.7), pai=raiz, seg=48)
    for i, zz in enumerate((0.25, 0.5, 0.75)):  # marcas de profundidade a laser
        cil(f'{nome}_marca{i}', diam / 2 * 1.03, 0.018,   # 1,002 ficava colada na lâmina (pisca girando)
            mat('#2B2F36', 0.4, 1.0), pos=(0, 0, zz * comp), pai=raiz, seg=48, raio=0)
    return raiz


# ------------------------------------------------------------------ osso, gengiva, arcada
def bloco_osso(nome='rebordo', larg=3.2, prof=1.6, alt=2.2, gengiva=0.22, pai=None, pos=(0, 0, 0)):
    """Trecho de rebordo (corte de mandíbula): osso com topo arredondado e gengiva por cima. Topo do osso em z=0.
    X = ao longo da arcada, Y = de dentro para fora. Devolve (osso, gengiva)."""
    def secao_rebordo(bm, espessura, z_base, z_topo, larg):
        """Perfil em U invertido (rebordo) extrudado ao longo de X."""
        prof_pts = []
        n = 24
        for i in range(n + 1):
            a = math.pi * i / n
            prof_pts.append((math.cos(a) * espessura / 2, z_topo - (1 - math.sin(a)) * espessura * 0.45))
        prof_pts = [(espessura / 2, z_base)] + prof_pts + [(-espessura / 2, z_base)]
        cols = []
        for j in range(33):
            x = -larg / 2 + larg * j / 32
            cols.append([bm.verts.new((x, y, z)) for y, z in prof_pts])
        m = len(prof_pts)
        for j in range(32):
            for i in range(m - 1):
                bm.faces.new((cols[j][i], cols[j][i + 1], cols[j + 1][i + 1], cols[j + 1][i]))
        for c in (cols[0], cols[-1]):
            f = bm.faces.new(c if c is cols[-1] else list(reversed(c)))
        bot = [cols[j][0] for j in range(33)] + [cols[j][-1] for j in reversed(range(33))]
        bm.faces.new(bot)
    bm = bmesh.new(); secao_rebordo(bm, prof, -alt, 0.0, larg)
    me = bpy.data.meshes.new(nome + '_osso'); bm.to_mesh(me); bm.free()
    raiz = vazio(nome, pos=pos, pai=pai)
    osso = _obj(nome + '_osso', me, m_osso(), raiz)
    bm = bmesh.new(); secao_rebordo(bm, prof + gengiva * 2, -alt * 0.38, gengiva, larg * 0.99)   # 0,999 deixava a ponta da gengiva a 0,002 da do osso
    me = bpy.data.meshes.new(nome + '_gengiva'); bm.to_mesh(me); bm.free()
    gen = _obj(nome + '_gengiva', me, m_gengiva(), raiz)
    for o in (osso, gen):
        b = o.modifiers.new('bev', 'BEVEL'); b.width = 0.04; b.segments = 3; b.limit_method = 'ANGLE'
        suavizar(o)
    # gengiva = só a capa por cima do osso (gengiva menos osso). Bloco cheio ocupava o mesmo lugar do topo do osso: todo
    # alvéolo/furo/corte fazia DUAS paredes coladas (gengiva e osso) que piscavam (16/12).
    b = gen.modifiers.new('capa', 'BOOLEAN'); b.operation = 'DIFFERENCE'; b.object = osso; b.solver = 'EXACT'
    bpy.context.view_layer.update()
    assar(gen); suavizar(gen)
    if len(gen.data.polygons) < 50:      # 17/12: alt baixa para a prof (ex.: prof 1,7 com alt < 2,05) -> gengiva some calada
        raise ValueError(f'bloco_osso: a gengiva sumiu no booleano (alt={alt}, prof={prof}); use alt >= 1,3 x prof')
    return osso, gen


def curva_arcada(meia_larg=2.5, prof=4.2, n=600):
    """Pontos da metade direita da arcada em U (quarto de elipse: frente arredondada, abrindo para +Y), com
    comprimento acumulado. Devolve lista de (s, ponto, ângulo da tangente)."""
    pts = []
    for i in range(n + 1):
        th = (math.pi / 2) * i / n
        pts.append(Vector((meia_larg * math.sin(th), prof * (1 - math.cos(th)) ** 1.15, 0)))
    out, acum = [], 0.0
    for i, p in enumerate(pts):
        if i:
            acum += (p - pts[i - 1]).length
        q0, q1 = pts[max(i - 1, 0)], pts[min(i + 1, n)]
        out.append((acum, p, math.atan2(q1.y - q0.y, q1.x - q0.x)))
    return out


def ponto_arcada(s_dist, curva):
    """Ponto e ângulo da tangente a s_dist do meio (s_dist < 0 = lado esquerdo, espelhado)."""
    lado = -1 if s_dist < 0 else 1
    s_dist = abs(s_dist)
    for k in range(1, len(curva)):
        if curva[k][0] >= s_dist:
            s0, p0, a0 = curva[k - 1]; s1, p1, a1 = curva[k]
            u = (s_dist - s0) / max(s1 - s0, 1e-9)
            p = p0.lerp(p1, u); a = a0 + (a1 - a0) * u
            break
    else:
        _, p, a = curva[-1]
    if lado < 0:
        return Vector((-p.x, p.y, 0)), -a
    return Vector((p.x, p.y, 0)), a


ORDEM_ARCADA = ['incisivo', 'incisivo_lat', 'canino', 'premolar', 'premolar', 'molar', 'molar']
LARG = {'incisivo': 0.56, 'incisivo_lat': 0.6, 'canino': 0.7, 'premolar': 0.72, 'molar': 1.1, 'molar_sup': 1.04}


def arcada(nome='arcada', n_lado=7, gengiva=True, superior=False, pai=None, pos=(0, 0, 0), voxel=0.016, raiz_frac=0.55):
    """Arcada inteira: dentes na largura real ao longo da curva (X de cada dente na tangente, face da frente para
    fora), coroas para +Z (superior: espelhada para -Z), gengiva em ferradura recortada (papilas entre os dentes).
    Devolve (raiz, lista_dentes, gengiva)."""
    raiz = vazio(nome, pos=pos, pai=pai)
    if superior:
        raiz.rotation_euler = R(180, 0, 0)
    tipos = ORDEM_ARCADA[:n_lado]
    curva = curva_arcada()
    dentes, md, cache = [], m_dente(0.0), {}
    centros = []
    for lado in (-1, 1):
        acum = 0.0
        for i, tp in enumerate(tipos):
            meio = acum + LARG[tp] / 2; acum += LARG[tp]
            p, ang = ponto_arcada(lado * meio, curva)
            centros.append((lado * meio, LARG[tp]))
            if tp not in cache:
                cache[tp] = dente(f'{nome}_{tp}_mod', tp, material=md, voxel=voxel, raiz=raiz_frac)
                cache[tp].hide_render = cache[tp].hide_viewport = True
            d = cache[tp].copy(); d.data = cache[tp].data; d.name = f'{nome}_{"e" if lado < 0 else "d"}{i + 1}'
            colecao().objects.link(d)
            d.hide_render = d.hide_viewport = False
            d.parent = raiz
            d.location = (p.x, p.y, 0.0)
            d.rotation_euler = (0, 0, ang)
            esc = LARG[tp] / (2 * TIPOS[tp]['sx']) * 0.98
            d.scale = (esc, esc, esc)
            d['tipo'] = tp
            dentes.append(d)
    gen = None
    if gengiva:
        total = sum(LARG[t] for t in tipos)
        bm = bmesh.new(); N, S = 220, 24
        aneis = []
        for i in range(N + 1):
            sd = -total + 2 * total * i / N
            p, ang = ponto_arcada(sd, curva)
            fora = Vector((math.sin(ang), -math.cos(ang), 0))     # normal para fora (lado da bochecha/lábio)
            fase, acum, rec = abs(sd), 0.0, 0.0
            for tp in tipos:
                if fase <= acum + LARG[tp]:
                    u = (fase - acum) / LARG[tp]
                    rec = 0.5 - 0.5 * math.cos(2 * math.pi * u)     # 0 entre os dentes, 1 no meio do dente
                    break
                acum += LARG[tp]
            topo = 0.04 + 0.24 * (1 - rec) ** 2                   # papila alta entre os dentes
            esp = 0.5 if fase < 1.9 else 0.62
            anel = []
            for k in range(S):
                a = math.pi * k / (S - 1)
                anel.append(bm.verts.new(p + fora * (math.cos(a) * esp) + Vector((0, 0, topo - (1 - math.sin(a)) * 0.3))))
            base = [bm.verts.new(p + fora * esp * 0.92 + Vector((0, 0, -1.15))), bm.verts.new(p - fora * esp * 0.92 + Vector((0, 0, -1.15)))]
            aneis.append([base[0]] + anel + [base[1]])
        for i in range(N):
            for k in range(len(aneis[i]) - 1):
                bm.faces.new((aneis[i][k], aneis[i][k + 1], aneis[i + 1][k + 1], aneis[i + 1][k]))
        bm.faces.new(list(reversed(aneis[0]))); bm.faces.new(aneis[-1])
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        me = bpy.data.meshes.new(nome + '_gengiva'); bm.to_mesh(me); bm.free()
        gen = _obj(nome + '_gengiva', me, m_gengiva(), raiz)
        s_ = gen.modifiers.new('sub', 'SUBSURF'); s_.levels = 1; s_.render_levels = 2
        suavizar(gen)
    return raiz, dentes, gen


def alinhador(dentes, nome='alinhador', folga=0.025, esp=0.022, corte_z=0.12, pai=None):
    """Placa transparente: une as coroas (malhas fechadas), remesh grosso para virar uma peça contínua, corta abaixo
    de corte_z (perto da gengiva), afasta um pouco e dá espessura."""
    raiz = dentes[0].parent
    bpy.context.view_layer.update()   # sem isto a matrix_world de dentes recém-posicionados vem velha
    partes = []
    for d in dentes:
        c = d.copy(); c.data = d.data.copy(); colecao().objects.link(c)
        c.parent = None; c.matrix_world = d.matrix_world.copy()
        partes.append(c)
    bpy.ops.object.select_all(action='DESELECT')
    for c in partes:
        c.select_set(True)
    bpy.context.view_layer.objects.active = partes[0]
    bpy.ops.object.join()
    al = partes[0]; al.name = nome
    # traz para o espaço do mundo (sem rotação) para cortar por Z
    al.data.transform(al.matrix_world); al.matrix_world = Matrix.Identity(4)
    remesh(al, 0.03, 10, 0.7)
    zc = corte_z + (raiz.matrix_world.translation.z if raiz else 0)
    bm = bmesh.new(); bm.from_mesh(al.data)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.co.z < zc], context='VERTS')
    bm.to_mesh(al.data); bm.free()
    ds = al.modifiers.new('folga', 'DISPLACE'); ds.direction = 'NORMAL'; ds.mid_level = 0.0; ds.strength = folga
    so = al.modifiers.new('esp', 'SOLIDIFY'); so.thickness = esp; so.offset = 1.0
    sm = al.modifiers.new('suave', 'SMOOTH'); sm.iterations = 3
    assar(al); suavizar(al)
    al.data.materials.clear(); al.data.materials.append(m_alinhador())
    if pai:
        mw = al.matrix_world.copy(); al.parent = pai; al.matrix_world = mw
    return al


def faceta(d, nome='faceta', esp=0.03, material=None):
    """Lente/faceta: casca fina na face da frente (-Y local) da coroa de um incisivo ou canino."""
    bpy.context.view_layer.update()
    f = d.copy(); f.data = d.data.copy(); f.name = nome
    colecao().objects.link(f); f.parent = d.parent; f.matrix_world = d.matrix_world.copy()
    bm = bmesh.new(); bm.from_mesh(f.data)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.co.z < 0.08 or v.co.y > 0.02], context='VERTS')
    bm.to_mesh(f.data); bm.free()
    ds = f.modifiers.new('fora', 'DISPLACE'); ds.direction = 'NORMAL'; ds.mid_level = 0.0; ds.strength = 0.012
    so = f.modifiers.new('esp', 'SOLIDIFY'); so.thickness = esp; so.offset = 1.0
    assar(f); suavizar(f)
    f.data.materials.clear(); f.data.materials.append(material or m_zirconia())
    return f


# ------------------------------------------------------------------ corte (seção) em camadas
def metade_da_frente(objs, normal=(0, -1, 0), pos=0.0, nome='frente', recuos=None):
    """Cutaway: copia, em peças RÍGIDAS, a metade de cada objeto que o corte vai tirar (lado da câmera). Use com o corte
    PARADO (secao com pos fixo) e anime só o vazio devolvido (a metade cai/sai e revela o interior). Corte andando
    através de dente/osso faz listras na face cortada a cada quadro (16/12); peça rígida andando, não.
    Chame ANTES de secao() e de qualquer booleano animado (a cópia leva os booleanos que já existem, ex.: alvéolos)."""
    bpy.context.view_layer.update()
    n = Vector(normal).normalized()
    dg = bpy.context.evaluated_depsgraph_get()
    pai = vazio(nome)
    corte = bpy.data.objects.new(nome + '_meia', bpy.data.meshes.new(nome + '_meia'))
    colecao().objects.link(corte)
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0); bm.to_mesh(corte.data); bm.free()
    corte.scale = (20, 20, 20); corte.location = n * (pos + 10)
    bpy.context.view_layer.update()
    pecas = []
    recuos = recuos or [0.0] * len(objs)
    for o, rc in zip(objs, recuos):
        corte.location = n * (pos + 10 + rc)     # recuo = passo da camada no secao(): sem fatia dupla
        bpy.context.view_layer.update()
        dg = bpy.context.evaluated_depsgraph_get()
        me = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
        p = bpy.data.objects.new(f'{nome}_{o.name}', me); colecao().objects.link(p)
        p.matrix_world = o.matrix_world.copy()
        b = p.modifiers.new('meia', 'BOOLEAN'); b.operation = 'INTERSECT'; b.object = corte; b.solver = 'EXACT'
        bpy.context.view_layer.update()
        assar(p)
        p.parent = pai; p.matrix_parent_inverse = pai.matrix_world.inverted()
        pecas.append(p)
    bpy.data.objects.remove(corte, do_unlink=True)
    return pai


def secao(camadas_objs, normal=(1, 0, 0), pos=0.0, nome='corte', passo=0.01, pai=None):
    """Corta vários objetos aninhados (de fora para dentro) pelo mesmo plano, mostrando as camadas.
    Cada camada interna é cortada um pouco mais perto da câmera (passo) para a face dela aparecer por cima.
    passo 0,01: com 0,003 as faces quase coladas tremem de um quadro para o outro (teste de 16/12).
    normal aponta para o lado REMOVIDO (lado da câmera). pai: prende os cortadores (o corte gira junto com o objeto;
    sem pai o plano fica parado no mundo). Devolve a lista de cortadores (anime a posição para revelar)."""
    n = Vector(normal).normalized()
    cortadores = []
    for i, o in enumerate(camadas_objs):
        c = bpy.data.objects.new(f'{nome}_{i}', bpy.data.meshes.new(f'{nome}_{i}'))
        colecao().objects.link(c)
        bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0); bm.to_mesh(c.data); bm.free()
        c.scale = (20, 20, 20)
        c.location = n * (pos + 10 + passo * i)
        c.rotation_euler = n.to_track_quat('X', 'Z').to_euler()
        c.hide_render = True; c.display_type = 'WIRE'
        if pai is not None:
            c.parent = pai
        b = o.modifiers.new('corte', 'BOOLEAN'); b.operation = 'DIFFERENCE'; b.object = c
        try:
            b.solver = 'MANIFOLD'
        except Exception:
            b.solver = 'EXACT'
        cortadores.append(c)
    return cortadores


# ------------------------------------------------------------------ estúdio, luz, câmera, animação
def estudio(centro='#0A2440', borda='#020511', brilho=1.0, hdri='studio', forca_hdri=0.25):
    """Fundo de produtora: a câmera vê um degradê radial (centro petróleo, borda azul-noite) preso à tela, e os objetos
    refletem um HDRI de estúdio fraco. Funciona com a câmera girando à vontade."""
    w, bg, _ = mundo(hdri, forca_hdri)
    nt = w.node_tree
    out = [n for n in nt.nodes if n.type == 'OUTPUT_WORLD'][0]
    tc = nt.nodes.new('ShaderNodeTexCoord')
    mp = nt.nodes.new('ShaderNodeMapping'); mp.inputs['Location'].default_value = (-0.5, -0.42, 0)
    mp.inputs['Scale'].default_value = (1.0, 1.6, 1.0)
    nt.links.new(tc.outputs['Window'], mp.inputs['Vector'])
    gr = nt.nodes.new('ShaderNodeTexGradient'); gr.gradient_type = 'SPHERICAL'
    nt.links.new(mp.outputs['Vector'], gr.inputs['Vector'])
    cr = nt.nodes.new('ShaderNodeValToRGB'); e = cr.color_ramp.elements
    e[0].position = 0.0; e[0].color = (*hx(borda), 1)
    e[1].position = 0.75; e[1].color = (*hx(centro), 1)
    cr.color_ramp.interpolation = 'EASE'
    nt.links.new(gr.outputs['Fac'], cr.inputs['Fac'])
    bg2 = nt.nodes.new('ShaderNodeBackground'); bg2.inputs['Strength'].default_value = brilho
    nt.links.new(cr.outputs['Color'], bg2.inputs['Color'])
    lp = nt.nodes.new('ShaderNodeLightPath'); mx = nt.nodes.new('ShaderNodeMixShader')
    nt.links.new(lp.outputs['Is Camera Ray'], mx.inputs['Fac'])
    nt.links.new(bg.outputs['Background'], mx.inputs[1]); nt.links.new(bg2.outputs['Background'], mx.inputs[2])
    for l in list(out.inputs['Surface'].links):
        nt.links.remove(l)
    nt.links.new(mx.outputs[0], out.inputs['Surface'])
    return w


def luzes_estudio(alvo=(0, 0, 0), escala=1.0, chave=520, recorte=1300, giro=0.0):
    """Chave quente grande (frente-direita, alto), 2 recortes (ciano atrás-esquerda, azul atrás-direita), preenchimento baixo.
    Feito para câmera em -Y; giro (graus em Z) vira o conjunto para câmera de outro lado (ex.: câmera em +X -> giro=90)."""
    a = Vector(alvo); s = escala
    rz = Matrix.Rotation(math.radians(giro), 3, 'Z')
    def P(v):
        return tuple(a + (rz @ Vector(v)) * s)
    ls = [
        luz_area('chave', P((3.5, -3.0, 4.0)), tuple(a), chave * s * s, tam=2.5 * s, cor='#FFF3E6'),
        luz_area('recorte_ciano', P((-3.0, 3.0, 2.0)), tuple(a), recorte * s * s, tam=1.5 * s, cor=PALETA['ciano']),
        luz_area('recorte_azul', P((3.5, 3.0, -0.5)), tuple(a), recorte * 0.7 * s * s, tam=1.5 * s, cor='#4070FF'),
        luz_area('preench', P((0.5, -3.0, -2.5)), tuple(a), 200 * s * s, tam=3.0 * s, cor='#A8D8FF'),
    ]
    for l in ls:
        l.visible_camera = False
    return ls


def orbita(cam, centro, raio, ang0, ang1, alt0, alt1, t0, t1, lente=None, interp='BEZIER', passos=6):
    """Câmera girando em volta do centro (ângulos em graus, 0 = de frente, olhando +Y)."""
    c = Vector(centro)
    for i in range(passos + 1):
        u = i / passos
        e = u * u * (3 - 2 * u)
        ang = math.radians(ang0 + (ang1 - ang0) * e)
        alt = alt0 + (alt1 - alt0) * e
        p = c + Vector((math.sin(ang) * raio, -math.cos(ang) * raio, alt))
        cam.chave(t0 + (t1 - t0) * u, pos=tuple(p), alvo=tuple(c), lente=lente, interp='LINEAR' if 0 < i < passos else interp)
    return cam


def surgir(o, t0, dur=0.6, de=0.0, ate=None, interp='BACK'):
    """Escala de 'de' até o tamanho (salto de produtora)."""
    final = tuple(ate or o.scale)
    kf(o, 'scale', (de, de, de), t0, 'BEZIER')
    kf(o, 'scale', final, t0 + dur, interp)


# ------------------------------------------------------------------ regras anti-piscada (valem para toda cena)
# 1. Nada aparece/some de um quadro para o outro na frente da câmera: brilho entra e sai por fade (brilho()),
#    peça entra/sai voando de fora do quadro DEVAGAR (≤0,12 por quadro à vista; mais rápido cruza a tela em 2 quadros
#    e vira clarão; peça com rosca/estria rápida 'pula'). Escala 0→1 em menos de 0,3 s = proibido (vira disco).
#    Camadas do corte a 0,01 (0,003 treme). Peça com rosca/estria (implante, broca): surge por fade perto do lugar
#    (materializar) e anda no máximo ~25% do passo da rosca por quadro, senão a rosca 'pula' (efeito roda de carro).
# 5. Nunca duas superfícies no mesmo lugar: furo sempre MAIOR que a peça que passa nele (folga ≥0,005) e peça que gira
#    não atravessa a face do corte (rosca mais larga que o furo 'pisca' na borda a cada volta). Folga: FOLGA_FURO.
#    Vale parado também: alvéolo com molde próprio e folga (_alveolo), camadas de cortes diferentes sem face colada,
#    metade da frente com o mesmo recuo das camadas. checar_cena acha faces coladas (_checar_coladas).
# 6. Anel/onda de luz fino não atravessa nem passa raspando em peça e não ilumina nada (so_camera): luz forte colada
#    no dente vira clarão que corre e pisca. checar_cena confere (_checar_luz).
FOLGA_FURO = 0.008
# 2. Giro visível no máximo GIRO_MAX graus por quadro (acima disso a peça "pula" como roda de carro em filme).
# 3. Objeto com booleano não tem borrão de deformação (config_odonto desliga): a malha muda a cada instante e o
#    Cycles mistura malhas diferentes (listras e pedaços sumindo). O borrão de movimento normal continua.
# 4. checar_cena() roda antes do render (montar.py) e tools/checar_piscar.py depois; qualquer falha barra o vídeo.
GIRO_MAX = 15.0


def _giro_seguro(voltas, t0, t1, nome='', pico=1.0):
    """pico: quanto o meio do movimento passa da média (LINEAR = 1,0; BEZIER com entrada e saída suaves ≈ 1,5)."""
    graus_q = abs(voltas) * 360.0 / max((t1 - t0) * FPS, 1) * pico
    if graus_q > GIRO_MAX:
        novo = math.copysign(GIRO_MAX * (t1 - t0) * FPS / 360.0 / pico, voltas)
        print(f'AVISO giro de {nome}: {graus_q:.0f}°/quadro -> {GIRO_MAX:.0f}°/quadro ({voltas:.1f} -> {novo:.1f} voltas)')
        return novo
    return voltas


def girar(o, t0, t1, voltas, eixo=2, interp='LINEAR'):
    """Gira em torno do eixo (0=x, 1=y, 2=z) de t0 a t1, limitado a GIRO_MAX°/quadro."""
    voltas = _giro_seguro(voltas, t0, t1, o.name, pico=1.0 if interp == 'LINEAR' else 1.5)
    r0 = list(o.rotation_euler)
    kf(o, 'rotation_euler', tuple(r0), t0, interp)
    r1 = list(r0); r1[eixo] += voltas * 2 * math.pi
    kf(o, 'rotation_euler', tuple(r1), t1, interp)


def parafusar(o, z0, z1, t0, t1, voltas=4.0):
    """Desce girando (implante entrando no osso): posição e rotação juntas, com entrada e saída suaves."""
    voltas = _giro_seguro(voltas, t0, t1, o.name, pico=1.5)
    rz = o.rotation_euler.z
    kf(o, 'location', (o.location.x, o.location.y, z0), t0, 'BEZIER', idx=-1)
    kf(o, 'rotation_euler', (o.rotation_euler.x, o.rotation_euler.y, rz), t0, 'BEZIER')
    o.location.z = z1
    kf(o, 'location', (o.location.x, o.location.y, z1), t1, 'BEZIER')
    kf(o, 'rotation_euler', (o.rotation_euler.x, o.rotation_euler.y, rz + voltas * 2 * math.pi), t1, 'BEZIER')


def _malhas(raiz):
    out = [raiz] if raiz.type == 'MESH' else []
    for c in raiz.children_recursive:
        if c.type == 'MESH':
            out.append(c)
    return out


def materializar(raiz, chaves, interp='BEZIER'):
    """Peça surge/some por transparência (alfa): chaves = [(t, alfa 0..1), ...]. É a entrada certa para peça com rosca
    ou estria (implante, broca): ela aparece perto do lugar e anda devagar, em vez de cruzar a tela (o que faz a rosca
    'pular'). Copia os materiais só desta peça (as outras que usam o mesmo material não somem junto)."""
    copias = {}
    for o in _malhas(raiz):
        for sl in o.material_slots:
            if sl.material is None:
                continue
            if sl.material.name not in copias:
                copias[sl.material.name] = sl.material.copy()
                copias[sl.material.name].name = f'{raiz.name}_{sl.material.name}'
            sl.material = copias[sl.material.name]
        if not o.material_slots and o.data.materials:
            pass
    for m in copias.values():
        for n in m.node_tree.nodes:
            if n.type == 'BSDF_PRINCIPLED':
                for t, a in chaves:
                    kf(n.inputs['Alpha'], 'default_value', a, t, interp)
    # enquanto o alfa é 0 a peça sai do render de verdade (não encosta em nada, não pesa, a conferência ignora)
    ch = sorted(chaves)
    estados = [(0.0, ch[0][1] == 0)]        # 17/12: sempre o estado inicial (peça que SÓ some ficava oculta desde o quadro 0)
    for (t0, a0), (t1, a1) in zip(ch, ch[1:]):
        if a0 == 0 and a1 > 0:
            estados.append((t0, False))
        if a0 > 0 and a1 == 0:
            estados.append((t1 + 1.0 / FPS, True))
    for o in _malhas(raiz):
        for t, h in estados:
            o.hide_render = h
            o.keyframe_insert('hide_render', frame=round(t * FPS))
        o.hide_render = estados[0][1] if estados else False
    return list(copias.values())


def _forca_emissao(mat):
    for n in mat.node_tree.nodes:
        if n.type == 'EMISSION':
            return n.inputs['Strength']
        if n.type == 'BSDF_PRINCIPLED':
            return n.inputs['Emission Strength']
    raise ValueError('material sem emissão: ' + mat.name)


def so_camera(o):
    """Efeito de luz fino (anel, onda, holograma) aparece para a câmera mas NÃO ilumina nem reflete nas peças: anel fino
    e forte perto de dente vira mancha de luz que corre e pisca (16/12). O brilho em volta vem do bloom da montagem."""
    for a in ('visible_diffuse', 'visible_glossy', 'visible_transmission', 'visible_volume_scatter', 'visible_shadow'):
        if hasattr(o, a):
            setattr(o, a, False)
    return o


def brilho(mat, chaves, interp='BEZIER'):
    """Anima a força da emissão: chaves = [(t, forca), ...]. É o jeito certo de um efeito de luz aparecer e sumir
    (fade), sem pular de 0 para cheio num quadro. Use um material por objeto que pisca."""
    sock = _forca_emissao(mat)
    vis = mat.node_tree.nodes.get('vis')
    pico = max(v for _, v in chaves) or 1.0
    for t, v in chaves:
        kf(sock, 'default_value', v, t, interp)
        if vis is not None:                      # some junto (transparente), em vez de virar anel preto
            kf(vis.inputs['Fac'], 'default_value', min(1.0, v / pico), t, interp)


def anel_scan(nome, raio, z0, z1, t0, t1, cor=PALETA['ciano'], pai=None, forca=30):
    """Anel de luz que varre de z0 a z1 (scanner/planejamento). Entra e sai por fade de brilho (0,3 s)."""
    m = m_emissao(cor, 0.0, nome)
    a = toro(nome, raio, raio * 0.012, m, pai=pai)
    so_camera(a)
    kf(a, 'location', (0, 0, z0), t0, 'BEZIER'); kf(a, 'location', (0, 0, z1), t1, 'BEZIER')
    brilho(m, [(t0 - 0.3, 0.0), (t0, forca), (t1, forca), (t1 + 0.35, 0.0)])
    return a


def onda_luz(nome, raio, pos, t0, dur=0.8, cresce=2.6, cor=PALETA['ciano'], forca=40, pai=None):
    """Anel de 'encaixe' que nasce já com tamanho, cresce e apaga por fade (sem pular de escala 0)."""
    m = m_emissao(cor, 0.0, nome)
    a = toro(nome, raio, 0.008, m, pos=pos, pai=pai)
    so_camera(a)
    kf(a, 'scale', (1, 1, 1), t0, 'BEZIER'); kf(a, 'scale', (cresce, cresce, cresce), t0 + dur, 'BEZIER')
    brilho(m, [(t0 - 0.12, 0.0), (t0 + 0.05, forca), (t0 + dur * 0.5, forca * 0.6), (t0 + dur, 0.0)])
    return a


def _sem_borrao_deformacao():
    """Regra 3: tira o borrão de deformação de tudo que tem booleano (e dos próprios cortadores)."""
    n = 0
    for o in bpy.data.objects:
        if o.type == 'MESH' and any(m.type == 'BOOLEAN' for m in o.modifiers):
            for alvo in (o.cycles if hasattr(o, 'cycles') else None, o):
                if alvo is not None and hasattr(alvo, 'use_deform_motion'):
                    alvo.use_deform_motion = False; n += 1; break
    return n


def checar_cena(f0=None, f1=None, giro_max=GIRO_MAX + 3, pulo_max=0.12, passo=1):
    """Antes do render: passa quadro a quadro e acha o que vai piscar. Devolve a lista de problemas (vazia = OK).
    - giro de peça visível acima de giro_max °/quadro;
    - peça visível que anda mais de pulo_max (cm) num quadro ou cuja escala pula (aparece/some);
    - booleano que falha num quadro (nº de faces destoa dos 2 vizinhos);
    - brilho que vai de ~0 a cheio (ou o contrário) num quadro só."""
    from bpy_extras.object_utils import world_to_camera_view
    sc = bpy.context.scene; cam = sc.camera
    f0 = sc.frame_start if f0 is None else f0; f1 = sc.frame_end if f1 is None else f1
    quadros = list(range(f0, f1 + 1, passo))      # passo 2 = conferência rápida de autoria (a fila confere com 1)
    giro_max, pulo_max = giro_max * passo, pulo_max * passo
    def _anima_oculto(o):
        ad = o.animation_data
        return bool(ad and ad.action and any(fc.data_path == 'hide_render' for fc in fcurves(o)))
    objs = [o for o in sc.objects if o.type == 'MESH' and (not o.hide_render or _anima_oculto(o))]
    boole = [o for o in objs if any(m.type == 'BOOLEAN' for m in o.modifiers)]
    socks = []
    for mat in bpy.data.materials:
        ad = mat.node_tree.animation_data if mat.node_tree else None
        if ad and ad.action:
            try:
                socks.append((mat.name, _forca_emissao(mat)))
            except ValueError:
                pass
    faces = {o.name: [] for o in boole}; forca = {n: [] for n, _ in socks}
    trilha = {o.name: [] for o in objs}          # (mw, visível) por quadro
    tela = {o.name: [] for o in objs}            # cantos da caixa na tela (0..1) por quadro, só quando visível
    camtr = []
    fluxo = []                                   # (quadro, objeto, maior fluxo, nº de pontos acima) por quadro
    asp = sc.render.resolution_x / sc.render.resolution_y
    grade = [((gx + 0.5) / FLUXO_GX, (gy + 0.5) / FLUXO_GY) for gy in range(FLUXO_GY) for gx in range(FLUXO_GX)]
    pontos_ant = None
    problemas = []

    def visivel(o, mw):
        if o.hide_render:
            return False
        for c in o.bound_box:
            v = world_to_camera_view(sc, cam, mw @ Vector(c))
            if v.z > 0 and -0.05 <= v.x <= 1.05 and -0.05 <= v.y <= 1.05:
                return True
        return False

    for f in quadros:
        sc.frame_set(f)
        dg = bpy.context.evaluated_depsgraph_get()
        camtr.append(cam.matrix_world.copy())
        corte = len(camtr) > 1 and ((camtr[-1].translation - camtr[-2].translation).length > 0.3 * passo or
                                    math.degrees(camtr[-2].to_quaternion().rotation_difference(camtr[-1].to_quaternion()).angle) > 8 * passo)
        if pontos_ant is not None and not corte:
            n_acima, vmax, quem = 0, 0.0, ''
            for (u, v), h in zip(grade, pontos_ant):
                if not h:
                    continue
                ob = sc.objects.get(h[0])
                if ob is None or ob.hide_render:
                    continue
                q = world_to_camera_view(sc, cam, ob.matrix_world @ h[1])
                if q.z <= 0:
                    continue
                d = math.hypot((q.x - u) * asp, q.y - v) / passo
                if d > FLUXO_MAX:
                    n_acima += 1
                    if d > vmax:
                        vmax, quem = d, ob.name
            if n_acima >= FLUXO_PONTOS:
                fluxo.append((f, quem, f'fluxo {vmax * 100:.1f}% da tela por quadro em {n_acima} pontos (máx {FLUXO_MAX * 100:.1f}%: câmera/peça mais devagar)'))
        pontos_ant = _raios_grade(sc, cam, dg, grade)
        for o in objs:
            mw = o.matrix_world.copy()
            vis = visivel(o, mw)
            trilha[o.name].append((mw, vis))
            if vis:
                cw = [mw @ Vector(c) for c in o.bound_box]
                tela[o.name].append((world_to_camera_view(sc, cam, sum(cw, Vector()) / 8),
                                     [world_to_camera_view(sc, cam, c) for c in cw]))
            else:
                tela[o.name].append(None)
        for o in boole:
            faces[o.name].append(len(o.evaluated_get(dg).data.polygons))
        for n, s_ in socks:
            forca[n].append(s_.default_value)
    for n, tr in trilha.items():
        smax = max(m.to_scale().length for m, _ in tr)
        for i in range(1, len(tr)):
            (mw0, vis0), (mw, vis) = tr[i - 1], tr[i]
            if not (vis or vis0):
                continue
            f = quadros[i]
            ang = math.degrees(mw0.to_quaternion().rotation_difference(mw.to_quaternion()).angle)
            ang = min(ang, 360 - ang)
            if ang > giro_max:
                problemas.append((f, n, f'gira {ang:.0f}°/quadro'))
            d = (mw.translation - mw0.translation).length
            if d > pulo_max:
                problemas.append((f, n, f'pula {d:.2f} num quadro'))
            s0, s1 = mw0.to_scale().length, mw.to_scale().length
            if smax > 0 and abs(s1 - s0) > 0.3 * smax:
                problemas.append((f, n, f'escala pula {s0:.2f}->{s1:.2f} num quadro'))
    for n, c in faces.items():
        for i in range(1, len(c) - 1):
            viz = (c[i - 1] + c[i + 1]) / 2
            if viz > 0 and abs(c[i - 1] - c[i + 1]) < 0.15 * viz and abs(c[i] - viz) > 0.25 * viz:
                problemas.append((quadros[i], n, f'booleano falhou ({c[i]} faces, vizinhos {c[i - 1]}/{c[i + 1]})'))
            if c[i] == 0 and viz > 0:
                problemas.append((quadros[i], n, 'malha sumiu (0 faces)'))
    for n, v in forca.items():
        pico = max(v) if v else 0
        for i in range(1, len(v)):
            if pico > 0 and abs(v[i] - v[i - 1]) > 0.6 * pico:
                problemas.append((quadros[i], n, f'brilho pula {v[i - 1]:.0f}->{v[i]:.0f} num quadro'))
    p_tela = _checar_tela(tela, camtr, quadros, sc.render.resolution_x / sc.render.resolution_y)
    if TELA_BLOQUEIA or os.environ.get('ODONTO_TELA') == '1':
        problemas += p_tela
    else:                                          # em calibração: só avisa
        for f_, n_, m_ in _agrupar(p_tela):
            print(f'AVISO TELA q{f_} {n_}: {m_}')
    if FLUXO_BLOQUEIA or os.environ.get('ODONTO_FLUXO') == '1':
        problemas += fluxo
    else:
        for f_, n_, m_ in _agrupar(fluxo):
            print(f'AVISO FLUXO q{f_} {n_}: {m_}')
    problemas += _checar_contato(trilha, objs, quadros)
    problemas += _checar_coladas(trilha, objs, quadros)
    problemas += _checar_luz(objs, forca, quadros)
    sc.frame_set(f0)
    return _agrupar(problemas)


FLUXO_GX, FLUXO_GY = 12, 20      # mesma grade do tools/checar_piscar.py
FLUXO_MAX, FLUXO_PONTOS = 0.018, 2
FLUXO_BLOQUEIA = False       # 18/12: só avisa (o odonto-01 aprovado teria 4 avisos); quem decide é o ensaio
# 18/12 00:40: o centro das peças não pega câmera fazendo zoom sobre textura (osso trabecular: dental-osseointegration q106-128)
# nem a fresta fina entre duas raízes que atravessa um bloco (dental-why-root-canal q154). Agora: 240 raios pela grade do
# verificador; cada ponto atingido é seguido no objeto que ele toca até o quadro seguinte (conta câmera + peça).


def _raios_grade(sc, cam, dg, grade):
    """Para cada ponto da grade da tela: (nome do objeto visível atingido, ponto no espaço local dele) ou None."""
    fr = cam.data.view_frame(scene=sc)               # cantos do quadro no espaço da câmera: [tr, br, bl, tl]
    tr_, br, bl, tl = [Vector(c) for c in fr]
    mw = cam.matrix_world; orig = mw.translation; r3 = mw.to_3x3()
    out = []
    for u, v in grade:
        d = (r3 @ (bl + (br - bl) * u + (tl - bl) * v)).normalized()
        o0, achou = orig.copy(), None
        for _ in range(4):
            ok, loc, nor, idx, ob, m = sc.ray_cast(dg, o0, d)
            if not ok:
                break
            orig_ob = ob.original if hasattr(ob, 'original') else ob
            if orig_ob.hide_render or orig_ob.type != 'MESH':
                o0 = loc + d * 0.002                    # cortador/objeto oculto: atravessa
                continue
            achou = (orig_ob.name, m.inverted() @ loc)
            break
        out.append(achou)
    return out


VEL_TELA_PEQ, VEL_TELA_GR = 0.016, 0.020
TELA_BLOQUEIA = False         # 18/12: só avisa — quem decide é o ensaio (tools/fazer_odonto.py --ensaio), que reproduz o PISCAR


def _checar_tela(tela, camtr, quadros, aspecto, peq=None, gr=None):
    """17/12 (1ª noite da produção em massa): o checar_piscar acusa depois do render a ponta/borda de uma peça que
    atravessa um bloco da grade (1/20 da altura) em até 3 quadros. Mede a velocidade do CENTRO da peça na tela (contando
    a câmera; giro da peça em torno do próprio eixo não conta — esse é o limite de giro). Calibração: dental-cavity-stages
    reprovou com a metade da frente a 2,27%/quadro; odonto-01 passou com a dele a 2,18% e a broca a 1,9% -> limite 2,0%
    para peça grande (> 25% da altura da tela) e 1,6% para as menores; peça minúscula (< 2%) não conta. Corte de câmera
    (salto) não conta."""
    peq = peq or VEL_TELA_PEQ; gr = gr or VEL_TELA_GR
    passo = max(1, quadros[1] - quadros[0]) if len(quadros) > 1 else 1
    out = []
    for n, tl in tela.items():
        for i in range(1, len(tl)):
            a, b = tl[i - 1], tl[i]
            if not a or not b:
                continue
            m0, m1 = camtr[i - 1], camtr[i]
            giro = math.degrees(m0.to_quaternion().rotation_difference(m1.to_quaternion()).angle)
            if (m1.translation - m0.translation).length > 0.3 * passo or min(giro, 360 - giro) > 8 * passo:
                continue                                  # corte de câmera
            (c0, _), (c1, cantos) = a, b
            if c0.z <= 0 or c1.z <= 0 or not (-0.02 <= c1.x <= 1.02 and -0.02 <= c1.y <= 1.02):
                continue
            ys = [q.y for q in cantos if q.z > 0]
            alt = min(1.0, max(ys) - min(ys)) if ys else 0.0
            if alt < 0.02:
                continue
            v = math.hypot((c1.x - c0.x) * aspecto, c1.y - c0.y) / passo
            lim = gr if alt > 0.25 else peq
            if v > lim:
                out.append((quadros[i], n, f'anda {v * 100:.1f}% da tela por quadro (máx {lim * 100:.1f}%: mais devagar, ou fade)'))
    return out


def _raiz_de(o):
    while o.parent is not None:
        o = o.parent
    return o


def _bvh_mundo(o, dg):
    from mathutils.bvhtree import BVHTree
    oe = o.evaluated_get(dg)
    me = oe.to_mesh()
    mw = o.matrix_world
    t = BVHTree.FromPolygons([mw @ v.co for v in me.vertices], [p.vertices[:] for p in me.polygons])
    oe.to_mesh_clear()
    return t


def _caixa(o):
    pts = [o.matrix_world @ Vector(c) for c in o.bound_box]
    return Vector([min(p[i] for p in pts) for i in range(3)]), Vector([max(p[i] for p in pts) for i in range(3)])


def _dados_malha(o, dg, max_faces=4000):
    """Árvore (BVH) da malha avaliada em coordenadas do mundo + amostra de faces (centro, normal, área)."""
    from mathutils.bvhtree import BVHTree
    oe = o.evaluated_get(dg); me = oe.to_mesh(); mw = o.matrix_world
    nm = mw.to_3x3().inverted_safe().transposed()
    s2 = abs(mw.to_3x3().determinant()) ** (2.0 / 3.0)
    arv = BVHTree.FromPolygons([mw @ v.co for v in me.vertices], [p.vertices[:] for p in me.polygons])
    me.calc_loop_triangles()          # triângulos: o centro de um n-gono côncavo (tampa do corte) pode cair fora dele
    tris = me.loop_triangles
    k = max(1, len(tris) // max_faces)
    amostra = [(mw @ t.center, (nm @ t.normal).normalized(), t.area * s2 * k) for t in list(tris)[::k]]
    oe.to_mesh_clear()
    return arv, amostra


def _checar_coladas(trilha, objs, quadros, cada=45, eps=0.002, alinhado=0.9, area_min=0.0004):
    """Regra 5 parada: superfícies de objetos diferentes no MESMO lugar e viradas para o mesmo lado (z-fighting: listras
    que piscam quando a câmera anda). 16/12: a face do corte do osso ficou colada na da dentina (alvéolo usava o próprio
    dente, já cortado, como molde) e os dentes vizinhos piscavam. Faces que se tocam de frente uma para a outra (contato
    entre peças) não contam."""
    sc = bpy.context.scene; out = []
    passo = max(1, quadros[1] - quadros[0]) if len(quadros) > 1 else 1
    for k in range(0, len(quadros), max(1, cada // passo)):
        f = quadros[k]
        sc.frame_set(f); dg = bpy.context.evaluated_depsgraph_get()
        vis = [o for o in objs if not o.hide_render and trilha[o.name][k][1]]
        cx = {o.name: _caixa(o) for o in vis}
        cache = {}
        def dados(o):
            if o.name not in cache:
                cache[o.name] = _dados_malha(o, dg)
            return cache[o.name]
        for i, a in enumerate(vis):
            for b in vis[i + 1:]:
                (a0, a1), (b0, b1) = cx[a.name], cx[b.name]
                if any(a1[k] + eps < b0[k] or b1[k] + eps < a0[k] for k in range(3)):
                    continue
                (ta, sa), (tb, sb) = dados(a), dados(b)
                x, y, ty = (a, b, tb) if len(sa) <= len(sb) else (b, a, ta)
                amostra = sa if x is a else sb
                area = 0.0
                for c, n, ar in amostra:
                    loc, nn, idx, d = ty.find_nearest(c, eps)
                    if loc is None or n.dot(nn) <= alinhado:
                        continue
                    v = loc - c; tang = (v - n * v.dot(n)).length
                    if tang < 0.0005:        # em cima/embaixo = colada; ao lado = só a emenda de duas peças que se tocam
                        area += ar
                if area > area_min:
                    out.append((f, x.name, f'faces coladas em {y.name} ({area:.4f})'))
    return out


def _checar_luz(objs, forca, quadros, cada=3, perto=0.03):
    """Regra 6: anel/onda de luz animado (brilho()) não atravessa peça nenhuma; se ainda ilumina (não é so_camera),
    também não passa a menos de 'perto' de uma peça (clarão que corre e pisca no dente)."""
    sc = bpy.context.scene; out = []
    usa = {}
    for o in objs:
        for sl in o.material_slots:
            if sl.material and sl.material.name in forca:
                usa.setdefault(sl.material.name, []).append(o)
    luzes = {o.name for lst in usa.values() for o in lst}
    for mn, v in forca.items():
        pico = max(v) if v else 0
        if pico <= 0 or mn not in usa:
            continue
        passo = max(1, quadros[1] - quadros[0]) if len(quadros) > 1 else 1
        for i in range(0, len(v), max(1, cada // passo)):
            if v[i] <= 0.05 * pico:
                continue
            f = quadros[i]
            sc.frame_set(f); dg = bpy.context.evaluated_depsgraph_get()
            for o in usa[mn]:
                if o.hide_render:
                    continue
                ilumina = getattr(o, 'visible_diffuse', True) or getattr(o, 'visible_glossy', True)
                margem = perto if ilumina else 0.0
                r = _raiz_de(o); a0, a1 = _caixa(o)
                ta, sa = _dados_malha(o, dg, 600)
                for b in objs:
                    if b is o or b.hide_render or b.name in luzes or _raiz_de(b) is r:
                        continue
                    b0, b1 = _caixa(b)
                    if any(a1[k] + margem < b0[k] or b1[k] + margem < a0[k] for k in range(3)):
                        continue
                    tb, _ = _dados_malha(b, dg, 1)
                    if ta.overlap(tb):
                        out.append((f, o.name, f'luz atravessando {b.name}'))
                    elif margem and any(tb.find_nearest(c, margem)[0] is not None for c, _, _ in sa):
                        out.append((f, o.name, f'luz raspando em {b.name} (<{margem})'))
    return out


def _checar_contato(trilha, objs, quadros, giro_min=2.0, cada=3):
    """Regra 5: peça que GIRA não pode encostar nem atravessar outra superfície visível (a borda do contato muda a cada
    quadro e pisca). Testa a cada 'passo' quadros, só enquanto a peça gira e aparece."""
    sc = bpy.context.scene
    nomes = {o.name: o for o in objs}
    girando = {}
    for n, tr in trilha.items():
        for i in range(1, len(tr)):
            (m0, v0), (m1, v1) = tr[i - 1], tr[i]
            if v1 and math.degrees(m0.to_quaternion().rotation_difference(m1.to_quaternion()).angle) % 360 > giro_min \
                    and math.degrees(m0.to_quaternion().rotation_difference(m1.to_quaternion()).angle) < 360 - giro_min:
                girando.setdefault(quadros[i], []).append(n)
    out = []
    passo = max(1, quadros[1] - quadros[0]) if len(quadros) > 1 else 1
    for f in sorted(girando)[::max(1, cada // passo)]:
        sc.frame_set(f)
        dg = bpy.context.evaluated_depsgraph_get()
        cache = {}
        def arv(x):
            if x.name not in cache:
                cache[x.name] = _bvh_mundo(x, dg)
            return cache[x.name]
        for n in girando[f]:
            o = nomes[n]
            if o.hide_render:
                continue
            r = _raiz_de(o)
            a0, a1 = _caixa(o)
            for outro in objs:
                if outro is o or _raiz_de(outro) is r or outro.hide_render:
                    continue
                b0, b1 = _caixa(outro)
                if any(a1[i] < b0[i] or b1[i] < a0[i] for i in range(3)):
                    continue
                if arv(o).overlap(arv(outro)):
                    out.append((f, n, f'gira encostando/atravessando {outro.name}'))
    return out


def _agrupar(problemas):
    """Junta quadros seguidos do mesmo objeto (raiz do nome) e do mesmo tipo: 'q393-440 implante: gira até 22°/quadro'."""
    import re
    grupos = {}
    for f, n, m in problemas:
        raiz = n.split('_')[0]
        tipo = m.split(' ')[0]
        grupos.setdefault((raiz, tipo), []).append((f, m))
    out = []
    for (raiz, tipo), lst in grupos.items():
        lst.sort()
        ini = ant = lst[0][0]; pior = lst[0][1]
        def num(m):
            x = re.findall(r'[\d.]+', m)
            return float(x[0]) if x else 0
        for f, m in lst[1:] + [(None, None)]:
            if f is not None and f - ant <= 2:
                ant = f
                if num(m) > num(pior):
                    pior = m
                continue
            out.append((ini, f'{raiz}', (f'até q{ant} ' if ant != ini else '') + pior))
            if f is not None:
                ini = ant = f; pior = m
    return sorted(out)


def config_odonto(saida, amostras=24, desfoque=True):
    """Render de produtora: Cycles GPU, OptiX, AgX alto contraste, motion blur leve, 1080x1920, PNG/JPG em render/<id>/."""
    config_render('CYCLES', amostras, saida=saida)
    sc = bpy.context.scene
    sc.cycles.max_bounces = 8; sc.cycles.transmission_bounces = 8; sc.cycles.glossy_bounces = 4
    # 16/12: 24 amostras + OptiX deixava a sombra/metal 'fervendo' de um quadro para o outro. Medido com 2 sementes:
    # 48 amostras + limiar 0,01 + OIDN + filtro de brilho 3 + limite indireto 3 = ~40% menos tremor (~4,4 s/quadro).
    sc.cycles.samples = max(amostras, 48)
    sc.cycles.adaptive_threshold = 0.01
    sc.cycles.adaptive_min_samples = 0
    sc.cycles.denoiser = 'OPENIMAGEDENOISE'
    sc.cycles.denoising_use_gpu = True
    sc.cycles.denoising_prefilter = 'ACCURATE'
    sc.cycles.denoising_input_passes = 'RGB_ALBEDO_NORMAL'
    sc.cycles.blur_glossy = 3.0
    sc.cycles.sample_clamp_indirect = 3.0
    sc.render.use_motion_blur = desfoque
    sc.render.motion_blur_shutter = 0.35
    sc.render.use_persistent_data = True      # 17/12: 4,15 -> 3,60 s/quadro, imagem igual (diferença só de JPEG)
    n = _sem_borrao_deformacao()
    print('BORRAO deformação desligada em', n, 'objetos com booleano')
    return sc
