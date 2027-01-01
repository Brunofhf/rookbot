import types
import unittest

import falso
from mundo import Relogio
from rookbot import canto, mapa, vision

SALA = ["##########",
        "#........#",
        "#........#",
        "#....Y...#",
        "#........#",
        "#........#",
        "##########"]


def livre(x, y):
    return SALA[y][x] != "#"


class Lugar(unittest.TestCase):
    def test_vai_para_a_parede_ou_canto(self):
        c = canto.melhor_lugar((3, 3), livre, livre, set())
        self.assertTrue(c)
        self.assertLessEqual(canto.abertos(livre, *c[-1]), 5)
        self.assertEqual(abs(c[0][0] - 3) + abs(c[0][1] - 3), 1)   # um passo de seta por vez

    def test_no_canto_fica(self):
        self.assertEqual(canto.melhor_lugar((1, 1), livre, livre, set()), [])

    def test_nao_atravessa_monstro(self):
        cercado = {(2, 3), (4, 3), (3, 2), (3, 4)}
        self.assertEqual(canto.melhor_lugar((3, 3), livre, livre, cercado), [])


class Luta(unittest.TestCase):
    def setUp(self):
        self.g = canto.time, vision.barras_na_tela, falso.win.tecla
        canto.time = Relogio
        self.teclas = []
        falso.win.tecla = lambda h, n: self.teclas.append(n)
        mp = mapa.Mapa()
        import numpy as np
        cor = {"#": (153, 51, 0), ".": (153, 102, 51), "Y": mapa.AMARELO}
        mp.andares[8] = (0, 0, np.array([[cor[c] for c in l] for l in SALA], np.uint8))
        self.m = types.SimpleNamespace(
            hwnd=1, mapa=mp, registro=types.SimpleNamespace(anotar=lambda *a: None), cave=types.SimpleNamespace(pos=(3, 3, 8)),
            cfg={"regioes": {"jogo": [0, 0, 1, 1]}, "targeting": {"encostar_n": 3}})
        vision.barras_na_tela = lambda i, j: [(1, 0, 90), (2, 1, 90), (0, 0, 100)]
        self.c = canto.Canto(self.m)

    def tearDown(self):
        canto.time, vision.barras_na_tela, falso.win.tecla = self.g

    def anda(self, obedece=True, voltas=40):
        d = {"Up": (0, -1), "Down": (0, 1), "Left": (-1, 0), "Right": (1, 0)}
        for _ in range(voltas):
            Relogio.agora += 0.3
            n = len(self.teclas)
            self.c.passo(None, 3)
            if obedece and len(self.teclas) > n:
                x, y, z = self.m.cave.pos
                a, b = d[self.teclas[-1]]
                self.m.cave.pos = (x + a, y + b, z)

    def test_encosta_e_para(self):
        self.anda()
        self.assertLessEqual(len(self.teclas), 4)
        self.assertLessEqual(canto.abertos(livre, *self.m.cave.pos[:2]), 5)
        self.assertTrue(self.c.ativo)

    def test_poucos_monstros_nao_mexe(self):
        for _ in range(10):
            Relogio.agora += 0.3
            self.c.passo(None, 2)
        self.assertEqual(self.teclas, [])

    def test_bloqueado_tenta_outro_e_desiste(self):
        """Caixa ou pilar que o mapa não mostra: troca de lado e não fica apertando seta para sempre."""
        self.anda(obedece=False, voltas=200)
        self.assertGreater(len(set(self.teclas)), 1)
        self.assertLessEqual(len(self.teclas), canto.MAX_PASSOS)


if __name__ == "__main__":
    unittest.main()
