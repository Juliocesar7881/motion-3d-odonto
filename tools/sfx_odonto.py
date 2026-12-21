"""Trilha cinematográfica + efeitos sonoros, tudo sintetizado aqui (numpy/scipy), sem arquivos
de terceiros. Lê render/<id>_odonto.json (eventos) e roteiros/odonto/<id>.json (musica: tom, bpm) e grava
audio/<id>/mix.wav (estéreo 48 kHz, sem normalizar: a montagem leva a -14 LUFS).
  python tools/sfx_odonto.py <id>
Sons: impacto, whoosh, scan, broca, rosca, clique, brilho, encaixe, riser."""
import json, os, sys, zlib
import numpy as np
from scipy.signal import butter, sosfilt
from scipy.io import wavfile

SR = 48000
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NOTAS = {'C': 0, 'C#': 1, 'D': 2, 'D#': 3, 'E': 4, 'F': 5, 'F#': 6, 'G': 7, 'G#': 8, 'A': 9, 'A#': 10, 'B': 11,
         'Db': 1, 'Eb': 3, 'Gb': 6, 'Ab': 8, 'Bb': 10}   # bemóis (antes caíam em D sem aviso)


def hz(m):
    return 440.0 * 2 ** ((m - 69) / 12)


def filt(x, tipo, f, ordem=2):
    f = np.clip(np.asarray(f, dtype=float) / (SR / 2), 1e-4, 0.999)
    wn = float(f) if f.ndim == 0 else list(f)
    return sosfilt(butter(ordem, wn, btype=tipo, output='sos'), x)


def env(n, a, r, sustain=1.0):
    e = np.ones(n) * sustain
    na, nr = max(1, int(a * SR)), max(1, int(r * SR))
    e[:na] = np.linspace(0, 1, na) ** 1.5 * (sustain if na < n else 1)
    if nr < n:
        e[-nr:] *= np.linspace(1, 0, nr) ** 2
    return e


def t_(n):
    return np.arange(n) / SR


# ------------------------------------------------------------------ trilha
def trilha(dur, tom='D', bpm=92, semente=1):
    rnd = np.random.default_rng(semente)
    n = int(dur * SR)
    L = np.zeros(n); Rr = np.zeros(n)
    raiz = 50 + NOTAS.get(tom, 2)              # D3 ~ 50
    prog = [(0, [0, 3, 7, 10]), (-4, [0, 4, 7, 11]), (3, [0, 4, 7, 14]), (-2, [0, 4, 7, 9])]  # i - VI - III - VII (menor épico)
    beat = 60 / bpm
    compasso = 4 * beat * 2
    t = 0.0; k = 0
    while t < dur:
        grau, acorde = prog[k % 4]
        d = min(compasso, dur - t)
        m = int(d * SR) + int(1.5 * SR)
        tt = t_(m)
        pad = np.zeros(m)
        for nota in acorde:
            for det in (-0.07, 0.0, 0.07):
                f = hz(raiz + 12 + grau + nota + det)
                ph = rnd.uniform(0, 6.28)
                pad += (np.sin(2 * np.pi * f * tt + ph) + 0.35 * np.sin(4 * np.pi * f * tt + ph) + 0.12 * np.sin(6 * np.pi * f * tt)) / 9
        pad = filt(pad, 'lowpass', 1800) * env(m, 1.2, 1.4)
        baixo = np.sin(2 * np.pi * hz(raiz - 12 + grau) * tt) * env(m, 0.4, 1.2) * 0.5
        i0 = int(t * SR)
        i1 = min(n, i0 + m)
        L[i0:i1] += (pad[:i1 - i0] * 0.9 + baixo[:i1 - i0])
        Rr[i0:i1] += (pad[:i1 - i0] * 1.0 + baixo[:i1 - i0])
        t += compasso; k += 1
    # pulso grave (sub) em semínimas que cresce ao longo do vídeo + arpejo de sinos
    tt = t_(n)
    pulso = np.zeros(n)
    nb = int(dur / beat)
    for b in range(nb):
        i0 = int(b * beat * SR); m = int(0.35 * SR)
        if i0 + m > n:
            break
        cresc = 0.25 + 0.75 * (b / max(nb - 1, 1))
        pulso[i0:i0 + m] += np.sin(2 * np.pi * hz(raiz - 12) * t_(m)) * np.exp(-t_(m) * 9) * cresc
    sino = np.zeros(n)
    escala = [0, 3, 7, 10, 12, 15, 19]
    for b in range(int(dur / (beat / 2))):
        if rnd.random() < 0.55:
            continue
        i0 = int(b * beat / 2 * SR); m = int(1.6 * SR)
        if i0 + m > n:
            break
        f = hz(raiz + 24 + escala[rnd.integers(len(escala))])
        sino[i0:i0 + m] += (np.sin(2 * np.pi * f * t_(m)) + 0.3 * np.sin(2 * np.pi * f * 2.76 * t_(m))) * np.exp(-t_(m) * 3.5) * 0.18
    sino = filt(sino, 'highpass', 600)
    L += pulso * 0.55 + sino * 0.8
    Rr += pulso * 0.55 + np.roll(sino, int(0.012 * SR)) * 0.8
    # entrada e saída suaves
    fade = np.ones(n); fi = int(0.8 * SR); fo = int(2.0 * SR)
    fade[:fi] = np.linspace(0, 1, fi); fade[-fo:] = np.linspace(1, 0, fo)
    return np.stack([L * fade, Rr * fade], 1) * 0.35


# ------------------------------------------------------------------ efeitos
def ruido(n, rnd):
    return rnd.standard_normal(n)


def s_impacto(rnd):
    n = int(2.2 * SR); tt = t_(n)
    f = 70 * np.exp(-tt * 3) + 38
    sub = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-tt * 2.2)
    corpo = filt(ruido(n, rnd), 'lowpass', 900) * np.exp(-tt * 9) * 0.5
    cauda = filt(ruido(n, rnd), 'bandpass', [200, 2500]) * np.exp(-tt * 2.5) * 0.08
    return (sub * 1.1 + corpo + cauda) * 0.9


def s_whoosh(rnd, dur=0.9):
    n = int(dur * SR); tt = t_(n)
    x = ruido(n, rnd)
    out = np.zeros(n)
    blocos = 24
    for b in range(blocos):
        i0, i1 = b * n // blocos, (b + 1) * n // blocos
        fc = 300 + 3500 * np.sin(np.pi * (b + 0.5) / blocos) ** 2
        out[i0:i1] = filt(x, 'bandpass', [fc * 0.6, fc * 1.5])[i0:i1]
    e = np.sin(np.pi * tt / dur) ** 2
    return out * e * 0.6


def s_scan(rnd, dur=2.2):
    n = int(dur * SR); tt = t_(n)
    f = 1800 + 900 * np.sin(2 * np.pi * 0.9 * tt)
    tom = np.sin(2 * np.pi * np.cumsum(f) / SR) * 0.12
    bips = np.zeros(n)
    for i in range(int(dur * 7)):
        i0 = int(i / 7 * SR); m = int(0.035 * SR)
        if i0 + m < n:
            bips[i0:i0 + m] += np.sin(2 * np.pi * 3200 * t_(m)) * np.hanning(m) * 0.25
    ar = filt(ruido(n, rnd), 'highpass', 6000) * 0.04
    return (tom + bips + ar) * env(n, 0.15, 0.4)


def s_broca(rnd, dur=3.4):
    n = int(dur * SR); tt = t_(n)
    f = 2300 + 250 * np.tanh(tt * 2)
    ph = 2 * np.pi * np.cumsum(f) / SR
    whine = (np.sin(ph) + 0.4 * np.sin(2 * ph) + 0.2 * np.sin(3.01 * ph)) * (0.8 + 0.2 * np.sin(2 * np.pi * 37 * tt))
    grit = filt(ruido(n, rnd), 'bandpass', [1500, 6000]) * 0.35 * (0.5 + 0.5 * np.sin(2 * np.pi * 11 * tt) ** 2)
    return (whine * 0.16 + grit * 0.25) * env(n, 0.25, 0.35)


def s_clique(rnd):
    n = int(0.5 * SR); tt = t_(n)
    clk = filt(ruido(n, rnd), 'highpass', 2500) * np.exp(-tt * 140)
    res = sum(np.sin(2 * np.pi * f * tt) * np.exp(-tt * d) for f, d in ((3150, 28), (5230, 34), (7400, 45))) * 0.25
    return (clk * 0.7 + res) * 0.8


def s_rosca(rnd, dur=4.6):
    n = int(dur * SR); out = np.zeros(n)
    taxa = 9.0
    for i in range(int(dur * taxa)):
        i0 = int(i / taxa * SR)
        c = s_clique(rnd)[: int(0.12 * SR)] * (0.35 + 0.15 * rnd.random())
        if i0 + len(c) < n:
            out[i0:i0 + len(c)] += c
    return out * env(n, 0.1, 0.3)


def s_brilho(rnd, dur=2.8):
    n = int(dur * SR); out = np.zeros(n)
    for _ in range(int(dur * 30)):
        i0 = rnd.integers(0, n - int(0.4 * SR)); m = int(rnd.uniform(0.15, 0.4) * SR)
        f = rnd.uniform(2500, 7500)
        out[i0:i0 + m] += np.sin(2 * np.pi * f * t_(m)) * np.hanning(m) * 0.05
    pad = np.sin(2 * np.pi * 880 * t_(n)) * 0.03 + np.sin(2 * np.pi * 1318.5 * t_(n)) * 0.02
    return (out + pad) * env(n, 0.5, 0.8)


def s_encaixe(rnd):
    a = s_clique(rnd) * 1.2
    b = s_impacto(rnd)[: int(1.2 * SR)] * 0.6
    n = int(2.0 * SR); tt = t_(n)
    chime = sum(np.sin(2 * np.pi * f * tt) * np.exp(-tt * 2.2) for f in (1046.5, 1568, 2093)) * 0.07
    out = np.zeros(n); out[:len(a)] += a; out[:len(b)] += b; out += chime
    return out


def s_riser(rnd, dur=1.6):
    n = int(dur * SR); tt = t_(n)
    x = ruido(n, rnd)
    out = np.zeros(n)
    for b in range(20):
        i0, i1 = b * n // 20, (b + 1) * n // 20
        fc = 400 * 2 ** (b / 20 * 4)
        out[i0:i1] = filt(x, 'bandpass', [fc * 0.7, fc * 1.4])[i0:i1]
    tomf = 200 * 2 ** (tt / dur * 2)
    tom = np.sin(2 * np.pi * np.cumsum(tomf) / SR) * 0.1
    return (out * 0.5 + tom) * (tt / dur) ** 2


SONS = {'impacto': s_impacto, 'whoosh': s_whoosh, 'scan': s_scan, 'broca': s_broca, 'rosca': s_rosca, 'clique': s_clique,
        'brilho': s_brilho, 'encaixe': s_encaixe, 'riser': s_riser}
GANHO = {'impacto': 0.9, 'whoosh': 0.55, 'scan': 0.5, 'broca': 0.55, 'rosca': 0.6, 'clique': 0.7, 'brilho': 0.6, 'encaixe': 0.9, 'riser': 0.5}


def main(ID):
    info = json.load(open(os.path.join(RAIZ, 'render', ID + '_odonto.json'), encoding='utf-8'))
    rot = json.load(open(os.path.join(RAIZ, 'roteiros', 'odonto', ID + '.json'), encoding='utf-8'))
    mus = rot.get('musica', {})
    sem = zlib.crc32(ID.encode())
    rnd = np.random.default_rng(sem)
    dur = float(info['dur'])
    mix = trilha(dur, mus.get('tom', 'D'), mus.get('bpm', 92), sem)
    n = len(mix)
    for e in info['eventos']:
        fn = SONS.get(e['som'])
        if not fn:
            print('som desconhecido:', e['som']); continue
        x = fn(rnd, e['dur']) if 'dur' in e and fn.__code__.co_argcount > 1 else fn(rnd)
        x = x * GANHO.get(e['som'], 0.6)
        i0 = int(e['t'] * SR)
        if i0 >= n:
            continue
        x = x[: n - i0]
        pan = 0.5 + 0.25 * np.sin(e['t'] * 1.7)
        mix[i0:i0 + len(x), 0] += x * (1 - pan) * 1.4
        mix[i0:i0 + len(x), 1] += x * pan * 1.4
    pico = np.abs(mix).max()
    if pico > 0.98:
        mix *= 0.98 / pico
    os.makedirs(os.path.join(RAIZ, 'audio', ID), exist_ok=True)
    saida = os.path.join(RAIZ, 'audio', ID, 'mix.wav')
    wavfile.write(saida, SR, (mix * 32767).astype(np.int16))
    print('AUDIO', saida, round(dur, 1), 's', len(info['eventos']), 'efeitos')


if __name__ == '__main__':
    for i in sys.argv[1:]:
        main(i)
