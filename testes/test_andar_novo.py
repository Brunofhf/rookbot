"""Andar que o mapa do bot não conhece: tem que se achar pela escada/buraco (mesma posição nos dois andares)."""
import os
import tempfile
import unittest

import falso  # noqa: F401
import numpy as np
from mundo import Relogio
from rookbot import config, mapa

REG, Z, N = [0, 0, 107, 107], 4, 27
CHAO, PAREDE, PRETO = (153, 102, 51), (153, 51, 0), (0, 0, 0)
X0, Y0 = 32000, 32000


def tela(ref, pos):
    """Minimapa 27x27 quadrados centrado em pos, como o jogo desenha (sem a cruz)."""
    x, y = pos[0] - X0, pos[1] - Y0
    p = np.pad(ref, ((N, N), (N, N), (0, 0)))
    return np.kron(p[y + N - 13:y + N + 14, x + N - 13:x + N + 14], np.ones((Z, Z, 1), np.uint8))


def caverna(semente, amarelos):
    r = np.random.default_rng(semente)
    v = r.random((110, 110))
    for _ in range(2):
        v = sum(np.roll(v, (a, b), (0, 1)) for a in (-1, 0, 1) for b in (-1, 0, 1)) / 9
    ref = np.where((v > np.median(v))[..., None], CHAO, PAREDE).astype(np.uint8)
    for x, y in amarelos:
        ref[y - Y0, x - X0] = mapa.AMARELO
    return ref


A, B = (32050, 32050), (32064, 32058)  # passagem 9<->10 e 10<->11


class AndarNovo(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.guardado = config.PASTA, mapa.time
        config.PASTA, mapa.time = self.tmp.name, Relogio
        self.ref = {9: caverna(1, [A]), 10: caverna(2, [A, B]), 11: caverna(3, [B])}

    def tearDown(self):
        config.PASTA, mapa.time = self.guardado
        self.tmp.cleanup()

    def novo(self, *conhecidos):
        m = mapa.Mapa()
        m._t_salvo = Relogio.agora
        for z in conhecidos:
            m.andares[z] = (X0 - 64, Y0 - 64, np.pad(self.ref[z], ((64, 64), (64, 64), (0, 0))))
        return m

    def andar(self, m, passos, ult=None, dt=0.3):
        """Mostra cada posição ao bot; devolve as que ele disse."""
        out = []
        for p in passos:
            Relogio.agora += dt
            pos, _ = m.localizar(tela(self.ref[p[2]], p), REG, ult)
            ult = pos or ult
            out.append(pos)
        return out

    def caminho(self, *pontos):
        out = [pontos[0]]
        for x, y, z in pontos[1:]:
            while out[-1] != (x, y, z):
                a, b, c = out[-1]
                out.append((a + int(np.sign(x - a)), b + int(np.sign(y - b)), z))
        return out

    def test_desce_dois_andares_desconhecidos(self):
        for dt in (0.3, 1.0):  # gravando, e com o bot só olhando (1x por segundo)
            m = self.novo(9)
            ida = self.caminho((*p(A, -5, 0), 9), (*p(A, -1, 0), 9)) + self.caminho((*A, 10), (*B, 10)) + \
                self.caminho((*B, 11), (*p(B, 20, 3), 11))
            self.assertEqual(self.andar(m, ida, dt=dt), ida)

    def test_sobe_para_andar_desconhecido(self):
        m = self.novo(11)
        m.dica = lambda: "sobe"
        sobe = self.caminho((*p(B, 6, 0), 11), (*p(B, 0, 1), 11)) + self.caminho((*p(B, 0, 1), 10), (*p(B, -12, 4), 10))
        self.assertEqual(self.andar(m, sobe), sobe)

    def test_sem_marca_amarela_nao_chuta(self):
        m = self.novo(9)
        longe = (32080, 32080)
        r = self.andar(m, [(*longe, 9), (*p(longe, 8, 8), 11), (*p(longe, 9, 8), 11)])
        self.assertEqual(r, [(*longe, 9), None, None])
        self.assertEqual(m.localizar(tela(self.ref[11], longe), REG)[1], mapa.LUGAR_NOVO)

    def test_deducao_fica_separada_e_mapa_do_jogo_manda(self):
        from PIL import Image
        m = self.novo(9)
        self.andar(m, self.caminho((*p(A, -3, 0), 9), (*p(A, -1, 0), 9)) + [(*A, 10)])
        m.salvar_aprendido()
        prov = os.listdir(mapa.pasta_provisoria())
        self.assertEqual(prov, ["Minimap_Color_32000_32000_10.png"])
        # reabrindo o bot, a dedução ajuda a se achar
        m2 = mapa.Mapa()
        m2.carregar(forcar=True)
        self.assertEqual(m2.localizar(tela(self.ref[10], A), REG)[0], (*A, 10))
        # o jogo salvou o andar e é diferente do que o bot deduziu: a dedução vai embora
        cli = os.path.join(config.PASTA, "cliente", "minimap")
        os.makedirs(cli)
        real = np.zeros((256, 256, 3), np.uint8)
        real[:110, :110] = np.roll(self.ref[10], 3, axis=1)
        Image.fromarray(real).save(os.path.join(cli, prov[0]))
        m2.carregar(os.path.dirname(cli), forcar=True)
        self.assertEqual(os.listdir(mapa.pasta_provisoria()), [])
        self.assertTrue((m2.andares[10][2][64:64 + 256, 64:64 + 256] == real).all())


def p(q, dx, dy):
    return q[0] + dx, q[1] + dy


if __name__ == "__main__":
    unittest.main()
