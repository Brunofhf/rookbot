"""Itens do jogo (nome + imagem tirados do cliente) e busca do item na barra de ações.

A barra de ações desenha o item do mesmo tamanho do arquivo do cliente (32x32),
então dá para achar o espaço comparando pixel a pixel e clicar nele: é o jeito
de "arrastar o item para o bot" sem ler a memória do jogo.
"""

import base64
import io
import json
import os
import sys
import time

import numpy as np

_BASE = getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_DADOS = os.path.join(_BASE, "rookbot", "dados")


def _carregar(nome):
    try:
        with open(os.path.join(_DADOS, nome), encoding="utf-8") as f:
            return json.load(f)
    except OSError:
        return []


ITENS = {i["nome"]: i for i in _carregar("itens.json")}
CRIATURAS = _carregar("criaturas.json")
_img_cache = {}


def nomes(tipos=None):
    return sorted(n for n, i in ITENS.items() if tipos is None or i["tipo"] in tipos)


def imagens(nome):
    """Lista de imagens RGBA (numpy) do item: uma por quantidade/animação."""
    if nome in _img_cache:
        return _img_cache[nome]
    from PIL import Image
    it = ITENS.get(nome)
    out = []
    for b in (it or {}).get("imagens", []):
        out.append(np.array(Image.open(io.BytesIO(base64.b64decode(b))).convert("RGBA")))
    _img_cache[nome] = out
    return out


def icone(nome, tamanho=32):
    """PIL.Image do item (para mostrar na janela)."""
    from PIL import Image
    ims = imagens(nome)
    if not ims:
        return None
    img = Image.fromarray(ims[0])
    return img if tamanho == 32 else img.resize((tamanho, tamanho), Image.NEAREST)


def _mascara(rgba):
    m = (rgba[..., 3] > 128).astype(np.uint8)
    m[20:, 16:] = 0  # canto de baixo à direita: número de quantidade
    return m


LIMITE = 250.0  # diferença média aceitável (0 = idêntico)


class Achador:
    """Acha (e lembra onde está) cada item na barra de ações."""

    def __init__(self):
        self.onde = {}
        self.visto = {}   # nome -> última vez que o item foi confirmado no lugar

    def _nota(self, img, x, y, rgba, aparar=False):
        """Erro médio. aparar=True ignora a faixa de cima (tecla 'F12') e a de baixo (quantidade '100'),
        mas compara o meio do ícone inteiro (é ali que uma runa difere da outra)."""
        h, w = img.shape[:2]
        if x < 0 or y < 0 or x + 32 > w or y + 32 > h:
            return 1e9
        m = _mascara(rgba).astype(bool)
        if aparar:
            m = m.copy()
            m[:9] = False
            m[23:] = False
            if m.sum() < 40:
                return 1e9
        d = img[y:y + 32, x:x + 32].astype(np.int32) - rgba[..., :3].astype(np.int32)
        return float((d[m] ** 2).sum()) / max(1, m.sum() * 3)

    def estado(self, img, nome, regiao=None, so_lugar=False):
        """("pronto", centro) se o ícone está nítido na barra; ("espera", centro) se o lugar é conhecido
        mas o ícone está escurecido (cooldown, "3.3" por cima); (None, None) se não achou.
        so_lugar=True: só olha o lugar já conhecido (rápido), sem procurar na barra toda."""
        ims = imagens(nome)
        if not ims or img is None:
            return None, None
        if nome in self.onde:
            x, y = self.onde[nome]
            if min(self._nota(img, x, y, r) for r in ims) <= LIMITE or \
                    min(self._nota(img, x, y, r, True) for r in ims) <= LIMITE:
                self.visto[nome] = time.monotonic()
                return "pronto", (x + 16, y + 16)
            if so_lugar or time.monotonic() - self.visto.get(nome, -1e9) < 45:
                return "espera", (x + 16, y + 16)
        if so_lugar:
            return None, None
        pos = self.achar(img, nome, regiao)
        if pos is None:
            return None, None
        if time.monotonic() - self.visto.get(nome, -1e9) < 0.05:
            return "pronto", pos
        return "espera", pos

    def achar(self, img, nome, regiao=None):
        """Centro (x, y) do item na tela, ou None."""
        ims = imagens(nome)
        if not ims:
            return None
        if nome in self.onde:
            x, y = self.onde[nome]
            if min(self._nota(img, x, y, r) for r in ims) <= LIMITE:
                self.visto[nome] = time.monotonic()
                return x + 16, y + 16
        import cv2
        x0, y0 = 0, 0
        area = img
        if regiao:
            x0, y0 = max(0, regiao[0]), max(0, regiao[1])
            area = img[y0:regiao[3] + 1, x0:regiao[2] + 1]
        if area.shape[0] < 32 or area.shape[1] < 32:
            return None
        area = np.ascontiguousarray(area)
        melhor = None
        for rgba in ims:
            m = _mascara(rgba)
            if m.sum() < 20:
                continue
            r = cv2.matchTemplate(area, np.ascontiguousarray(rgba[..., :3]), cv2.TM_SQDIFF,
                                  mask=cv2.merge([m, m, m]))
            mn, _, loc, _ = cv2.minMaxLoc(r)
            nota = mn / (m.sum() * 3)
            if melhor is None or nota < melhor[0]:
                melhor = (nota, loc[0] + x0, loc[1] + y0)
        if melhor and melhor[0] > LIMITE:  # confere aparando o que cobre o ícone ("F12", "100")
            if min(self._nota(img, melhor[1], melhor[2], r, True) for r in ims) <= LIMITE:
                melhor = (0.0,) + melhor[1:]
        if melhor and melhor[0] <= LIMITE:
            self.onde[nome] = (melhor[1], melhor[2])
            self.visto[nome] = time.monotonic()
            return melhor[1] + 16, melhor[2] + 16
        # escurecido pelo tempo de espera (cooldown, "1.4" por cima): o lugar ainda vale por um tempo
        if nome in self.onde and time.monotonic() - self.visto.get(nome, -1e9) < 45:
            x, y = self.onde[nome]
            return x + 16, y + 16
        self.onde.pop(nome, None)
        return None
