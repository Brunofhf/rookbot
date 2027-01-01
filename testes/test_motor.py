import os
import tempfile
import unittest
import zipfile

import falso  # noqa: F401
import numpy as np
from mundo import Relogio
from rookbot import config, mapa, motor, registro, vision


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self._pasta, config.PASTA = config.PASTA, self.tmp.name
        self.m = motor.Motor()
        self.m.personagem = "Teste"

    def tearDown(self):
        config.PASTA = self._pasta
        motor.Motor.todos.clear()
        self.tmp.cleanup()


class Teimoso(Base):
    def test_desiste_do_inalcancavel(self):
        t0, motor.time = motor.time, Relogio
        e0, vision.esta_atacando = vision.esta_atacando, lambda img, e: True
        try:
            lig = {"cavebot": True, "targeting": True}
            Relogio.strftime = staticmethod(lambda f, *a: "x")

            def voltas(seg, vida):
                r = False
                for k in range(int(seg * 4)):
                    Relogio.agora += 0.25
                    r = self.m._vigiar_teimoso(None, [{"vida": vida(k / 4)}], ["rat"], lig)
                return r
            self.assertFalse(voltas(15, lambda t: 100))
            self.assertTrue(voltas(8, lambda t: 100))       # passou de 20 s sem perder vida
            self.assertFalse(voltas(2, lambda t: 80))       # começou a apanhar: volta a lutar
            self.assertFalse(voltas(60, lambda t: 80 - t))  # luta normal, demorada
            lig["cavebot"] = False                          # trainer: nunca desiste
            self.assertFalse(voltas(90, lambda t: 100))
        finally:
            motor.time, vision.esta_atacando = t0, e0


class PararParaMatar(Base):
    def test_opcao_funciona(self):
        """A 0.12 ignorava "Stop to kill" (a condição tinha ficado dentro de um comentário)."""
        m = self.m
        m.hwnd, m.ligado = 1, True
        m.cfg["ligado"].update(cavebot=True, targeting=True)
        m.cfg["cavebot"]["rota"] = [{"tipo": "walk", "x": 1, "y": 1, "z": 7}]
        vistos = []
        m.cave.seguir = lambda img, pos, ocupado: vistos.append(ocupado)
        m.cave.atualizar_posicao = lambda img: (5, 5, 7)
        m.cave.confirmar_andar = lambda a, b: None

        def ataque(*a):
            m._ocupado = True
        m._ataque = ataque
        falso.win.capturar = lambda h: np.zeros((1009, 1920, 3), np.uint8)
        try:
            for quer in (True, False):
                m.cfg["cavebot"]["parar_atacar"] = quer
                m._passo()
        finally:
            falso.win.capturar = lambda h: None
        self.assertEqual(vistos, [True, False])


class PosicaoNaJanela(Base):
    def test_nao_some_no_meio_da_volta(self):
        """A janela lê o status enquanto o bot ainda está procurando a posição (a 0.13.0 mostrava "posição: ?")."""
        m = self.m
        m.hwnd = 1
        m.cfg["cavebot"]["gravando"] = True
        vistas = []

        def procurar(img):
            vistas.append(m.status.get("pos"))
            return 5, 5, 7
        m.cave.atualizar_posicao = procurar
        falso.win.capturar = lambda h: np.zeros((1009, 1920, 3), np.uint8)
        try:
            m._passo()
            m._passo()
        finally:
            falso.win.capturar = lambda h: None
        self.assertEqual(vistas, [None, (5, 5, 7)])


class LutarNoCanto(Base):
    def test_liga_desliga_e_para_de_perseguir(self):
        m = self.m
        e = {"vida": 90, "nome": None, "clique": (1, 1)}
        t0 = vision.esta_atacando, motor.vision.assinatura_nome
        vision.esta_atacando = lambda img, x: True
        vision.assinatura_nome = lambda img, x: None
        m._conhecer = lambda img, x: "rat"
        m._vigiar_teimoso = lambda *a: False
        chamadas, modos = [], []
        m.canto.passo = lambda img, n: chamadas.append(n)
        m._modo_ataque = lambda img, modo: modos.append(modo)
        t = m.cfg["targeting"]
        t.update(modo="Chase", tecla_stand="F9")
        lig = {"runes": False, "targeting": True, "cavebot": False}
        try:
            m._ataque(None, [e, e, e], lig)
            self.assertEqual((chamadas, modos), ([], ["Chase"]))  # vem desligado
            t["encostar"] = True
            m.canto.ativo = True
            m._ataque(None, [e, e, e], lig)
            self.assertEqual((chamadas, modos), ([3], ["Chase", "Stand"]))
        finally:
            vision.esta_atacando, vision.assinatura_nome = t0


class Config(Base):
    def test_config_antiga_continua_valendo(self):
        import json
        velho = {"versao": 3, "cavebot": {"rota": [{"tipo": "walk", "x": 1, "y": 2, "z": 7}], "nome": "larva"},
                 "ligado": {"healing": True}, "regioes": {"vida": [1, 2, 3, 4]}}
        with open(os.path.join(config.PASTA, "Velho.json"), "w") as f:
            json.dump(velho, f)
        c = config.carregar("Velho")
        self.assertEqual(c["cavebot"]["nome"], "larva")
        self.assertTrue(c["ligado"]["healing"] and not c["ligado"]["distancia"])
        self.assertEqual(c["distancia"]["minima"], 3)
        self.assertEqual(c["cavebot"]["desistir_s"], 20)

    def test_pacote_sem_segredos(self):
        self.m.cfg["geral"].update(tg_token="123:SEGREDO", tg_chat="987654")
        self.m.registro.anotar("oi")
        self.m.registro.foto(np.zeros((20, 20, 3), np.uint8), "travou")
        z = zipfile.ZipFile(registro.pacote([self.m]))
        nomes = z.namelist()
        self.assertTrue(any(n.endswith(".txt") and n.startswith("registro/") for n in nomes))
        self.assertTrue(any(n.endswith("travou.png") for n in nomes))
        tudo = b"".join(z.read(n) for n in nomes)
        self.assertNotIn(b"SEGREDO", tudo)
        self.assertNotIn(b"987654", tudo)
        self.assertEqual(self.m.cfg["geral"]["tg_token"], "123:SEGREDO")  # só na cópia


class Minimapa(unittest.TestCase):
    def test_andar_pequeno(self):
        """Torre: poucos quadrados explorados e andares quase iguais. A 0.12 ficava cega aqui."""
        m = mapa.Mapa()
        m._aprender = lambda *a: None
        rng = np.random.default_rng(1)
        base = np.zeros((256, 256, 3), np.uint8)
        chao = np.array([(0, 204, 0), (153, 153, 153), (102, 102, 102)], np.uint8)
        base[140:151, 140:151] = chao[rng.integers(0, 3, (11, 11))]
        for z, (x, y) in {4: (44, 44), 5: (46, 45), 6: (45, 47)}.items():
            a = base.copy()
            a[y + 100, x + 100] = (255, 255, 0)
            m.andares[z] = (31900, 31900, a)
        for s in (1, 2, 4):
            for z in (4, 5, 6):
                for dz in (-1, 0, 1):
                    with self.subTest(zoom=s, andar=z, vinha=z + dz):
                        c = 53
                        j = (np.arange(107) - c + s // 2) // s
                        img = m.andares[z][2][np.ix_(45 + 100 + j, 45 + 100 + j)]
                        m._lento = m._t_cheia = -1e9
                        r = m.localizar(img, (0, 0, 106, 106), (32045, 32046, z + dz))[0]
                        self.assertIsNotNone(r)
                        self.assertEqual(r[2], z)
                        self.assertLessEqual(max(abs(r[0] - 32045), abs(r[1] - 32045)), 1)

    def test_beirada_do_mapa(self):
        """Perto da borda do arquivo do mapa (sem o vizinho salvo) também tem que achar."""
        from PIL import Image
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "mapa_explorado"))
            rng = np.random.default_rng(2)
            a = np.array([(153, 102, 51), (153, 51, 0), (153, 153, 153)], np.uint8)[rng.integers(0, 3, (256, 256))]
            Image.fromarray(a).save(os.path.join(tmp, "mapa_explorado", "Minimap_Color_32000_32000_9.png"))
            antes, config.PASTA = config.PASTA, tmp
            try:
                m = mapa.Mapa()
                m._aprender = lambda *x: None
                m.carregar(forcar=True)
                tela = np.zeros((107, 107, 3), np.uint8)
                tela[:, 53 - 10:] = a[100 - 53:100 + 54, :64]  # jogador em (32010, 32100): 43 colunas pretas
                self.assertEqual(m.localizar(tela, (0, 0, 106, 106), (32011, 32100, 9))[0], (32010, 32100, 9))
            finally:
                config.PASTA = antes


if __name__ == "__main__":
    unittest.main()
