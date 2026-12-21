"""Mede o TREMOR fino (sombra, reflexo ou ruído que "ferve"), que o checar_piscar (blocos grandes) não vê.
  python tools/checar_tremor.py <pasta_dos_quadros|video.mp4> [--mapa saida.jpg] [--de f0 --ate f1]
Como: fluxo óptico (DIS) alinha cada quadro ao anterior; o resto r_i = q_i - alinhado(q_{i-1}) é o que mudou sem ser
movimento. Tremor = r que sobe e desce em quadros seguidos (r_i e r_{i+1} com sinais opostos); oclusão e luz que muda
devagar não oscilam. Nota = p99 da oscilação (0..255), média por janela de 1 s; o pior segundo decide.
Saída: TREMOR OK nota=x.x  |  TREMOR ALTO nota=x.x no segundo s (q..-..)   (código 1 se alto)
--mapa: onde ferve (vermelho) sobre o quadro do pior segundo."""
import glob, os, subprocess, sys
import numpy as np
import cv2

W, H = 540, 960
LIMITE = float(sys.argv[sys.argv.index('--limite') + 1]) if '--limite' in sys.argv else 6.0   # ver calibração na skill


def arg(n, d=None):
    return sys.argv[sys.argv.index(n) + 1] if n in sys.argv else d


def ler(fonte, f0=None, f1=None):
    if os.path.isdir(fonte):
        arqs = sorted(glob.glob(os.path.join(fonte, 'f_*.jpg')) + glob.glob(os.path.join(fonte, 'f_*.png')))
        if f0 is not None:
            arqs = [a for a in arqs if f0 <= int(os.path.splitext(a)[0][-4:]) <= f1]
        return np.stack([cv2.resize(cv2.imread(a, cv2.IMREAD_GRAYSCALE), (W, H), interpolation=cv2.INTER_AREA) for a in arqs])
    vf = f'scale={W}:{H}:flags=area,format=gray'
    if f0 is not None:
        vf = f'trim=start_frame={f0}:end_frame={f1 + 1},' + vf
    r = subprocess.run(['ffmpeg', '-v', 'error', '-i', fonte, '-vf', vf, '-f', 'rawvideo', '-'], capture_output=True, check=True)
    return np.frombuffer(r.stdout, np.uint8).reshape(-1, H, W)


def residuos(q):
    dis = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)
    gx, gy = np.meshgrid(np.arange(W, dtype=np.float32), np.arange(H, dtype=np.float32))
    res = []
    for i in range(1, len(q)):
        fl = dis.calc(q[i], q[i - 1], None)                      # para cada pixel de i, onde ele estava em i-1
        ali = cv2.remap(q[i - 1].astype(np.float32), gx + fl[..., 0], gy + fl[..., 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        res.append(q[i].astype(np.float32) - ali)
    return np.stack(res)


def oscilacao(res):
    """Tremor = sobe, desce e sobe de novo (3 resíduos seguidos alternando o sinal). Borda de peça passando na frente
    (oclusão) muda uma vez só e não conta."""
    a, b, c = res[:-2], res[1:-1], res[2:]
    o1 = np.sqrt(np.maximum(0, -(a * b)))
    o2 = np.sqrt(np.maximum(0, -(b * c)))
    o = np.minimum(o1, o2)
    return np.stack([cv2.GaussianBlur(x, (0, 0), 2.0) for x in o])  # mancha, não grão de 1 pixel


if __name__ == '__main__':
    fonte = sys.argv[1]
    f0 = int(arg('--de')) if arg('--de') else None
    f1 = int(arg('--ate')) if arg('--ate') else None
    q = ler(fonte, f0, f1)
    o = oscilacao(residuos(q))
    base = (f0 or 0) + 1
    nota_q = np.array([np.percentile(x, 99) for x in o])
    seg = [(s, nota_q[s:s + 30].mean()) for s in range(0, max(1, len(nota_q) - 29), 15)]
    s_pior, nota = max(seg, key=lambda t: t[1])
    ok = nota <= LIMITE
    q0 = base + s_pior
    print(f'TREMOR {"OK" if ok else "ALTO"} nota={nota:.1f} (limite {LIMITE}) pior trecho q{q0}-{q0 + 29} '
          f'| média {nota_q.mean():.1f}')
    if arg('--mapa'):
        m = o[s_pior:s_pior + 30].mean(0)
        m = np.clip(m / 12.0, 0, 1)
        fundo = q[s_pior + 15].astype(np.float32)
        rgb = np.stack([fundo * 0.5, fundo * 0.5, fundo * 0.5], -1)
        rgb[..., 2] = np.maximum(rgb[..., 2], m * 255)                 # BGR: vermelho = onde ferve
        cv2.imwrite(arg('--mapa'), rgb.astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, 88])
        print('MAPA', arg('--mapa'))
    sys.exit(0 if ok else 1)
