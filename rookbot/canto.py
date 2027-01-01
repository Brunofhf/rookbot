"""Cercado por vários monstros: anda até um canto, beirada ou corredor perto, onde menos deles alcançam você.

Em campo aberto 8 monstros batem ao mesmo tempo; num canto, 3; num corredor, 2. O mapa diz quais quadrados são
parede. Anda com as setas, no máximo alguns passos, e depois fica parado lutando ali.
"""

import time

from . import mapa, vision, win
from .distancia import SETAS

RAIO = 4            # até quantos passos vale a pena andar
GANHO = 2           # só sai do lugar se pelo menos 2 monstros a menos alcançarem
MAX_PASSOS = 8      # por luta


def abertos(livre, x, y):
    """Quantos dos 8 vizinhos dão para um monstro ficar e bater."""
    return sum(1 for a in (-1, 0, 1) for b in (-1, 0, 1) if (a or b) and livre(x + a, y + b))


def melhor_lugar(pos, livre, pode, ocupado):
    """Caminho [(x, y), ...] até o melhor quadrado perto, ou [] para ficar. livre: monstro pode ficar ali;
    pode: eu posso pisar ali."""
    x0, y0 = pos
    aqui = abertos(livre, x0, y0)
    veio, fila = {(x0, y0): None}, [(x0, y0, 0)]
    melhor = None
    while fila:
        x, y, n = fila.pop(0)
        if n:
            ganho = aqui - abertos(livre, x, y)
            if ganho >= GANHO and (melhor is None or ganho - 0.7 * n > melhor[0]):
                melhor = (ganho - 0.7 * n, (x, y))
        if n >= RAIO:
            continue
        for a, b in SETAS:
            p = (x + a, y + b)
            if p not in veio and p not in ocupado and pode(*p):
                veio[p] = (x, y)
                fila.append((p[0], p[1], n + 1))
    if melhor is None:
        return []
    caminho, p = [], melhor[1]
    while veio[p] is not None:
        caminho.append(p)
        p = veio[p]
    return caminho[::-1]


class Canto:
    def __init__(self, motor):
        self.m = motor
        self.ativo = False        # lutando num canto (ou indo para ele)
        self._ultimo = None       # (posição antes, quadrado, hora)
        self._ruins = {}          # quadrado que não deu para pisar -> até quando
        self._passos = 0
        self._t_luta = -1e9

    def passo(self, img, quantos):
        """Lutando: dá no máximo um passo. quantos = monstros na Battle List."""
        m, agora = self.m, time.monotonic()
        if agora - self._t_luta > 4:  # luta nova
            self._passos, self.ativo, self._ultimo = 0, False, None
        self._t_luta = agora
        pos, jogo = m.cave.pos, m.cfg["regioes"].get("jogo")
        if pos is None or not jogo or quantos < int(m.cfg["targeting"].get("encostar_n", 3) or 3):
            return False
        u = self._ultimo
        if u:
            if u[0] == pos and agora - u[2] < 0.7:
                return False  # ainda andando
            if u[0] == pos:   # caixa, pilar ou monstro na frente (o mapa não mostra)
                self._ruins[u[1]] = agora + 10
            self._ultimo = None
        if self._passos >= MAX_PASSOS:
            return False
        bichos = {(pos[0] + dx, pos[1] + dy) for dx, dy, _ in vision.barras_na_tela(img, jogo) if (dx, dy) != (0, 0)}
        if sum(max(abs(x - pos[0]), abs(y - pos[1])) <= 3 for x, y in bichos) < 2:
            return False  # ainda longe: não precisa se mexer
        z = pos[2]
        self._ruins = {q: t for q, t in self._ruins.items() if t > agora}

        def livre(x, y):
            return m.mapa.andavel(x, y, z) is not False

        def pode(x, y):
            return m.mapa.andavel(x, y, z) is True and m.mapa.cor(x, y, z) != mapa.AMARELO and (x, y) not in self._ruins
        caminho = melhor_lugar(pos[:2], livre, pode, bichos)
        if not caminho:
            return False
        if not self.ativo:
            m.registro.anotar("Muitos monstros: indo para um canto", 20)
        self.ativo = True
        x, y = caminho[0]
        win.tecla(m.hwnd, SETAS[(x - pos[0], y - pos[1])])
        self._passos += 1
        self._ultimo = (pos, (x, y), agora)
        return True
