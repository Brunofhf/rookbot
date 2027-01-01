# rookbot

Bot simples para o **Rookzera** (servidor OpenTibia que permite bot, desde que o jogador
esteja no computador para responder o `!check`).

O cliente do Rookzera é o cliente moderno do Tibia (versão 15.25, Qt6). O bot **não mexe
no jogo nem lê a memória**: ele olha a tela e manda teclas e cliques, como uma pessoa.

O bot **nunca responde o `!check` sozinho**: só pausa e toca um alarme.

## Usar
Baixe `Rookbot.exe` em **Releases → Rookbot (versão mais nova)** e abra com o jogo aberto.
No menu, a bolinha ao lado de cada nome liga e desliga aquela parte:

- **Cura, Comida, Magias, Runas**: listas de regras (item da barra, magia ou tecla).
- **Ataque**: quais monstros atacar, prioridade e jeito de lutar.
- **Distância**: para arco, besta e lança. Mantém distância dos monstros e puxa flechas para o quiver.
- **CaveBot**: ● Gravar, ande pela caverna, ■ Parar, ▶ Seguir. Grava sozinho escada, buraco, corda e exani tera,
  tira corpos de cima do lugar de subir, e "Conferir rota" mostra o que falta.
- **Ajustes**: atalhos, posições na tela, alarmes, Telegram e o Histórico (botão "Juntar para o Claude").

Tudo fica em `rookbot_dados/`, ao lado do `.exe`.

## Testes
```
cd testes && python -m unittest        # caverna de mentira: gravar, seguir, subir, descer, corpos, distância
python testes/fumaca_janela.py         # abre todas as telas
```

## Programa de teste
Baixe `TesteRookbot.exe` em **Releases → Teste de janela** e siga as instruções da janela preta.
Ele descobre se o jogo aceita teclas e cliques com outra janela na frente.
