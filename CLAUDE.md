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
