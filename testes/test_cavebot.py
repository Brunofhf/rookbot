import random
import unittest

from mundo import Mundo, Relogio, X0, Y0
from rookbot import cavebot

# descer no buraco, atravessar a caverna, subir pelo outro lado e voltar por cima
CIMA = """
####################
#..................#
#..H............{f}..#
#..................#
#..................#
####################"""
BAIXO = """
####################
#..................#
#...............{s}..#
#...####...####....#
#..................#
####################"""


def caverna(subida):
    return {7: CIMA.format(f="."), 8: BAIXO.format(s=subida)}


def p(x, y):
    return X0 + x, Y0 + y


def gravar(subida, jeito, cego=0, corda=True):
    w = Mundo(caverna(subida), (*p(10, 4), 7), corda=corda)
    w.jogar([p(4, 2), p(3, 2), p(8, 4), p(15, 2) if jeito != "tera" else p(16, 2), (jeito, *p(16, 2)), p(12, 4)], cego)
    return w


class Gravar(unittest.TestCase):
    def test_reconhece_cada_jeito(self):
        for subida, jeito, tipo in (("R", "corda", "rope"), ("R", "tera", "tera"), ("L", "escada", "use")):
            for cego in (0, 6):  # 6 leituras cegas (~1 s) depois de trocar de andar
                with self.subTest(jeito=jeito, cego=cego):
                    w = gravar(subida, jeito, cego)
                    mud = [wp for wp in w.cave.cfg["rota"] if wp["tipo"] != "walk"]
                    self.assertEqual([m["tipo"] for m in mud], ["step", tipo])
                    for m, q in zip(mud, (p(3, 2), p(16, 2))):
                        self.assertEqual((m["x"] + m["alvo"][0], m["y"] + m["alvo"][1]), q)
                    self.assertEqual(cavebot.conferir(w.cave.cfg["rota"]), [])

    def test_botao_de_marcar(self):
        w = gravar("R", "tera", corda=True)
        self.assertEqual(w.cave.marcar("rope"), "ultima")
        self.assertEqual([m["tipo"] for m in w.cave.cfg["rota"] if m["tipo"] != "walk"], ["step", "rope"])
        Relogio.agora += 30
        x, y, z = w.cave._antes
        w.cave._antes = (x + 12, y, z)   # 30 s depois e já longe dali: vale para a próxima
        self.assertEqual(w.cave.marcar("use"), "proxima")
        w.cave._antes, w.cave._marca = (x, y, z), None
        Relogio.agora += 40              # ainda perto, mas já faz mais de 1 min
        self.assertEqual(w.cave.marcar("use"), "proxima")


class Seguir(unittest.TestCase):
    def rodar(self, w, seg=600, eventos=None, minimo=5):
        w.seguir(seg, eventos)
        self.assertGreaterEqual(w.voltas(), minimo, f"log: {w.log[-8:]} aviso: {w.cave.aviso}")

    def test_da_voltas(self):
        for subida, jeito in (("R", "corda"), ("R", "tera"), ("L", "escada")):
            with self.subTest(jeito=jeito):
                w = gravar(subida, jeito, corda=jeito == "corda")
                self.rodar(w)
                self.assertEqual(w.alarmes, [])

    def test_corpo_em_cima(self):
        """A cada volta morre um monstro em cima do lugar de subir."""
        for subida, jeito in (("R", "corda"), ("R", "tera"), ("L", "escada")):
            with self.subTest(jeito=jeito):
                w = gravar(subida, jeito, corda=jeito == "corda")

                def morre(m):
                    if m.pos[2] == 7:
                        m.corpos = {(*p(16, 2), 8)}
                self.rodar(w, eventos=morre)
                self.assertEqual(w.alarmes, [])

    def test_corda_de_qualquer_lado(self):
        for a in (-1, 0, 1):
            for b in (-1, 0, 1):
                with self.subTest(lado=(a, b)):
                    w = Mundo(caverna("R"), (*p(10, 4), 7))
                    w.jogar([p(3, 2), p(16 + a, 2 + b), ("corda", *p(16, 2)), p(12, 4)])
                    self.rodar(w)

    def test_gravado_com_o_jeito_errado(self):
        w = gravar("L", "escada")
        for wp in w.cave.cfg["rota"]:
            if wp["tipo"] == "use":
                wp.update(tipo="rope", alvo=[0, 0])
        self.rodar(w)
        self.assertIn("use", [wp["tipo"] for wp in w.cave.cfg["rota"]])

    def test_rota_antiga_sem_a_subida(self):
        """Rota da versão 0.12 em que a mudança de andar não foi gravada: conferir acha e consertar resolve."""
        w = gravar("L", "escada")
        w.cave.cfg["rota"] = [wp for wp in w.cave.cfg["rota"] if wp["tipo"] == "walk"]
        self.assertEqual(len([x for x in cavebot.conferir(w.cave.cfg["rota"]) if x[2]]), 2)
        self.assertEqual(w.cave.consertar(), 2)
        self.rodar(w)

    def test_rota_antiga_exani_tera_gravada_como_escada(self):
        w = gravar("R", "tera", corda=False)
        for wp in w.cave.cfg["rota"]:
            if wp["tipo"] == "tera":
                wp["tipo"] = "step"
                wp.pop("alvo")
        self.rodar(w, 900)

    def test_caiu_no_buraco_sem_querer(self):
        andares = caverna("R")
        andares[7] = andares[7].replace("#..................#\n####", "#.........H........#\n####")
        andares[8] = andares[8].replace("#..................#\n####", "#.........R........#\n####")
        w = gravar("R", "corda")
        rota = w.cave.cfg["rota"]
        w2 = Mundo(andares, (*p(12, 4), 7))
        w2.cave.cfg["rota"] = rota

        def empurra(m):
            if random.random() < 0.01 and m.pos[2] == 7:
                m.pos = (*p(10, 4), 8)
        random.seed(3)
        self.rodar(w2, eventos=empurra, minimo=3)

    def test_sem_saida_toca_alarme(self):
        w = gravar("R", "corda")
        w.g[8] = [l.replace("R", ".") for l in w.g[8]]
        w.seguir(400)
        self.assertTrue(w.alarmes)

    def test_nao_atravessa_parede(self):
        """Perdido: retoma num ponto aonde dá para ir andando, não no mais perto atrás da parede."""
        w = Mundo({7: "#########\n#...#...#\n#...#...#\n#...#...#\n#...#...#\n#.......#\n#########"}, (*p(3, 1), 7))
        w.cave.cfg["rota"] = [{"tipo": "walk", "x": p(x, 0)[0], "y": p(0, y)[1], "z": 7}
                              for x, y in ((5, 1), (1, 3), (4, 5))]
        self.assertEqual(w.cave._reencontrar((*p(3, 1), 7)), 1)


class EscadaDePisar(unittest.TestCase):
    """Print de 1/1/2027: escada larga gravada como "Escada de mão" porque o jogador tinha acabado de pegar o loot."""

    def mundo(self, sobe):
        cima = CIMA.replace("H", "D").format(f="D")
        w = Mundo({7: cima, 8: BAIXO.format(s=sobe)}, (*p(10, 4), 7), corda=False)
        grava = w._grava

        def com_loot(cego=0):
            w.cave._ultimo_direito = Relogio.agora - 0.5   # botão direito no corpo o tempo todo
            grava(cego)
        w._grava = com_loot
        return w

    def test_grava_como_pisar_mesmo_pegando_loot(self):
        w = self.mundo("S")
        w.jogar([p(4, 3), p(3, 2), p(8, 4), p(15, 1), p(16, 2), p(12, 4)])
        mud = [wp for wp in w.cave.cfg["rota"] if wp["tipo"] != "walk"]
        self.assertEqual([m["tipo"] for m in mud], ["step", "step"])
        self.assertEqual((mud[1]["x"] + mud[1]["alvo"][0], mud[1]["y"] + mud[1]["alvo"][1]), p(16, 2))

    def test_rota_ja_gravada_errado_pisa_de_primeira(self):
        w = self.mundo("S")
        w.jogar([p(4, 3), p(3, 2), p(8, 4), p(15, 1), p(16, 2), p(12, 4)])
        wp = [x for x in w.cave.cfg["rota"] if x["tipo"] != "walk"][1]
        wp.update(tipo="use", alvo=[1, -1])   # como a 0.13.0 gravou
        w.seguir(120)
        self.assertEqual(wp["tipo"], "step")
        self.assertTrue(any("na 1ª tentativa" in l for l in w.log), w.log)
        self.assertEqual(w.falas, [])         # não gastou mana com exani tera
        self.assertGreaterEqual(w.voltas(), 3)

    def test_escada_para_o_sul(self):
        """No mapa é igual à escada de mão: se errar na gravação, acerta na 2ª tentativa."""
        w = self.mundo("Z")
        w.jogar([p(4, 3), p(3, 2), p(8, 4), p(15, 1), p(16, 2), p(12, 4)])
        w.seguir(300)
        self.assertGreaterEqual(w.voltas(), 8)
        self.assertEqual([x["tipo"] for x in w.cave.cfg["rota"] if x["tipo"] != "walk"], ["step", "step"])
        self.assertEqual(w.falas, [])

    def test_botao_um_pouco_depois_muda_a_ultima(self):
        w = self.mundo("S")
        w.jogar([p(4, 3), p(3, 2), p(8, 4), p(15, 1), p(16, 2)])
        Relogio.agora += 30
        self.assertEqual(w.cave.marcar("use"), "ultima")


if __name__ == "__main__":
    unittest.main()
