"""Mini Tibia para testar o CaveBot: andares, buracos, escadas de mão, pontos de corda e corpos no chão.

Mapa em letras: '#' parede, '.' chão, 'H' buraco (pisou, caiu), 'L' escada de mão (usar), 'R' ponto de corda
(corda, ou exani tera em cima dele), 'S' escada de pisar que sobe para o norte, 'Z' que sobe para o sul, 'D' que desce para o sul.
Subir por corda/magia/escada de mão aparece 1 quadrado ao sul, como no jogo."""
import types
from collections import deque

import falso  # noqa: F401
import numpy as np
from rookbot import cavebot, mapa, win

CORES = {"#": (153, 51, 0), ".": (153, 102, 51), "H": (255, 255, 0), "L": (255, 255, 0), "R": (255, 255, 0),
         "S": (255, 255, 0), "Z": (255, 255, 0), "D": (255, 255, 0)}
X0, Y0 = 32000, 32000
LADOS = [(a, b) for a in (-1, 0, 1) for b in (-1, 0, 1) if a or b]


class Relogio:
    agora = 1000.0

    @classmethod
    def monotonic(cls):
        return cls.agora

    @staticmethod
    def sleep(_):
        pass


class Mundo:
    def __init__(self, andares, pos, corda=True, mana=100):
        self.g = {z: [l for l in t.strip("\n").split("\n")] for z, t in andares.items()}
        self.pos, self.mana, self.corda = pos, mana, corda
        self.caminho, self.corpos, self.falas = [], set(), []
        self.t_passo = 0.0
        self.mudancas = []
        self.corda_na_mao = False
        self.log = []
        m = types.SimpleNamespace(hwnd=1, avisos={}, novidades_cave=False, salvar=lambda: None,
                                  salvar_rota_atual=lambda: None)
        m.cfg = {"cavebot": {"rota": [], "distancia": 4, "corda": "F5" if corda else "Nenhum", "tecla_tera": "Nenhum",
                             "tirar_corpo": True},
                 "targeting": {"clicar_atras": True}, "regioes": {"jogo": [0, 0, 1500, 1100], "barra": None}}
        m.achador = types.SimpleNamespace(achar=lambda *a: None)
        m.registro = types.SimpleNamespace(anotar=lambda t, repetir=0: self.log.append(t), foto=lambda *a: None)
        self.alarmes = []
        m.avisar = lambda ch, t, img=None, repetir=0: self.alarmes.append(t)
        m.mapa = mapa.Mapa()
        for z, linhas in self.g.items():
            w = max(map(len, linhas))
            m.mapa.andares[z] = (X0, Y0, np.array([[CORES.get(c, (0, 0, 0)) for c in l.ljust(w)] for l in linhas],
                                                   np.uint8))
        self.m = m
        cavebot.time = Relogio
        self.cave = m.cave = cavebot.CaveBot(m)
        self.cave.info = {"zoom": 2, "cruz": (5000, 5000), "regiao": (4947, 4947, 5053, 5053)}
        win.mundo = self

    # ------------------------------------------------------------- mundo ---
    def em(self, x, y, z):
        l = self.g.get(z, [])
        return l[y - Y0][x - X0] if 0 <= y - Y0 < len(l) and 0 <= x - X0 < len(l[y - Y0]) else "#"

    def rota_ate(self, alvo):
        """O caminho que o jogo faria: não pisa em buraco no meio."""
        ini = self.pos[:2]
        z = self.pos[2]
        de, fila = {ini: None}, deque([ini])
        while fila:
            p = fila.popleft()
            if p == alvo:
                out = []
                while p != ini:
                    out.append(p)
                    p = de[p]
                return out[::-1]
            for a, b in LADOS:
                q = (p[0] + a, p[1] + b)
                if q not in de and self.em(*q, z) != "#" and (q == alvo or self.em(*q, z) not in "HSZD"):
                    de[q] = p
                    fila.append(q)
        return []

    def _vai(self, pos):
        self.mudancas.append((self.pos, pos))
        self.pos, self.caminho = pos, []

    def _pisou(self):
        x, y, z = self.pos
        c = self.em(x, y, z)
        if c == "H":
            self._vai((x, y, z + 1))
        elif c == "S":
            self._vai((x, y - 1, z - 1))
        elif c == "Z":
            self._vai((x, y + 1, z - 1))
        elif c == "D":
            self._vai((x, y + 1, z + 1))

    def tempo(self, seg=0.15):
        Relogio.agora += seg
        if self.caminho and Relogio.agora - self.t_passo >= 0.22:
            self.pos = (*self.caminho.pop(0), self.pos[2])
            self.t_passo = Relogio.agora
            self._pisou()
        self.mana = min(100, self.mana + seg * 1.5)

    # ------------------------------------------------- o que o bot manda ---
    def clique(self, x, y, direito):
        if x > 4000:  # minimapa
            dx, dy = round((x - 5000) / 2), round((y - 5000) / 2)
        else:
            dx, dy = int(x // 100) - 7, int(y // 100) - 5
        q = (self.pos[0] + dx, self.pos[1] + dy)
        if self.corda_na_mao:
            self.corda_na_mao = False
            if self._perto(q) and self.em(*q, self.pos[2]) == "R" and (*q, self.pos[2]) not in self.corpos:
                self._vai((q[0], q[1] + 1, self.pos[2] - 1))
        elif direito:
            if self._perto(q) and self.em(*q, self.pos[2]) == "L" and (*q, self.pos[2]) not in self.corpos:
                self._vai((q[0], q[1] + 1, self.pos[2] - 1))
        else:
            self.caminho = self.rota_ate(q)

    def _perto(self, q):
        return max(abs(q[0] - self.pos[0]), abs(q[1] - self.pos[1])) <= 1

    def tecla(self, n):
        d = {"Up": (0, -1), "Down": (0, 1), "Left": (-1, 0), "Right": (1, 0)}.get(n)
        if d:
            q = (self.pos[0] + d[0], self.pos[1] + d[1])
            if self.em(*q, self.pos[2]) != "#":
                self.caminho = [q]
        elif n == "F5" and self.corda:
            self.corda_na_mao = True

    def escrever(self, t):
        self.falas.append(t)
        if t == "exani tera" and self.mana >= 20:
            self.mana -= 20
            if self.em(*self.pos) == "R" and self.pos not in self.corpos:
                x, y, z = self.pos
                self._vai((x, y + 1, z - 1))

    def arrastar(self, x0, y0, x1, y1):
        a = (self.pos[0] + int(x0 // 100) - 7, self.pos[1] + int(y0 // 100) - 5, self.pos[2])
        b = (self.pos[0] + int(x1 // 100) - 7, self.pos[1] + int(y1 // 100) - 5, self.pos[2])
        if a in self.corpos and self.em(*b) != "#":
            self.corpos.discard(a)
            self.corpos.add(b)

    # --------------------------------------------------- jogador de verdade ---
    def _grava(self, cego=0):
        self.tempo()
        self.cave.ver_mana(int(self.mana))
        if win.direito:
            self.cave.vigiar_entradas()
        if "F5" in win.apertadas:
            self.cave.vigiar_entradas()
        self.cave.gravar(None if cego > 0 else self.pos)

    def jogar(self, passos, cego=0):
        """Anda gravando. passos: (x, y) = andar até; "corda"/"tera"/"escada" + quadrado. cego = quantas leituras
        falham logo depois de mudar de andar."""
        for p in passos:
            antes = len(self.mudancas)
            if p[0] == "corda":
                win.apertadas.add("F5")
                self._grava()
                win.apertadas.clear()
                self._vai((p[1], p[2] + 1, self.pos[2] - 1))
            elif p[0] == "tera":
                self._grava()
                self.escrever("exani tera")
            elif p[0] == "escada":
                win.direito = True
                self._grava()
                win.direito = False
                self._vai((p[1], p[2] + 1, self.pos[2] - 1))
            else:
                self.caminho = self.rota_ate((p[0], p[1]))
                assert self.caminho or self.pos[:2] == (p[0], p[1]), f"sem caminho para {p} desde {self.pos}"
                while self.caminho:
                    if len(self.mudancas) != antes:
                        break
                    self._grava()
            n = cego if len(self.mudancas) != antes else 0
            for k in range(n + 2):
                self._grava(n - k)

    def seguir(self, segundos, eventos=None):
        """Roda o CaveBot. eventos(mundo) é chamado a cada volta."""
        self.cave.reiniciar()
        self.visitas = []
        fim = Relogio.agora + segundos
        while Relogio.agora < fim:
            self.tempo()
            antes, pos = self.cave.pos, self.pos
            self.cave.ver_mana(int(self.mana))
            if pos != self.cave._mov[0]:
                self.cave._mov = (pos, Relogio.agora)
            self.cave.pos = pos
            self.cave.confirmar_andar(antes, pos)
            self.cave.seguir(None, pos, False)
            if not self.visitas or self.visitas[-1] != self.cave.indice:
                self.visitas.append(self.cave.indice)
            if eventos:
                eventos(self)

    def voltas(self):
        return sum(1 for a, b in zip(self.visitas, self.visitas[1:]) if b == 0 and a == len(self.cave.cfg["rota"]) - 1)
