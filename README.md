# rookbot

Bot simples para o **Rookzera** (servidor OpenTibia que permite bot, desde que o jogador
esteja no computador para responder o `!check`).

O cliente do Rookzera é o cliente moderno do Tibia (versão 15.25, Qt6). O bot **não mexe
no jogo nem lê a memória**: ele olha a tela e manda teclas e cliques, como uma pessoa.

## Planejado
1. Auto-heal / auto-mana, auto-eat, auto-ataque com lista de monstros a ignorar, alarme do `!check`.
2. Maker (runas + comida em outro personagem, outro cliente aberto).
3. CaveBot com gravador automático (posição pelo minimapa comparado ao mapa que vem no cliente).

O bot **nunca responde o `!check` sozinho**: só pausa e toca um alarme.

## Agora: programa de teste
Baixe `TesteRookbot.exe` em **Releases → Teste de janela** e siga as instruções da janela preta.
Ele descobre se o jogo aceita teclas e cliques com outra janela na frente.
