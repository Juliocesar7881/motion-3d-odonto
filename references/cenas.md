# Como escrever uma cena nova (blender/odonto_cenas.py)

Cada cena é uma função `nome(dur)` que monta tudo e devolve `dict(dur, eventos, rotulos)`:
- `eventos`: `{'t': s, 'som': impacto|whoosh|scan|broca|rosca|clique|brilho|encaixe|riser, 'dur'?: s}`.
  Ponha um som em cada coisa que aparece, encaixa ou se move rápido. Sons novos: função `s_<nome>` + `SONS`/`GANHO`
  em `tools/sfx_odonto.py`.
- `rotulos`: `{'t0', 't1', 'texto', 'sub'?}`. O 1º (com `sub`) é o título grande. Etapas: 2–3 palavras.

## Esqueleto (siga a ordem)
1. `estudio()` e `luzes_estudio(alvo)` (para arcada inteira: `escala=2`).
2. Modelos do kit. Escala: 1 = 1 cm. Rebordo: `bloco_osso()`, topo do osso em z=0, gengiva até z≈0,22; dente vizinho
   com a junção em z≈0,12.
3. Corte (CUTAWAY, o único jeito sem piscar): monte osso, gengiva e dentes (`camadas(d)` + `_alveolo(d, [osso, gen])`),
   depois `frente = metade_da_frente([gen, osso, dentes...])`, e só então os cortes PARADOS: `secao([gen, osso],
   normal=(0,-1,0), pos=0.0)` e `secao([d, dentina, polpa], ..., pos=0.0)`. Para abrir, anime `frente` (cai ≤0,12 por
   quadro e sai do quadro). Nunca anime o cortador através de dente/osso (`_abrir_corte` ficou só para compatibilidade):
   a face cortada muda a cada quadro e faz listras.
4. Peças que entram depois: `materializar(peca, [(t0, 0), (t0+0,6, 1)])` (surge por transparência perto do lugar) e
   desce devagar até o encaixe; saída: `materializar(peca, [(t, 1), (t+0,5, 0)])`. Obrigatório para peça com rosca ou
   estria (implante, broca). `_escondido()` (voar de fora do quadro) só para peça lisa e devagar.
5. Animação: `kf()` do kit (BEZIER suave; BACK para encaixe com sobra). Giro: `girar(obj, t0, t1, voltas)` (limita a
   15°/quadro). Luz/efeito: material próprio + `brilho(mat, [(t, força)...])` ou `onda_luz()`; nunca escala 0→1 à vista. Furo que acompanha a ponta da broca:
   `_furo()` + `_ponta(cortador, z, t)`. Rosqueado: `parafusar(obj, z0, z1, t0, t1, voltas)`.
6. Câmera: `Cam('cam', lente=50, fstop=2.8)`; `cam.chave(t, pos, alvo, lente)` e `orbita(...)`; termine com
   `cam.mao(0.006, 40)` (tremida mínima de mão) e `bpy.context.scene.camera = cam.o`.
7. Registre em `CENAS`.

## Armadilhas já resolvidas (não repita)
- PISCADAS do 1º render: broca a 96°/quadro (estrias pulando), corte e furo com borrão de deformação (listras
  marrons e pedaços sumindo), anel do scanner e onda de encaixe saindo de escala 0 em 1 quadro (viram disco cheio) e
  peças teleportando de z=9. Tudo isso agora é barrado por `checar_cena` antes do render.
- 2º render (16/12), achado pelo `checar_piscar` depois do render: luz com brilho 0 vira anel PRETO (m_emissao agora
  mistura com transparente e `brilho()` apaga os dois); camadas do corte a 0,003 tremiam nas raízes (0,01 resolve,
  testado em trecho); peça que entra/sai rápido cruza a tela em 1–2 quadros e vira clarão (limite 0,12 por quadro e
  parada de 0,05 s na borda do quadro, fora da vista).
- 3º pedido (16/12, "flick nas sombras"): filetes escuros/vermelhos piscando nas bordas do furo e na junção das peças.
  Causa: superfícies no mesmo lugar com peça girando (furo do raio exato da broca; rosca do implante mais larga que o
  furo cruzando a face do corte; broca à frente do fundo do furo; ponta do implante abaixo do fundo; base do pilar
  dentro do implante). Regra 5 + `_checar_contato` (BVH) barram isso antes do render. O furo segue a ponta da
  ferramenta quadro a quadro (`_furo_segue`) e é sempre FOLGA_FURO maior que a peça mais larga que passa nele.
  `location` de `pilar()` é o CENTRO (base = centro − 0,21). Peça com alfa 0 sai do render (`materializar` liga
  `hide_render`). Render: 48 amostras, limiar 0,01, OIDN, filtro de brilho 3, limite indireto 3 (metal sem
  anisotropia/relevo): ~40% menos ruído "fervendo" nas sombras, medido com 2 sementes (`teste_ruido.py`).
- 4º pedido (16/12, "os dentes do lado ficam piscando a iluminação"): listras claras/escuras piscando na raiz dos
  dentes vizinhos. Causa: faces COLADAS paradas (z-fighting), não ruído. (1) `_alveolo` usava o próprio dente como
  molde; depois do `secao` ele vira meio dente e a fatia da frente do osso (0,01) não era cavada: a face do corte do
  osso ficava no mesmo plano da face da dentina. Agora o molde é uma cópia do dente inteiro inflada 0,006 (folga de
  ligamento). (2) A gengiva era um bloco cheio por cima do topo do osso: todo alvéolo/furo fazia duas paredes no mesmo
  lugar. Agora `bloco_osso` faz a gengiva = gengiva − osso (capa) e mais curta nas pontas (0,99). (3) `metade_da_frente`
  recebe `recuos` = passo de cada camada do `secao` (sem fatia dupla). (4) Implante: núcleo sem tampa no topo (colava no
  colar) e rosca entra/sai em 0,05 volta. Broca: marcas a 1,03 do raio. Fantasma em z 0,02. (5) Fundo do furo com folga
  0,0317 ("quebrada"): exato em z=0 o booleano falhava num quadro. (6) Anéis de luz e holograma `so_camera` (não acendem
  dente) e longe dos vizinhos (scan raio 0,55 até z 0,28; encaixe 0,52→0,58).
  Conferência nova no `checar_cena`: `_checar_coladas` (faces de objetos diferentes a <0,002 e viradas para o mesmo
  lado; triângulos, não n-gonos) e `_checar_luz` (anel de luz atravessando/raspando peça). Medir no vídeo: brilho por
  dente com a caixa projetada do Blender e mapa de sobe-desce compensando o movimento (scratch luz_caixas/zoom_mapa).
  Leitura de trecho de MP4 com ffmpeg: `trim=...,setpts=PTS-STARTPTS`, senão os primeiros quadros vêm repetidos.
- Teste de trecho: `blender -b render/<id>.blend -P blender/odonto/teste_trecho.py -- <pasta ABSOLUTA> f0 f1 50 24`
  e `python tools/checar_piscar.py <pasta>`. Caminho relativo no Blender cai em C:\ (aconteceu em 16/12).
- `secao`: a camada de DENTRO vem depois na lista e é cortada mais perto da câmera; sem isso a face de fora cobre a
  de dentro. Corte que gira com o objeto: `pai=objeto`. pos 3 = nada cortado (NÃO -3: isso corta tudo).
- Gengiva antes do osso na lista do corte, senão a gengiva maciça cobre o osso.
- `alinhador()`/`faceta()` chamam `view_layer.update()`: sem isso a matriz dos dentes recém-posicionados vem velha
  e a placa sai deslocada.
- Material de vidro puro some em cima do dente branco: o alinhador é fosco e azulado de propósito.
- Suavização forte some com tubos finos (canais): a polpa usa remesh fino e pouca suavização.
- Peça que ainda não entrou: esconder fora do quadro (z=9), não deixar parada no alto da cena.
- Câmera de frente para a parede da gengiva FECHADA fica feia (bloco rosa enche a tela). O plano final que vende é a
  volta com o corte ABERTO (coroa + pilar + implante no osso, polpa dos vizinhos): órbita raio ~4,9, altura 0,9–1,5,
  ±12–24°, lente 46. O cartão final cobre os últimos 2,8 s.
- Trava da placa: só pelo `fazer_odonto.py` (ele espera). Nunca crie/apague `render/.placa.lock` à mão num teste:
  em 15/12 isso apagou a trava de outra sessão.

## Ideias de cenas 
implante unitário (pronta) · alinhador invisível (arcada + `alinhador`, dentes girando/andando em etapas) · lentes de
contato dental (`faceta` sobre incisivos, desgaste mínimo) · tratamento de canal (`camadas` + lima entrando no canal,
polpa saindo, obturação dourada) · All-on-4 (arcada sem dentes, 4 implantes inclinados, prótese descendo) · enxerto
ósseo e levantamento de seio · cárie avançando em camadas + restauração · periodontite (tártaro, retração, perda
óssea) · siso incluso · clareamento (cor mudando) · ponte fixa · bruxismo + placa.

## Estilos de rótulo (montagem)
`{t0, t1, texto, sub?, estilo?}` — estilos: titulo, passo, numero (n), contador, selo (selo, cor: vermelho|verde|ciano),
pergunta, dado, tag (lado: esq|dir), lado (lado: esq|dir). O cartão final cobre os últimos 2,8 s (texto em `marca.json`).
