"""O motor inteiro em cima de uma tela desenhada: acha a posição pelo minimapa, grava, segue a rota, sobe e desce."""
import tempfile
import unittest

import falso
import numpy as np
from mundo import Mundo, Relogio, X0, Y0
from rookbot import cavebot, config, mapa, motor
from test_cavebot import caverna, p

MINI, JOGO = config.REGIOES["minimapa"], config.REGIOES["jogo"]
ZOOM = 4


class Tela(Mundo):
    """O Mundo visto pela janela do jogo: converte os cliques e desenha o minimapa."""

    def _quad(self, x, y):
        tw, th = (JOGO[2] - JOGO[0]) / 15, (JOGO[3] - JOGO[1]) / 11
        return int((x - JOGO[0]) // tw) - 7, int((y - JOGO[1]) // th) - 5

    def clique(self, x, y, direito):
        if MINI[0] <= x <= MINI[2] and MINI[1] <= y <= MINI[3]:
            c = (MINI[0] + MINI[2]) / 2, (MINI[1] + MINI[3]) / 2
            super().clique(5000 + 2 * round((x - c[0]) / ZOOM), 5000 + 2 * round((y - c[1]) / ZOOM), direito)
        elif JOGO[0] <= x <= JOGO[2] and JOGO[1] <= y <= JOGO[3]:
            dx, dy = self._quad(x, y)
            super().clique((dx + 7) * 100 + 50, (dy + 5) * 100 + 50, direito)

    def arrastar(self, *v):
        a, b = self._quad(*v[:2]), self._quad(*v[2:])
        super().arrastar(*[(q + d) * 100 + 50 for par in (a, b) for q, d in zip(par, (7, 5))])

    def desenhar(self, base):
        img = base.copy()
        x, y, z = self.pos
        ax, ay, ref = self.m.mapa.andares[z]
        lado = MINI[2] - MINI[0] + 1
        alt = MINI[3] - MINI[1] + 1
        jx = (np.arange(lado) - lado // 2 + ZOOM // 2) // ZOOM + x - ax
        jy = (np.arange(alt) - alt // 2 + ZOOM // 2) // ZOOM + y - ay
        img[MINI[1]:MINI[3] + 1, MINI[0]:MINI[2] + 1] = ref[np.ix_(jy, jx)]
        return img


class Completo(unittest.TestCase):
    def test_grava_e_segue(self):
        tmp = tempfile.TemporaryDirectory()
        guardado = config.PASTA, motor.time, mapa.time
        config.PASTA = tmp.name
        try:
            w = Tela(caverna("R"), (*p(10, 4), 7), corda=False)
            m = motor.Motor()
            m.hwnd, m.personagem = 1, "Teste"
            # mapa com margem em volta, como o que é lido dos arquivos
            for z, (x, y, ref) in w.m.mapa.andares.items():
                m.mapa.andares[z] = (x - 64, y - 64, np.pad(ref, ((64, 64), (64, 64), (0, 0))))
            m.mapa.carregar = lambda *a, **k: None
            m.mapa._aprender = lambda *a: None
            w.m.mapa = m.mapa
            Relogio.strftime = staticmethod(lambda f, *a: "00:00:00")
            motor.time = mapa.time = cavebot.time = Relogio
            Relogio.perf_counter = Relogio.monotonic
            base = np.zeros((1009, 1920, 3), np.uint8)
            falso.win.capturar = lambda h: w.desenhar(base)
            m._seguir_battle = lambda *a: None
            m.cfg["cavebot"]["gravando"] = True
            w._grava = lambda cego=0: (w.tempo(0.2), m.cave.ver_mana(int(w.mana)), m._passo())
            w.jogar([p(4, 2), p(3, 2), p(8, 4), p(16, 2), ("tera", *p(16, 2)), p(12, 4)])
            rota = m.cfg["cavebot"]["rota"]
            self.assertEqual(cavebot.conferir(rota), [])
            tipos = [wp["tipo"] for wp in rota if wp["tipo"] != "walk"]
            self.assertEqual(tipos[0], "step")
            self.assertIn(tipos[1], ("tera", "use"))
            m.cfg["cavebot"]["gravando"] = False
            m.cfg["ligado"]["cavebot"] = m.ligado = True
            w.mudancas.clear()
            w.corpos = {(*p(16, 2), 8)}
            for _ in range(900):  # 3 minutos
                w.tempo(0.2)
                m._passo()
            sobe = sum(1 for a, b in w.mudancas if b[2] < a[2])
            self.assertGreaterEqual(sobe, 4, list(m.registro.ultimos)[-12:])
            self.assertEqual(m.alerta, "")
            self.assertIn("tera", [wp["tipo"] for wp in rota])
        finally:
            config.PASTA, motor.time, mapa.time = guardado
            falso.win.capturar = lambda h: None
            motor.Motor.todos.clear()
            tmp.cleanup()


if __name__ == "__main__":
    unittest.main()
