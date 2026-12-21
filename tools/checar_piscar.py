"""Acha "piscadas" de objeto num render: um pedaço da imagem que aparece/some por 1–3 quadros e volta ao que era
(geometria que falha num quadro, booleano que some, peça que pula). Não é o flashes.py (que mede clarões de luz).
  python tools/checar_piscar.py <pasta_dos_quadros|video.mp4> [--folha saida.jpg] [--limite 0.05]
Saída: PISCAR OK  ou  PISCAR FALHOU <n> trechos: q120-121 (x%,y%) ...   (código 1 quando falha)
Como funciona: para cada trecho de k=1..3 quadros, compara bloco a bloco (grade 12x20) o quadro de antes (A) e o de
depois (B) com os do meio (M). Movimento normal de câmera faz A≠B; piscada faz A≈B e M≠A, M≠B."""
import glob, os, subprocess, sys
import numpy as np
from PIL import Image

LIMITE = float(sys.argv[sys.argv.index('--limite') + 1]) if '--limite' in sys.argv else 0.05
GX, GY = 12, 20          # blocos (largura, altura) numa imagem 9:16
W, H = 144, 240     # múltiplos da grade


def quadros(fonte):
    if os.path.isdir(fonte):
        arqs = sorted(glob.glob(os.path.join(fonte, 'f_*.jpg')) + glob.glob(os.path.join(fonte, 'f_*.png')))
        arr = np.stack([np.asarray(Image.open(a).convert('L').resize((W, H), Image.BILINEAR), dtype=np.float32) / 255 for a in arqs])
        nomes = [int(os.path.splitext(os.path.basename(a))[0].split('_')[-1]) for a in arqs]
        return arr, nomes
    r = subprocess.run(['ffmpeg', '-v', 'error', '-i', fonte, '-vf', f'scale={W}:{H},format=gray', '-f', 'rawvideo', '-'],
                       capture_output=True, check=True)
    arr = np.frombuffer(r.stdout, np.uint8).reshape(-1, H, W).astype(np.float32) / 255
    return arr, list(range(len(arr)))


def blocos(d):
    """média de |diferença| por bloco: (n, GY, GX)"""
    n = d.shape[0]
    return d.reshape(n, GY, H // GY, GX, W // GX).mean(axis=(2, 4))


def checar(fonte, folha=None):
    q, nomes = quadros(fonte)
    n = len(q)
    achados = []          # (score, i0, k, by, bx)
    for k in (1, 2, 3):
        if n < k + 2:
            break
        A = q[:n - k - 1]
        B = q[k + 1:]
        ab = blocos(np.abs(A - B))                      # antes x depois
        meio = np.zeros_like(ab)
        for j in range(1, k + 1):                       # quanto o meio difere dos dois lados (o mínimo dos dois)
            M = q[j:n - k - 1 + j]
            meio = np.maximum(meio, np.minimum(blocos(np.abs(M - A)), blocos(np.abs(M - B))))
        score = meio - 1.5 * ab                         # piscada: meio diferente, pontas iguais
        for i0, by, bx in zip(*np.nonzero(score > LIMITE)):
            achados.append((float(score[i0, by, bx]), int(i0) + 1, k, int(by), int(bx)))
    # junta achados vizinhos no mesmo trecho
    trechos = {}
    for s, i, k, by, bx in sorted(achados, reverse=True):
        chave = next((c for c in trechos if abs(c[0] - i) <= 3), None)
        if chave is None:
            trechos[(i, k)] = [s, i, k, by, bx, 1]
        else:
            trechos[chave][5] += 1
    res = sorted(trechos.values(), key=lambda t: t[1])
    if not res:
        print('PISCAR OK'); return True
    txt = ' '.join(f'q{nomes[t[1]]}' + (f'-{nomes[t[1] + t[2] - 1]}' if t[2] > 1 else '') +
                   f'({100 * (t[4] + .5) / GX:.0f}%,{100 * (t[3] + .5) / GY:.0f}%;{t[0]:.2f})' for t in res[:60])
    print(f'PISCAR FALHOU {len(res)} trechos: {txt}')
    refazer = sorted({nomes[j] for t in res for j in range(max(0, t[1] - 1), min(len(nomes), t[1] + t[2] + 1))})
    print('QUADROS ' + ','.join(map(str, refazer)))
    if folha:
        _folha(fonte, res, nomes, folha)
    return False


def _folha(fonte, res, nomes, saida):
    """Para cada trecho (até 6): quadro antes | quadro que pisca | quadro depois, com o bloco marcado."""
    from PIL import ImageDraw
    linhas = []
    for s, i, k, by, bx, _ in res[:6]:
        ims = []
        for j in (i - 1, i, i + k):
            if os.path.isdir(fonte):
                im = Image.open(os.path.join(fonte, f'f_{nomes[j]:04d}.jpg')).convert('RGB')
            else:
                r = subprocess.run(['ffmpeg', '-v', 'error', '-i', fonte, '-vf', f'select=eq(n\\,{j})', '-frames:v', '1',
                                    '-f', 'image2pipe', '-vcodec', 'png', '-'], capture_output=True)
                import io
                im = Image.open(io.BytesIO(r.stdout)).convert('RGB')
            im = im.resize((270, 480))
            d = ImageDraw.Draw(im)
            bw, bh = 270 / GX, 480 / GY
            d.rectangle((bx * bw - bw, by * bh - bh, (bx + 2) * bw, (by + 2) * bh), outline=(255, 40, 40), width=3)
            d.text((6, 6), f'q{nomes[j]}', fill=(255, 255, 0))
            ims.append(im)
        linha = Image.new('RGB', (810, 480))
        for c, im in enumerate(ims):
            linha.paste(im, (c * 270, 0))
        linhas.append(linha)
    f = Image.new('RGB', (810, 480 * len(linhas)))
    for r_, l in enumerate(linhas):
        f.paste(l, (0, r_ * 480))
    f.save(saida, quality=85)
    print('FOLHA', saida)


if __name__ == '__main__':
    args = [a for a in sys.argv[1:] if not a.startswith('--') and a != (sys.argv[sys.argv.index('--limite') + 1] if '--limite' in sys.argv else None)]
    folha = sys.argv[sys.argv.index('--folha') + 1] if '--folha' in sys.argv else None
    args = [a for a in args if a != folha]
    sys.exit(0 if checar(args[0], folha) else 1)
