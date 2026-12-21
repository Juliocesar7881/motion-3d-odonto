"""Kit de cena 3D estilo "brinquedo" para Blender 5.x (rodar dentro do Blender).

Tudo é criado por código: materiais, formas arredondadas, bonecos com poses por keyframe,
câmeras com foco/desfoque, luzes, e exportação da posição de objetos na tela (para etiquetas).
Unidade = metro. Personagens olham para -Y. Tempo em segundos (FPS = 30).
"""
import bpy, bmesh, math, random, json, zlib, os
from mathutils import Vector, Euler, Matrix


def semente(txt):
    """Número fixo para um texto. O hash() do Python muda a cada execução do Blender (hash aleatório do Python):
    com ele a tremida da câmera e os detalhes sorteados mudavam a cada montagem do .blend."""
    return zlib.crc32(str(txt).encode('utf-8'))

FPS = 30
_MAT = {}
_MESH = {}


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    _MAT.clear(); _MESH.clear()
    sc = bpy.context.scene
    sc.render.fps = FPS
    sc.frame_start = 0


_ALVO = [None]


def colecao():
    return _ALVO[0] or bpy.context.scene.collection


class em_colecao:
    """Cria objetos numa coleção fora da cena (para instanciar várias vezes)."""

    def __init__(s, nome):
        s.c = bpy.data.collections.new(nome)

    def __enter__(s):
        s.prev = _ALVO[0]
        _ALVO[0] = s.c
        return s.c

    def __exit__(s, *a):
        _ALVO[0] = s.prev


def instancia(nome, col, pos=(0, 0, 0), rot=(0, 0, 0), esc=1.0):
    o = bpy.data.objects.new(nome, None)
    o.instance_type = 'COLLECTION'
    o.instance_collection = col
    bpy.context.scene.collection.objects.link(o)
    o.location = pos
    o.rotation_euler = rot
    o.scale = esc if isinstance(esc, (tuple, list)) else (esc, esc, esc)
    return o


def R(x=0, y=0, z=0):
    return (math.radians(x), math.radians(y), math.radians(z))


def hx(h):
    """'#RRGGBB' (sRGB) -> rgb linear."""
    h = h.lstrip('#')
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(((x + 0.055) / 1.055) ** 2.4 if x > 0.04045 else x / 12.92 for x in c)


def _cor(c):
    return hx(c) if isinstance(c, str) else tuple(c)


# ------------------------------------------------------------------ materiais
def _bsdf(m):
    for n in m.node_tree.nodes:
        if n.type == 'BSDF_PRINCIPLED':
            return n


def _novo_mat(nome):
    m = bpy.data.materials.new(nome)
    try:
        m.use_nodes = True
    except Exception:
        pass
    return m


def _sock(socks, nome, tipo=None):
    for s in socks:
        if s.name == nome and (tipo is None or s.type == tipo) and getattr(s, 'enabled', True):
            return s
    raise KeyError(nome)


def mat(cor, rough=0.5, metal=0.0, sss=0.0, coat=0.0, emit=0.0, alpha=1.0, transm=0.0, nome=None, unico=False):
    key = (cor if isinstance(cor, str) else tuple(cor), rough, metal, sss, coat, emit, alpha, transm)
    if key in _MAT and not unico:
        return _MAT[key]
    m = _novo_mat(nome or f'm{len(_MAT)}')
    b = _bsdf(m)
    c = _cor(cor)
    b.inputs['Base Color'].default_value = (*c, 1)
    b.inputs['Roughness'].default_value = rough
    b.inputs['Metallic'].default_value = metal
    if sss:
        b.inputs['Subsurface Weight'].default_value = sss
        b.inputs['Subsurface Scale'].default_value = 0.04
        b.inputs['Subsurface Radius'].default_value = (1.0, 0.4, 0.25)
    if coat:
        b.inputs['Coat Weight'].default_value = coat
        b.inputs['Coat Roughness'].default_value = 0.12
    if emit:
        b.inputs['Emission Color'].default_value = (*c, 1)
        b.inputs['Emission Strength'].default_value = emit
    if transm:
        b.inputs['Transmission Weight'].default_value = transm
    if alpha < 1:
        b.inputs['Alpha'].default_value = alpha
    if not unico:
        _MAT[key] = m
    return m


def _coord(nt, escala=1.0, tipo='Object'):
    mp = nt.nodes.new('ShaderNodeMapping')
    mp.inputs['Scale'].default_value = (escala, escala, escala)
    if tipo == 'World':
        ge = nt.nodes.new('ShaderNodeNewGeometry')
        nt.links.new(ge.outputs['Position'], mp.inputs['Vector'])
    elif tipo == 'Fachada':  # (x+y, z): grade que não estica com a escala do objeto
        ge = nt.nodes.new('ShaderNodeNewGeometry')
        sp = nt.nodes.new('ShaderNodeSeparateXYZ')
        nt.links.new(ge.outputs['Position'], sp.inputs['Vector'])
        ad = nt.nodes.new('ShaderNodeMath'); ad.operation = 'ADD'
        nt.links.new(sp.outputs['X'], ad.inputs[0]); nt.links.new(sp.outputs['Y'], ad.inputs[1])
        cb = nt.nodes.new('ShaderNodeCombineXYZ')
        nt.links.new(ad.outputs[0], cb.inputs['X']); nt.links.new(sp.outputs['Z'], cb.inputs['Y'])
        nt.links.new(cb.outputs['Vector'], mp.inputs['Vector'])
    else:
        tc = nt.nodes.new('ShaderNodeTexCoord')
        nt.links.new(tc.outputs[tipo], mp.inputs['Vector'])
    return mp.outputs['Vector'], mp


def _mix_cor(nt, a, b, fac=1.0, modo='MULTIPLY'):
    mx = nt.nodes.new('ShaderNodeMix')
    mx.data_type = 'RGBA'
    mx.blend_type = modo
    _sock(mx.inputs, 'Factor', 'VALUE').default_value = fac
    for nome, v in (('A', a), ('B', b)):
        s = _sock(mx.inputs, nome, 'RGBA')
        if isinstance(v, tuple):
            s.default_value = (*v, 1) if len(v) == 3 else v
        else:
            nt.links.new(v, s)
    return _sock(mx.outputs, 'Result', 'RGBA')


def mat_madeira(c1='#C08A52', c2='#8E5C33', escala=1.0, tabua=(1.8, 0.2), rough=0.5, nome='madeira', vertical=False):
    """Piso/painel de tábuas: veios (wave) x variação por tábua (brick) + frestas escuras com relevo."""
    m = _novo_mat(nome)
    nt = m.node_tree
    b = _bsdf(m)
    vec, mp = _coord(nt, escala)
    if vertical:
        mp.inputs['Rotation'].default_value = R(0, 90, 0)
    wv = nt.nodes.new('ShaderNodeTexWave')
    wv.wave_type = 'BANDS'; wv.bands_direction = 'Y'
    wv.inputs['Scale'].default_value = 2.2
    wv.inputs['Distortion'].default_value = 7.0
    wv.inputs['Detail'].default_value = 3.0
    wv.inputs['Detail Scale'].default_value = 1.5
    nt.links.new(vec, wv.inputs['Vector'])
    rp = nt.nodes.new('ShaderNodeValToRGB')
    rp.color_ramp.elements[0].color = (*hx(c2), 1)
    rp.color_ramp.elements[1].color = (*hx(c1), 1)
    nt.links.new(wv.outputs['Fac'], rp.inputs['Fac'])
    br = nt.nodes.new('ShaderNodeTexBrick')
    br.offset = 0.5
    br.inputs['Color1'].default_value = (0.95, 0.95, 0.95, 1)
    br.inputs['Color2'].default_value = (0.72, 0.72, 0.72, 1)
    br.inputs['Mortar'].default_value = (0.12, 0.1, 0.09, 1)
    br.inputs['Scale'].default_value = 1.0
    br.inputs['Mortar Size'].default_value = 0.008
    br.inputs['Mortar Smooth'].default_value = 0.3
    br.inputs['Brick Width'].default_value = tabua[0]
    br.inputs['Row Height'].default_value = tabua[1]
    nt.links.new(vec, br.inputs['Vector'])
    cor = _mix_cor(nt, rp.outputs['Color'], br.outputs['Color'], 1.0, 'MULTIPLY')
    nt.links.new(cor, b.inputs['Base Color'])
    b.inputs['Roughness'].default_value = rough
    bump = nt.nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.35
    bump.inputs['Distance'].default_value = 0.01
    inv = nt.nodes.new('ShaderNodeMath'); inv.operation = 'SUBTRACT'; inv.inputs[0].default_value = 1.0
    nt.links.new(br.outputs['Fac'], inv.inputs[1])
    nt.links.new(inv.outputs[0], bump.inputs['Height'])
    nt.links.new(bump.outputs['Normal'], b.inputs['Normal'])
    return m


def mat_ladrilho(c1='#BFE3D6', c2='#A9D6C6', rejunte='#F4F1EA', escala=1.0, tam=(0.3, 0.3), rough=0.25, nome='ladrilho', coords='Object'):
    m = _novo_mat(nome)
    nt = m.node_tree
    b = _bsdf(m)
    vec, mp = _coord(nt, escala, coords)
    br = nt.nodes.new('ShaderNodeTexBrick')
    br.offset = 0.0
    br.inputs['Color1'].default_value = (*hx(c1), 1)
    br.inputs['Color2'].default_value = (*hx(c2), 1)
    br.inputs['Mortar'].default_value = (*hx(rejunte), 1)
    br.inputs['Scale'].default_value = 1.0
    br.inputs['Mortar Size'].default_value = 0.012
    br.inputs['Mortar Smooth'].default_value = 0.4
    br.inputs['Brick Width'].default_value = tam[0]
    br.inputs['Row Height'].default_value = tam[1]
    nt.links.new(vec, br.inputs['Vector'])
    nt.links.new(br.outputs['Color'], b.inputs['Base Color'])
    b.inputs['Roughness'].default_value = rough
    bump = nt.nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.4
    bump.inputs['Distance'].default_value = 0.01
    inv = nt.nodes.new('ShaderNodeMath'); inv.operation = 'SUBTRACT'; inv.inputs[0].default_value = 1.0
    nt.links.new(br.outputs['Fac'], inv.inputs[1])
    nt.links.new(inv.outputs[0], bump.inputs['Height'])
    nt.links.new(bump.outputs['Normal'], b.inputs['Normal'])
    return m


def mat_tijolo(c1='#B5573C', c2='#9A4630', rejunte='#D9CBB5', escala=1.0, rough=0.8, nome='tijolo'):
    return mat_ladrilho(c1, c2, rejunte, escala, (0.25, 0.085), rough, nome, 'Fachada')


def mat_janelas(fachada='#E8DCC8', vidro='#7FA7C9', escala=1.0, tam=(0.9, 0.9), rough=0.4, nome='janelas', luz=0.0):
    """Fachada com grade de janelas (para prédios)."""
    m = _novo_mat(nome)
    nt = m.node_tree
    b = _bsdf(m)
    vec, mp = _coord(nt, escala, 'Fachada')
    br = nt.nodes.new('ShaderNodeTexBrick')
    br.offset = 0.0
    br.inputs['Color1'].default_value = (*hx(vidro), 1)
    br.inputs['Color2'].default_value = (*[x * 0.8 for x in hx(vidro)], 1)
    br.inputs['Mortar'].default_value = (*hx(fachada), 1)
    br.inputs['Scale'].default_value = 1.0
    br.inputs['Mortar Size'].default_value = tam[0] * 0.4
    br.inputs['Brick Width'].default_value = tam[0]
    br.inputs['Row Height'].default_value = tam[1]
    nt.links.new(vec, br.inputs['Vector'])
    nt.links.new(br.outputs['Color'], b.inputs['Base Color'])
    rr = nt.nodes.new('ShaderNodeMapRange')
    rr.inputs['To Min'].default_value = 0.12
    rr.inputs['To Max'].default_value = rough
    nt.links.new(br.outputs['Fac'], rr.inputs['Value'])
    nt.links.new(rr.outputs['Result'], b.inputs['Roughness'])
    if luz:
        b.inputs['Emission Color'].default_value = (1.0, 0.75, 0.45, 1)
        inv = nt.nodes.new('ShaderNodeMath'); inv.operation = 'MULTIPLY_ADD'
        inv.inputs[1].default_value = -luz; inv.inputs[2].default_value = luz
        nt.links.new(br.outputs['Fac'], inv.inputs[0])
        nt.links.new(inv.outputs[0], b.inputs['Emission Strength'])
    return m


def mat_corda(c1='#C9A46A', c2='#8F6B3A', escala=14.0, nome='corda'):
    m = _novo_mat(nome)
    nt = m.node_tree
    b = _bsdf(m)
    vec, mp = _coord(nt, escala, 'World')
    wv = nt.nodes.new('ShaderNodeTexWave')
    wv.wave_type = 'BANDS'; wv.bands_direction = 'DIAGONAL'
    wv.inputs['Scale'].default_value = 1.0
    wv.inputs['Distortion'].default_value = 0.5
    nt.links.new(vec, wv.inputs['Vector'])
    rp = nt.nodes.new('ShaderNodeValToRGB')
    rp.color_ramp.elements[0].color = (*hx(c2), 1)
    rp.color_ramp.elements[1].color = (*hx(c1), 1)
    nt.links.new(wv.outputs['Fac'], rp.inputs['Fac'])
    nt.links.new(rp.outputs['Color'], b.inputs['Base Color'])
    b.inputs['Roughness'].default_value = 0.85
    bump = nt.nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.6
    nt.links.new(wv.outputs['Fac'], bump.inputs['Height'])
    nt.links.new(bump.outputs['Normal'], b.inputs['Normal'])
    return m


def mat_metal_escovado(cor='#C9CDD2', rough=0.28, nome='inox'):
    m = _novo_mat(nome)
    nt = m.node_tree
    b = _bsdf(m)
    b.inputs['Base Color'].default_value = (*hx(cor), 1)
    b.inputs['Metallic'].default_value = 1.0
    vec, mp = _coord(nt, 1.0)
    mp.inputs['Scale'].default_value = (1.0, 1.0, 60.0)
    nz = nt.nodes.new('ShaderNodeTexNoise')
    nz.inputs['Scale'].default_value = 40.0
    nt.links.new(vec, nz.inputs['Vector'])
    rr = nt.nodes.new('ShaderNodeMapRange')
    rr.inputs['To Min'].default_value = rough * 0.7
    rr.inputs['To Max'].default_value = rough * 1.3
    nt.links.new(nz.outputs['Fac'], rr.inputs['Value'])
    nt.links.new(rr.outputs['Result'], b.inputs['Roughness'])
    return m


def mat_gradiente(c_baixo, c_cima, altura=10.0, nome='fundo', emit=0.0):
    """Material com degradê vertical (coordenada Object Z), bom para fundo infinito de estúdio."""
    m = _novo_mat(nome)
    nt = m.node_tree
    b = _bsdf(m)
    tc = nt.nodes.new('ShaderNodeTexCoord')
    sep = nt.nodes.new('ShaderNodeSeparateXYZ')
    nt.links.new(tc.outputs['Object'], sep.inputs['Vector'])
    mr = nt.nodes.new('ShaderNodeMapRange')
    mr.inputs['From Min'].default_value = 0.0
    mr.inputs['From Max'].default_value = altura
    nt.links.new(sep.outputs['Z'], mr.inputs['Value'])
    rp = nt.nodes.new('ShaderNodeValToRGB')
    rp.color_ramp.elements[0].color = (*hx(c_baixo), 1)
    rp.color_ramp.elements[1].color = (*hx(c_cima), 1)
    nt.links.new(mr.outputs['Result'], rp.inputs['Fac'])
    nt.links.new(rp.outputs['Color'], b.inputs['Base Color'])
    b.inputs['Roughness'].default_value = 0.9
    if emit:
        nt.links.new(rp.outputs['Color'], b.inputs['Emission Color'])
        b.inputs['Emission Strength'].default_value = emit
    return m


# ------------------------------------------------------------------ malhas
def _malha(key, fn, suave=True):
    if key in _MESH:
        return _MESH[key]
    bm = bmesh.new()
    fn(bm)
    me = bpy.data.meshes.new('me_' + str(len(_MESH)))
    bm.to_mesh(me)
    bm.free()
    if suave:
        me.shade_smooth()
    me.materials.append(None)
    _MESH[key] = me
    return me


def _m_caixa(sx, sy, sz):
    def f(bm):
        bmesh.ops.create_cube(bm, size=1.0)
        for v in bm.verts:
            v.co.x *= sx; v.co.y *= sy; v.co.z *= sz
    return _malha(('caixa', sx, sy, sz), f)


def _m_esfera(r, seg=48, an=24):
    def f(bm):
        bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=an, radius=r)
    return _malha(('esf', r, seg, an), f)


def _m_capsula(r, h, seg=32):
    def f(bm):
        bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=seg // 2 + (seg // 2) % 2, radius=r)
        for v in bm.verts:
            if v.co.z > 1e-5:
                v.co.z += h / 2
            elif v.co.z < -1e-5:
                v.co.z -= h / 2
    return _malha(('cap', r, h, seg), f)


def _m_cone(r1, r2, h, seg=48):
    def f(bm):
        bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=seg, radius1=r1, radius2=r2, depth=h)
    return _malha(('cone', r1, r2, h, seg), f)


def _m_toro(R_, r, seg=48, seg2=16):
    def f(bm):
        for i in range(seg):
            a = 2 * math.pi * i / seg
            for j in range(seg2):
                b = 2 * math.pi * j / seg2
                bm.verts.new(((R_ + r * math.cos(b)) * math.cos(a), (R_ + r * math.cos(b)) * math.sin(a), r * math.sin(b)))
        bm.verts.ensure_lookup_table()
        for i in range(seg):
            for j in range(seg2):
                a = i * seg2 + j; b2 = ((i + 1) % seg) * seg2 + j
                c = ((i + 1) % seg) * seg2 + (j + 1) % seg2; d = i * seg2 + (j + 1) % seg2
                bm.faces.new((bm.verts[a], bm.verts[b2], bm.verts[c], bm.verts[d]))
    return _malha(('toro', R_, r, seg, seg2), f)


def objeto(nome, me, material=None, pos=(0, 0, 0), rot=(0, 0, 0), esc=(1, 1, 1), pai=None):
    o = bpy.data.objects.new(nome, me)
    colecao().objects.link(o)
    o.location = pos
    o.rotation_euler = rot
    o.scale = esc if isinstance(esc, (tuple, list)) else (esc, esc, esc)
    if pai is not None:
        o.parent = pai
    if me is not None and material is not None:
        if len(o.material_slots) == 0:
            me.materials.append(None)
        o.material_slots[0].link = 'OBJECT'
        o.material_slots[0].material = material
    return o


def vazio(nome, pos=(0, 0, 0), rot=(0, 0, 0), pai=None, tam=0.2):
    o = bpy.data.objects.new(nome, None)
    o.empty_display_size = tam
    colecao().objects.link(o)
    o.location = pos
    o.rotation_euler = rot
    if pai is not None:
        o.parent = pai
    return o


def _bevel(o, w, seg=3, angulo=None, harden=True):
    m = o.modifiers.new('bev', 'BEVEL')
    m.width = w
    m.segments = seg
    m.profile = 0.5
    if angulo is not None:
        m.limit_method = 'ANGLE'
        m.angle_limit = math.radians(angulo)
    else:
        m.limit_method = 'NONE'
    m.harden_normals = harden
    return m


def caixa(nome, tam, material, pos=(0, 0, 0), rot=(0, 0, 0), raio=0.03, pai=None, seg=3):
    o = objeto(nome, _m_caixa(*tam), material, pos, rot, pai=pai)
    if raio > 0:
        _bevel(o, min(raio, min(tam) * 0.49), seg)
    return o


def bola(nome, r, material, pos=(0, 0, 0), esc=(1, 1, 1), pai=None, seg=48, rot=(0, 0, 0)):
    return objeto(nome, _m_esfera(r, seg, seg // 2), material, pos, rot, esc, pai)


def capsula(nome, r, h, material, pos=(0, 0, 0), rot=(0, 0, 0), pai=None, esc=(1, 1, 1)):
    return objeto(nome, _m_capsula(r, h), material, pos, rot, esc, pai)


def cil(nome, r, h, material, pos=(0, 0, 0), rot=(0, 0, 0), raio=0.02, pai=None, r2=None, seg=48, esc=(1, 1, 1)):
    o = objeto(nome, _m_cone(r, r if r2 is None else r2, h, seg), material, pos, rot, esc, pai)
    if raio > 0:
        _bevel(o, min(raio, h * 0.45, r * 0.45), 3, angulo=40)
    return o


def toro(nome, R_, r, material, pos=(0, 0, 0), rot=(0, 0, 0), pai=None, esc=(1, 1, 1)):
    return objeto(nome, _m_toro(R_, r), material, pos, rot, esc, pai)


def plano(nome, sx, sy, material, pos=(0, 0, 0), rot=(0, 0, 0), pai=None):
    def f(bm):
        bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=0.5)
        for v in bm.verts:
            v.co.x *= sx; v.co.y *= sy
    me = _malha(('plano', sx, sy), f, suave=False)
    return objeto(nome, me, material, pos, rot, pai=pai)


def barra(nome, comp, larg, esp, material, n=40, pos=(0, 0, 0), rot=(0, 0, 0), pai=None, bevel=0.0):
    """Barra ao longo de X com n segmentos (dobra bem com SIMPLE_DEFORM)."""
    vs, fs = [], []
    for i in range(n + 1):
        x = -comp / 2 + comp * i / n
        for y, z in ((-larg / 2, -esp / 2), (larg / 2, -esp / 2), (larg / 2, esp / 2), (-larg / 2, esp / 2)):
            vs.append((x, y, z))
    for i in range(n):
        a, b = i * 4, (i + 1) * 4
        for k in range(4):
            fs.append((a + k, a + (k + 1) % 4, b + (k + 1) % 4, b + k))
    fs.append((3, 2, 1, 0))
    fs.append((n * 4, n * 4 + 1, n * 4 + 2, n * 4 + 3))
    o = malha_livre(nome, vs, fs, material, pos, rot, pai)
    if bevel:
        _bevel(o, bevel, 2, angulo=50)
    return o


def malha_livre(nome, verts, faces, material, pos=(0, 0, 0), rot=(0, 0, 0), pai=None, suave=False):
    me = bpy.data.meshes.new(nome)
    me.from_pydata(verts, [], faces)
    me.update()
    if suave:
        me.shade_smooth()
    me.materials.append(None)
    return objeto(nome, me, material, pos, rot, pai=pai)


def tubo(nome, pontos, r, material, pai=None, suave=True, res=12, pos=(0, 0, 0)):
    """Curva com espessura (corda, cabo, fio). pontos: lista de (x,y,z) locais."""
    cu = bpy.data.curves.new(nome, 'CURVE')
    cu.dimensions = '3D'
    cu.bevel_depth = r
    cu.bevel_resolution = 4
    cu.resolution_u = res
    cu.use_fill_caps = True
    if suave:
        sp = cu.splines.new('BEZIER')
        sp.bezier_points.add(len(pontos) - 1)
        for bp, p in zip(sp.bezier_points, pontos):
            bp.co = p
            bp.handle_left_type = bp.handle_right_type = 'AUTO'
    else:
        sp = cu.splines.new('POLY')
        sp.points.add(len(pontos) - 1)
        for pt, p in zip(sp.points, pontos):
            pt.co = (*p, 1)
    o = bpy.data.objects.new(nome, cu)
    colecao().objects.link(o)
    o.location = pos
    if pai is not None:
        o.parent = pai
    cu.materials.append(material)
    return o


def subsurf(o, nivel=2, vista=1):
    m = o.modifiers.new('sub', 'SUBSURF')
    m.levels = vista
    m.render_levels = nivel
    return m


def array(o, n, desloc, rel=True):
    m = o.modifiers.new('arr', 'ARRAY')
    m.count = n
    if rel:
        m.use_relative_offset = True
        m.relative_offset_displace = desloc
    else:
        m.use_relative_offset = False
        m.use_constant_offset = True
        m.constant_offset_displace = desloc
    return m


def copia(o, nome, pos=None, rot=None, esc=None, pai='igual'):
    n = o.copy()
    n.name = nome
    colecao().objects.link(n)
    if pos is not None:
        n.location = pos
    if rot is not None:
        n.rotation_euler = rot
    if esc is not None:
        n.scale = esc if isinstance(esc, (tuple, list)) else (esc, esc, esc)
    if pai != 'igual':
        n.parent = pai
    return n


# ------------------------------------------------------------------ animação
def kf(o, path, val, t, interp='BEZIER', idx=-1, easing='AUTO'):
    """Keyframe em t segundos. interp: BEZIER, LINEAR, CONSTANT, BACK, BOUNCE, ELASTIC, SINE, EXPO..."""
    pe = bpy.context.preferences.edit
    pe.keyframe_new_interpolation_type = interp
    if idx >= 0:
        getattr(o, path)[idx] = val
    else:
        try:
            setattr(o, path, val)
        except TypeError:
            getattr(o, path)[:] = val
    o.keyframe_insert(path, index=idx, frame=t * FPS)
    # o Blender 5 não respeita a preferência de interpolação ao inserir por Python: define direto na chave
    idd = o.id_data
    try:
        full = path if o == idd else o.path_from_id(path)
    except Exception:
        full = path
    f = t * FPS
    for fc in fcurves(idd):
        if fc.data_path == full and (idx < 0 or fc.array_index == idx):
            for kp in fc.keyframe_points:
                if abs(kp.co.x - f) < 1e-3:
                    kp.interpolation = interp
                    if easing != 'AUTO' or interp in ('BACK', 'ELASTIC', 'BOUNCE'):
                        kp.easing = easing if easing != 'AUTO' else 'EASE_OUT'
                    if interp == 'BACK':
                        kp.back = 1.6


def keys(o, path, lista, interp='BEZIER', idx=-1):
    """lista de (t, valor) ou (t, valor, interp)."""
    for item in lista:
        t, v = item[0], item[1]
        kf(o, path, v, t, item[2] if len(item) > 2 else interp, idx)


def fcurves(o):
    ad = getattr(o, 'animation_data', None)
    if not ad or not ad.action:
        return []
    act = ad.action
    try:
        return list(act.fcurves)
    except AttributeError:
        from bpy_extras import anim_utils
        cb = anim_utils.action_get_channelbag_for_slot(act, ad.action_slot)
        return list(cb.fcurves) if cb else []


def ruido(o, path, forca=0.02, escala=25.0, fase=0.0, idxs=(0, 1, 2)):
    """Ruído suave (mão na câmera, respiração). Precisa existir ao menos um keyframe no path."""
    if not any(fc.data_path == path for fc in fcurves(o)):
        o.keyframe_insert(path, frame=0)
    for fc in fcurves(o):
        if fc.data_path == path and fc.array_index in idxs:
            m = fc.modifiers.new('NOISE')
            m.strength = forca
            m.scale = escala
            m.phase = fase + fc.array_index * 13.7


def visivel(o, intervalos, total):
    """Mostra o objeto (render) só dentro dos intervalos [(t0,t1), ...]."""
    pe = bpy.context.preferences.edit
    pe.keyframe_new_interpolation_type = 'CONSTANT'
    o.hide_render = True
    o.keyframe_insert('hide_render', frame=-1)
    for t0, t1 in intervalos:
        o.hide_render = False
        o.keyframe_insert('hide_render', frame=max(0, t0 * FPS - 0.5))
        o.hide_render = True
        o.keyframe_insert('hide_render', frame=t1 * FPS - 0.5)
    try:
        o.hide_viewport = False
    except Exception:
        pass


def hierarquia(o):
    yield o
    for c in o.children:
        yield from hierarquia(c)


# ------------------------------------------------------------------ bonecos
PELES = ['#F2C7A5', '#E8B48F', '#C98F65', '#9C6644', '#F5D3B8']
CABELOS = ['#3B2416', '#5A3A22', '#1E1A18', '#8C6239', '#B5B0A8', '#E3DCD2']


class Boneco:
    """Personagem de brinquedo (cabeça grande, olhos brilhantes, sobrancelhas grossas).

    pose(t, ...) grava keyframes. Ângulos em graus.
    """

    def __init__(s, nome, pos=(0, 0, 0), giro=0, pele='#F2C7A5', cabelo='#3B2416', roupa='#2B2B30', calca='#3A3F55',
                 sapato='#2A1E18', camisa='#F4F1EA', estilo_cabelo='curto', chapeu=None, barba=None, bigode=None,
                 gravata=None, escala=1.0, cor_chapeu='#1C1A1C', saia=None, bone=None, oculos=False, avental=None):
        s.nome = nome
        mp = mat(pele, 0.55, sss=0.25)
        mc = mat(cabelo, 0.6)
        mr = mat(roupa, 0.65)
        ml = mat(calca, 0.7)
        ms = mat(sapato, 0.45)
        mb = mat('#3A1712', 0.5)
        s.raiz = vazio(nome, pos, R(0, 0, giro))
        s.raiz.scale = (escala, escala, escala)
        # pernas
        s.pernas = []
        for lado, x in (('E', 0.12), ('D', -0.12)):
            pv = vazio(f'{nome}_perna{lado}', (x, 0, 0.44), pai=s.raiz)
            capsula(f'{nome}_coxa{lado}', 0.085, 0.27, ml, (0, 0, -0.2), pai=pv)
            caixa(f'{nome}_sapato{lado}', (0.15, 0.24, 0.1), ms, (0, -0.04, -0.4), raio=0.045, pai=pv)
            s.pernas.append(pv)
        # corpo
        s.corpo = vazio(f'{nome}_corpo', (0, 0, 0.42), pai=s.raiz)
        if saia:
            cil(f'{nome}_saia', 0.36, 0.5, mat(saia, 0.7), (0, 0, -0.05), r2=0.22, raio=0.05, pai=s.corpo)
        t = cil(f'{nome}_tronco', 0.25, 0.5, mr, (0, 0, 0.25), r2=0.21, raio=0.09, pai=s.corpo)
        bola(f'{nome}_ombros', 0.215, mr, (0, 0, 0.47), (1.0, 0.92, 0.55), pai=s.corpo)
        if avental:
            caixa(f'{nome}_avental', (0.34, 0.04, 0.42), mat(avental, 0.75), (0, -0.235, 0.2), raio=0.02, pai=s.corpo)
        if camisa:
            # gola em V
            malha_livre(f'{nome}_gola', [(-0.07, 0, 0.0), (0.07, 0, 0.0), (0, 0, -0.16)], [(0, 1, 2)], mat(camisa, 0.6),
                        (0, -0.205, 0.52), R(-8, 0, 0), pai=s.corpo)
        if gravata:
            for sx in (-1, 1):
                cil(f'{nome}_gravata{sx}', 0.035, 0.07, mat(gravata, 0.5), (sx * 0.035, -0.22, 0.48), R(0, 90 * sx, 0), r2=0.012,
                    raio=0.008, pai=s.corpo)
            bola(f'{nome}_no', 0.02, mat(gravata, 0.5), (0, -0.225, 0.48), pai=s.corpo)
        cil(f'{nome}_pescoco', 0.085, 0.1, mp, (0, 0, 0.55), raio=0.02, pai=s.corpo)
        # braços
        s.ombros, s.cotovelos, s.maos = [], [], []
        for lado, x in (('E', 0.27), ('D', -0.27)):
            ob = vazio(f'{nome}_ombro{lado}', (x, 0, 0.43), pai=s.corpo)
            ob.rotation_mode = 'YXZ'  # abre para fora mesmo com o braço erguido
            capsula(f'{nome}_braco{lado}', 0.068, 0.14, mr, (0, 0, -0.1), pai=ob)
            co = vazio(f'{nome}_cotovelo{lado}', (0, 0, -0.21), pai=ob)
            capsula(f'{nome}_antebraco{lado}', 0.062, 0.12, mr, (0, 0, -0.09), pai=co)
            mao = bola(f'{nome}_mao{lado}', 0.072, mp, (0, 0, -0.2), pai=co)
            s.ombros.append(ob); s.cotovelos.append(co); s.maos.append(mao)
        # cabeça
        s.cab = vazio(f'{nome}_cabeca', (0, 0, 0.6), pai=s.corpo)
        rc = 0.32
        s.rc = rc
        hc = (0, 0, 0.3)
        s.cranio = bola(f'{nome}_cranio', rc, mp, hc, (1.0, 0.96, 0.98), pai=s.cab)
        for sx in (-1, 1):
            bola(f'{nome}_orelha{sx}', 0.065, mp, (sx * 0.31, 0.02, 0.3), (0.6, 1, 1), pai=s.cab)

        def sup(x, z, dy=0.0):
            yy = -math.sqrt(max(rc * rc - x * x - z * z, 0.0)) * 0.96 + dy
            return (x, yy, 0.3 + z)

        s._sup = sup
        # olhos
        s.olhos = []
        mbr = mat('#FBFAF7', 0.25)
        mir = mat('#4A2C1A', 0.3)
        mpu = mat('#0B0807', 0.2)
        mbri = mat('#FFFFFF', 0.1, emit=2.0)
        for sx in (-1, 1):
            ov = vazio(f'{nome}_olho{sx}', sup(sx * 0.115, 0.04, 0.035), pai=s.cab)
            bola(f'{nome}_esclera{sx}', 0.072, mbr, (0, 0, 0), (1, 0.6, 1.08), pai=ov)
            bola(f'{nome}_iris{sx}', 0.046, mir, (0, -0.032, -0.004), (1, 0.4, 1.05), pai=ov)
            bola(f'{nome}_pupila{sx}', 0.026, mpu, (0, -0.049, -0.004), (1, 0.35, 1.05), pai=ov, seg=24)
            bola(f'{nome}_brilho{sx}', 0.011, mbri, (0.016 * -sx, -0.058, 0.02), pai=ov, seg=16)
            s.olhos.append(ov)
        # sobrancelhas
        s.sobr = []
        for sx in (-1, 1):
            sv = vazio(f'{nome}_sobr{sx}', sup(sx * 0.12, 0.155, 0.02), pai=s.cab)
            caixa(f'{nome}_sobrm{sx}', (0.13, 0.04, 0.042), mc if cabelo else mat('#3B2416'), raio=0.018, pai=sv)
            s.sobr.append(sv)
        # nariz
        bola(f'{nome}_nariz', 0.058, mat(pele, 0.5, sss=0.25), sup(0, -0.055, -0.005), (1, 0.85, 0.9), pai=s.cab)
        # boca: cavidade escura (escala anima) + sorriso (arco)
        s.boca = vazio(f'{nome}_bocav', sup(0, -0.155, 0.012), R(-25, 0, 0), pai=s.cab)
        bola(f'{nome}_boca', 0.06, mb, (0, 0, 0), (1, 0.35, 1), pai=s.boca)
        bola(f'{nome}_lingua', 0.03, mat('#C0545A', 0.5), (0, -0.004, -0.02), (1.1, 0.4, 0.6), pai=s.boca)
        s.sorriso = vazio(f'{nome}_sorrisov', sup(0, -0.14, 0.004), R(-22, 0, 0), pai=s.cab)
        pts = [(math.sin(a) * 0.075, 0, -math.cos(a) * 0.05 + 0.02) for a in [i * math.pi / 8 - math.pi / 2 for i in range(9)]]
        pts = [(x, 0, z) for x, _, z in pts]
        tubo(f'{nome}_arco', pts, 0.013, mb, pai=s.sorriso)
        # cabelo
        if estilo_cabelo and estilo_cabelo != 'careca':
            s._cabelo(estilo_cabelo, mc, rc)
        if barba:
            s._barba(mat(barba, 0.7), rc)
        if bigode:
            for sx in (-1, 1):
                bola(f'{nome}_bigode{sx}', 0.06, mat(bigode, 0.7), sup(sx * 0.05, -0.105, 0.0), (1.2, 0.55, 0.45),
                     rot=R(0, sx * 18, 0), pai=s.cab)
        if oculos:
            mo = mat('#151515', 0.3)
            for sx in (-1, 1):
                p = sup(sx * 0.115, 0.04, -0.03)
                toro(f'{nome}_lente{sx}', 0.085, 0.012, mo, p, R(90, 0, 0), pai=s.cab)
            cil(f'{nome}_ponte', 0.01, 0.06, mo, sup(0, 0.05, -0.04), R(0, 90, 0), raio=0, pai=s.cab)
        s.chapeu = None
        if chapeu == 'cartola':
            s.chapeu = vazio(f'{nome}_chapeuv', (0, 0, 0.3 + rc * 0.82), R(-6, 0, 0), pai=s.cab)
            mh = mat(cor_chapeu, 0.45, coat=0.2)
            cil(f'{nome}_aba', 0.36, 0.03, mh, (0, 0, 0.0), raio=0.012, pai=s.chapeu)
            cil(f'{nome}_copa', 0.215, 0.4, mh, (0, 0, 0.2), r2=0.23, raio=0.03, pai=s.chapeu)
            cil(f'{nome}_fita', 0.219, 0.07, mat('#4A3A35', 0.6), (0, 0, 0.06), raio=0.01, pai=s.chapeu)
        elif chapeu == 'boina' or bone:
            s.chapeu = vazio(f'{nome}_chapeuv', (0, 0, 0.3 + rc * 0.7), R(-10, 0, 0), pai=s.cab)
            mh = mat(bone or cor_chapeu, 0.7)
            bola(f'{nome}_boina', rc * 1.04, mh, (0, 0.02, 0.0), (1.02, 1.05, 0.5), pai=s.chapeu)
            cil(f'{nome}_pala', 0.16, 0.025, mh, (0, -0.3, -0.03), esc=(1.3, 1.0, 1.0), raio=0.01, pai=s.chapeu)
        elif chapeu == 'touca':
            s.chapeu = vazio(f'{nome}_chapeuv', (0, 0, 0.3), R(0, 0, 0), pai=s.cab)
            mh = mat(cor_chapeu, 0.7)
            bola(f'{nome}_touca', rc * 1.08, mh, (0, 0.05, 0.08), (1.0, 1.0, 0.9), pai=s.chapeu)
            toro(f'{nome}_fitat', rc * 0.98, 0.03, mat('#E9D9C4', 0.6), (0, -0.05, 0.02), R(70, 0, 0), pai=s.chapeu)
        s.expr = {}
        s.pose(0)

    def _cabelo(s, estilo, mc, rc):
        def f(bm):
            bmesh.ops.create_uvsphere(bm, u_segments=48, v_segments=24, radius=rc * 1.045)
            geom = bm.verts[:] + bm.edges[:] + bm.faces[:]
            no = Vector((0, 0.5, 1)).normalized() if estilo == 'curto' else Vector((0, 0.3, 1)).normalized()
            bmesh.ops.bisect_plane(bm, geom=geom, plane_co=(0, 0, 0.06), plane_no=no, clear_inner=True)
        me = _malha(('cabelo', estilo, rc), f)
        o = objeto(f'{s.nome}_cabelo', me, mc, (0, 0.012, 0.3), pai=s.cab)
        so = o.modifiers.new('sol', 'SOLIDIFY'); so.thickness = 0.03; so.offset = 1.0
        if estilo == 'topete':
            bola(f'{s.nome}_topete', 0.12, mc, (0.05, -0.2, 0.3 + 0.25), (1.3, 0.8, 0.6), pai=s.cab)

    def _barba(s, mb, rc):
        def f(bm):
            bmesh.ops.create_uvsphere(bm, u_segments=48, v_segments=24, radius=rc * 1.04)
            fora = [v for v in bm.verts
                    if not (v.co.y < 0.08 and v.co.z < -0.215 + 0.235 * (abs(v.co.x) / rc) ** 2)]
            bmesh.ops.delete(bm, geom=fora, context='VERTS')
        me = _malha(('barba2', rc), f)
        o = objeto(f'{s.nome}_barba', me, mb, (0, -0.004, 0.3), esc=(1, 1, 1.08), pai=s.cab)
        so = o.modifiers.new('sol', 'SOLIDIFY'); so.thickness = 0.04; so.offset = 1.0
        subsurf(o, 1, 1)
        bola(f'{s.nome}_queixo', 0.11, mb, (0, -0.17, 0.3 - 0.3), (1.2, 0.85, 0.8), pai=s.cab)

    BOCAS = {
        'fechada': ((0.9, 0.35, 0.18), 0), 'sorriso': ((0.0, 0.0, 0.0), 1), 'o': ((0.6, 0.4, 0.75), 0),
        'aberta': ((1.15, 0.4, 0.8), 0), 'grito': ((1.25, 0.4, 1.25), 0), 'riso': ((1.2, 0.4, 0.7), 1),
        'fala': ((0.9, 0.4, 0.5), 0), 'triste': ((0.8, 0.35, 0.15), 0),
    }
    OLHOS = {'normal': (1, 1, 1), 'fechado': (1.05, 1, 0.1), 'arregalado': (1.25, 1, 1.3), 'feliz': (1.05, 1, 0.42),
             'meio': (1, 1, 0.6)}
    SOBR = {  # (dz, rot_y para o lado +x) por expressão
        'normal': (0.0, 0.0), 'surpresa': (0.045, 0.0), 'brava': (-0.02, -18.0), 'triste': (0.015, 16.0),
        'alegre': (0.025, 4.0),
    }

    def pose(s, t, corpo=None, cabeca=None, bracoE=None, bracoD=None, cotE=None, cotD=None, pernaE=None, pernaD=None,
             boca=None, olhos=None, sobr=None, olhar=None, y=None, pos=None, giro=None, interp='BEZIER'):
        """Ângulos (graus). bracoX = (frente, abrir, torcer); corpo/cabeca = (x, y, z); cotX = flexão.
        olhar = (dx, dz) em graus. pos = (x,y,z) da raiz; y = altura extra (pulo)."""
        if corpo is not None:
            kf(s.corpo, 'rotation_euler', R(*corpo), t, interp)
        if cabeca is not None:
            kf(s.cab, 'rotation_euler', R(*cabeca), t, interp)
        for ob, val, lado in ((s.ombros[0], bracoE, 1), (s.ombros[1], bracoD, -1)):
            if val is not None:
                fr, ab, tw = (list(val) + [0, 0, 0])[:3]
                kf(ob, 'rotation_euler', R(-fr, -ab * lado, tw * lado), t, interp)
        for co, val in ((s.cotovelos[0], cotE), (s.cotovelos[1], cotD)):
            if val is not None:
                kf(co, 'rotation_euler', R(-val, 0, 0), t, interp)
        for pv, val in ((s.pernas[0], pernaE), (s.pernas[1], pernaD)):
            if val is not None:
                kf(pv, 'rotation_euler', R(-val, 0, 0), t, interp)
        if boca is not None:
            if isinstance(boca, str):
                esc, sorr = s.BOCAS[boca]
            else:
                esc, sorr = (0.9 + boca * 0.3, 0.4, 0.18 + boca * 1.0), 0
            kf(s.boca, 'scale', esc, t, interp)
            kf(s.sorriso, 'scale', (sorr, sorr, sorr) if sorr else (0.001, 0.001, 0.001), t, 'CONSTANT' if interp != 'LINEAR' else interp)
        if olhos is not None:
            e = s.OLHOS[olhos]
            for ov in s.olhos:
                kf(ov, 'scale', e, t, interp)
        if olhar is not None:
            for ov in s.olhos:
                kf(ov, 'rotation_euler', R(-olhar[1], 0, olhar[0]), t, interp)
        if sobr is not None:
            dz, ry = s.SOBR[sobr]
            for sv, sx in zip(s.sobr, (-1, 1)):
                base = s._sup(sx * 0.12, 0.155, 0.02)
                kf(sv, 'location', (base[0], base[1], base[2] + dz), t, interp)
                kf(sv, 'rotation_euler', R(0, ry * sx, 0), t, interp)
        if pos is not None:
            kf(s.raiz, 'location', pos, t, interp)
        if y is not None:
            kf(s.raiz, 'location', y, t, interp, idx=2)
        if giro is not None:
            kf(s.raiz, 'rotation_euler', math.radians(giro), t, interp, idx=2)
        if t == 0 and not s.expr:
            s.expr = {'ok': 1}

    def piscar(s, tempos):
        for t in tempos:
            for ov in s.olhos:
                kf(ov, 'scale', (1, 1, 1), t - 0.07)
                kf(ov, 'scale', (1.05, 1, 0.08), t)
                kf(ov, 'scale', (1, 1, 1), t + 0.09)

    def falar(s, t0, t1, ritmo=0.13, abertura=0.6):
        """Mexe a boca entre t0 e t1."""
        t = t0
        i = 0
        rnd = random.Random(semente(s.nome) & 0xffff)
        while t < t1:
            a = abertura * (0.5 + 0.5 * rnd.random()) if i % 2 == 0 else 0.05
            kf(s.boca, 'scale', (0.9 + a * 0.3, 0.4, 0.18 + a * 1.0), t)
            t += ritmo * (0.8 + 0.4 * rnd.random())
            i += 1
        kf(s.boca, 'scale', s.BOCAS['fechada'][0], t1 + 0.05)

    def respirar(s, t0, t1, amp=1.5, per=2.6):
        t = t0
        k = 0
        while t <= t1:
            kf(s.corpo, 'rotation_euler', math.radians(amp if k % 2 else -amp * 0.3), t, idx=0)
            t += per / 2
            k += 1


def peao(nome, pos, giro=0, corpo='#3B2A22', cabeca='#EBD9C0', chapeu=None, saia=False, escala=1.0, rnd=None,
         cor_chapeu='#1A1717'):
    """Boneco de plateia (estilo pino de madeira) com olhinhos."""
    raiz = vazio(nome, pos, R(0, 0, giro))
    raiz.scale = (escala, escala, escala)
    mc = mat(corpo, 0.6)
    if saia:
        cil(nome + '_s', 0.3, 0.62, mc, (0, 0, 0.31), r2=0.14, raio=0.06, pai=raiz)
    else:
        cil(nome + '_c', 0.2, 0.62, mc, (0, 0, 0.31), r2=0.15, raio=0.07, pai=raiz)
    bola(nome + '_o', 0.17, mc, (0, 0, 0.62), (1, 0.9, 0.62), pai=raiz, seg=32)
    cab = vazio(nome + '_cv', (0, 0, 0.66), pai=raiz)
    bola(nome + '_h', 0.155, mat(cabeca, 0.55, sss=0.15), (0, 0, 0.17), pai=cab, seg=32)
    mo = mat('#120D0B', 0.3)
    for sx in (-1, 1):
        bola(nome + f'_e{sx}', 0.019, mo, (sx * 0.055, -0.138, 0.19), (1, 0.5, 1.2), pai=cab, seg=12)
    ch = None
    if chapeu == 'cartola':
        mh = mat(cor_chapeu, 0.45)
        ch = vazio(nome + '_ch', (0, 0, 0.29), pai=cab)
        cil(nome + '_a', 0.18, 0.02, mh, (0, 0, 0), raio=0.008, pai=ch)
        cil(nome + '_k', 0.11, 0.22, mh, (0, 0, 0.11), raio=0.02, pai=ch)
    elif chapeu == 'touca':
        bola(nome + '_t', 0.165, mat(cor_chapeu, 0.7), (0, 0.03, 0.21), (1, 1, 0.85), pai=cab, seg=32)
    elif chapeu == 'boina':
        bola(nome + '_b', 0.16, mat(cor_chapeu, 0.7), (0, 0.0, 0.27), (1.05, 1.05, 0.45), pai=cab, seg=32)
    return raiz, cab, ch


# ------------------------------------------------------------------ luz, mundo, câmera, render
def _mirar(o, alvo):
    d = Vector(alvo) - Vector(o.location)
    o.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()


def luz_area(nome, pos, alvo, energia, tam=2.0, cor='#FFF4E5', forma='DISK', tam_y=None, sombra_suave=True):
    ld = bpy.data.lights.new(nome, 'AREA')
    ld.energy = energia
    ld.color = hx(cor)
    ld.shape = forma
    ld.size = tam
    if tam_y:
        ld.size_y = tam_y
    o = bpy.data.objects.new(nome, ld)
    colecao().objects.link(o)
    o.location = pos
    _mirar(o, alvo)
    return o


def luz_ponto(nome, pos, energia, cor='#FFE2B8', raio=0.2):
    ld = bpy.data.lights.new(nome, 'POINT')
    ld.energy = energia
    ld.color = hx(cor)
    ld.shadow_soft_size = raio
    o = bpy.data.objects.new(nome, ld)
    colecao().objects.link(o)
    o.location = pos
    return o


def luz_spot(nome, pos, alvo, energia, angulo=40, cor='#FFE2B8', raio=0.3, blend=0.6):
    ld = bpy.data.lights.new(nome, 'SPOT')
    ld.energy = energia
    ld.color = hx(cor)
    ld.spot_size = math.radians(angulo)
    ld.spot_blend = blend
    ld.shadow_soft_size = raio
    o = bpy.data.objects.new(nome, ld)
    colecao().objects.link(o)
    o.location = pos
    _mirar(o, alvo)
    return o


def sol(nome, rot, energia=3.0, cor='#FFE9CC', angulo=4.0):
    ld = bpy.data.lights.new(nome, 'SUN')
    ld.energy = energia
    ld.color = hx(cor)
    ld.angle = math.radians(angulo)
    o = bpy.data.objects.new(nome, ld)
    colecao().objects.link(o)
    o.rotation_euler = R(*rot)
    return o


HDRI_DIR = os.path.join(os.path.dirname(bpy.app.binary_path), '%d.%d' % bpy.app.version[:2], 'datafiles', 'studiolights', 'world')


def mundo(hdri='interior', forca=0.5, cor_fundo=None, forca_fundo=1.0, giro=0.0):
    """Ilumina com HDRI do Blender; a câmera pode ver uma cor lisa (cor_fundo)."""
    w = bpy.data.worlds.new('mundo')
    bpy.context.scene.world = w
    try:
        w.use_nodes = True
    except Exception:
        pass
    nt = w.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new('ShaderNodeOutputWorld')
    bg = nt.nodes.new('ShaderNodeBackground')
    env = nt.nodes.new('ShaderNodeTexEnvironment')
    env.image = bpy.data.images.load(f'{HDRI_DIR}\\{hdri}.exr')
    tc = nt.nodes.new('ShaderNodeTexCoord')
    mp = nt.nodes.new('ShaderNodeMapping')
    mp.inputs['Rotation'].default_value = R(0, 0, giro)
    nt.links.new(tc.outputs['Generated'], mp.inputs['Vector'])
    nt.links.new(mp.outputs['Vector'], env.inputs['Vector'])
    nt.links.new(env.outputs['Color'], bg.inputs['Color'])
    bg.inputs['Strength'].default_value = forca
    if cor_fundo:
        bg2 = nt.nodes.new('ShaderNodeBackground')
        bg2.inputs['Color'].default_value = (*hx(cor_fundo), 1)
        bg2.inputs['Strength'].default_value = forca_fundo
        lp = nt.nodes.new('ShaderNodeLightPath')
        mx = nt.nodes.new('ShaderNodeMixShader')
        nt.links.new(lp.outputs['Is Camera Ray'], mx.inputs['Fac'])
        nt.links.new(bg.outputs['Background'], mx.inputs[1])
        nt.links.new(bg2.outputs['Background'], mx.inputs[2])
        nt.links.new(mx.outputs['Shader'], out.inputs['Surface'])
        return w, bg, bg2
    nt.links.new(bg.outputs['Background'], out.inputs['Surface'])
    return w, bg, None


class Cam:
    """Câmera com alvo (Track To) e foco separado; keyframes por tempo."""

    def __init__(s, nome, lente=35.0, fstop=2.2):
        cd = bpy.data.cameras.new(nome)
        cd.lens = lente
        cd.sensor_fit = 'HORIZONTAL'
        cd.sensor_width = 24.0
        cd.clip_start = 0.05
        cd.clip_end = 600.0
        cd.dof.use_dof = True
        cd.dof.aperture_fstop = fstop
        cd.dof.aperture_blades = 7
        s.o = bpy.data.objects.new(nome, cd)
        colecao().objects.link(s.o)
        s.alvo = vazio(nome + '_alvo')
        s.foco = vazio(nome + '_foco')
        c = s.o.constraints.new('TRACK_TO')
        c.target = s.alvo
        c.track_axis = 'TRACK_NEGATIVE_Z'
        c.up_axis = 'UP_Y'
        cd.dof.focus_object = s.foco
        s.cd = cd

    def chave(s, t, pos=None, alvo=None, foco='alvo', lente=None, fstop=None, interp='BEZIER'):
        if pos is not None:
            kf(s.o, 'location', pos, t, interp)
        if alvo is not None:
            kf(s.alvo, 'location', alvo, t, interp)
        if foco == 'alvo' and alvo is not None:
            kf(s.foco, 'location', alvo, t, interp)
        elif foco not in (None, 'alvo'):
            kf(s.foco, 'location', foco, t, interp)
        if lente is not None:
            kf(s.cd, 'lens', lente, t, interp)
        if fstop is not None:
            kf(s.cd.dof, 'aperture_fstop', fstop, t, interp)
        return s

    def mao(s, forca=0.012, escala=30.0):
        ruido(s.o, 'location', forca, escala, fase=semente(s.o.name) % 100)
        ruido(s.alvo, 'location', forca * 0.6, escala * 1.3, fase=semente(s.o.name) % 77)
        return s


def corte(t, cam):
    """Troca para a câmera cam no tempo t (marcador da timeline)."""
    sc = bpy.context.scene
    m = sc.timeline_markers.new(f'c{len(sc.timeline_markers)}', frame=int(round(t * FPS)))
    m.camera = cam.o if isinstance(cam, Cam) else cam
    if sc.camera is None:
        sc.camera = m.camera


def config_render(motor='CYCLES', amostras=48, res=(1080, 1920), pct=100, saida='//render/f_', formato='JPEG'):
    sc = bpy.context.scene
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.render.resolution_percentage = pct
    sc.render.fps = FPS
    sc.render.film_transparent = False
    sc.render.use_motion_blur = False
    if motor == 'CYCLES':
        sc.render.engine = 'CYCLES'
        try:
            p = bpy.context.preferences.addons['cycles'].preferences
            p.compute_device_type = 'OPTIX'
            try:
                p.refresh_devices()
            except Exception:
                p.get_devices()
            for d in p.devices:
                d.use = d.type == 'OPTIX'
            sc.cycles.device = 'GPU'
        except Exception as e:
            print('GPU?', e)
        sc.cycles.samples = amostras
        sc.cycles.use_adaptive_sampling = True
        sc.cycles.adaptive_threshold = 0.03
        sc.cycles.use_denoising = True
        try:
            sc.cycles.denoiser = 'OPTIX'
        except Exception:
            pass
        sc.cycles.max_bounces = 6
        sc.cycles.diffuse_bounces = 3
        sc.cycles.glossy_bounces = 3
        sc.cycles.transmission_bounces = 6
        sc.cycles.transparent_max_bounces = 8
        sc.cycles.caustics_reflective = False
        sc.cycles.caustics_refractive = False
        sc.cycles.blur_glossy = 1.0
        sc.render.use_persistent_data = True
    else:
        for nome in ('BLENDER_EEVEE', 'BLENDER_EEVEE_NEXT'):
            try:
                sc.render.engine = nome
                break
            except Exception:
                continue
        ee = sc.eevee
        ee.taa_render_samples = amostras
        for attr, v in (('use_raytracing', True), ('use_shadows', True), ('shadow_ray_count', 2),
                        ('shadow_step_count', 8), ('use_volumetric_shadows', False), ('fast_gi_method', 'GLOBAL_ILLUMINATION')):
            try:
                setattr(ee, attr, v)
            except Exception:
                pass
    vs = sc.view_settings
    try:
        vs.view_transform = 'AgX'
    except Exception:
        pass
    for look in ('AgX - Medium High Contrast', 'Medium High Contrast', 'AgX - Punchy', 'Punchy'):
        try:
            vs.look = look
            break
        except Exception:
            continue
    vs.exposure = 0.0
    sc.render.filepath = saida
    if formato == 'JPEG':
        sc.render.image_settings.file_format = 'JPEG'
        sc.render.image_settings.quality = 94
    else:
        sc.render.image_settings.file_format = 'PNG'
        sc.render.image_settings.color_depth = '8'
        sc.render.image_settings.compression = 15
    sc.render.use_overwrite = False
    sc.render.use_placeholder = True


def na_tela(objs, t0, t1, passo=1):
    """Posição (0..1, origem no topo) de cada objeto na câmera ativa, quadro a quadro de t0 a t1."""
    from bpy_extras.object_utils import world_to_camera_view
    sc = bpy.context.scene
    dg = bpy.context.evaluated_depsgraph_get()
    res = {}
    f0, f1 = int(round(t0 * FPS)), int(round(t1 * FPS))
    for f in range(f0, f1 + 1, passo):
        sc.frame_set(f)
        cam = sc.camera
        for nome, o in objs.items():
            p = o.matrix_world.translation
            v = world_to_camera_view(sc, cam, p)
            res.setdefault(nome, []).append([f, round(v.x, 4), round(1 - v.y, 4), round(v.z, 3)])
    return res
