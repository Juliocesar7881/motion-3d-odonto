"""Confere piscadas num MP4 pronto (regra WCAG 2.3.1: no máximo 3 clarões em qualquer 1 segundo).
Clarão = par de mudanças opostas de 10% ou mais de luminância relativa, com o lado escuro abaixo de 0,80, em pelo
menos 1/4 da tela (tela inteira, 4 quartos, centro e faixas). Também mede vermelho saturado.
  python tools/flashes.py <id ou mp4> [...]      -> uma linha por vídeo: OK ou REPROVADO, com os segundos
"""
import os, subprocess, sys
import numpy as np

sys.stdout.reconfigure(encoding='utf-8')
L, A = 72, 128
LUT = np.array([(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4) for c in np.arange(256) / 255.0], np.float32)
AREAS = [(0, A, 0, L), (0, A // 2, 0, L // 2), (0, A // 2, L // 2, L), (A // 2, A, 0, L // 2), (A // 2, A, L // 2, L),
         (A // 4, 3 * A // 4, L // 4, 3 * L // 4), (0, A // 4, 0, L), (3 * A // 4, A, 0, L), (3 * A // 8, 5 * A // 8, 0, L)]


def mudancas(v, minimo, teto=None):
    """Quadros em que o sinal vira e anda pelo menos `minimo` desde o último extremo."""
    q, lado = [], 0
    alto = baixo = float(v[0])
    for i, x in enumerate(v):
        x = float(x)
        if lado <= 0:
            baixo = min(baixo, x)
            if x - baixo >= minimo:
                if teto is None or baixo < teto:
                    q.append(i)
                lado, alto = 1, x
                continue
        if lado >= 0:
            alto = max(alto, x)
            if alto - x >= minimo:
                if teto is None or x < teto:
                    q.append(i)
                lado, baixo = -1, x
    return q


def conferir(mp4):
    p = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=r_frame_rate', '-of', 'csv=p=0', mp4],
                       capture_output=True, text=True).stdout.split()[0].strip(',').split('/')
    fps = float(p[0]) / float(p[1])
    proc = subprocess.Popen(['ffmpeg', '-v', 'error', '-i', mp4, '-vf', f'scale={L}:{A}:flags=area', '-pix_fmt', 'rgb24', '-f', 'rawvideo', '-'],
                            stdout=subprocess.PIPE)
    lum, verm = [], []
    while True:
        b = proc.stdout.read(L * A * 3)
        if len(b) < L * A * 3:
            break
        c = LUT[np.frombuffer(b, np.uint8).reshape(A, L, 3)]
        y = c[..., 0] * 0.2126 + c[..., 1] * 0.7152 + c[..., 2] * 0.0722
        s = c.sum(-1) + 1e-6
        r = np.where(c[..., 0] / s >= 0.8, np.maximum(c[..., 0] - c[..., 1] - c[..., 2], 0) * 320, 0)
        lum.append([y[a:b_, e:d].mean() for a, b_, e, d in AREAS])
        verm.append([r[a:b_, e:d].mean() for a, b_, e, d in AREAS])
    proc.wait()
    if not lum:
        return None
    ruins, pior = [], 0
    for sinal, minimo, teto in ((np.array(lum), 0.10, 0.80), (np.array(verm), 20.0, None)):
        for k in range(len(AREAS)):
            q = mudancas(sinal[:, k], minimo, teto)
            for i, ini in enumerate(q):
                n = sum(1 for x in q[i:] if x - ini < fps)
                pior = max(pior, n)
                if n > 6:
                    ruins.append(ini / fps)
    juntos = []
    for t in sorted(ruins):
        if not juntos or t - juntos[-1] > 1.0:
            juntos.append(t)
    return pior, juntos


if __name__ == '__main__':
    falhou = False
    for a in sys.argv[1:]:
        mp4 = a if a.endswith('.mp4') else os.path.join('saida', f'{a}.mp4')
        r = conferir(mp4) if os.path.exists(mp4) else None
        if r is None:
            print(f'{a}: não deu para ler'); falhou = True; continue
        falhou |= bool(r[1])
        print(f"{a}: {'REPROVADO' if r[1] else 'OK'} | até {r[0] / 2:.1f} clarões em 1 s" + (' | em ' + ', '.join(f'{t:.2f} s' for t in r[1]) if r[1] else ''))
    sys.exit(1 if falhou else 0)
