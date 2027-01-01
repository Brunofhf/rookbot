# CLAUDE.md — rookbot

Fale com o usuário em **português do Brasil**, linguagem simples (ele não é desenvolvedor).
Ele roda tudo no Windows dele; daqui não dá para testar no jogo: mande `.exe` pelo GitHub
Actions (Releases) e peça o resultado.

- Jogo: Rookzera (OpenTibia), cliente moderno do Tibia **15.25** (`client.exe`, Qt6), dois monitores.
  O servidor permite bot, mas não 100% AFK: aparece mensagem laranja pedindo `!check` e uma pergunta.
  **O bot nunca responde o check**: pausa e toca alarme.
- Abordagem: ler a tela + mandar teclas/cliques. Sem injeção de DLL e sem ler memória.
- O cliente traz o mapa completo em `Client/assets/minimap-<escala>-<bx>-<by>-<andar>-<hash>.bmp.lzma`
  (formato CIP: bytes zero + `70 0A FA 80` + tamanho varint + cabeçalho LZMA-alone a partir de `5D 00 00`;
  bx*32 / by*32 = coordenada do canto). Base para o CaveBot achar a posição.
- Ordem: 1) heal/mana/eat/ataque com ignorados/alarme do check; 2) maker; 3) CaveBot com gravador.

## Código
- `main.py` → `rookbot/janela.py` (tkinter, sempre por cima), `rookbot/motor.py` (laço ~8x/s),
  `rookbot/vision.py` (numpy, testável no Linux), `rookbot/win.py` (Win32: PrintWindow, PostMessage).
- Teste de janela (7/12/2026): PostMessage de tecla funciona com o jogo atrás; PrintWindow funciona;
  clique por PostMessage ainda não confirmado (o teste marcou o ponto fora do jogo).
- Posições padrão medidas no layout do Pondox (área interna 1920x1009): ver `config.PADRAO`.
  Barra de mana enche da direita para a esquerda; a porcentagem conta colunas coloridas.
- Battle List: barrinha de vida com borda preta (5 px de altura) debaixo de cada nome; o monstro é
  reconhecido pela máscara do texto do nome (sem OCR). Quadrado vermelho do ataque ainda não visto num print.
- Smoke test no Linux: python3.12 (tem tkinter) + xvfb-run, trocando `rookbot.win` por um stub.
- v0.2: atalho liga/desliga por módulo (cura, comida, magias, ataque, runa; `config.MODULOS`), prioridade
  (primeiro da lista / menor vida), "Só os da lista", nomes digitados (`texto.py`: desenha o nome com fontes do
  Windows; sem calibrar exige nota ≥0.94 e folga; depois que um nome conhecido tem imagem, calibra a fonte).
- v0.3 (8/12/2026): visual estilo Tibia (menu lateral Healing/Food/Spells/Runes/Targeting/CaveBot/Settings,
  listas com ícone, Add/Edit, Enable + Set Key). Config v3 (`config.PADRAO`, chaves em inglês por módulo).
  Ação = item (acha o ícone na barra de ações com OpenCV e clica), magia (digita no chat) ou tecla.
  `ferramentas/extrair_dados.py` tira do cliente `rookbot/dados/itens.json` (comida/potion/runa/ferramentas com
  ícones 32x32) e `criaturas.json` (bestiário). Barra de ações desenha o ícone 1:1 (match exato no print).
  Testado pelo usuário na v0.2: ataque (clique com jogo atrás) OK, teclas F com jogo atrás OK (runa, comida).
- v0.4: jogadores/NPCs fora do Targeting: `texto.Reconhecedor` compara o nome da tela com o bestiário
  (`criaturas.json`) + nomes digitados (pré-filtro por largura com `getlength`; tolerante ≥0.94 e folga 0.05;
  calibra a fonte com os acertos e passa a comparar pixel a pixel, folga 0.04). Não reconhecidos ficam em
  `Motor.desconhecidos` (botão "Ver" → "É monstro"). Janela redimensionável livre (toolwindow, sem
  min/max), menu vira só ícones abaixo de 470 px, tamanho salvo em `rookbot_dados/_janela.txt`.
- v0.5: fundo no cinza do Tibia (`#474747`), topo compacto: botão ON/OFF pequeno, sem barras de HP/MP,
  linha com só os módulos ligados (ou o problema: jogo não achado/minimizado). Título das seções cinza.
- v0.6: `rookbot/estilo.py` desenha os botões como no cliente (pedra com textura, relevo, contorno preto,
  texto com sombra; fonte Verdana Bold via PIL, escala pelo zoom do Windows). `Botao` aceita
  `.config(text=, fg=, command=)`; `selecionar()` para o menu. Listas em moldura afundada (`painel().dentro`).
- v0.7: CaveBot com Auto Recorder. `mapa.py`: posição (x, y, andar) comparando o minimapa da tela
  (região `minimapa`) com o mapa explorado que o cliente salva em `Client/minimap/Minimap_Color_X_Y_Z.png`
  (pasta achada pelo processo do jogo, `win.pasta_cliente`) + andar 7 de fábrica em `dados/mapa/`.
  Zoom do minimapa descoberto sozinho (blocos constantes), cores exatas (paleta múltipla de 51); com cores
  suavizadas tenta de forma tolerante (lento, no máx. a cada 5 s). `cavebot.py`: grava walk a cada N sqm e,
  quando muda de andar, um waypoint step/use/rope (palpite: tecla da corda ou clique direito recente).
  Seguir: anda clicando no minimapa; para mudar de andar clica na tela do jogo (região `jogo`, 15x11
  quadrados) e, se não funcionar, tenta os outros jeitos e guarda o que deu certo. Rotas em
  `rookbot_dados/rotas/<nome>.json`. Para quando tem monstro para matar ("Stop to kill").
  Simulação completa passou no Linux; 9/12 o usuário testou numa cave: CaveBot funcionou ok.
- v0.8: alarme do !check refeito pela página do servidor (texto laranja sobre o personagem + mensagem
  vermelha "Sistema Anti-Bot: ..." na tela e no Server Log; 2 minutos para responder `!check <palavra>`).
  `vision.aviso_check`: frase colorida com contorno preto, larga (>22% da tela) e centrada no personagem
  (dano e fala de monstro não contam); também linha vermelha nova no chat. Contagem de 2:00 na janela
  (vermelha nos últimos 30 s, bipe mais forte), Enter com o jogo na frente = respondeu (desliga o alarme;
  se vier outro check, toca de novo). Aviso no celular pelo Telegram (`notificar.py`, token/chat ID em
  Settings, ficam só no config local). CaveBot/ataque/magias param durante o check; cura e comida não.
  **Pedido do usuário para responder o check sozinho: recusado** (burla o anti-bot do servidor). Se virar
  ferramenta oficial, a isenção tem que ser feita no servidor pelo dono (Léo), não no bot.
  Cores reais do texto do check ainda não vistas num print do jogo (testado com texto desenhado).

- v0.9 (9/12/2026): **fonte do jogo** aprendida de um print PNG do usuário (`dados/fonte.json`, script
  `ferramentas/aprender_fonte.py`; Skills, Hunt Analyser, Battle List e chat usam o mesmo bitmap). `fonte.py`
  monta qualquer texto pixel a pixel (`compor`); conferido igual ao print (Crocodile, Rat, linha do chat).
  Letras que faltam (k W O z N Q U q ' Y - J Z j) são aprendidas sozinhas: quando um nome da Battle List
  bate em todas as letras conhecidas e só um nome do bestiário serve, as novas vão para
  `rookbot_dados/fonte_aprendida.json`. Battle List: máscara do nome por brilho (aceita nome verde);
  `Reconhecedor.pela_fonte_do_jogo` primeiro, fontes do Windows depois.
  **Alarme do !check**: só com a frase VERMELHA "Sistema Anti" (letra a letra, palavras procuradas
  separadas, anel de 1 px sem a cor em volta) nova no chat ou na tela; a frase BRANCA "Sistema Anti"
  desliga; Enter/"Já respondi" também. Sai `aviso_check` (falsos alarmes). Testado com texto desenhado na
  fonte do jogo; cor real ainda não vista num print.
  **Vários personagens numa janela só**: um `Motor` por personagem, todos rodando; a lista só escolhe qual
  aparece. Atalhos valem para o personagem com o jogo na frente (senão o mostrado). Lista atualiza a cada 4 s.
  **Food "When hungry"**: acha o rótulo "Food" (Skills), lê mm:ss; em 00:00 come a cada 1,6 s até o tempo
  parar de subir. Sem Skills: a cada N min. **Modo minimizado**: magia por tempo (aprendido com o jogo
  visível ou "Minimized: every X s") e comida a cada N min no último lugar visto; cura/ataque/CaveBot
  parados. Não testado no Windows se PostMessage funciona com o Qt minimizado.
  Achador de item: lugar conhecido vale 45 s mesmo escurecido (cooldown); confere sem as faixas de cima/baixo
  ("F12", "100"). Símbolos ↻ ▲ ▼ ✔ ✘ dos botões com a Segoe UI Symbol.
  Pedido 9/12 que motivou: Severino parou de runar quando o usuário trocou o personagem na lista do bot.

- v0.10 (9-10/12/2026), pedido "faz as alterações + varredura, deixa o mais pro possível":
  **Quadrado do ataque** no Rookzera é vermelho ESCURO (~145,45,45; prints 26/29) e o bot procurava r>170 →
  nunca via o ataque ("Cliquei mas não vi..." e runa falhando). `esta_atacando`: r>110 e r-max(g,b)>55.
  Clique de ataque que não pegou: tenta de novo a cada ~2,5 s (aviso só depois de 3 falhas).
  **Barra como relógio**: `Achador.estado` → "pronto" (ícone nítido) / "espera" (escurecido, cooldown) /
  None; item em cooldown não é clicado; depois de usar, `_conferir_usos` vê se escureceu em 1,2 s, senão
  libera tentar de novo. Delay vira tempo mínimo (padrão runa 0,5 s), editado em SEGUNDOS (guarda ms).
  Simulação com cd 3 s: runa a cada ~3,0 s, primeiro clique falho refeito em 0,6 s.
  **Tempo por regra** (`id(r)`), não pelo índice (▲/▼ trocava os tempos: utani hur 2x em 23:45).
  Coluna **Now** nas listas (pronta / em X s / mana N / cooldown na barra / sem alvo / não achei na barra).
  **Números da barra** ("148/180", fonte do jogo, texto branco): mana em pontos de verdade e Max mana
  preenchido sozinho. **Minimapa achado sozinho** (`vision.achar_minimapa`: maior quadrado de cores da
  paleta do mapa, múltiplos de 51, na metade direita; testado no print e com o minimapa mudado de lugar);
  o CaveBot tenta quando perde a posição (a cada 5 s) e salva a região. Aviso claro do gravador sem posição.
  Posição pelo minimapa só a cada 1 s quando CaveBot/gravador desligados (laço mais leve); aviso "Bot lento"
  se a volta passar de 0,6 s. Título da seção mostra o personagem ("Targeting — Severino").
  Dwarf: espaçamento por letra + quadrado vermelho fora da máscara do nome (já descrito abaixo).
  Ficou para depois: Nearest (paliativo: Battle List do cliente ordenada por distância), Chase/Stand (o
  cliente já guarda o modo; dá para escolher lá), Kite, rota automática pelo minimapa (usuário concordou
  que o gravador bom basta).

- v0.11 (9/12/2026), pedido "faz todas agora": **Targeting** ganhou Priority **Nearest** (procura o nome da
  criatura em cima dela na tela do jogo, `vision.nomes_na_tela`, molde da fonte com folga 12%; se não achar,
  fica a ordem da Battle List) e **Mode** geral + por criatura (botão "Mode": Default/Client/Chase/Stand/Keep
  distance). Chase/Stand = o bot aperta a tecla que o usuário pôs no Hotkeys do cliente (Chase key/Stand key;
  de novo a cada 30 s). **Keep distance** = Stand + passos com as setas (`win.SETAS`) quando o alvo (quadrado
  vermelho puro na tela, `vision.alvo_na_tela`, conferido nos prints 24-29) fica a menos de Distance sqm;
  se o passo não afastou, tenta outra direção. Nearest e kite não testados no jogo (prints webp com perda).

- v0.12 (10/12/2026), pedido "versão boa para usar por dias + CaveBot melhor": **CaveBot** retoma depois da luta
  no waypoint mais perto entre os próximos 7 (sem pular mudança de andar), não conta o tempo da luta para pular
  waypoint, espera 1 s depois de cada morte (loot automático do próprio jogo; usuário NÃO quer tecla de loot),
  desvia quando clica e não sai do lugar por 3 s (passo de lado pela tela do jogo), e depois de 3 waypoints
  pulados seguidos volta ao mais perto. Botão "Add here" (waypoint na posição atual). **Alarmes extras**
  (`Motor.avisar`: bipe + Telegram, sem repetir): jogador/desconhecido na Battle List (desligado por padrão),
  vida abaixo de X%, CaveBot parado 2 min, jogo fechou. **Atualização automática** (`atualizar.py`): lê
  `versao.txt` do release `rookbot` (o build publica junto do .exe), baixa o .exe novo, renomeia o atual para
  `.old.exe` (Windows deixa renomear .exe rodando), reabre com `PYINSTALLER_RESET_ENVIRONMENT=1`; instala sozinho
  quando todos os bots estão OFF (ou Settings → Update now); confere a cada 30 min. **Precisa do repositório
  público** (o dono escolheu deixar o rookbot público em 10/12); sem isso o download dá 404.

- v0.12.2 (10/12, print 31.webp): Severino parou de atacar com 3 Dwarfs na Battle List porque o jogo abriu
  Player Guide/Quest Tracker no painel e a **Battle List desceu** (região salva ficou em cima das outras
  janelas → 0 entradas). `Motor._seguir_battle`: confere o título "Battle List" (fonte do jogo) 22 px à
  esquerda/8 acima da região; se sumiu, procura na tela (no máx. a cada 5 s, ~0,15 s) e move a região mantendo
  o tamanho. v0.12.1: .exe dentro da `rookbot_dados` usa a própria pasta.

- v0.12.3 (10/12, print 33.webp): **Nearest** pelo nome na tela falhava (webp e nomes iguais: dois "Dwarf"
  davam a mesma distância → ordem da lista → atacou um a 4 sqm com outro colado). Agora `vision.barras_na_tela`
  acha as barrinhas de vida (borda preta ~31x4 px, não escala) em cima das criaturas → (dx, dy, vida%);
  `_mais_perto` liga a mais perto da tela à entrada da Battle List com a mesma vida (±12); `_trocar_para_perto`:
  atacando um a 3+ sqm e tem um colado (1 sqm) → troca (no máx. a cada 3 s). Testado no print: 97% colado →
  2ª entrada (100%). v0.12.4 (print 34): o usuário QUER usar a pasta onde o .exe está (a de
  dentro: Área de Trabalho/rookbot_dados/rookbot_dados) → voltou a regra da 0.12.1 (exe dentro de uma pasta
  rookbot_dados = usa ela), sem juntar pastas.

- v0.12.6 (10/12, print 40.webp): Pondox "não reconheci o minimapa" em partes da cave de dwarf que o
  Severino gravou (cada personagem roda num cliente/pasta diferente; o mapa explorado é por cliente, e o
  cliente traz de fábrica só o andar 7). Agora `mapa.juntar_no_compartilhado` copia os `Minimap_Color_*` de
  todo cliente para `rookbot_dados/mapa_explorado` (pixel a pixel, só quando o arquivo muda) e todos os
  personagens leem dali: o que um explorou, os outros reconhecem.
- v0.12.7 (10/12, print 43.webp): a causa real era outra: o mapa salvo TINHA a cave (marcas verdes iguais),
  mas a tela mostrava corredores que o arquivo ainda não tinha (preto no salvo) e isso estragava a nota.
  `Mapa._comparar`: diferença média só onde o salvo conhece o lugar (4 matchTemplate TM_CCORR), exige 60%
  conhecido. Busca tolerante testa todos os zooms e fica com o melhor (antes aceitava andar errado). No print:
  32012, 32285, 8 = waypoint 5 (zoom 4). CaveBot perdido >3 s: `_voltar_conhecido` clica no minimapa rumo ao
  último waypoint alcançado (conta a partir da última posição reconhecida); 4 cliques sem se achar → waypoint
  anterior; quando reconhece de novo, segue do waypoint mais perto.
- v0.12.8 (10/12, print 44.webp, Severino gravando cave de larvas nova): **aprende o mapa da tela** —
  `Mapa._aprender`: com cores exatas, nota < LIMITE/10 e ≥80% conhecido, copia os quadrados novos do minimapa
  para o mapa na memória e (a cada 30 s / ao reler) para `rookbot_dados/mapa_explorado`; assim entrar numa área
  nova vai ampliando o mapa passo a passo (simulação 40/40). Busca no mapa inteiro no máx. a cada 2 s (perdido
  dava "Bot lento 0,7 s"); perto da última posição procura também andar ±1 (troca de andar continua rápida).
- v0.12.9 (11/12, prints 45/46, rota "larva" do Severino): waypoint Ladder ↑ (32077,32111,6 → 32078,32112,5)
  clicava com o direito só em "para - wp" (1,1) e (0,0) ("Sorry, not possible"), depois tentava corda sem ter
  corda e ficava avisando "ponha a corda". Agora ladder tenta primeiro `para - (0,1)` (no Tibia você aparece
  1 sqm ao sul da escada → aqui (1,0)), depois os 8 vizinhos (pisar em d logo na 3ª tentativa, caso tenha
  sido gravado errado); corda só é tentada se tiver tecla/rope na barra (ou se o waypoint for de corda).

- v0.13.0 (1/1/2027, publicada no mesmo dia com o ok do usuário):
  **CaveBot refeito**: tipos walk/step/use/rope/**tera** (rotas antigas continuam valendo). Corda, tera e escada para
  cima: você aparece 1 sqm ao sul do lugar (`para - (0,1)`); buraco: aparece embaixo. O amarelo do minimapa
  (255,255,0) marca esses lugares e é usado para achar o quadrado certo. Gravando, os botões Escada/Corda/Tera valem
  para a próxima mudança de andar ou a que acabou de acontecer (`marcar`); tera também é percebido pela mana.
  `conferir(rota)` acha trocas de andar que faltam e `consertar` põe (com `palpite`, "?" na lista). Corpo em cima:
  `_limpar` arrasta para o lado. Perdido: `_reencontrar` só usa ponto aonde dá para chegar andando (`mapa.distancias`).
  Monstro que não perde vida em `desistir_s` é largado. **Mapa**: `_zoom` ignora preto, compara andares vizinhos e
  tem margem na borda (antes ficava cego em andar pequeno).
  **Distância** (`distancia.py`): recua olhando um passo à frente, entre mínima e máxima; flechas no quiver por tecla
  (Equip na barra) ou arrastando da mochila (regiões `mochila`/`quiver`). Não lê a quantidade de flechas ainda.
  **Histórico** (`registro.py`): `rookbot_dados/` guarda o que o bot fez; "Juntar para o Claude" faz o
  `para_claude_*.zip` sem o token do Telegram. Peça esse zip quando ele relatar problema.
  **Janela** em português: luz no menu liga/desliga, abas, CaveBot com Gravar/Seguir/Parar, mapa da rota, Desfazer.
  Valores guardados na config continuam em inglês ("Nearest", "Keep distance"...): a tela só traduz.
  **Não testado no jogo**: arrastar corpo/flecha com o jogo atrás, setas com o jogo atrás, exani tera, tecla Equip.

- v0.13.1 (1/1/2027, prints do Pondox gravando "orc wolf" nos andares 10 a 12, caverna nova): gravação e buraco 11→12
  funcionaram no jogo. (1) "posição: ?" era só a janela lendo `status` no meio da volta. (2) O nome da rota voltava para
  "larva": "Limpar tudo" guardava o nome antigo e parar de gravar redesenhava o campo; agora o nome digitado fica em
  `_digitado`, rota nova nasce sem nome e é salva ao parar (`_cave_dar_nome`, nunca por cima de outra); abrir rota
  gravando é recusado; rodinha do mouse não troca mais a escolha. (3) **Andar desconhecido**: `Mapa._ancorar` usa a marca
  amarela (mesmo x,y nos dois andares) para se achar; o deduzido vai para `rookbot_dados/mapa_provisorio` (só vale onde
  não há mapa do jogo; some se o do jogo não combinar). Com dúvida, não chuta. Limite: andares iguais empilhados
  (torre) podem confundir se um deles ainda não estiver no mapa. Abrir o bot já dentro de lugar desconhecido continua
  sem posição (`LUGAR_NOVO`): voltar até lugar conhecido ou relogar (o cliente parece salvar o mapa ao sair).

  **Lutar num canto** (`canto.py`, pedido do usuário, print com 8 minotauros em volta; Ataque → Opções, vem desligado): com N+
  monstros anda de seta até 4 quadrados para onde menos vizinhos são livres no mapa. Simulação no mapa dele: cercado por
  5+, a média colada caiu de 5,9 para 4,3. Não testado no jogo (setas com perseguir ligado, caixas que o mapa não mostra).

  **Escada larga gravada como "de mão"** (prints na cave dos minotauros, 12→11): quem sobe por escada de pisar aparece ao NORTE
  (ou ao lado) da marca amarela; de mão/corda/tera, ao SUL. `_de_pisar` usa isso na gravação e, em rota já gravada errada,
  tenta pisar primeiro. Escada que sobe para o sul é igual no mapa: tenta pisar na 2ª. Botão do jeito com uma subida
  selecionada na lista muda aquela, mesmo gravando.

## Testes e publicação
- `testes/`: `falso.py` (rookbot.win de mentira), `mundo.py` (mini Tibia), `test_*.py`, `fumaca_janela.py`.
  Rode as partes em paralelo (`python -m unittest test_cavebot` etc.; `test_completo` leva ~1 min).
- `build.yml`: todo push roda os testes e gera o .exe como artifact; **só o ramo principal publica no release**, e o
  release atualiza sozinho o bot de quem usa. Suba o número da versão antes de publicar.

## Pendências
- 9/12 (print 26.webp, Severino em dwarfs): "Dwarf" não reconhecido. Causas: (1) "rf" encosta (gap 0) e a
  fonte usava o vão padrão do r → agora cada letra tem "depois" (lado direito) e "esq" (lado esquerdo; f e t
  = -1), ajustados por mínimos quadrados nos pares do print (489 de 490 exatos); (2) o quadrado vermelho do
  ataque entrava na máscara do nome → `assinatura_nome` ignora pixels vermelhos. Testado no webp: 3/3 Dwarf.
  Commit com [skip ci] (ainda não publicado). Severino também mostrou "não reconheci o minimapa": o layout
  dele tem o minimapa em ~x1725-1830, y25-135; ele precisa marcar a região Minimap em Settings → Posições.
- 9/12 (print 27.webp): Auto Recorder do Severino não grava ("Pos: ?") — mesma causa: região Minimap é a do
  layout do Pondox; o do Severino fica em ~x1752-1860, y28-137. Melhorias: (1) achar o minimapa sozinho
  (procurar o quadrado do minimapa no canto de cima à direita / testar candidatos contra o mapa);
  (2) com o gravador ligado e sem posição, mostrar aviso claro "não sei onde você está: marque o Minimap em
  Settings → Posições" em vez de só "Pos: ?". Obs.: o mapa explorado é relido a cada 1 min; área nunca
  explorada só entra depois que o cliente salva o arquivo do minimapa.
- Pedido 9/12: diminuir o tempo entre runas de ataque. Hoje: regra com Delay (espera_ms, padrão 2000) e só
  usa quando já vê o quadrado vermelho (atacando). O jogo tem ~2 s de exhausted para runa ("You are
  exhausted." apareceu no print 26). Ideias: padrão 1000-1200 ms e tentar de novo logo se não foi
  (medir pelo cooldown da barra: slot escurecido = usou); usar a runa já no mesmo passo do clique de ataque.
- 9/12 (print 28.png): "o tempo não bate" (runa com Delay 1000; cd real da runa no servidor = 3 s, a barra
  mostra "3.3"). Causa provável: o bot não sabe se a runa saiu; clica no exhausted, conta como usado e espera
  o Delay de novo → intervalo real vira múltiplo do Delay acima do cd (ex.: 1 s → ~4 s; 3 s → até 6 s).
  Plano: usar o próprio slot como relógio: no lugar conhecido, ícone nítido (match exato) = pronto → usa;
  escurecido/"3.3" = esperando. Delay vira só mínimo (~0,5 s anti-duplo-clique). Mesma ideia para magia que
  estiver na barra. Também: laço por personagem demora ~0,3 s (minimapa ~0,15 s por volta mesmo com o
  CaveBot desligado) → localizar só com gravador/CaveBot ligado ou a cada 1 s; mostrar tempo do laço.
  Usuário disse "não só na runa": perguntar qual outro (utani hur saiu 2x em 23:45 — índice da regra muda
  ao mover com ▲/▼ e `_t["spell{i}"]` fica trocado; chavear o tempo pela regra, não pelo índice).
  Resposta: foi o **utani hur** (Delay 60 s): saiu 2x em 23:45 e depois ficou 6 min sem sair (23:47→23:53).
  Fazer: tempo por regra (id fixo), mostrar na lista "próxima em Xs" ou o motivo de não usar (mana abaixo,
  esperando Delay, alarme), e conferir se o texto digitado chegou (linha "Pondox [26]: utani hur" no chat).
- Compatibilidade: o usuário está salvando rotas do CaveBot (`rookbot_dados/rotas/*.json`) e configs de
  personagem; versões novas têm que continuar lendo esses arquivos (não mudar o formato sem converter).
- Pedir print real de um check (cor e se aparece no Server Log/tela) para confirmar o alarme.
- Se o modo minimizado não funcionar no Qt, sugerir deixar o jogo atrás (não minimizado).
- Ideia do usuário (9/12, só anotar): modo de ataque no Targeting por criatura ou geral: **Chase** (segue o
  alvo), **Stand** (fica parado; bom para não puxar respawn) e **Kite/andando** (ataca andando, mantendo
  distância; bom para caçar com flechas). Chase/Stand: o cliente já tem esses botões (clicar neles ou atalho).
  Kite: precisa achar o monstro na tela do jogo e dar passos para longe; mais trabalhoso.
- Relato 9/12 (v0.9): parou de atacar um crocodilo e não voltou sozinho. Usuário vai mandar print se
  repetir. Suspeita no código: em `Motor._ataque`, depois de um clique sem quadrado vermelho, se a Battle List
  continua igual (`sig_antes == assinatura`) ele só avisa e retorna, e nunca limpa `self._clique` → não
  clica de novo enquanto a lista não mudar. Corrigir: tentar de novo a cada ~3 s.
  CONFIRMADO pelo usuário (print 23.webp): aviso "Cliquei mas não vi o quadrado vermelho" e o Pondox parado
  com crocodilos em volta. Corrigir na próxima versão.
- Spell por tempo (utani hur a cada 60 s): já funciona com Delay 60000 ms + MP >= 60 pontos; o problema era
  "Max mana" errado (Pondox = 180, não 175). Ideia: ler o "148/180" da barra de mana e preencher sozinho;
  mostrar Delay em segundos.
- Training Machine (Severino no trainer, print 24.webp): usuário quer que o Targeting considere. Nome verde na
  Battle List, fora do bestiário; digitado na lista ele entra no reconhecedor, e todas as letras já estão na
  fonte → a v0.9 deve reconhecer. Atenção: no print ele adicionou na lista do PONDOX (janela "Rookbot ·
  Pondox"), por isso "ainda não visto". Tem que adicionar com o Severino escolhido no bot. Conferir na
  próxima versão; talvez deixar a lista do Targeting mostrar de qual personagem é mais claramente.
  9/12 (print 25.webp): com o Severino escolhido, Training Machine RECONHECIDO (v0.9 ok).
- (Feito na v0.11) Pedido: prioridade "Nearest" (mais perto). Hoje "First in list" pega um trainer longe. Paliativo dado:
  ordenar a Battle List do cliente por distância (botão ▼ da Battle List → Sort by distance) e usar
  "First in list". Na próxima versão: opção "Nearest" + dica na tela (ou achar o monstro na tela do jogo
  pela barrinha de vida/nome e medir a distância até o centro).
- Testado pelo usuário na v0.8 (9/12): Healing, Targeting, Runes, Food (item na barra) e Spells (rune maker adori min vis) funcionando;
  dois personagens com dois bots ok. Ele deixou o alarme do check desligado até a correção.
- Aviso: push no ramo principal dispara o build e troca o .exe do release.
