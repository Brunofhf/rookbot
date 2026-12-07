"""Reconhecer um nome DIGITADO na Battle List, sem precisar de print antes.

O jogo escreve os nomes com uma fonte do Windows (parece Verdana em negrito).
Desenhamos o nome digitado com algumas fontes e tamanhos parecidos e comparamos
com o que aparece na tela, com tolerância de 1 pixel. Quando bate, o bot guarda
a imagem real do nome e daí em diante compara de forma exata.
"""

import os

import numpy as np

FONTES = ["verdanab.ttf", "verdana.ttf", "tahomabd.ttf", "tahoma.ttf", "arialbd.ttf", "segoeuib.ttf",
          "DejaVuSans-Bold.ttf", "DejaVuSans.ttf"]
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
