"""Faz os vídeos do roteiro ao MP4 conferido, um comando por lote.
  python tools/fazer_odonto.py <id> [<id> ...]            monta o .blend e a prévia (qa/<id>_previa.jpg) e PARA
  python tools/fazer_odonto.py <id> ... --render           + render (trava render/.placa.lock), som, montagem, conferência
  python tools/fazer_odonto.py <id> ... --so-montagem      refaz só som + montagem + conferência (quadros já prontos)
  Prévia (sem --render) confere a cena a cada 2 quadros (rápido); --completo confere todos. A fila (tools/fila_odonto.py)
  sempre confere todos. Montagem do .blend e prévia usam uma das 3 vagas de processador (render/.cpu_N.lock).
Rótulos (roteiro ou cena): {t0, t1, texto, sub?, estilo?} — estilos: titulo, passo, numero (n), contador, selo (selo, cor:
  vermelho|verde|ciano), pergunta, dado, tag (lado: esq|dir, fica junto com os outros), lado (lado: esq|dir, idem).
Anti-piscada: a cena é conferida quadro a quadro antes do render (CENA OK) e os quadros depois (PISCAR OK); qualquer
falha para o id. --forcar passa por cima (só com motivo).
Saída: saida/<id>.mp4 (1080x1920, 30 fps, -14 LUFS, até ~22 MB) + saida/<id>_meta.json + qa/<id>_final.jpg.
Fim de cada id: PRONTO saida/<id>.mp4 | duração | LUFS | pico | piscadas | MB"""
import json
import os, re, subprocess, sys, time, shutil, glob
from PIL import Image, ImageDraw, ImageFont, ImageFilter

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BLENDER = os.environ.get('BLENDER', r'C:\Program Files\Blender Foundation\Blender 5.2\blender.exe')
PY = sys.executable
FONTES = os.path.join(RAIZ, 'fonts')
F800, F700 = os.path.join(FONTES, 'montserrat-800-normal.ttf'), os.path.join(FONTES, 'montserrat-700-normal.ttf')
CIANO, BRANCO = (51, 217, 255), (255, 255, 255)
W, H, FPS = 1080, 1920, 30
TRAVA = os.path.join(RAIZ, 'render', '.placa.lock')
ARGS = [a for a in sys.argv[1:] if not a.startswith('--')]
RENDER = '--render' in sys.argv
SO_MONTAGEM = '--so-montagem' in sys.argv
ENSAIO = '--ensaio' in sys.argv
COMPLETO = '--completo' in sys.argv or RENDER or ENSAIO
VAGAS_CPU = 3


def run(cmd, **kw):
    r = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='ignore', **kw)
    if r.returncode != 0:
        raise RuntimeError(f'falhou: {" ".join(map(str, cmd))[:200]}\n{(r.stdout + r.stderr)[-1500:]}')
    return r.stdout + r.stderr


# ------------------------------------------------------------------ trava da placa (um trabalho pesado por vez)
def pegar_trava(tarefa):
    t0 = time.time()
    while os.path.exists(TRAVA):
        try:   # dono da trava morreu (render interrompido): pode assumir já
            m = re.search(r'pid: (\d+)', open(TRAVA, encoding='utf-8', errors='ignore').read())
            if m and int(m.group(1)) != os.getpid() and not _vivo(int(m.group(1))):
                print('trava de processo morto', m.group(1), ': assumindo'); os.remove(TRAVA); break
        except OSError:
            pass
        try:
            idade = (time.time() - os.path.getmtime(TRAVA)) / 60
        except OSError:          # soltou agora mesmo
            continue
        if idade > 120:
            print(f'trava com {idade:.0f} min (abandonada): assumindo')
            try:
                os.remove(TRAVA)
            except OSError:
                pass
            break
        if time.time() - t0 > 6 * 3600:
            raise RuntimeError('a trava da placa não soltou em 6 h: ' + open(TRAVA, encoding='utf-8').read())
        time.sleep(30)
    try:   # 19/12: criação atômica; se outra vaga pegou no mesmo instante, volta a esperar
        fd = os.open(TRAVA, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        time.sleep(5); return pegar_trava(tarefa)
    os.write(fd, f'sessao: odonto3d\nhora: {time.strftime("%Y-%m-%d %H:%M")}\ntarefa: {tarefa}\npid: {os.getpid()}\n'.encode('utf-8')); os.close(fd)


def _vivo(pid):
    try:
        import ctypes
        h = ctypes.windll.kernel32.OpenProcess(0x1000, False, int(pid))
        if not h:
            return False
        cod = ctypes.c_ulong()
        ctypes.windll.kernel32.GetExitCodeProcess(h, ctypes.byref(cod)); ctypes.windll.kernel32.CloseHandle(h)
        return cod.value == 259
    except Exception:
        return True


def pegar_vaga_cpu(tarefa, tipo='cpu', vagas=None):
    """Montar .blend / conferir cena: no máximo VAGAS_CPU ao mesmo tempo (poupar o processador). tipo='previa': no
    máximo 2 prévias na placa junto com o render da fila (8 GB de memória de vídeo)."""
    vagas = vagas or VAGAS_CPU
    while True:
        for i in range(vagas):
            p = os.path.join(RAIZ, 'render', f'.{tipo}_{i}.lock')
            try:
                fd = os.open(p, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, f'{os.getpid()} {tarefa} {time.strftime("%H:%M")}'.encode()); os.close(fd)
                return p
            except FileExistsError:
                try:
                    pid = int(open(p, encoding='utf-8').read().split()[0])
                    if (time.time() - os.path.getmtime(p)) > 45 * 60 or not _vivo(pid):
                        os.remove(p)
                except Exception:
                    pass
        time.sleep(4)


def soltar_vaga_cpu(p):
    try:
        if p and open(p, encoding='utf-8').read().split()[0] == str(os.getpid()):
            os.remove(p)
    except Exception:
        pass


def soltar_trava():
    try:
        if os.path.exists(TRAVA) and f'pid: {os.getpid()}\n' in open(TRAVA, encoding='utf-8').read():
            os.remove(TRAVA)
    except OSError:
        pass


# ------------------------------------------------------------------ etapas
FORCAR = '--forcar' in sys.argv


def montar_blend(ID):
    env = dict(os.environ, ODONTO_RAPIDO='0' if COMPLETO else '1')
    out = run([BLENDER, '-b', '-t', '3', '-P', os.path.join(RAIZ, 'blender', 'odonto', 'montar.py'), '--', ID], env=env)
    feito = [l for l in out.splitlines() if l.startswith('MONTADO')]
    if not feito:                          # o Blender sai com código 0 mesmo quando o script quebra: mostre o erro real
        i = out.rfind('Traceback')
        raise RuntimeError('montar.py não terminou (erro do Blender):\n' + (out[i:] if i >= 0 else out)[-2500:])
    print(feito[-1])
    for l in out.splitlines():
        if l.startswith('AVISO'):
            print(l)
    info = json.load(open(os.path.join(RAIZ, 'render', ID + '_odonto.json'), encoding='utf-8'))
    probs = info.get('problemas_cena', [])
    if probs:
        print(f'CENA PROBLEMA {ID}: ' + ' | '.join(probs[:15]))
        if not FORCAR and RENDER:          # na prévia só avisa (a folha sai igual, para ver o trecho)
            raise RuntimeError('a cena vai piscar (lista acima): corrija em blender/odonto_cenas.py antes de renderizar '
                               '(regras no topo de blender/odonto.py). --forcar ignora.')
    else:
        print('CENA OK', ID)
    return info


def checar_quadros(ID, info=None, tentativa=1):
    """Depois do render: nenhum pedaço pode aparecer/sumir por 1–3 quadros (tools/checar_piscar.py). Na 1ª falha
    apaga só os quadros acusados e renderiza de novo (o GPU às vezes erra 1 quadro ao acaso); na 2ª, para."""
    folha = os.path.join(RAIZ, 'qa', ID + '_piscar.jpg')
    r = subprocess.run([PY, os.path.join(RAIZ, 'tools', 'checar_piscar.py'), os.path.join(RAIZ, 'render', ID), '--folha', folha],
                       capture_output=True, text=True, encoding='utf-8', errors='ignore')
    linhas = r.stdout.strip().splitlines() or ['?']
    print(linhas[0] + (f' (tentativa {tentativa})' if tentativa > 1 else ''))
    if r.returncode != 0 and tentativa == 1 and info is not None:
        qs = next((l[8:] for l in linhas if l.startswith('QUADROS ')), '')
        qs = [int(x) for x in qs.split(',') if x.strip().isdigit()]
        if 0 < len(qs) <= 120:
            for q in qs:
                try:
                    os.remove(os.path.join(RAIZ, 'render', ID, f'f_{q:04d}.jpg'))
                except OSError:
                    pass
            print(f'refazendo {len(qs)} quadros acusados')
            render(ID, info)
            return checar_quadros(ID, info, 2)
    if r.returncode != 0 and not FORCAR:
        raise RuntimeError(f'quadros piscando: veja {os.path.relpath(folha, RAIZ)}; corrija a cena e apague os quadros '
                           f'desses trechos em render/{ID}/ para o render refazer só eles. --forcar monta mesmo assim.')


def previa(ID, info):
    pasta = os.path.join(RAIZ, 'qa', ID + '_previa')
    shutil.rmtree(pasta, ignore_errors=True)
    dur = info['dur']
    ts = [round(0.6 + i * (dur - 1.2) / 11, 2) for i in range(12)]
    vaga = pegar_vaga_cpu(f'previa {ID}', 'previa', 2)
    try:
        _previa_render(ID, pasta, ts)
    finally:
        soltar_vaga_cpu(vaga)
    _previa_folha(ID, pasta, ts)


def _raiz_nome(t):
    """X em X, X['k'], X.a, X.a[0]... (None se não começa num nome)."""
    import ast
    while isinstance(t, (ast.Subscript, ast.Attribute)):
        t = t.value
    return t.id if isinstance(t, ast.Name) else None


def _donos_v3(no):
    """v3: nomes de módulo que uma instrução de nível de módulo define ou altera (X['k'] = ..., X.a = ..., X += ...,
    X.metodo(...), A, B = ...). [] = vai para a base (vale para todas as cenas)."""
    import ast
    alvos = []
    if isinstance(no, ast.Assign):
        alvos = no.targets
    elif isinstance(no, (ast.AugAssign, ast.AnnAssign)):
        alvos = [no.target]
    elif isinstance(no, ast.Expr) and isinstance(no.value, ast.Call) and isinstance(no.value.func, ast.Attribute):
        alvos = [no.value.func]
    donos = []
    for a in alvos:
        partes = a.elts if isinstance(a, (ast.Tuple, ast.List)) else [a]
        for p in partes:
            n = _raiz_nome(p)
            if n is None or n == 'CENAS':
                return []
            donos.append(n)
    return donos


def _globais_por_def(fonte, caminho):
    """{(nome, linha): nomes que a função/classe de nível de módulo lê ou escreve no módulo}, pelo symtable do Python:
    variável local da cena não conta (v3)."""
    import symtable
    def junta(t):
        s = {x.get_name() for x in t.get_symbols() if x.is_global()}
        for c in t.get_children():
            s |= junta(c)
        return s
    topo = symtable.symtable(fonte, caminho, 'exec')
    return {(c.get_name(), c.get_lineno()): junta(c) for c in topo.get_children()
            if str(c.get_type()).lower() in ('function', 'class')}


def _nomes_usados(no, globais):
    """Nomes de módulo de que um nó de nível de módulo pode depender. Função/classe: os globais do corpo (symtable) +
    decoradores, padrões e anotações (avaliados no módulo). Resto: todo nome que aparece (conservador)."""
    import ast
    if isinstance(no, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and (no.name, no.lineno) in globais:
        s = set(globais[(no.name, no.lineno)])
        fora = list(no.decorator_list)
        if isinstance(no, ast.ClassDef):
            fora += list(no.bases) + [k.value for k in no.keywords]
        else:
            a = no.args
            fora += list(a.defaults) + [d for d in a.kw_defaults if d is not None]
            fora += [x.annotation for x in a.posonlyargs + a.args + a.kwonlyargs + [a.vararg, a.kwarg]
                     if x is not None and x.annotation is not None]
            if no.returns is not None:
                fora.append(no.returns)
        for e in fora:
            s |= {n.id for n in ast.walk(e) if isinstance(n, ast.Name)}
        return s
    return {n.id for n in ast.walk(no) if isinstance(n, ast.Name)}


def _fonte_da_cena(caminho, chave, versao=3):
    """Só o código que monta ESTA cena no módulo do lote: instruções de nível de módulo que não são def nem NOME = ...
    (imports etc.), a entrada da chave em CENAS e, direta ou indiretamente, as funções/classes/constantes que ela usa.
    Assim, acrescentar o vídeo seguinte ao módulo não invalida o ensaio dos que já passaram (18/12). None = formato
    inesperado (a assinatura cai no arquivo inteiro).
    versao=2 (18/12 manhã): todo nome escrito na função conta, até variável local, e X['k'] = ... vai para a base.
    versao=3 (18/12 tarde): variável local não conta (symtable) e X['k'] = ..., X.a = ..., X.metodo(...), A, B = ...
    contam só para quem usa X/A/B. As marcas v2 continuam aceitas (a v2 olha tudo o que a v3 olha)."""
    import ast
    fonte_mod = open(caminho, encoding='utf-8').read()
    arv = ast.parse(fonte_mod)
    nomes, base, entrada = {}, [], None
    for no in arv.body:
        if isinstance(no, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            nomes.setdefault(no.name, []).append(no)
        elif isinstance(no, ast.Assign) and len(no.targets) == 1 and isinstance(no.targets[0], ast.Name):
            if no.targets[0].id == 'CENAS':
                if not isinstance(no.value, ast.Dict):
                    return None
                for k, v in zip(no.value.keys, no.value.values):
                    if isinstance(k, ast.Constant) and k.value == chave:
                        entrada = v
            else:
                nomes.setdefault(no.targets[0].id, []).append(no)
        elif isinstance(no, ast.Assign) and len(no.targets) == 1 and isinstance(no.targets[0], ast.Subscript) \
                and isinstance(no.targets[0].value, ast.Name) and no.targets[0].value.id == 'CENAS' \
                and isinstance(no.targets[0].slice, ast.Constant):
            if no.targets[0].slice.value == chave:      # CENAS['chave'] = funcao (registro um a um)
                entrada = no.value
        elif versao >= 3 and _donos_v3(no):
            for n in _donos_v3(no):
                nomes.setdefault(n, []).append(no)
        else:
            base.append(no)
    if entrada is None:
        return None
    if versao >= 3:
        globais = _globais_por_def(fonte_mod, caminho)
        usados = lambda no: _nomes_usados(no, globais)
        pilha = [entrada] + base                # o que a base chama no import também conta
    else:
        usados = lambda no: {n.id for n in ast.walk(no) if isinstance(n, ast.Name)}
        pilha = [entrada]
    vistos = set()
    while pilha:
        for nome in usados(pilha.pop()):
            if nome in nomes and nome not in vistos:
                vistos.add(nome)
                pilha.extend(nomes[nome])
    partes = [ast.dump(n) for n in base] + ['CENA ' + ast.dump(entrada)]
    for nome in sorted(vistos):
        partes += [ast.dump(d) for d in nomes[nome]]
    return '\n'.join(partes)


def _assinatura(ID, so_a_cena=True, versao=3):
    """Muda quando muda o que monta a cena (roteiro, kit, odonto, odonto_cenas e, no módulo do lote, só o código desta
    cena): o ensaio aprovado vale só para essa versão. so_a_cena=False = jeito antigo (módulo inteiro), aceito nas marcas
    feitas antes de 18/12 09h; versao=2 = cena do jeito de 18/12 manhã (aceita nas marcas dessa época)."""
    import hashlib
    r = _roteiro(ID)
    arqs = [os.path.join(RAIZ, 'roteiros', 'odonto', ID + '.json')] + \
           [os.path.join(RAIZ, 'blender', a) for a in ('odonto.py', 'odonto_cenas.py', 'kit.py')]
    h = hashlib.sha1()
    for a in arqs:
        h.update(open(a, 'rb').read())
    if r.get('lote'):
        mod = os.path.join(RAIZ, 'blender', 'cenas_odonto', r['lote'] + '.py')
        fonte = None
        if so_a_cena:
            try:
                fonte = _fonte_da_cena(mod, r.get('cena'), versao)
            except Exception:
                fonte = None
        h.update(open(mod, 'rb').read() if fonte is None else f'v{versao}\n'.encode() + fonte.encode('utf-8'))
    return h.hexdigest()


def ensaio_valido(ID, assin=None):
    p = os.path.join(RAIZ, 'render', ID + '_ensaio.ok')
    if not os.path.exists(p):
        return False
    marca = open(p, encoding='utf-8').read().strip()
    return marca in (assin or _assinatura(ID), _assinatura(ID, versao=2), _assinatura(ID, so_a_cena=False))


def ensaio(ID, assin=None):
    """Render inteiro em 25% / 16 amostras + checar_piscar: acha o que vai piscar antes do render caro (~3-6 min na GPU,
    junto com a fila; usa uma das 2 vagas de prévia). Saída: ENSAIO OK | ENSAIO FALHOU <trechos> (folha qa/<id>_ensaio.jpg)."""
    pasta = os.path.join(RAIZ, 'render', ID + '_ensaio')
    shutil.rmtree(pasta, ignore_errors=True)
    vaga = pegar_vaga_cpu(f'ensaio {ID}', 'previa', 2)
    try:
        t = time.time()
        run([BLENDER, '-b', os.path.join(RAIZ, 'render', ID + '.blend'), '-t', '4', '-P',
             os.path.join(RAIZ, 'blender', 'odonto', 'ensaio.py'), '--', pasta, '25', '16'])
    finally:
        soltar_vaga_cpu(vaga)
    folha = os.path.join(RAIZ, 'qa', ID + '_ensaio.jpg')
    r = subprocess.run([PY, os.path.join(RAIZ, 'tools', 'checar_piscar.py'), pasta, '--folha', folha],
                       capture_output=True, text=True, encoding='utf-8', errors='ignore')
    linha = (r.stdout.strip().splitlines() or ['?'])[0]
    print(linha.replace('PISCAR', 'ENSAIO') + f' ({(time.time() - t) / 60:.1f} min)' + (f' — folha {os.path.relpath(folha, RAIZ)}' if r.returncode else ''))
    shutil.rmtree(pasta, ignore_errors=True)
    if r.returncode == 0:
        open(os.path.join(RAIZ, 'render', ID + '_ensaio.ok'), 'w', encoding='utf-8').write(assin or _assinatura(ID))
    return r.returncode == 0


def _previa_render(ID, pasta, ts):
    run([BLENDER, '-b', os.path.join(RAIZ, 'render', ID + '.blend'), '-t', '6', '-P', os.path.join(RAIZ, 'blender', 'quadros.py'), '--',
         pasta, '30', '10', ','.join(map(str, ts))])


def _previa_folha(ID, pasta, ts):
    ims = [Image.open(p) for p in sorted(glob.glob(os.path.join(pasta, 'q_*.jpg')))]
    w, h = ims[0].size
    folha = Image.new('RGB', (w * 6, h * 2), (0, 0, 0))
    for i, im in enumerate(ims):
        folha.paste(im, ((i % 6) * w, (i // 6) * h))
        ImageDraw.Draw(folha).text(((i % 6) * w + 8, (i // 6) * h + 6), f'{ts[i]:.1f}s', fill=(255, 255, 0))
    saida = os.path.join(RAIZ, 'qa', ID + '_previa.jpg')
    folha.save(saida, quality=88)
    print('PREVIA', saida)


def render(ID, info):
    n = int(round(info['dur'] * FPS))
    pasta = os.path.join(RAIZ, 'render', ID)
    for q in glob.glob(os.path.join(pasta, 'f_*.jpg')):        # quadro vazio = render interrompido (marcador do Blender)
        try:
            if os.path.getsize(q) == 0 and time.time() - os.path.getmtime(q) > 120:
                os.remove(q)
        except OSError:
            pass
    feitos = len(glob.glob(os.path.join(pasta, 'f_*.jpg')))
    if feitos >= n:
        print('quadros já prontos', feitos); return
    pegar_trava(f'render {ID}')
    try:
        t = time.time()
        run([BLENDER, '-b', os.path.join(RAIZ, 'render', ID + '.blend'), '-t', '6', '-P', os.path.join(RAIZ, 'blender', 'animar.py'), '--',
             '0', str(n - 1)])
        print('RENDER', ID, round((time.time() - t) / 60, 1), 'min')
    finally:
        soltar_trava()


def _fonte(f, tam):
    return ImageFont.truetype(f, tam)


def _texto_espacado(d, xy, txt, fonte, fill, esp=0, ancora='mm'):
    """Texto centrado com espaçamento entre letras."""
    larg = sum(d.textlength(c, font=fonte) for c in txt) + esp * (len(txt) - 1)
    x, y = xy[0] - larg / 2, xy[1]
    for c in txt:
        d.text((x, y), c, font=fonte, fill=fill, anchor='lm')
        x += d.textlength(c, font=fonte) + esp
    return larg


CORES_SELO = {'vermelho': (255, 92, 92), 'verde': (70, 226, 146), 'ciano': CIANO, 'ouro': (242, 189, 110)}
PARALELOS = ('tag', 'lado')          # ficam na tela junto com o rótulo principal


def _cabe(d, txt, fonte_arq, tam, larg_max, esp=1, minimo=30):
    """Diminui a fonte até o texto caber em larg_max."""
    while tam > minimo:
        f = _fonte(fonte_arq, tam)
        if sum(d.textlength(c, font=f) for c in txt) + esp * (len(txt) - 1) <= larg_max:
            return f
        tam -= 2
    return _fonte(fonte_arq, minimo)


def _quebrar(d, txt, fonte, larg_max):
    linhas, atual = [], ''
    for w in txt.split():
        teste = (atual + ' ' + w).strip()
        if d.textlength(teste, font=fonte) <= larg_max or not atual:
            atual = teste
        else:
            linhas.append(atual); atual = w
    if atual:
        linhas.append(atual)
    return linhas


def png_rotulo(r, caminho, titulo=False):
    im = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    sombra = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    ds, d = ImageDraw.Draw(sombra), ImageDraw.Draw(im)
    estilo = r.get('estilo') or ('titulo' if titulo else 'passo')
    y = int(H * r.get('y', 0.205))
    if estilo not in ('titulo', 'passo'):
        _estilos_novos(r, estilo, d, ds, y)
    elif estilo == 'titulo':
        f1 = _cabe(d, r['texto'], F800, 74 if len(r['texto']) <= 18 else 62, W * 0.9, esp=5)
        for dd, cor in ((ds, (0, 0, 0, 190)), (d, BRANCO + (255,))):
            larg = _texto_espacado(dd, (W / 2, y), r['texto'], f1, cor, esp=5)
        d.rounded_rectangle((W / 2 - 70, y + 52, W / 2 + 70, y + 57), 3, fill=CIANO + (255,))
        if r.get('sub'):
            f2 = _fonte(F700, 40)
            for dd, cor in ((ds, (0, 0, 0, 200)), (d, CIANO + (255,))):
                _texto_espacado(dd, (W / 2, y + 104), r['sub'].upper(), f2, cor, esp=4)
    else:
        f1 = _cabe(d, r['texto'], F700, 54, W * 0.88)
        for dd, cor in ((ds, (0, 0, 0, 200)), (d, BRANCO + (255,))):
            larg = _texto_espacado(dd, (W / 2, y), r['texto'], f1, cor, esp=1)
        d.rounded_rectangle((W / 2 - 28, y + 44, W / 2 + 28, y + 48), 2, fill=CIANO + (255,))
    sombra = sombra.filter(ImageFilter.GaussianBlur(14))
    Image.alpha_composite(sombra, im).save(caminho)


def _estilos_novos(r, estilo, d, ds, y):
    txt = r.get('texto', '')
    sombra_cor = (0, 0, 0, 200)
    if estilo == 'numero':                      # bolinha com o número + texto embaixo
        n = str(r.get('n', ''))
        cy = y - 64
        for dd, fill in ((ds, sombra_cor), (d, CIANO + (255,))):
            dd.ellipse((W / 2 - 44, cy - 44, W / 2 + 44, cy + 44), fill=fill)
        d.text((W / 2, cy + 2), n, font=_fonte(F800, 56), fill=(3, 8, 26, 255), anchor='mm')
        f1 = _cabe(d, txt, F700, 54, W * 0.88)
        for dd, cor in ((ds, sombra_cor), (d, BRANCO + (255,))):
            _texto_espacado(dd, (W / 2, y + 22), txt, f1, cor, esp=1)
    elif estilo == 'contador':                  # "MÊS 3" grande + legenda ciano
        f1 = _cabe(d, txt, F800, 104, W * 0.9, esp=6)
        for dd, cor in ((ds, sombra_cor), (d, BRANCO + (255,))):
            _texto_espacado(dd, (W / 2, y), txt, f1, cor, esp=6)
        if r.get('sub'):
            f2 = _cabe(d, r['sub'].upper(), F700, 40, W * 0.88, esp=4)
            for dd, cor in ((ds, sombra_cor), (d, CIANO + (255,))):
                _texto_espacado(dd, (W / 2, y + 86), r['sub'].upper(), f2, cor, esp=4)
    elif estilo == 'selo':                      # carimbo MITO / VERDADE (MYTH / FACT) + frase
        cor = CORES_SELO.get(r.get('cor', 'ciano'), CIANO)
        selo = r.get('selo', '').upper()
        f1 = _fonte(F800, 78)
        larg = sum(d.textlength(c, font=f1) for c in selo) + 8 * (len(selo) - 1)
        x0, x1 = W / 2 - larg / 2 - 40, W / 2 + larg / 2 + 40
        for dd, fill in ((ds, sombra_cor), (d, cor + (255,))):
            dd.rounded_rectangle((x0, y - 62, x1, y + 62), 22, outline=fill, width=8)
        _texto_espacado(d, (W / 2, y), selo, f1, cor + (255,), esp=8)
        if txt:
            f2 = _fonte(F700, 44)
            for k, linha in enumerate(_quebrar(d, txt, f2, W * 0.74)[:3]):
                for dd, c2 in ((ds, sombra_cor), (d, BRANCO + (255,))):
                    _texto_espacado(dd, (W / 2, y + 120 + k * 58), linha, f2, c2, esp=1)
    elif estilo == 'pergunta':                  # frase grande no meio-alto, até 3 linhas
        f1 = _fonte(F800, 68)
        linhas = _quebrar(d, txt, f1, W * 0.8)[:3]
        for k, linha in enumerate(linhas):
            for dd, cor in ((ds, sombra_cor), (d, BRANCO + (255,))):
                _texto_espacado(dd, (W / 2, y + k * 86), linha, f1, cor, esp=2)
        yb = y + len(linhas) * 86 - 30
        d.rounded_rectangle((W / 2 - 70, yb, W / 2 + 70, yb + 6), 3, fill=CIANO + (255,))
    elif estilo == 'dado':                      # número grande ciano + legenda
        f1 = _cabe(d, txt, F800, 160, W * 0.9, esp=4)
        for dd, cor in ((ds, sombra_cor), (d, CIANO + (255,))):
            _texto_espacado(dd, (W / 2, y), txt, f1, cor, esp=4)
        if r.get('sub'):
            f2 = _fonte(F700, 42)
            for k, linha in enumerate(_quebrar(d, r['sub'], f2, W * 0.74)[:2]):
                for dd, cor in ((ds, sombra_cor), (d, BRANCO + (255,))):
                    _texto_espacado(dd, (W / 2, y + 112 + k * 56), linha, f2, cor, esp=1)
    elif estilo == 'tag':                       # etiqueta ANTES / DEPOIS no canto de cima
        lado = r.get('lado', 'esq')
        f1 = _fonte(F800, 38)
        larg = sum(d.textlength(c, font=f1) for c in txt.upper()) + 4 * (len(txt) - 1)
        cx = W * (0.2 if lado == 'esq' else 0.8) if lado in ('esq', 'dir') else W / 2
        yy = int(H * r.get('y', 0.12))
        d.rounded_rectangle((cx - larg / 2 - 30, yy - 40, cx + larg / 2 + 30, yy + 40), 40, fill=(3, 8, 26, 200),
                            outline=CIANO + (255,), width=4)
        _texto_espacado(d, (cx, yy), txt.upper(), f1, BRANCO + (255,), esp=4)
    elif estilo == 'lado':                      # legenda embaixo, à esquerda ou à direita (comparativos)
        lado = r.get('lado', 'esq')
        cx = W * (0.27 if lado == 'esq' else 0.73)
        yy = int(H * r.get('y', 0.74))
        f1 = _cabe(d, txt, F800, 48, W * 0.44, esp=2)
        for dd, cor in ((ds, sombra_cor), (d, BRANCO + (255,))):
            _texto_espacado(dd, (cx, yy), txt, f1, cor, esp=2)
        d.rounded_rectangle((cx - 24, yy + 40, cx + 24, yy + 44), 2, fill=CIANO + (255,))
        if r.get('sub'):
            f2 = _cabe(d, r['sub'], F700, 36, W * 0.44)
            for dd, cor in ((ds, sombra_cor), (d, CIANO + (255,))):
                _texto_espacado(dd, (cx, yy + 82), r['sub'], f2, cor, esp=1)
    else:
        raise ValueError(f'estilo de rótulo desconhecido: {estilo}')


# Marca d'água e cartão final: marca.json na raiz (copie marca.exemplo.json). Sem o arquivo: sem marca d'água e
# cartão final só com o nome genérico.
def _marca():
    p = os.path.join(RAIZ, 'marca.json')
    return json.load(open(p, encoding='utf-8')) if os.path.exists(p) else {}


def png_marca(caminho):
    im = Image.new('RGBA', (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    arroba = _marca().get('marca_dagua', '')
    if arroba:
        _texto_espacado(d, (W / 2, int(H * 0.865)), arroba, _fonte(F700, 26), (255, 255, 255, 105), esp=2)
    im.save(caminho)


def png_cartao(caminho, lingua='pt'):
    im = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    # véu escuro radial para o texto ler bem sobre o herói
    veu = Image.new('L', (W, H), 0); dv = ImageDraw.Draw(veu)
    dv.ellipse((-300, H * 0.26, W + 300, H * 0.8), fill=215)
    veu = veu.filter(ImageFilter.GaussianBlur(120))
    im.putalpha(veu)
    base = Image.new('RGBA', (W, H), (2, 6, 18, 255)); base.putalpha(veu)
    im = base
    d = ImageDraw.Draw(im)
    y = int(H * 0.47)
    mc = _marca()
    _texto_espacado(d, (W / 2, y - 120), mc.get('nome', 'SEU ESTÚDIO 3D'), _fonte(F800, 64), BRANCO + (255,), esp=6)
    d.rounded_rectangle((W / 2 - 90, y - 66, W / 2 + 90, y - 61), 3, fill=CIANO + (255,))
    l1, l2 = (mc.get('cartao', {}).get('en' if lingua == 'en' else 'pt') or ['', ''])[:2]
    _texto_espacado(d, (W / 2, y - 2), l1, _fonte(F700, 44), BRANCO + (255,), esp=1)
    _texto_espacado(d, (W / 2, y + 72), l2, _fonte(F800, 40), CIANO + (255,), esp=4)
    if mc.get('marca_dagua'):
        _texto_espacado(d, (W / 2, y + 150), mc['marca_dagua'], _fonte(F700, 34), (255, 255, 255, 200), esp=2)
    im.save(caminho)


def audio(ID):
    print(run([PY, os.path.join(RAIZ, 'tools', 'sfx_odonto.py'), ID]).strip().splitlines()[-1])


def montagem(ID, info):
    dur = float(info['dur'])
    pasta_qa = os.path.join(RAIZ, 'qa', ID + '_textos'); os.makedirs(pasta_qa, exist_ok=True)
    entradas = ['-framerate', str(FPS), '-i', os.path.join(RAIZ, 'render', ID, 'f_%04d.jpg'),
                '-i', os.path.join(RAIZ, 'audio', ID, 'mix.wav')]
    camadas = []
    cartao_t0 = dur - 2.8
    todos = sorted(info['rotulos'], key=lambda r: r['t0'])
    rot = [r for r in todos if r.get('estilo') not in PARALELOS]       # principais: um de cada vez
    par = [r for r in todos if r.get('estilo') in PARALELOS]           # etiquetas: junto com os principais
    for i, r in enumerate(rot):
        p = os.path.join(pasta_qa, f'r{i:02d}.png')
        png_rotulo(r, p, titulo=(bool(r.get('sub')) or i == 0) and not r.get('estilo'))
        fim = min(r['t1'], cartao_t0 - 0.15)                        # nenhum rótulo por cima do cartão final
        if i + 1 < len(rot):
            fim = min(fim, rot[i + 1]['t0'] - 0.1)                  # nem dois rótulos ao mesmo tempo
        if fim - r['t0'] > 0.3:
            camadas.append((p, r['t0'], fim, True))
    for i, r in enumerate(par):
        p = os.path.join(pasta_qa, f'p{i:02d}.png')
        png_rotulo(r, p)
        fim = min(r['t1'], cartao_t0 - 0.15)
        if fim - r['t0'] > 0.3:
            camadas.append((p, r['t0'], fim, False))
    pm = os.path.join(pasta_qa, 'marca.png'); png_marca(pm); camadas.append((pm, 0.0, cartao_t0, False))
    pc = os.path.join(pasta_qa, 'cartao.png'); png_cartao(pc, _roteiro(ID).get('lingua', 'pt')); camadas.append((pc, cartao_t0, dur, False))
    for p, *_ in camadas:
        entradas += ['-loop', '1', '-framerate', str(FPS), '-t', f'{dur:.2f}', '-i', p]
    # pós: brilho (bloom) em RGB, vinheta e grão fino; depois os textos com entrada suave
    fc = [f'[0:v]scale={W}:{H}:flags=lanczos,format=gbrp,split[a][b]', "[b]curves=all='0/0 0.62/0 1/1',gblur=sigma=26[g]",
          '[a][g]blend=all_mode=screen:all_opacity=0.45,vignette=angle=PI/5.5,noise=alls=2:allf=t,format=rgba[v0]']
    atual = 'v0'
    for k, (p, t0, t1, desliza) in enumerate(camadas):
        ent = k + 2
        fi = min(0.35, (t1 - t0) / 3)
        fade = f'fade=t=in:st={t0:.2f}:d={fi:.2f}:alpha=1'
        if t1 < dur - 0.05:
            fade += f',fade=t=out:st={t1 - fi:.2f}:d={fi:.2f}:alpha=1'
        fc.append(f'[{ent}:v]format=rgba,{fade}[o{k}]')
        y = f"'(1-min(1,max(0,(t-{t0:.2f})/0.45)))*26'" if desliza else '0'
        fc.append(f"[{atual}][o{k}]overlay=0:{y}:enable='between(t,{t0:.2f},{t1:.2f})'[v{k + 1}]")
        atual = f'v{k + 1}'
    fc.append(f'[{atual}]format=yuv420p[vf]')
    fc.append(_filtro_audio())   # 17/12: só o loudnorm deixou pico -0,4
    saida = os.path.join(RAIZ, 'saida', ID + '.mp4')
    os.makedirs(os.path.dirname(saida), exist_ok=True)
    cmd = ['ffmpeg', '-y', '-threads', '4'] + entradas + ['-filter_complex', ';'.join(fc), '-map', '[vf]', '-map', '[af]',
           '-t', f'{dur:.2f}', '-r', str(FPS), '-c:v', 'h264_nvenc', '-preset', 'p6', '-rc', 'vbr', '-cq', '21', '-b:v', '4M',
           '-maxrate', '4.6M', '-bufsize', '9M', '-profile:v', 'high', '-c:a', 'aac', '-b:a', '192k', '-ar', '48000',
           '-movflags', '+faststart', saida]
    try:
        run(cmd)
    except RuntimeError as e:
        if 'nvenc' not in str(e).lower():
            raise
        i = cmd.index('h264_nvenc'); cmd[i:i + 13] = ['libx264', '-preset', 'slow', '-crf', '21', '-maxrate', '4.6M', '-bufsize', '9M']
        run(cmd)
    return saida


TETO_AUDIO = 0.79   # alimiter (linear) a 192 kHz; o AAC ainda pode passar ~1,4 dB disso em transiente forte


def _filtro_audio(teto=TETO_AUDIO):
    return (f'[1:a]loudnorm=I=-14:TP=-1.5:LRA=11,aresample=192000,alimiter=limit={teto:.4f}:attack=2:release=60:'
            f'level=disabled,aresample=48000[af]')


def _pico(saida):
    out = run(['ffmpeg', '-hide_banner', '-nostats', '-i', saida, '-af', 'ebur128=peak=true', '-f', 'null', '-'])
    return float(re.findall(r'Peak:\s+(-?[\d.]+) dBFS', out)[-1])


def refazer_audio(ID, saida, info, teto):
    """Só o som de novo (vídeo copiado), com o limitador mais baixo. Volume (LUFS) quase não muda: só os picos descem."""
    tmp = saida[:-4] + '.tmp.mp4'
    run(['ffmpeg', '-y', '-i', saida, '-i', os.path.join(RAIZ, 'audio', ID, 'mix.wav'), '-filter_complex', _filtro_audio(teto),
         '-map', '0:v', '-map', '[af]', '-t', f'{float(info["dur"]):.2f}', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k',
         '-ar', '48000', '-movflags', '+faststart', tmp])
    os.replace(tmp, saida)


def acertar_pico(ID, saida, info, alvo=-1.3, limite=-1.1, tentativas=3):
    """18/12: dental-tartar saiu com pico -0,7 dBTP (raspagem = transiente forte; o AAC passou do limitador).
    Mede o pico real do MP4 e, se passar de -1,1, baixa o teto do limitador e refaz só o áudio (até 3 vezes)."""
    teto = TETO_AUDIO
    pico = _pico(saida)
    for _ in range(tentativas):
        if pico <= limite:
            break
        teto *= 10 ** (-(pico - alvo) / 20)
        refazer_audio(ID, saida, info, teto)
        novo = _pico(saida)
        print(f'PICO {pico} dBTP -> teto {teto:.3f} -> {novo} dBTP')
        pico = novo
    return pico


def conferir(ID, saida, info):
    out = run(['ffmpeg', '-hide_banner', '-nostats', '-i', saida, '-af', 'ebur128=peak=true', '-f', 'null', '-'])
    lufs = float(re.findall(r'I:\s+(-?[\d.]+) LUFS', out)[-1])
    pico = float(re.findall(r'Peak:\s+(-?[\d.]+) dBFS', out)[-1])
    dur = float(run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', saida]).strip())
    pisc = run([PY, os.path.join(RAIZ, 'tools', 'flashes.py'), saida]).strip().splitlines()[-1]
    mb = os.path.getsize(saida) / 1e6
    # folha final (8 quadros)
    folha = os.path.join(RAIZ, 'qa', ID + '_final.jpg')
    run(['ffmpeg', '-y', '-i', saida, '-vf', f'fps=8/{dur:.2f},scale=270:480,tile=8x1', '-frames:v', '1', folha])
    problemas = []
    if abs(lufs + 14) > 1.0: problemas.append(f'volume {lufs} LUFS')
    if pico > -1.0: problemas.append(f'pico {pico} dBTP')
    if 'OK' not in pisc: problemas.append('piscadas: ' + pisc)
    if mb > 24.5: problemas.append(f'{mb:.1f} MB (limite de 25 MB)')
    if abs(dur - info['dur']) > 0.3: problemas.append(f'duração {dur:.1f}s')
    linha = f'{"PRONTO" if not problemas else "AJUSTAR"} {os.path.relpath(saida, RAIZ)} | {dur:.1f}s | {lufs} LUFS | pico {pico} | {pisc} | {mb:.1f} MB'
    if problemas:
        linha += ' | ' + '; '.join(problemas)
    print(linha)
    return not problemas


def _roteiro(ID):
    return json.load(open(os.path.join(RAIZ, 'roteiros', 'odonto', ID + '.json'), encoding='utf-8'))


def meta(ID):
    r = _roteiro(ID)
    m = {'titulo': r['titulo'], 'lingua': r.get('lingua', 'pt'), 'formato': r.get('formato', '')}
    json.dump(m, open(os.path.join(RAIZ, 'saida', ID + '_meta.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


def main():
    if not ARGS:
        print(__doc__); return
    for ID in ARGS:
        try:
            if SO_MONTAGEM:
                info = json.load(open(os.path.join(RAIZ, 'render', ID + '_odonto.json'), encoding='utf-8'))
            else:
                assin = _assinatura(ID)     # 18/12: antes de montar = a versão que o ensaio testa de verdade
                vaga = pegar_vaga_cpu(f'montar {ID}')
                try:
                    info = montar_blend(ID)
                finally:
                    soltar_vaga_cpu(vaga)
                if ENSAIO:
                    ensaio(ID, assin)
                    continue
                if not RENDER:
                    previa(ID, info)
                    continue
                n_feitos = len(glob.glob(os.path.join(RAIZ, 'render', ID, 'f_*.jpg')))
                if not FORCAR and not ensaio_valido(ID, assin) and n_feitos < int(round(info['dur'] * FPS)):
                    if not ensaio(ID, assin):          # 18/12: o ensaio em 25% reproduz o PISCAR em ~3 min (o render caro leva 30)
                        raise RuntimeError(f'ENSAIO FALHOU: veja qa/{ID}_ensaio.jpg; corrija a cena antes do render caro')
                render(ID, info)
            checar_quadros(ID, info)
            t = subprocess.run([PY, os.path.join(RAIZ, 'tools', 'checar_tremor.py'), os.path.join(RAIZ, 'render', ID), '--limite', '99'],
                               capture_output=True, text=True, encoding='utf-8', errors='ignore')
            print((t.stdout.strip().splitlines() or ['TREMOR ?'])[0].replace(' (limite 99.0)', ''))   # informativo
            audio(ID)
            saida = montagem(ID, info)
            meta(ID)
            acertar_pico(ID, saida, info)
            conferir(ID, saida, info)
        except Exception as e:
            print(f'FALHOU {ID}: {e}')


if __name__ == '__main__':
    main()
