---
name: motion-3d-odonto
description: "Animações 3D de odontologia de nível de produtora: vídeos verticais 9:16 de 25–40 s feitos no Blender (Cycles) com modelos gerados por código (dentes por tipo com raiz, esmalte/dentina/polpa em corte, osso trabecular, gengiva, implante com rosca de verdade, pilar, coroa, broca, arcada, alinhador, faceta), câmera de cinema, trilha e efeitos sintetizados, textos mínimos e conferência automática anti-piscada. Use quando pedirem vídeo/animação 3D de odontologia, 'faz o vídeo do implante', um procedimento novo em 3D ou um lote de animações odontológicas."
---

# Motion 3D de odontologia

`RAIZ` = pasta deste repositório (`blender/`, `tools/`, `roteiros/odonto/`, `fonts/`). Saída em `saida/`, quadros em
`render/<id>/`, folhas de conferência em `qa/`.

## Requisitos
- Blender 5.2 com GPU (Cycles OptiX/CUDA). Caminho padrão no Windows; outro: variável de ambiente `BLENDER`.
- Python 3.12 com `numpy`, `scipy`, `Pillow`; `ffmpeg` no PATH.
- Fontes Montserrat 700 e 800 (OFL, Google Fonts) em `fonts/montserrat-700-normal.ttf` e `fonts/montserrat-800-normal.ttf`.
- Opcional: `marca.json` (copie `marca.exemplo.json`) com o nome, a marca d'água e as 2 linhas do cartão final.

## Padrão de qualidade (não negociável)
- Modelos SÓ do kit `blender/odonto.py` (gerados por código). Nada de modelo, logo ou marca de terceiros.
- Estúdio azul-noite + recortes ciano/azul + chave quente (`estudio()`, `luzes_estudio()`), AgX alto contraste,
  profundidade de campo, motion blur leve, brilho (bloom) e vinheta na montagem. Ciano `#33D9FF` para luz, scanner e
  destaques; dourado só em metal; esmalte `#EDE9E0`.
- Um procedimento por vídeo, em 5–8 etapas visuais, câmera sempre em movimento suave. O corte em camadas (`secao`) é a
  assinatura visual: osso, gengiva e dentes por dentro.
- Texto mínimo: título com subtítulo no começo + rótulos curtos de etapa (2–3 palavras) + cartão final. Sem narração.
  Rótulo no terço de cima (fora do meio, onde está o modelo).
- Som: trilha cinematográfica + efeitos nos eventos da cena (`tools/sfx_odonto.py`), -14 LUFS, pico ≤ -1 dBTP.
- Fotossensibilidade: nada de clarão branco; `tools/flashes.py` tem de dar OK (a montagem confere sozinha).
- NADA PISCA (peça aparecendo/sumindo, giro rápido, listra de booleano, sombra pulando = defeito). Regras no topo de
  `blender/odonto.py`, valem para toda cena: corte em CUTAWAY (corte parado + `metade_da_frente()` que cai), peça
  surge por fade perto do lugar (`materializar()`), luz por fade (`brilho()`, `anel_scan()`, `onda_luz()`), giro com
  `girar()`/`parafusar()` (máx. 15°/quadro), nada andando mais de 0,12 por quadro à vista, nunca `CONSTANT` nem escala
  0→1 à vista, nunca duas superfícies no mesmo lugar (furo maior que a peça, alvéolo com molde próprio e folga,
  gengiva em capa sobre o osso), anel de luz `so_camera` e longe dos dentes. Rosca/estria cruzando a tela rápido faz
  efeito roda de carroça: corte seco ou movimento lento.
  Travas automáticas: `CENA OK` (checar_cena, antes do render), ensaio em baixa resolução e `PISCAR OK`
  (`tools/checar_piscar.py`, depois do render; folha `qa/<id>_piscar.jpg`). Na 1ª falha o script refaz só os quadros
  acusados e confere de novo; falhou de novo = não monta. `--forcar` só com motivo escrito.
- Anatomia plausível: conferir a prévia contra referência de livro (proporção coroa/raiz, colo, canais).

## Fazer vídeos (lote: passe todos os ids em cada comando)
1. Roteiro `roteiros/odonto/<id>.json`: `id`, `lingua` (pt|en), `lote` (módulo em `blender/cenas_odonto/`), `cena`
   (função), `formato`, `dur`, `amostras`, `musica` {tom, bpm}, `titulo`; `rotulos` opcional (substitui os da cena).
   Exemplo: `roteiros/odonto/exemplo-implante.json`.
2. Cena: função `nome(dur)` num módulo seu em `blender/cenas_odonto/` (ou em `blender/odonto_cenas.py`), partindo de
   `implante_unitario` (modelo completo). Receita, estilos de rótulo e armadilhas: references/cenas.md.
3. Prévia: `python tools/fazer_odonto.py <ids>` → monta `render/<id>.blend`, confere a cena (`CENA OK` ou a lista do
   que vai piscar) e faz `qa/<id>_previa.jpg`. Olhe só a folha; corrija e rode de novo.
4. Render + montagem: `python tools/fazer_odonto.py <ids> --render` em segundo plano (Cycles GPU, 48 amostras + OIDN,
   trava `render/.placa.lock`: um render por vez). Fim de cada id:
   `PRONTO saida/<id>.mp4 | duração | LUFS | pico | piscadas | MB` ou `AJUSTAR ... | motivo`. Olhe `qa/<id>_final.jpg`.
   Só som/textos: `--so-montagem`. ~4,4 s/quadro numa RTX 4060 Ti (~70 min para 32 s).
5. Muitos vídeos: fila que roda fora da sessão — `python tools/fila_odonto.py por <ids>`, `iniciar`, `status`,
   `parar` (para depois do vídeo atual). Vídeo consertado: apague `render/<id>/f_*.jpg`, `render/fila_odonto/feitos/<id>.ok`
   e `falhas/<id>.txt`, e ponha de novo.

## Kit (blender/odonto.py) em uma linha cada
`dente(tipo)` molar/molar_sup/premolar/canino/incisivo/incisivo_lat · `camadas(d)` dentina+polpa ·
`secao([fora..dentro], normal, pos, pai)` corte (pos 3 = fechado, 0 = meio) · `implante()` · `pilar()` ·
`coroa_protese()` · `broca()` · `bloco_osso()` rebordo + gengiva · `arcada()` · `alinhador(dentes)` · `faceta(d)` ·
`m_holo()` holograma · `anel_scan()` · `materializar()` · `parafusar()` · `girar()` · `orbita(cam, ...)` · `config_odonto()`.
Escala: 1 unidade = 1 cm. Testes de forma: `blender/odonto/teste_kit.py` e `teste_tipos.py`.
