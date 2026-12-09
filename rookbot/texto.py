"""Reconhecer um nome DIGITADO na Battle List, sem precisar de print antes.

O jogo escreve os nomes com uma fonte do Windows (parece Verdana em negrito).
Desenhamos o nome digitado com algumas fontes e tamanhos parecidos e comparamos
com o que aparece na tela, com tolerância de 1 pixel. Quando bate, o bot guarda
a imagem real do nome e daí em diante compara de forma exata.
"""

import os

import numpy as np

FONTES = ["verdanab.ttf", "tahomabd.ttf", "verdana.ttf", "arialbd.ttf", "segoeuib.ttf",
          "DejaVuSans-Bold.ttf"]
PASTAS = [os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"),
          "/usr/share/fonts/truetype/dejavu"]
TAMANHOS = range(9, 15)
_cache = {}


def _fontes():
    """[(chave, fonte)] para cada fonte/tamanho disponível."""
    from PIL import ImageFont
    achadas = []
    for nome in FONTES:
        for pasta in PASTAS:
            p = os.path.join(pasta, nome)
            if os.path.exists(p):
                for t in TAMANHOS:
                    try:
                        achadas.append((f"{nome}:{t}", ImageFont.truetype(p, t)))
                    except OSError:
                        pass
                break
    return achadas


def _desenhar(nome, fonte):
    from PIL import Image, ImageDraw
    img = Image.new("L", (16 * len(nome) + 20, 30), 0)
    ImageDraw.Draw(img).text((4, 4), nome, fill=255, font=fonte)
    a = np.array(img) > 110
    cols, rows = np.where(a.any(axis=0))[0], np.where(a.any(axis=1))[0]
    if not (cols.size and rows.size):
        return None
    return a[rows[0]:rows[-1] + 1, cols[0]:cols[-1] + 1]


def desenhos(nome):
    """{chave da fonte: máscara do nome desenhado nela}."""
    if nome in _cache:
        return _cache[nome]
    if "fontes" not in _cache:
        _cache["fontes"] = _fontes()
    out = {}
    for chave, f in _cache["fontes"]:
        m = _desenhar(nome, f)
        if m is not None:
            out[chave] = m
    _cache[nome] = out
    return out


def exata(tela, desenho):
    """0 a 1: sobreposição exata (melhor encaixe com até 2 px de deslocamento)."""
    if abs(tela.shape[1] - desenho.shape[1]) > 3 or abs(tela.shape[0] - desenho.shape[0]) > 2:
        return 0.0
    H, W = max(tela.shape[0], desenho.shape[0]) + 2, max(tela.shape[1], desenho.shape[1]) + 2
    A = np.zeros((H, W), bool)
    A[1:1 + tela.shape[0], 1:1 + tela.shape[1]] = tela
    melhor = 0.0
    for dy in (0, 1, 2):
        for dx in (0, 1, 2):
            B = np.zeros((H, W), bool)
            B[dy:dy + desenho.shape[0], dx:dx + desenho.shape[1]] = desenho
            u = (A | B).sum()
            if u:
                melhor = max(melhor, float((A & B).sum()) / u)
    return melhor


def calibrar(pares):
    """Descobre a fonte do jogo a partir de nomes já conhecidos: [(nome, máscara da tela)]."""
    if not pares:
        return None
    totais = {}
    for nome, tela in pares:
        for chave, d in desenhos(nome).items():
            totais[chave] = totais.get(chave, 0.0) + exata(tela, d)
    if not totais:
        return None
    chave, soma = max(totais.items(), key=lambda kv: kv[1])
    media = soma / len(pares)
    return (chave, media) if media >= 0.45 else None


def _dilatar(m):
    d = m.copy()
    d[1:] |= m[:-1]
    d[:-1] |= m[1:]
    d[:, 1:] |= m[:, :-1]
    d[:, :-1] |= m[:, 1:]
    return d


def nota(tela, desenho):
    """0 a 1: quanto o desenho do nome bate com o nome na tela (tolerando 1 px)."""
    if abs(tela.shape[1] - desenho.shape[1]) > max(4, tela.shape[1] // 8) or abs(tela.shape[0] - desenho.shape[0]) > 3:
        return 0.0
    h = max(tela.shape[0], desenho.shape[0])
    w = max(tela.shape[1], desenho.shape[1])
    a = np.zeros((h, w), bool)
    a[:tela.shape[0], :tela.shape[1]] = tela
    b = np.zeros((h, w), bool)
    b[:desenho.shape[0], :desenho.shape[1]] = desenho
    # estica o desenho na largura para compensar diferença de espaçamento
    if desenho.shape[1] != tela.shape[1]:
        idx = np.clip((np.arange(tela.shape[1]) * desenho.shape[1] / tela.shape[1]).astype(int), 0, desenho.shape[1] - 1)
        b = np.zeros((h, w), bool)
        b[:desenho.shape[0], :tela.shape[1]] = desenho[:, idx]
    da, db = _dilatar(a), _dilatar(b)
    p = (a & db).sum() / max(1, a.sum())
    r = (b & da).sum() / max(1, b.sum())
    return 0.0 if p + r == 0 else float(2 * p * r / (p + r))


def melhor_nome(tela, nomes, fonte=None):
    """(nome, nota) do nome digitado que bate com a máscara da tela, ou (None, nota).

    Sem a fonte do jogo descoberta, compara com tolerância e exige nota muito alta
    e folga sobre o segundo colocado. Com a fonte descoberta (depois que o bot
    conhece pelo menos um nome), compara pixel a pixel nessa fonte.
    """
    if not nomes:
        return None, 0.0
    if fonte:
        chave, media = fonte
        notas = sorted(((exata(tela, desenhos(n)[chave]) if chave in desenhos(n) else 0.0, n)
                        for n in nomes), reverse=True)
        segundo = notas[1][0] if len(notas) > 1 else 0.0
        if notas[0][0] >= max(0.5, media - 0.12) and notas[0][0] - segundo >= 0.10:
            return notas[0][1], notas[0][0]
    notas = sorted(((max((nota(tela, d) for d in desenhos(n).values()), default=0.0), n)
                    for n in nomes), reverse=True)
    melhor, nome = notas[0]
    segundo = notas[1][0] if len(notas) > 1 else 0.0
    if melhor >= 0.94 and melhor - segundo >= 0.05:
        return nome, melhor
    return None, melhor


class Reconhecedor:
    """Diz se o nome na Battle List é um MONSTRO (do bestiário do jogo ou digitado).

    Jogadores e NPCs não estão no bestiário, então ficam como "não reconhecidos" e
    o bot nem considera. Para ser rápido, só desenha os nomes com largura parecida.
    """

    def __init__(self, nomes):
        self.fontes = None
        self.variantes = {}       # texto desenhado -> nome (minúsculo)
        self.adicionar(nomes)
        self._larg = {}           # (fonte, texto) -> largura
        self._des = {}            # (fonte, texto) -> máscara
        self.fonte = None         # (chave, média) depois de calibrar
        self.pares = []           # (texto, máscara) reconhecidos com certeza
        self._jogo, self._jogo_n, self._falta = None, None, {}

    def adicionar(self, nomes):
        for n in nomes:
            n = n.strip()
            if not n:
                continue
            base = n.lower()
            for v in {n, base.capitalize(), base.title()}:
                self.variantes[v] = base

    def _preparar(self):
        if self.fontes is None:
            self.fontes = _fontes()

    def _largura(self, chave, fonte, txt):
        k = (chave, txt)
        if k not in self._larg:
            try:
                self._larg[k] = fonte.getlength(txt)
            except Exception:
                self._larg[k] = -999
        return self._larg[k]

    def _desenho(self, chave, fonte, txt):
        k = (chave, txt)
        if k not in self._des:
            self._des[k] = _desenhar(txt, fonte)
        return self._des[k]

    def _notas(self, tela, fontes, funcao):
        w = tela.shape[1]
        notas = {}  # nome -> (nota, texto)
        for chave, fonte in fontes:
            for txt, base in self.variantes.items():
                if abs(self._largura(chave, fonte, txt) - w) <= 5:
                    d = self._desenho(chave, fonte, txt)
                    if d is not None:
                        n = funcao(tela, d)
                        if n > notas.get(base, (-1, ""))[0]:
                            notas[base] = (n, txt)
        return notas

    def _do_jogo(self):
        """Máscaras montadas com a fonte do jogo: {(altura, largura): [(máscara, nome)]}."""
        from .fonte import fonte
        f = fonte()
        if self._jogo is None or self._jogo_n != (len(self.variantes), f.versao):
            idx, falta = {}, {}
            for txt, base in self.variantes.items():
                m = f.compor(txt)
                if m is not None:
                    idx.setdefault(m.shape, []).append((m, base))
                else:  # tem letra que a fonte ainda não conhece: separa pelo tamanho das palavras
                    falta.setdefault(tuple(len(w) for w in txt.split()), []).append((txt, base))
            self._jogo, self._falta = idx, falta
            self._jogo_n = (len(self.variantes), f.versao)
        return self._jogo

    def _aprendendo(self, tela):
        """Nome com letra nova: as letras conhecidas batem e as novas são aprendidas."""
        from .fonte import fonte
        f = fonte()
        gs = f._grupos(tela)
        tam, n = [], 0
        for k in range(len(gs)):
            n += 1
            if k + 1 == len(gs) or gs[k + 1][0] - gs[k][1] - 1 >= 4:
                tam.append(n)
                n = 0
        achados = {}
        for txt, base in self._falta.get(tuple(tam), ()):
            novas = f.casar(txt, tela)
            if novas is not None:
                achados.setdefault(base, novas)
        if len(achados) != 1:
            return None
        base, novas = achados.popitem()
        f.aprender(novas)
        return base

    def pela_fonte_do_jogo(self, tela):
        """Compara com os nomes montados letra a letra com a fonte do jogo (exato)."""
        idx = self._do_jogo()
        h, w = tela.shape
        notas = {}
        for dh in (0, -1, 1):
            for dw in (0, -1, 1, -2, 2):
                for m, base in idx.get((h + dh, w + dw), ()):
                    if dh == 0 and dw == 0 and np.array_equal(m, tela):
                        return base, 1.0
                    n = exata(tela, m)
                    if n > notas.get(base, (-1, ""))[0]:
                        notas[base] = (n, base)
        r = _decidir(notas, 0.93, 0.03)
        if r[0] is None:
            nome = self._aprendendo(tela)
            if nome:
                return nome, 0.99
        return r

    def reconhecer(self, tela):
        """(nome em minúsculo, nota) ou (None, nota)."""
        nome, n = self.pela_fonte_do_jogo(tela)
        if nome:
            return nome, n
        self._preparar()
        if self.fonte:
            fonte = [(k, f) for k, f in self.fontes if k == self.fonte[0]]
            notas = self._notas(tela, fonte, exata)
            r = _decidir(notas, max(0.5, self.fonte[1] - 0.12), 0.04)
            if r[0]:
                return r
        notas = self._notas(tela, self.fontes, nota)
        nome, n = _decidir(notas, 0.94, 0.05)
        if nome:
            # aprende a fonte do jogo com os nomes que tem certeza
            self.pares.append((notas[nome][1], tela))
            self.fonte = calibrar(self.pares[-10:])
        return nome, n


def _decidir(notas, minimo, folga):
    if not notas:
        return None, 0.0
    ordem = sorted(((v[0], k) for k, v in notas.items()), reverse=True)
    melhor, nome = ordem[0]
    segundo = ordem[1][0] if len(ordem) > 1 else 0.0
    if melhor >= minimo and melhor - segundo >= folga:
        return nome, melhor
    return None, melhor
