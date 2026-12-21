"""Cenas prontas (uma função por procedimento). Cada função monta a cena inteira com o kit
odonto.py, anima tudo em segundos e devolve:
  {'dur': s, 'eventos': [{'t': s, 'som': nome, 'dur': s?}], 'rotulos': [{'t0', 't1', 'texto', 'sub'?}]}
Os eventos viram efeitos sonoros e os rótulos viram os textos da montagem (tools/fazer_odonto.py).
Para um procedimento novo: copie a função mais parecida, troque modelos e tempos, registre em CENAS.
"""
import math
from odonto import *


def _alveolo(dente_obj, alvos, folga=0.006):
    """Cava o lugar do dente no osso/gengiva com uma folga fininha em volta (o ligamento da raiz).
    O molde é uma CÓPIA do dente inteiro, inflada 'folga'. Nunca use o próprio dente como molde: depois do corte
    (secao) ele vira meio dente, a fatia da frente do osso deixa de ser cavada e a face do osso fica colada na face da
    dentina; as duas brigam e a raiz pisca em listras claras e escuras (16/12, dentes vizinhos)."""
    molde = bpy.data.objects.new('molde_' + dente_obj.name, dente_obj.data.copy())
    colecao().objects.link(molde)
    molde.matrix_world = dente_obj.matrix_world.copy()
    molde.data.materials.clear()
    dp = molde.modifiers.new('folga', 'DISPLACE'); dp.direction = 'NORMAL'; dp.mid_level = 0.0; dp.strength = folga
    molde.hide_render = True; molde.display_type = 'WIRE'
    for o in alvos:
        b = o.modifiers.new('alv_' + dente_obj.name, 'BOOLEAN'); b.operation = 'DIFFERENCE'; b.object = molde
        try:
            b.solver = 'MANIFOLD'
        except Exception:
            b.solver = 'EXACT'
    return molde


def _escondido(o, ate, z_fora=9.0):
    """Deixa o objeto lá em cima (fora do quadro) até 'ate'; dali ele desce até a próxima chave (BEZIER).
    Receita: chave logo acima da borda do quadro (~2,4–3,2, ainda fora) ~0,5 s depois, REPETIDA 0,05 s depois (para a
    peça parar ali e não trazer a velocidade do trecho invisível), e então a chave final com tempo para andar no máximo
    0,12 por quadro à vista. Saída: o mesmo ao contrário. checar_cena confere."""
    kf(o, 'location', (o.location.x, o.location.y, z_fora), 0.0, 'CONSTANT')
    kf(o, 'location', (o.location.x, o.location.y, z_fora), ate, 'BEZIER')


def _furo(nome, raio, alvos):
    """Cilindro que cava os alvos (boolean) acompanhando a ponta da broca. Devolve o cortador (anime location.z = ponta)."""
    c = cil(nome, raio, 3.0, None, pos=(0, 0, 5.0), raio=0, seg=48)
    c.hide_render = True; c.display_type = 'WIRE'
    for o in alvos:
        b = o.modifiers.new(nome, 'BOOLEAN'); b.operation = 'DIFFERENCE'; b.object = c
        try:
            b.solver = 'MANIFOLD'
        except Exception:
            b.solver = 'EXACT'
    return c


def _furo_segue(furo, ferramenta, t0, t1, folga=0.0317):   # número 'quebrado': fundo nunca cai exato em z=0 (topo do osso), o que fazia o booleano falhar num quadro
    """O fundo do furo copia a ponta da ferramenta quadro a quadro (folga abaixo dela) e só aprofunda, nunca volta.
    Assim a ponta girando nunca toca osso/gengiva ainda não cavados, qualquer que seja a curva da descida."""
    fz = next((fc for fc in fcurves(ferramenta) if fc.data_path == 'location' and fc.array_index == 2), None)
    fundo = 99.0
    for f in range(int(t0 * FPS), int(t1 * FPS) + 1):
        fundo = min(fundo, fz.evaluate(f) - folga)
        kf(furo, 'location', (0, 0, fundo + 1.5), f / FPS, 'LINEAR')


def _ponta(c, z, t, interp='BEZIER'):
    """Põe a base do cortador (cilindro de 3 de altura) em z no tempo t."""
    kf(c, 'location', (0, 0, z + 1.5), t, interp)


def _abrir_corte(cortadores, t0, t1, de=3.0, ate=0.0, passo=0.01):
    """Desliza os cortadores da seção (normal -Y): pos 3 = fechado (nada cortado), 0 = aberto ao meio.
    Cada grupo de camadas recomeça o passo (cortadores com o atributo 'camada')."""
    for c in cortadores:
        i = c.get('camada', 0)
        for t, p in ((t0, de), (t1, ate)):
            kf(c, 'location', (0, -(p + 10 + passo * i), 0), t, 'BEZIER')


def implante_unitario(dur=32.0):
    ev, rot = [], []
    estudio()
    luzes_estudio((0, 0, 0.2))
    osso, gen = bloco_osso(larg=3.7, prof=1.7, alt=2.3)
    dentes = []
    for x, tp in ((-1.1, 'premolar'), (1.2, 'molar')):
        d = dente(f'viz_{tp}', tp, pos=(x, 0, 0.12))
        den, pol = camadas(d)
        _alveolo(d, [osso, gen])
        dentes.append((d, den, pol, tp))
    # cutaway: corte PARADO desde o início + metade da frente em peças rígidas que caem para revelar o interior
    # recuos = o mesmo passo de cada camada no secao() abaixo (gengiva 0, osso 0,01): a metade da frente encosta na de
    # trás sem sobrar fatia dupla (fatia dupla = faces coladas por fora do bloco)
    frente = metade_da_frente([gen, osso] + [d for d, *_ in dentes], normal=(0, -1, 0), pos=0.0, recuos=[0, 0.01, 0, 0])
    secao([gen, osso], normal=(0, -1, 0), pos=0.0)
    for d, den, pol, tp in dentes:
        secao([d, den, pol], normal=(0, -1, 0), pos=0.0, nome='corte_' + tp)
    # furo maior que a rosca do implante (0,21) e que a broca (0,20): nada de superfície coincidindo (pisca nas bordas)
    furo = _furo('furo', 0.21 + FOLGA_FURO, [gen, osso])
    _ponta(furo, 3.0, 0.0)

    # 0–3,5 s: o espaço do dente perdido + scanner (planejamento)
    rot.append(dict(t0=0.5, t1=3.2, texto='IMPLANTE DENTÁRIO', sub='do osso à coroa'))
    ev += [dict(t=0.25, som='impacto'), dict(t=1.0, som='scan', dur=2.2)]
    anel_scan('scan', 0.55, 1.4, 0.28, 1.0, 3.0)    # raio 0,55 e para acima da gengiva: longe dos vizinhos (x≥0,64) e sem entrar no bloco
    fant = implante('fantasma', material=m_holo(), pos=(0, 0, 0.02))   # z 0 colava o topo dele no topo do osso
    for o in fant.children_recursive:              # holograma não acende os dentes do lado
        if o.type == 'MESH':
            so_camera(o)
    kf(fant, 'scale', (0, 0, 0), 2.0, 'BEZIER'); kf(fant, 'scale', (1, 1, 1), 2.6, 'BACK')
    kf(fant, 'scale', (1, 1, 1), 5.6, 'BEZIER'); kf(fant, 'scale', (0, 0, 0), 6.1, 'BEZIER')

    # 3,5–6 s: corte abre (vemos o osso por dentro)
    rot.append(dict(t0=3.6, t1=6.0, texto='Planejamento 3D'))
    ev.append(dict(t=3.5, som='whoosh'))
    kf(frente, 'location', (0, 0, 0), 3.5, 'BEZIER')
    kf(frente, 'location', (0, -0.6, -4.2), 5.4, 'BEZIER')       # cai devagar (≤0,12 por quadro) e sai por baixo
    kf(frente, 'location', (0, -0.6, -4.2), 5.45, 'BEZIER'); kf(frente, 'location', (0, -0.6, -30), 6.5, 'BEZIER')

    # 6–11 s: broca perfura (o furo acompanha a ponta)
    rot.append(dict(t0=6.2, t1=10.8, texto='Perfuração guiada'))
    br = broca('broca', comp=1.3, diam=0.40, pos=(0, 0, 0.95))
    materializar(br, [(5.4, 0.0), (6.0, 1.0), (10.4, 1.0), (10.9, 0.0)])   # surge e some no lugar (sem cruzar a tela)
    kf(br, 'location', (0, 0, 0.95), 5.4, 'BEZIER'); kf(br, 'location', (0, 0, 0.35), 6.6, 'BEZIER')
    # fundo: mais fundo que a ponta arredondada do implante (-1,08) com folga, senão ela gira dentro do osso
    kf(br, 'location', (0, 0, -1.12), 9.6, 'LINEAR'); kf(br, 'location', (0, 0, -1.12), 9.8, 'BEZIER')
    kf(br, 'location', (0, 0, 0.3), 10.9, 'BEZIER')
    girar(br, 5.9, 10.9, -4.1)          # 10°/quadro
    _furo_segue(furo, br, 5.4, 10.0)      # fundo do furo sempre 0,03 abaixo da ponta da broca
    ev += [dict(t=5.4, som='whoosh'), dict(t=6.5, som='broca', dur=3.4)]

    # 11–17 s: implante entra girando
    rot.append(dict(t0=11.2, t1=16.8, texto='Implante de titânio'))
    imp = implante('implante', pos=(0, 0, 0.8))
    materializar(imp, [(11.0, 0.0), (11.5, 1.0)])     # só depois que a broca sumiu (10,9)
    kf(imp, 'location', (0, 0, 0.8), 11.0, 'BEZIER'); kf(imp, 'location', (0, 0, 0.55), 11.8, 'BEZIER')
    imp.location.z = 0.55
    parafusar(imp, 0.55, 0.02, 11.8, 16.4, voltas=6)
    ev += [dict(t=10.8, som='whoosh'), dict(t=11.8, som='rosca', dur=4.6), dict(t=16.45, som='clique')]

    # 17–20 s: osseointegração (o osso "abraça" o implante)
    rot.append(dict(t0=17.0, t1=20.0, texto='Osseointegração'))
    aura = cil('osseo', 0.232, 1.06, m_holo('#7CF2FF', 2.2, 'osseo'), pos=(0, 0, -0.52), raio=0, seg=64)
    aura.visible_shadow = False
    for t, e in ((16.8, 0.0), (17.4, 1.0), (18.4, 1.12), (19.6, 1.0), (20.0, 0.0)):
        kf(aura, 'scale', (e, e, 1.0 if e else 0.0), t, 'BEZIER')
    ev.append(dict(t=17.0, som='brilho', dur=2.8))

    # 20–24 s: pilar
    pl = pilar('pilar', pos=(0, 0, 0.6))
    materializar(pl, [(19.8, 0.0), (20.5, 1.0)])
    # base do pilar logo acima da plataforma do implante (z 0,02): ele gira e não pode entrar no implante
    kf(pl, 'location', (0, 0, 0.6), 19.8, 'BEZIER'); kf(pl, 'location', (0, 0, 0.02 + 0.007 + 0.004 + 0.21), 21.6, 'BEZIER')   # CENTRO do pilar (alt 0,42); base acima do hexágono (topo 0,027)
    kf(pl, 'rotation_euler', (0, 0, 0), 21.6, 'BEZIER'); kf(pl, 'rotation_euler', (0, 0, math.pi), 22.4, 'BEZIER')
    ev += [dict(t=19.8, som='whoosh'), dict(t=22.4, som='clique')]

    # 24–27 s: coroa encaixa
    rot.append(dict(t0=23.8, t1=27.0, texto='Coroa sob medida'))
    cr = coroa_protese('coroa', 'molar', escala=0.95, pos=(0, 0, 1.05))
    materializar(cr, [(23.6, 0.0), (24.3, 1.0)])
    kf(cr, 'location', (0, 0, 1.05), 23.6, 'BEZIER'); kf(cr, 'location', (0, 0, 0.62), 25.6, 'BEZIER')
    kf(cr, 'location', (0, 0, 0.2), 26.3, 'BACK')
    kf(cr, 'rotation_euler', R(0, 0, -50), 23.6, 'BEZIER'); kf(cr, 'rotation_euler', R(0, 0, 0), 26.0, 'BEZIER')
    onda_luz('encaixe', 0.52, (0, 0, 0.27), 26.3, dur=0.8, cresce=1.12)   # fica entre a coroa e os vizinhos (antes crescia até 1,56 e atravessava os dentes do lado)
    ev += [dict(t=23.6, som='whoosh'), dict(t=26.3, som='encaixe')]

    # 27–fim: volta do herói com o corte aberto (coroa, pilar e implante dentro do osso); o cartão entra em dur-2,8
    rot.append(dict(t0=27.4, t1=dur - 3.0, texto='Sorriso completo de novo'))
    ev += [dict(t=26.9, som='riser', dur=1.6), dict(t=28.5, som='impacto')]

    cam = Cam('cam', lente=50, fstop=2.8)
    cam.chave(0.0, pos=(1.2, -7.6, 3.6), alvo=(0, 0, 0.3), lente=42)
    cam.chave(3.3, pos=(0.6, -3.9, 2.9), alvo=(0, 0, 0.25), lente=50)
    cam.chave(5.6, pos=(0.2, -5.4, 0.3), alvo=(0, 0, -0.35), lente=50)
    cam.chave(10.6, pos=(1.0, -4.3, 0.0), alvo=(0, 0, -0.45), lente=55)
    orbita(cam, (0, 0, -0.35), 4.6, 12, -16, 0.25, 0.1, 11.0, 16.6, lente=55)
    cam.chave(18.0, pos=(0.35, -3.4, -0.45), alvo=(0, 0, -0.55), lente=60)
    cam.chave(20.2, pos=(0.5, -3.6, -0.3), alvo=(0, 0, -0.45), lente=60)
    cam.chave(22.8, pos=(0.7, -4.8, 0.8), alvo=(0, 0, 0.25), lente=50)
    cam.chave(26.4, pos=(1.0, -4.6, 0.9), alvo=(0, 0, -0.1), lente=48)
    orbita(cam, (0, 0, -0.1), 4.9, 12, -24, 0.9, 1.5, 26.6, dur, lente=46)
    cam.mao(0.006, 40)
    bpy.context.scene.camera = cam.o
    return dict(dur=dur, eventos=ev, rotulos=rot)


CENAS = {
    'implante_unitario': implante_unitario,
}

# atalhos públicos para os módulos de cenas (from odonto_cenas import alveolo, furo, furo_segue, escondido)
alveolo, furo, furo_segue, escondido, ponta = _alveolo, _furo, _furo_segue, _escondido, _ponta


def _carregar_modulos():
    """Cada família de vídeos vive em blender/cenas_odonto/<familia>.py com um dicionário CENAS próprio."""
    import importlib, os, sys, traceback
    pasta = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'cenas_odonto')
    if not os.path.isdir(pasta):
        return
    if pasta not in sys.path:
        sys.path.insert(0, pasta)
    for arq in sorted(os.listdir(pasta)):
        if arq.endswith('.py') and not arq.startswith('_'):
            nome = arq[:-3]
            try:
                mod = importlib.import_module(nome)
                for k, fn in getattr(mod, 'CENAS', {}).items():
                    if k in CENAS and CENAS[k] is not fn:
                        print(f'AVISO cena repetida {k} em {arq}')
                    CENAS[k] = fn
            except Exception:
                print(f'AVISO módulo de cenas com erro: {arq}')
                traceback.print_exc()


_carregar_modulos()
