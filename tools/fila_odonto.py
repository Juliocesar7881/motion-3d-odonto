"""Fila de render. Roda sozinha, FORA da sessão do Claude (continua se a sessão parar no limite).
  python tools/fila_odonto.py por <id> [<id> ...]   põe na fila (cena já conferida com CENA OK na prévia)
  python tools/fila_odonto.py status                o que está esperando, rodando, pronto e com falha
  python tools/fila_odonto.py iniciar               liga o processador da fila destacado (pythonw, sem janela)
  python tools/fila_odonto.py parar                 para depois do vídeo atual (cria render/fila_odonto/PARAR)
  python tools/fila_odonto.py rodar                 (o que o iniciar chama)
Cada vídeo: tools/fazer_odonto.py <id> --render (conferência completa da cena, render na GPU com a trava
render/.placa.lock, quadros, som, montagem, meta e conferência). Ordem: alterna PT/EN (a língua atrasada primeiro), depois menor "dia" do roteiro e o id.
Arquivos em render/fila_odonto/: <id>.pronto · <id>.rodando · feitos/<id>.ok · falhas/<id>.txt · fila.log · .vivo
Proteção de calor (PC já desligou sozinho em 11/2026): CPU > 90 °C ou GPU > 84 °C em 2 leituras seguidas durante o
render -> para o render, espera 10 min e continua dos quadros prontos.
"""
import ctypes
import glob
import json
import os
import re
import subprocess
import sys
import time

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILA = os.path.join(RAIZ, 'render', 'fila_odonto')
FEITOS, FALHAS = os.path.join(FILA, 'feitos'), os.path.join(FILA, 'falhas')
LOGS = os.path.join(RAIZ, 'logs', 'fila_odonto')
PARAR = os.path.join(FILA, 'PARAR')
VIVO = os.path.join(FILA, '.vivo')
TRAVA = os.path.join(RAIZ, 'render', '.placa.lock')
PY = sys.executable
PYW = os.path.join(os.path.dirname(sys.executable), 'pythonw.exe')
SEM_JANELA = 0x08000000
for p in (FILA, FEITOS, FALHAS, LOGS):
    os.makedirs(p, exist_ok=True)


def diga(msg):
    linha = time.strftime('%d/%m %H:%M:%S ') + msg
    with open(os.path.join(FILA, 'fila.log'), 'a', encoding='utf-8') as f:
        f.write(linha + '\n')


def vivo(pid):
    try:
        h = ctypes.windll.kernel32.OpenProcess(0x1000, False, int(pid))
        if not h:
            return False
        cod = ctypes.c_ulong()
        ctypes.windll.kernel32.GetExitCodeProcess(h, ctypes.byref(cod)); ctypes.windll.kernel32.CloseHandle(h)
        return cod.value == 259
    except Exception:
        return True


def dia_de(ID):
    try:
        r = json.load(open(os.path.join(RAIZ, 'roteiros', 'odonto', ID + '.json'), encoding='utf-8'))
        return int(r.get('dia', 999))
    except Exception:
        return 999


def lingua_de(ID):
    try:
        r = json.load(open(os.path.join(RAIZ, 'roteiros', 'odonto', ID + '.json'), encoding='utf-8'))
        return r.get('lingua') or ('en' if ID.startswith('dental-') else 'pt')
    except Exception:
        return 'en' if ID.startswith('dental-') else 'pt'


def proximo(prontos):
    """18/12: alterna PT/EN — vai primeiro a língua com menos vídeos feitos (o odonto-01-implante, PT, já existe),
    para os dois idiomas andarem juntos; dentro dela, menor "dia" e depois o id."""
    n = {'pt': 1, 'en': 0}
    for f in glob.glob(os.path.join(FILA, 'feitos', '*.ok')):
        l = lingua_de(os.path.basename(f)[:-3]); n[l] = n.get(l, 0) + 1
    vez = min(n, key=lambda l: n[l])
    da_vez = [p for p in prontos if lingua_de(os.path.basename(p)[:-7]) == vez]
    return sorted(da_vez or prontos, key=lambda p: (dia_de(os.path.basename(p)[:-7]), os.path.basename(p)))[0]


def por(ids):
    for ID in ids:
        if not os.path.exists(os.path.join(RAIZ, 'roteiros', 'odonto', ID + '.json')):
            print('sem roteiro:', ID); continue
        for velho in (os.path.join(FALHAS, ID + '.txt'), os.path.join(FEITOS, ID + '.ok')):
            if os.path.exists(velho):
                os.remove(velho)
        open(os.path.join(FILA, ID + '.pronto'), 'w', encoding='utf-8').write(time.strftime('%Y-%m-%d %H:%M'))
        print('NA FILA', ID, 'dia', dia_de(ID))


def temps():
    try:
        g = float(subprocess.run(['nvidia-smi', '--query-gpu=temperature.gpu', '--format=csv,noheader'], capture_output=True,
                                 text=True, timeout=20, creationflags=SEM_JANELA).stdout.split()[0])
    except Exception:
        g = 0.0
    try:
        r = subprocess.run(['powershell', '-NoProfile', '-Command', '(Get-CimInstance Win32_PerfFormattedData_Counters_'
                            'ThermalZoneInformation).HighPrecisionTemperature'], capture_output=True, text=True, timeout=60,
                           creationflags=SEM_JANELA)
        c = max(int(x) for x in r.stdout.split()) / 10 - 273.15
    except Exception:
        c = 0.0
    return c, g


def matar_arvore(pid):
    subprocess.run(['taskkill', '/PID', str(pid), '/T', '/F'], capture_output=True, creationflags=SEM_JANELA)


def soltar_trava_de(pid):
    try:
        if os.path.exists(TRAVA) and f'pid: {pid}\n' in open(TRAVA, encoding='utf-8').read():
            os.remove(TRAVA)
    except OSError:
        pass


def fazer(ID):
    """Roda o fazer_odonto --render; devolve (ok, resumo)."""
    log = os.path.join(LOGS, ID + '.log')
    quentes, tentativas = 0, 0
    while True:
        tentativas += 1
        with open(log, 'a', encoding='utf-8') as f:
            f.write(f'\n===== {time.strftime("%d/%m %H:%M")} tentativa {tentativas}\n')
        with open(log, 'a', encoding='utf-8') as f:
            p = subprocess.Popen([PY, '-X', 'utf8', '-u', os.path.join(RAIZ, 'tools', 'fazer_odonto.py'), ID, '--render'],
                                 cwd=RAIZ, stdout=f, stderr=subprocess.STDOUT, creationflags=SEM_JANELA)
            esfriar = False
            ultimo_toque = time.time()
            while p.poll() is None:
                time.sleep(90)
                open(VIVO, 'w', encoding='utf-8').write(f'{os.getpid()} {time.strftime("%d/%m %H:%M:%S")} rodando {ID}')
                if os.path.exists(TRAVA) and f'pid: {p.pid}\n' in open(TRAVA, encoding='utf-8', errors='ignore').read():
                    if time.time() - ultimo_toque > 300:           # trava viva: ninguém acha que está abandonada
                        os.utime(TRAVA, None); ultimo_toque = time.time()
                    c, g = temps()
                    quentes = quentes + 1 if (c > 90 or g > 84) else 0
                    if quentes >= 2:
                        diga(f'QUENTE CPU {c:.0f} °C GPU {g:.0f} °C em {ID}: parando o render 10 min')
                        matar_arvore(p.pid); p.wait(); soltar_trava_de(p.pid)
                        esfriar = True
                        break
        if esfriar and tentativas < 8:
            time.sleep(600); quentes = 0
            continue
        txt = open(log, encoding='utf-8', errors='ignore').read()
        ultima = txt[txt.rfind('===== '):]
        pronto = [l for l in ultima.splitlines() if l.replace('\\', '/').startswith(f'PRONTO saida/{ID}.mp4')]
        if pronto and f'FALHOU {ID}' not in ultima and os.path.exists(os.path.join(RAIZ, 'saida', ID + '.mp4')):
            return True, pronto[-1]
        return False, '\n'.join(ultima.splitlines()[-40:])


def rodar():
    trava_fila = os.path.join(FILA, '.processador.pid')
    if os.path.exists(trava_fila):
        try:
            outro = int(open(trava_fila).read().strip())
            if outro != os.getpid() and vivo(outro):
                print('já existe um processador da fila:', outro); return
        except ValueError:
            pass
    open(trava_fila, 'w').write(str(os.getpid()))
    try:   # PC acordado enquanto a fila roda (sem mudar configuração nenhuma)
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)
    except Exception:
        pass
    for r in glob.glob(os.path.join(FILA, '*.rodando')):        # sobrou de uma queda: volta para a fila
        os.replace(r, r[:-8] + '.pronto')
    for fz in glob.glob(os.path.join(FALHAS, '*.txt')):          # falha que na verdade ficou PRONTO (bug da barra, 17/12)
        ID = os.path.basename(fz)[:-4]
        txt = open(fz, encoding='utf-8', errors='ignore').read().replace('\\', '/')
        linha = next((l for l in txt.splitlines() if l.startswith(f'PRONTO saida/{ID}.mp4')), None)
        if linha and os.path.exists(os.path.join(RAIZ, 'saida', ID + '.mp4')):
            open(os.path.join(FEITOS, ID + '.ok'), 'w', encoding='utf-8').write(linha + '\n')
            os.remove(fz)
            diga(f'PRONTO {ID} (estava em falhas por engano)')
    diga(f'processador ligado (pid {os.getpid()})')
    # 19/12: 2 vagas. A placa continua com UM render por vez (trava render/.placa.lock), mas enquanto um vídeo faz a
    # parte de CPU (montar .blend antes; quadros, tremor, som, montagem e conferência depois, ~3-6 min) o outro já
    # renderiza: a GPU não fica parada entre um vídeo e outro.
    import threading
    escolha = threading.Lock()

    def vaga(n):
        while not os.path.exists(PARAR):
            with escolha:
                prontos = sorted(glob.glob(os.path.join(FILA, '*.pronto')),
                                 key=lambda p: (dia_de(os.path.basename(p)[:-7]), os.path.basename(p)))
                if prontos:
                    tk = proximo(prontos); ID = os.path.basename(tk)[:-7]
                    rod = tk[:-7] + '.rodando'
                    try:
                        os.replace(tk, rod)
                    except OSError:
                        continue
            if not prontos:
                open(VIVO, 'w', encoding='utf-8').write(f'{os.getpid()} {time.strftime("%d/%m %H:%M:%S")} esperando')
                time.sleep(60)
                continue
            t0 = time.time()
            diga(f'começando {ID} (vaga {n}; dia {dia_de(ID)}; {len(prontos) - 1} esperando)')
            try:
                ok, resumo = fazer(ID)
            except Exception as e:
                ok, resumo = False, f'erro do processador: {e!r}'
            if not os.path.exists(rod):                 # alguém tirou da fila no meio
                continue
            if ok:
                open(os.path.join(FEITOS, ID + '.ok'), 'w', encoding='utf-8').write(resumo + f' | {(time.time() - t0) / 60:.0f} min\n')
                os.remove(rod)
                diga(f'PRONTO {ID} em {(time.time() - t0) / 60:.0f} min: {resumo}')
            else:
                open(os.path.join(FALHAS, ID + '.txt'), 'w', encoding='utf-8').write(resumo)
                os.remove(rod)
                diga(f'FALHOU {ID} ({(time.time() - t0) / 60:.0f} min) — veja falhas/{ID}.txt')

    vagas = []
    for n in (1, 2):
        th = threading.Thread(target=vaga, args=(n,), daemon=True); th.start(); vagas.append(th)
        time.sleep(90)                                  # a 2ª entra depois da 1ª já ter pego a placa
    for th in vagas:
        th.join()
    diga('processador parado (PARAR)')
    if os.path.exists(PARAR):
        os.remove(PARAR)
    try:
        os.remove(trava_fila)
    except OSError:
        pass


def status():
    def ids(pat):
        return sorted(os.path.basename(p).split('.')[0] for p in glob.glob(os.path.join(pat)))
    esp, rod = ids(os.path.join(FILA, '*.pronto')), ids(os.path.join(FILA, '*.rodando'))
    ok, fal = ids(os.path.join(FEITOS, '*.ok')), ids(os.path.join(FALHAS, '*.txt'))
    v = open(VIVO, encoding='utf-8').read() if os.path.exists(VIVO) else '(nunca rodou)'
    pid = open(os.path.join(FILA, '.processador.pid')).read().strip() if os.path.exists(os.path.join(FILA, '.processador.pid')) else ''
    print(f'processador: {"VIVO " + pid if pid and vivo(int(pid)) else "PARADO"} | último sinal: {v}')
    print(f'rodando: {" ".join(rod) or "-"}')
    print(f'esperando ({len(esp)}): {" ".join(esp)}')
    print(f'prontos ({len(ok)}): {" ".join(ok)}')
    print(f'falhas ({len(fal)}): {" ".join(fal)}')


def reiniciar():
    """Para depois do vídeo atual e liga o processador de novo (código novo) sem deixar a GPU parada."""
    pidf = os.path.join(FILA, '.processador.pid')
    velho = open(pidf).read().strip() if os.path.exists(pidf) else ''
    if not (velho.isdigit() and vivo(int(velho))):
        iniciar(); return
    open(PARAR, 'w').write(time.strftime('%Y-%m-%d %H:%M'))
    cmd = f'"{PYW}" -X utf8 "{os.path.abspath(__file__)}" esperar_e_iniciar {velho}'
    ps = ("$r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{CommandLine='" + cmd.replace("'", "''") +
          "'; CurrentDirectory='" + RAIZ.replace("'", "''") + "'}; $r.ProcessId")
    r = subprocess.run(['powershell', '-NoProfile', '-Command', ps], capture_output=True, text=True)
    print('vai reiniciar depois do vídeo atual; vigia pid', r.stdout.strip())


def esperar_e_iniciar(velho):
    while vivo(int(velho)):
        time.sleep(20)
    time.sleep(5)
    if os.path.exists(PARAR):
        os.remove(PARAR)
    diga(f'reiniciando o processador (o {velho} saiu)')
    iniciar()


def iniciar():
    pid = os.path.join(FILA, '.processador.pid')
    if os.path.exists(pid) and open(pid).read().strip().isdigit() and vivo(int(open(pid).read().strip())):
        print('processador já está ligado:', open(pid).read().strip()); return
    if os.path.exists(PARAR):
        os.remove(PARAR)
    cmd = f'"{PYW}" -X utf8 "{os.path.abspath(__file__)}" rodar'
    ps = ("$r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{CommandLine='" + cmd.replace("'", "''") +
          "'; CurrentDirectory='" + RAIZ.replace("'", "''") + "'}; $r.ProcessId")
    r = subprocess.run(['powershell', '-NoProfile', '-Command', ps], capture_output=True, text=True)
    print('processador ligado, pid', r.stdout.strip(), r.stderr.strip()[:300])


if __name__ == '__main__':
    a = sys.argv[1:]
    if not a:
        print(__doc__)
    elif a[0] == 'por':
        por(a[1:])
    elif a[0] == 'status':
        status()
    elif a[0] == 'rodar':
        rodar()
    elif a[0] == 'iniciar':
        iniciar()
    elif a[0] == 'reiniciar':
        reiniciar()
    elif a[0] == 'esperar_e_iniciar':
        esperar_e_iniciar(a[1])
    elif a[0] == 'parar':
        open(PARAR, 'w').write(time.strftime('%Y-%m-%d %H:%M')); print('vai parar depois do vídeo atual')
    else:
        print(__doc__)
