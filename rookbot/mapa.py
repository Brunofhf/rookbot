"""Onde o personagem está: compara o minimapa da tela com o mapa que o próprio cliente guarda.

O cliente salva o que você já explorou em `Client/minimap/Minimap_Color_<x>_<y>_<andar>.png`
(1 pixel = 1 quadrado, 256x256 por arquivo). O minimapa da tela usa as mesmas cores (paleta de
216 cores, tudo múltiplo de 51), aumentado 1x, 2x, 4x... O jogador fica na cruz branca.
Também levamos o andar 7 de Rookgaard completo (tirado dos arquivos do cliente) para quando os
arquivos ainda não foram salvos.
"""

import glob
import os
import re
import threading
import time
from collections import deque

import numpy as np

try:
    import cv2
except ImportError:  # pragma: no cover
    cv2 = None

PASTA_DADOS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dados", "mapa")
_NOME = re.compile(r"Minimap_Color_(\d+)_(\d+)_(\d+)\.png$")
_NOME_BASE = re.compile(r"mapa_(\d+)_(\d+)_(\d+)\.png$")
LIMITE = 300.0             # diferença média aceita com cores exatas (dá ~0)
LIMITE_TOLERANTE = 1500.0  # print com perda dá ~950
MIN_PIXELS = 120
MARGEM = 64
MIN_PERTO = 24             # andar pequeno (torre): basta isso, se for perto de onde já estava

# Cores do minimapa do Tibia: amarelo = escada, buraco, bueiro, ponto de corda. Estas aqui não dá para pisar.
AMARELO = (255, 255, 0)
PAREDES = {(0, 0, 0), (255, 51, 0), (153, 51, 0), (102, 102, 102), (0, 102, 0), (51, 102, 153),
           (51, 0, 204), (255, 102, 0)}
_TRAVA = threading.Lock()
_LADOS = ((0, -1), (1, 0), (0, 1), (-1, 0), (1, -1), (1, 1), (-1, 1), (-1, -1))


def pasta_compartilhada():
    """Mapa explorado de TODOS os personagens/clientes juntos (o que um explorou, todos reconhecem)."""
    from . import config
    return os.path.join(config.PASTA, "mapa_explorado")


def juntar_no_compartilhado(pasta_cliente, vistos):
    """Copia o que o cliente salvou para o mapa compartilhado, pixel a pixel (não apaga o que já tinha)."""
    from PIL import Image
    destino = pasta_compartilhada()
    for f in glob.glob(os.path.join(pasta_cliente, "minimap", "Minimap_Color_*.png")):
        try:
            mt = os.path.getmtime(f)
        except OSError:
            continue
        if vistos.get(f) == mt:
            continue
        try:
            novo = _ler_png(f)
            with _TRAVA:
                os.makedirs(destino, exist_ok=True)
                alvo = os.path.join(destino, os.path.basename(f))
                if os.path.exists(alvo):
                    junto = _ler_png(alvo)
                    if junto.shape == novo.shape:
                        tem = novo.any(axis=2)
                        if not (junto[tem] != novo[tem]).any():
                            vistos[f] = mt
                            continue
                        junto[tem] = novo[tem]
                        novo = junto
                tmp = alvo + ".tmp.png"
                Image.fromarray(novo).save(tmp)
                os.replace(tmp, alvo)
            vistos[f] = mt
        except (OSError, ValueError):
            pass


def _ler_png(caminho):
    from PIL import Image
    with Image.open(caminho) as im:
        return np.array(im.convert("RGB"))


class Mapa:
    def __init__(self):
        self.pasta = None
        self.andares = {}        # z -> (x0, y0, img HxWx3 uint8)
        self._lido = 0.0
        self.zoom = None         # pixels por quadrado no minimapa da tela (descoberto sozinho)
        self._modo = None        # (zoom, fase y, fase x) quando as cores vêm suavizadas
        self._lento = -1e9
        self._vistos = {}        # arquivo do cliente -> data em que já foi copiado
        self._t_cheia = -1e9     # última busca no mapa inteiro
        self._cheia_ok = True
        self._novos = {}         # (x do arquivo, y do arquivo, z) -> 256x256x3 aprendido da tela
        self._t_salvo = time.monotonic()
        self._extra = {}         # z -> (ref float, ref², explorado 1 canal, explorado 3 canais)

    def _prep(self, z):
        if z not in self._extra:
            ref = self.andares[z][2].astype(np.float32)
            k = ref.any(axis=2).astype(np.float32)
            self._extra[z] = (ref, ref * ref, k, np.repeat(k[..., None], 3, axis=2))
        return self._extra[z]

    def _aprender(self, modelo, masc, z, wx, wy):
        """Copia o minimapa da tela para o mapa (a área nova fica conhecida na hora, sem esperar o
        jogo salvar). Só com cores exatas e quando a posição bateu muito bem."""
        ax, ay, ref = self.andares[z]
        h, w = masc.shape
        novo = masc & ~(ref[max(0, wy - ay):, max(0, wx - ax):][:h, :w].any(axis=2)
                        if 0 <= wy - ay and 0 <= wx - ax and wy - ay + h <= ref.shape[0]
                        and wx - ax + w <= ref.shape[1] else np.zeros_like(masc))
        if not novo.any():
            return
        ys, xs = np.nonzero(novo)
        mudou_ref = False
        for y, x in zip(ys, xs):
            gx, gy = wx + int(x), wy + int(y)
            ch = (gx // 256 * 256, gy // 256 * 256, z)
            tile = self._novos.get(ch)
            if tile is None:
                tile = self._novos[ch] = np.zeros((256, 256, 3), np.uint8)
            tile[gy - ch[1], gx - ch[0]] = modelo[y, x]
            ry, rx = gy - ay, gx - ax
            if 0 <= ry < ref.shape[0] and 0 <= rx < ref.shape[1]:
                ref[ry, rx] = modelo[y, x]
                mudou_ref = True
        if mudou_ref:
            self._extra.pop(z, None)
        if time.monotonic() - self._t_salvo > 30:
            self.salvar_aprendido()

    def salvar_aprendido(self):
        """Grava o que aprendeu da tela no mapa compartilhado (rookbot_dados/mapa_explorado)."""
        from PIL import Image
        self._t_salvo = time.monotonic()
        if not self._novos:
            return
        destino = pasta_compartilhada()
        novos, self._novos = self._novos, {}
        try:
            with _TRAVA:
                os.makedirs(destino, exist_ok=True)
                for (x, y, z), tile in novos.items():
                    alvo = os.path.join(destino, f"Minimap_Color_{x}_{y}_{z}.png")
                    junto = tile
                    if os.path.exists(alvo):
                        junto = _ler_png(alvo)
                        tem = tile.any(axis=2)
                        junto[tem] = tile[tem]
                    tmp = alvo + ".tmp.png"
                    Image.fromarray(junto).save(tmp)
                    os.replace(tmp, alvo)
        except (OSError, ValueError):
            pass

    @staticmethod
    def _comparar(r, r2, k, k3, t, m3, m1, perto=None):
        """Diferença média só onde o mapa salvo conhece o lugar (o que a tela mostra e o arquivo ainda
        não tem não conta). Devolve (nota, x, y); lugar com menos de 60% conhecido não vale."""
        a = cv2.matchTemplate(r2, m3, cv2.TM_CCORR)
        b = cv2.matchTemplate(r, m3 * t, cv2.TM_CCORR)
        c = cv2.matchTemplate(k3, m3 * t * t, cv2.TM_CCORR)
        n = cv2.matchTemplate(k, m1, cv2.TM_CCORR)
        nota = (a - 2 * b + c) / np.maximum(n * 3, 1)
        nota[n < 0.6 * float(m1.sum())] = 1e12
        nota = np.nan_to_num(nota, nan=1e12, posinf=1e12)
        mn, _, loc, _ = cv2.minMaxLoc(nota)
        if perto:  # empate (chão todo igual): fica com o mais perto de onde estava
            ys, xs = np.nonzero(nota <= mn + 0.5)
            i = int(np.argmin(np.maximum(abs(xs - perto[0]), abs(ys - perto[1]))))
            loc = (int(xs[i]), int(ys[i]))
        conhecido = float(n[loc[1], loc[0]]) / max(1.0, float(m1.sum()))
        return mn, loc[0], loc[1], conhecido

    # ------------------------------------------------------------ carregar ---
    def carregar(self, pasta_cliente=None, forcar=False, perdido=False):
        """Lê o mapa explorado do cliente (e o andar 7 que vem junto com o bot)."""
        if pasta_cliente:
            self.pasta = pasta_cliente
        if not forcar and time.monotonic() - self._lido < (12 if perdido else 60) and self.andares:
            return
        self._lido = time.monotonic()
        self.salvar_aprendido()  # o que aprendeu da tela entra no mapa (inclusive fora da área antiga)
        pedacos = {}
        for f in glob.glob(os.path.join(PASTA_DADOS, "mapa_*.png")):
            m = _NOME_BASE.search(f)
            if m:
                x, y, z = map(int, m.groups())
                pedacos.setdefault(z, []).append((x, y, _ler_png(f), 0))
        if self.pasta:
            juntar_no_compartilhado(self.pasta, self._vistos)
        pastas = [pasta_compartilhada()]
        if self.pasta:
            pastas.append(os.path.join(self.pasta, "minimap"))  # o do próprio cliente por cima (mais novo)
        for i, pasta in enumerate(pastas, 1):
            for f in glob.glob(os.path.join(pasta, "Minimap_Color_*.png")):
                m = _NOME.search(f)
                if m:
                    x, y, z = map(int, m.groups())
                    try:
                        pedacos.setdefault(z, []).append((x, y, _ler_png(f), i))
                    except OSError:
                        pass
        andares = {}
        for z, lista in pedacos.items():
            # margem em volta: na beirada do mapa o minimapa da tela passa do que está salvo
            x0 = min(p[0] for p in lista) - MARGEM
            y0 = min(p[1] for p in lista) - MARGEM
            x1 = max(p[0] + p[2].shape[1] for p in lista) + MARGEM
            y1 = max(p[1] + p[2].shape[0] for p in lista) + MARGEM
            img = np.zeros((y1 - y0, x1 - x0, 3), np.uint8)
            for x, y, im, _ in sorted(lista, key=lambda p: p[3]):  # o explorado por cima do de fábrica
                h, w = im.shape[:2]
                alvo = img[y - y0:y - y0 + h, x - x0:x - x0 + w]
                novo = im.any(axis=2)
                alvo[novo] = im[novo]
            andares[z] = (x0, y0, img)
        self.andares = andares
        self._extra = {}

    # -------------------------------------------------------------- leitura ---
    @staticmethod
    def _zoom(mini):
        """Tamanho do bloco (1, 2, 4, 8) e a fase, olhando onde a imagem é constante em blocos."""
        h, w = mini.shape[:2]
        melhor = (1, 0, 0)
        for s in (2, 4, 8):
            achou = None
            for py in range(s):
                for px in range(s):
                    b = mini[py:py + (h - py) // s * s, px:px + (w - px) // s * s].astype(np.int16)
                    if b.shape[0] < 2 * s or b.shape[1] < 2 * s:
                        continue
                    bh, bw = b.shape[0] // s, b.shape[1] // s
                    blocos = b.reshape(bh, s, bw, s, 3)
                    cheios = blocos.any(axis=(1, 3, 4))  # só onde tem mapa: o preto "combina" com qualquer zoom
                    if cheios.sum() < 6:
                        continue
                    igual = (blocos == blocos[:, :1, :, :1]).all(axis=(1, 3, 4))[cheios].mean()
                    if igual > 0.9 and (achou is None or igual > achou[0]):
                        achou = (igual, py, px)
            if achou:
                melhor = (s, achou[1], achou[2])
        return melhor

    @staticmethod
    def _cruz(mini):
        """Centro da cruz branca (o jogador) em pixels do minimapa, ou None."""
        branco = (mini >= 250).all(axis=2)
        ys, xs = np.nonzero(branco)
        if len(ys) < 3 or len(ys) > 200 or np.ptp(ys) > 16 or np.ptp(xs) > 16:
            return None
        return float(xs.mean()), float(ys.mean())

    def localizar(self, img, regiao, ultimo=None):
        """(x, y, z) do jogador e detalhes, ou (None, motivo)."""
        if cv2 is None or not self.andares:
            return None, "sem mapa"
        x0, y0, x1, y1 = regiao
        mini = img[y0:y1 + 1, x0:x1 + 1]
        if mini.size == 0:
            return None, "minimapa fora da tela"
        s, py, px = self._zoom(mini)
        agora = time.monotonic()
        self._cheia_ok = agora - self._t_cheia >= 2.0
        if self._cheia_ok:
            self._t_cheia = agora
        r = (None, "não reconheci o minimapa")
        cores_exatas = (mini % 51 == 0).all(axis=2).mean() > 0.5
        if s > 1 or cores_exatas:
            r = self._localizar(mini, regiao, ultimo, s, py, px, exato=True)
        if r[0] is None and s == 1 and self._modo:  # o jeito tolerante que deu certo da última vez
            r = self._localizar(mini, regiao, ultimo, *self._modo, exato=False)
        if r[0] is None and s == 1 and time.monotonic() - self._lento < 5:
            return r  # a busca tolerante é lenta: no máximo a cada 5 s
        if r[0] is None and s == 1:  # cores suavizadas: tenta os zooms comuns, de forma tolerante
            self._lento = time.monotonic()
            for s2 in (self.zoom or 2, 2, 4):
                for fy in range(s2):
                    for fx in range(s2):
                        r2 = self._localizar(mini, regiao, ultimo, s2, fy, fx, exato=False)
                        if r2[0] is not None and (r[0] is None or r2[1]["nota"] < r[1]["nota"]):
                            r = r2
                if r[0] is not None and r[1]["nota"] < LIMITE_TOLERANTE * 0.3:
                    break  # muito bom: não precisa testar os outros zooms
            if r[0] is not None:
                self._modo = (r[1]["zoom"], r[1]["fase"][0], r[1]["fase"][1])
        return r

    def _localizar(self, mini, regiao, ultimo, s, py, px, exato):
        x0, y0 = regiao[0], regiao[1]
        cruz = self._cruz(mini)
        if cruz is None:
            cruz = ((mini.shape[1] - 1) / 2.0, (mini.shape[0] - 1) / 2.0)
        modelo = mini[py::s, px::s]
        h, w = modelo.shape[:2]
        modelo = modelo[:h, :w]
        paleta = (modelo % 51 == 0).all(axis=2)
        preto = ~modelo.any(axis=2)
        branco = (modelo == 255).all(axis=2)
        if exato:
            masc = paleta & ~preto & ~branco
        else:  # imagem com perda: usa tudo menos o escuro (não explorado) e o branco (cruz)
            masc = (modelo.max(axis=2) > 30) & (modelo.min(axis=2) < 235)
        poucos = masc.sum() < MIN_PIXELS
        if masc.sum() < MIN_PERTO or (poucos and not (exato and ultimo)):
            return None, "minimapa sem nada explorado"
        tx = int((cruz[0] - px) // s)
        ty = int((cruz[1] - py) // s)
        t = modelo.astype(np.float32)
        m1 = masc.astype(np.float32)
        m3 = np.repeat(m1[..., None], 3, axis=2)

        ordem = sorted(self.andares, key=lambda z: (0 if ultimo and z == ultimo[2] else 1,
                                                   abs(z - (ultimo[2] if ultimo else 7))))
        melhor = None
        bom = LIMITE / 4 if exato else LIMITE_TOLERANTE * 0.8  # bom o bastante: para de procurar

        def procurar(z, perto):
            nonlocal melhor
            ax, ay, ref = self.andares[z]
            partes, jx, jy = self._prep(z), 0, 0
            if perto:
                cx, cy = ultimo[0] - ax - tx, ultimo[1] - ay - ty
                jx, jy = max(0, cx - 12), max(0, cy - 12)
                partes = [q[jy:jy + h + 24, jx:jx + w + 24] for q in partes]
                perto = (cx - jx, cy - jy)
            if partes[0].shape[0] < h or partes[0].shape[1] < w:
                return
            nota, lx, ly, conh = self._comparar(*partes, t, m3, m1, perto or None)
            if melhor is None or nota < melhor[0]:
                melhor = (nota, z, lx + jx, ly + jy, conh)

        # 1) perto de onde estava: compara este andar com o de cima e o de baixo (andares de torre são
        #    quase iguais: só um quadrado amarelo muda) e fica com o mais parecido
        if ultimo:
            for z in ordem:
                if abs(z - ultimo[2]) <= 1:
                    procurar(z, True)
                    if z == ultimo[2] and melhor and melhor[0] < 0.5:
                        break  # igualzinho: nem precisa olhar os outros
        # 2) mapa inteiro: pesado, no máx. a cada 2 s, e nunca com poucos quadrados (daria lugar errado)
        if self._cheia_ok and not poucos and not (melhor and melhor[0] < bom):
            for z in ordem:
                procurar(z, False)
                if melhor and melhor[0] < bom:
                    break
        if melhor is None or melhor[0] > (LIMITE if exato else LIMITE_TOLERANTE):
            return None, "não reconheci o minimapa"
        nota, z, lx, ly, conh = melhor
        ax, ay, _ = self.andares[z]
        pos = (ax + lx + tx, ay + ly + ty, z)
        if exato and not poucos and nota < 8 and conh >= 0.8:
            self._aprender(modelo, masc, z, ax + lx, ay + ly)
        self.zoom = s
        info = {"zoom": s, "fase": (py, px), "cruz": (x0 + cruz[0], y0 + cruz[1]), "regiao": regiao,
                "nota": nota}
        return pos, info

    # ------------------------------------------------ o que tem em cada quadrado ---
    def cor(self, x, y, z):
        """Cor do quadrado no mapa, ou None se não conhece."""
        a = self.andares.get(z)
        if a is None:
            return None
        ax, ay, ref = a
        if not (0 <= y - ay < ref.shape[0] and 0 <= x - ax < ref.shape[1]):
            return None
        c = tuple(int(v) for v in ref[y - ay, x - ax])
        return c if any(c) else None

    def andavel(self, x, y, z):
        """True/False, ou None se o mapa não conhece o quadrado."""
        c = self.cor(x, y, z)
        return None if c is None else c not in PAREDES

    def amarelos(self, x, y, z, raio=2):
        """Escadas/buracos marcados no mapa em volta de (x, y), do mais perto para o mais longe."""
        out = [(a, b) for b in range(y - raio, y + raio + 1) for a in range(x - raio, x + raio + 1)
               if self.cor(a, b, z) == AMARELO]
        return sorted(out, key=lambda p: (max(abs(p[0] - x), abs(p[1] - y)), abs(p[0] - x) + abs(p[1] - y)))

    def distancias(self, pos, alvos, limite=120):
        """Passos andando de pos até cada alvo (x, y) do mesmo andar: {(x, y): passos}. Alvo que não está
        aqui = não dá para chegar andando (parede no meio). Não passa por cima de escada/buraco."""
        x0, y0, z = pos
        faltam = {(a[0], a[1]) for a in alvos}
        fim = {}
        vistos = {(x0, y0)}
        fila = deque([(x0, y0, 0)])
        while fila and faltam:
            x, y, d = fila.popleft()
            for a in list(faltam) if d == 0 else ((x, y),):
                if a == (x, y) and a in faltam:
                    fim[a] = d
                    faltam.discard(a)
            if d >= limite or (d and self.cor(x, y, z) == AMARELO):
                continue
            for dx, dy in _LADOS:
                p = (x + dx, y + dy)
                if p not in vistos and (self.andavel(p[0], p[1], z) or p in faltam):
                    vistos.add(p)
                    fila.append((p[0], p[1], d + 1))
        return fim
