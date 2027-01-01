import types
import unittest

import numpy as np
from mundo import Relogio
from rookbot import distancia, win
from rookbot.distancia import escolher_passo

ABERTO = (lambda dx, dy: True), (lambda dx, dy: 12)


def dist(a, b):
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


class Passo(unittest.TestCase):
    def test_foge_do_colado(self):
        p = escolher_passo((1, 0), [(1, 0)], 3, 6, *ABERTO)
        self.assertEqual(p, (-1, 0))

    def test_parado_na_distancia_certa(self):
        self.assertEqual(escolher_passo((4, 0), [(4, 0)], 3, 6, *ABERTO), (0, 0))

    def test_chega_perto_se_longe_demais(self):
        self.assertEqual(escolher_passo((7, 0), [(7, 0)], 3, 6, *ABERTO), (1, 0))

    def test_nao_foge_para_cima_de_outro(self):
        p = escolher_passo((1, 0), [(1, 0), (-2, 0)], 3, 6, *ABERTO)
        self.assertNotEqual(p, (-1, 0))

    def test_parede_atras(self):
        p = escolher_passo((1, 0), [(1, 0)], 3, 6, lambda dx, dy: (dx, dy) != (-1, 0), lambda dx, dy: 12)
        self.assertIn(p, [(0, 1), (0, -1)])

    def test_evita_beco(self):
        p = escolher_passo((1, 1), [(1, 1)], 3, 6, lambda dx, dy: True, lambda dx, dy: 1 if dx else 12)
        self.assertEqual(p, (0, -1))

    def test_sem_monstro(self):
        self.assertEqual(escolher_passo(None, [], 3, 6, *ABERTO), (0, 0))

    def test_perseguicao_em_campo_aberto(self):
        """Monstro anda 1 quadrado a cada 2 voltas; o bot dá no máximo 1 passo por volta: quase nunca fica colado."""
        eu, bicho, colado = [0, 0], [3, 1], 0
        for t in range(200):
            rel = (bicho[0] - eu[0], bicho[1] - eu[1])
            p = escolher_passo(rel, [rel], 3, 6, *ABERTO)
            eu[0] += p[0]
            eu[1] += p[1]
            if t % 2 and dist(eu, bicho) > 1:
                bicho[0] += (eu[0] > bicho[0]) - (eu[0] < bicho[0])
                bicho[1] += (eu[1] > bicho[1]) - (eu[1] < bicho[1])
            colado += dist(eu, bicho) <= 1
            self.assertLessEqual(dist(eu, bicho), 7)
        self.assertLess(colado, 10)


class Quiver(unittest.TestCase):
    def setUp(self):
        distancia.time = types.SimpleNamespace(monotonic=Relogio.monotonic, sleep=lambda s: None,
                                               strftime=lambda f: "00:00:00")
        self.teclas, self.arrasto, self.alarmes = [], [], []
        win.mundo = types.SimpleNamespace(tecla=self.teclas.append, arrastar=lambda *a: self.arrasto.append(a))
        self.m = types.SimpleNamespace(
            hwnd=1, avisos={}, cfg={"distancia": {"repor": "Tecla", "tecla": "F9", "a_cada_s": 60},
                                    "regioes": {"mochila": None, "quiver": None}},
            registro=types.SimpleNamespace(anotar=lambda *a: None), avisar=lambda *a, **k: self.alarmes.append(a[0]))
        self.d = distancia.Distancia(self.m)
        self.atacando = True
        distancia.vision = types.SimpleNamespace(esta_atacando=lambda img, e: self.atacando)

    def tearDown(self):
        from rookbot import vision
        distancia.vision = vision

    def lutar(self, seg, vida):
        for k in range(seg * 4):
            Relogio.agora += 0.25
            self.d.passo(None, [{"vida": vida(k / 4)}])

    def test_de_tempo_em_tempo(self):
        self.lutar(125, lambda t: 100 - int(t) % 90)
        self.assertEqual(len(self.teclas), 3)  # ao começar, 60 s e 120 s

    def test_vida_nao_cai_puxa_logo_e_avisa(self):
        self.lutar(50, lambda t: 80)
        self.assertGreaterEqual(len(self.teclas), 5)
        self.assertEqual(self.alarmes, ["municao"])

    def test_sem_luta_nao_gasta(self):
        self.atacando = False
        self.lutar(200, lambda t: 50)
        self.assertEqual(self.teclas, [])

    def test_arrastar(self):
        self.m.cfg["distancia"]["repor"] = "Arrastar"
        self.lutar(1, lambda t: 50)
        self.assertEqual(self.arrasto, [])
        self.assertIn("distancia", self.m.avisos)
        self.m.cfg["regioes"].update(mochila=[10, 10, 30, 30], quiver=[100, 100, 120, 120])
        self.lutar(70, lambda t: 100 - int(t) % 90)
        self.assertEqual(self.arrasto[0], (20, 20, 110, 110))


if __name__ == "__main__":
    unittest.main()
