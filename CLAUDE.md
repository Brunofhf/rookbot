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

## Pendências para a próxima versão (o usuário está juntando tudo; não publicar antes)
- Alarme do !check dispara com outras mensagens do servidor (ex.: "Encontrou algum bug? Utilize o Report
  Cordinate…" vermelha centrada embaixo do personagem; "Cooldown Bosses!", "Daily Reward" laranja nos objetos).
  Corrigir: só tocar se a frase começar com "Sistema Anti-Bot" (comparar formato das letras). Pedir print
  real de um check. Prints em `/tmp/.../images/9.png` e `10.png` (podem sumir).
- Também dispara ao levar dano: sangue vermelho no chão em volta do personagem + números de dano + vários
  monstros juntos (print images/12.png). Mais um motivo para exigir o texto "Sistema Anti-Bot".
- Achador não achou "brown mushroom" na barra (F12, quantidade 100): o sprite é o mesmo, mas o texto "F12"
  (em cima, à esquerda) e o "100" (embaixo, largo) cobrem o ícone; a máscara só tira o canto de baixo à
  direita. Corrigir: ignorar as linhas de cima (rótulo da tecla) e as de baixo inteiras (quantidade), ou
  nota robusta. (9/12: no Severino funcionou, slot sem tecla e quantidade 2; o usuário disse que não precisa
  corrigir. Baixa prioridade: só falha quando "F12"/"100" cobrem o ícone.)
- Botões "↻" e "▲▼" aparecem como quadrado no Windows (Verdana não tem esses símbolos): desenhar o símbolo
  ou usar a fonte Segoe UI Symbol.
- Dois personagens (Pondox caçando + Severino no maker): a lista de personagens só atualiza ao abrir o bot ou
  no botão ↻ (aparece como quadrado). Fazer: atualizar a lista sozinho a cada poucos segundos; avaliar
  vários personagens na mesma janela do bot (abas). Hoje dá com dois Rookbot.exe abertos, mas o atalho
  liga/desliga padrão (Pause) é o mesmo nos dois: avisar para trocar num deles.
- Crocodile (está no bestiário) não foi reconhecido na Battle List: ficou "ainda não visto" e "Jogadores/NPCs
  ignorados: 2" (provavelmente os crocodilos). Centipede/Butterfly reconheceu. Investigar com print da
  Battle List (nota estrita depois de calibrar?). Paliativo: "Ver" → "É monstro".
- Food novo (pedido 9/12): comer quando estiver com fome e continuar comendo até ficar "full"; repetir.
  Plano: ler o tempo "Food mm:ss" da janela Skills (região nova "food", dígitos da fonte do jogo aprendidos de
  um print PNG): 00:00 = com fome → come a cada ~1,5 s até o tempo parar de subir (cheio). Alternativa: ícone
  de fome nas condições. Pedir print PNG (Save print for Claude).
- CaveBot no Pondox mostrou "Pos: ?" (print images/16.webp, layout com minimapa em ~x1735-1840, y0-80 da
  captura recortada). Conferir região minimapa com print PNG.
- Crocodile foi atacado na mão pelo usuário. CAUSA achada: na Battle List do Rookzera os nomes aparecem
  VERDES (print 16), e `vision.assinatura_nome` só aceita pixels claros SEM cor (saturação < 40) → máscara
  vazia/errada → vira "desconhecido". Corrigir: máscara do texto por brilho (canal máximo alto) sem exigir
  cinza. Conferir com print PNG da Battle List. Nomes cinza (Naji/Draeven no print 3) também têm que funcionar.
- Runa: aviso "Não achei 'light magic missile rune'" mas ela é usada (slot com tecla 4). Provável: durante o
  cooldown o slot fica escuro com "1.4" por cima e a imagem não bate. Corrigir: não avisar se o lugar já é
  conhecido / tolerar o escurecido do cooldown.
- "All Creatures" já funciona como "todos menos os com ✘" para monstros reconhecidos; explicar. O botão
  "✔/✘" também vira quadrado (mesmo problema de símbolo do ↻).
- Maker com o jogo MINIMIZADO (pedido 9/12: um char joga, o outro fica no trainer runando; às vezes invertem).
  Atrás de outra janela já funciona (PrintWindow). Minimizado o print vem vazio → hoje para ("Jogo minimizado").
  Plano: "modo minimizado" — sem enxergar, magia por tempo (intervalo aprendido enquanto visível: tempo entre
  um cast e a mana voltar ao valor; ou campo "a cada X s") e comida por minutos; cura/ataque/cavebot
  desligados. Testar se PostMessage (WM_CHAR + Enter) funciona na janela do Qt minimizada.
  Lembrar: "Clicar com o jogo atrás" marcado, senão clicar no item traz a janela para frente e rouba o foco.
- Dados do usuário recebidos (rookbot_dados.zip, 9/12; em scratchpad/dados_user, sem token do Telegram):
  print PNG sem perda 1920x1009 (Battle List: Rat + 6 Crocodile com nomes CINZA 192,192,192; Skills com
  "Food 00:19"; minimapa → posição (32050, 32241, 9) achada, nota 214), rota Crocodile.json (31 waypoints, z9).
  No Linux (DejaVu) o Crocodile desse print é reconhecido (0.995); Rat não. No Windows falhou — fontes do
  Windows ≠ fonte do jogo. Ideia forte: aprender os glifos da FONTE DO JOGO (bitmap fixo) de prints reais
  (Battle List, Bestiary Tracker, rótulos da Skills/Hunt Analyser) e montar o nome letra a letra → máscara
  exata para os 857 nomes. Máscara do nome por brilho (aceitar nome verde do print 16).
- Testado pelo usuário na v0.8 (9/12): Healing, Targeting, Runes, Food (item na barra) e Spells (rune maker adori min vis) funcionando;
  dois personagens com dois bots ok. Ele deixou o alarme do check desligado até a correção.
- Aviso: publicar (push) dispara o build e troca o .exe do release.
