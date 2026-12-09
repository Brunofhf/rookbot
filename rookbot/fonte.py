"""Fonte do jogo (bitmap fixo) aprendida de prints reais.

O cliente desenha nomes, chat e rótulos sempre com as mesmas letras. Com o
desenho de cada letra (`dados/fonte.json`) dá para montar a máscara exata de
qualquer texto e procurar na tela, sem OCR e sem depender das fontes do Windows.
"""
import json
import os
import sys

import numpy as np


def _caminho():
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(base, "rookbot", "dados", "fonte.json")


def _extra():
    from . import config
    return os.path.join(config.PASTA, "fonte_aprendida.json")


def _bits(linhas):
    return np.array([[c == "1" for c in linha] for linha in linhas], dtype=bool)


def _linhas(bm):
    return ["".join("1" if v else "0" for v in r) for r in bm]


class Fonte:
    def __init__(self, caminho=None, extra=None):
        self.glifos = {}
        self.pares = {}
        self.esq = {}                 # quanto a letra encosta na anterior (f e t: -1)
        self.espaco = 6
        self.versao = 0               # muda quando aprende letra nova
        self._extra = extra
        for arq in (caminho or _caminho(), extra):
            try:
                with open(arq, encoding="utf-8") as f:
                    d = json.load(f)
            except (OSError, ValueError, TypeError):
                continue
            self.espaco = int(d.get("espaco", self.espaco))
            self.pares.update(d.get("pares", {}))
            for ch, g in d.get("glifos", {}).items():
                if ch not in self.glifos:
                    self.glifos[ch] = (_bits(g["bm"]), int(g["cima"]), int(g.get("depois", 2)))
                    self.esq[ch] = int(g.get("esq", 0))

    # ------------------------------------------------- aprender sozinha ---
    @staticmethod
    def _grupos(m):
        cols = m.any(axis=0)
        out, ini = [], None
        for i, v in enumerate(list(cols) + [False]):
            if v and ini is None:
                ini = i
            if not v and ini is not None:
                out.append((ini, i - 1))
                ini = None
        return out

    def casar(self, texto, tela):
        """Confere o texto com a máscara da tela letra a letra.

        As letras conhecidas têm que bater exatamente; as que a fonte ainda não tem
        são aceitas como curinga. Devolve [(letra, bitmap, cima, depois)] das novas,
        ou None se não bate.
        """
        letras = [c for c in texto if c != " "]
        gs = self._grupos(tela)
        if len(gs) != len(letras) or not letras:
            return None
        # palavras: o mesmo número de letras em cada uma
        tam, n = [], 0
        for k in range(len(gs)):
            n += 1
            if k + 1 == len(gs) or gs[k + 1][0] - gs[k][1] - 1 >= 4:
                tam.append(n)
                n = 0
        if tam != [len(w) for w in texto.split()]:
            return None
        fundos = []
        for g in gs:
            r = np.where(tela[:, g[0]:g[1] + 1].any(axis=1))[0]
            fundos.append(r[-1])
        base = max(set(fundos), key=fundos.count)
        novas, conhecidas = [], 0
        for k, (g, c) in enumerate(zip(gs, letras)):
            sub = tela[:, g[0]:g[1] + 1]
            r = np.where(sub.any(axis=1))[0]
            bm, cima = sub[r[0]:r[-1] + 1], int(base - r[0])
            if c in self.glifos:
                gb, gc, _ = self.glifos[c]
                if gc != cima or gb.shape != bm.shape or not np.array_equal(gb, bm):
                    return None
                conhecidas += 1
            else:
                depois = gs[k + 1][0] - g[1] - 1 if k + 1 < len(gs) and gs[k + 1][0] - g[1] - 1 < 4 else 2
                novas.append((c, bm, cima, depois))
        if conhecidas < max(2, len(letras) // 2):
            return None
        return novas

    def aprender(self, novas):
        mudou = False
        for c, bm, cima, depois in novas:
            if c not in self.glifos:
                self.glifos[c] = (bm.copy(), cima, depois)
                mudou = True
        if not mudou or not self._extra:
            return mudou
        self.versao += 1
        try:
            try:
                with open(self._extra, encoding="utf-8") as f:
                    d = json.load(f)
            except (OSError, ValueError):
                d = {"glifos": {}}
            for c, bm, cima, depois in novas:
                d["glifos"].setdefault(c, {"bm": _linhas(bm), "cima": cima, "depois": depois})
            os.makedirs(os.path.dirname(self._extra), exist_ok=True)
            with open(self._extra, "w", encoding="utf-8") as f:
                json.dump(d, f)
        except OSError:
            pass
        return True

    def conhece(self, texto):
        return bool(texto.strip()) and all(c == " " or c in self.glifos for c in texto)

    def faltam(self, texto):
        return sorted({c for c in texto if c != " " and c not in self.glifos})

    def compor(self, texto):
        """Máscara (bool) do texto como o jogo desenha, aparada; None se falta alguma letra."""
        if not self.conhece(texto):
            return None
        pecas, x, ant = [], 0, None
        for c in texto:
            if c == " ":
                if ant is not None:
                    x += self.espaco - self.glifos[ant][2]
                continue
            bm, cima, depois = self.glifos[c]
            if ant is not None and ant != " ":
                vao = self.pares.get(ant + c, self.glifos[ant][2] + self.esq.get(c, 0))
                x += vao - self.glifos[ant][2]
            pecas.append((x, cima, bm))
            x += bm.shape[1] + depois
            ant = c
        topo = max(p[1] for p in pecas)
        fundo = max(p[2].shape[0] - p[1] for p in pecas)
        larg = max(p[0] + p[2].shape[1] for p in pecas)
        m = np.zeros((topo + fundo, larg), dtype=bool)
        for x0, cima, bm in pecas:
            y0 = topo - cima
            m[y0:y0 + bm.shape[0], x0:x0 + bm.shape[1]] |= bm
        rows = np.where(m.any(axis=1))[0]
        return m[rows[0]:rows[-1] + 1]


_unica = None


def fonte():
    global _unica
    if _unica is None:
        try:
            extra = _extra()
        except Exception:
            extra = None
        _unica = Fonte(extra=extra)
    return _unica
