"""Leitura da tela do jogo: barras de vida/mana, Battle List e mensagem laranja.

Tudo trabalha com uma imagem numpy (altura, largura, 3) em RGB, em coordenadas
da área de dentro da janela do jogo (sem a barra de título).
Regiões são (x0, y0, x1, y1), com x1/y1 inclusive.
"""

import numpy as np


def _recorte(img, reg):
    x0, y0, x1, y1 = reg
    h, w = img.shape[:2]
    x0, x1 = max(0, x0), min(w - 1, x1)
    y0, y1 = max(0, y0), min(h - 1, y1)
    if x1 < x0 or y1 < y0:
        return None
    return img[y0:y1 + 1, x0:x1 + 1].astype(np.int16)


def saturacao(a):
    return a.max(axis=-1) - a.min(axis=-1)


def porcentagem_barra(img, reg):
    """Quanto da barra está preenchido (0 a 100).

    A parte cheia é colorida (verde/amarelo/vermelho na vida, azul na mana); a
    vazia é cinza. O texto "227/270" é branco/cinza, então não atrapalha: uma
    coluna conta como cheia se qualquer linha dela for colorida. Funciona para
    barras que enchem da esquerda ou da direita.
    """
    a = _recorte(img, reg)
    if a is None or a.shape[1] < 5:
        return None
    colorida = saturacao(a) > 45
    cheias = colorida.any(axis=0)
    return round(100.0 * cheias.sum() / cheias.size, 1)


# ------------------------------------------------------------ Battle List ---

def _escuro(a):
    return a.max(axis=-1) < 50


def entradas_battle(img, reg):
    """Acha as criaturas na Battle List.

    Cada criatura tem embaixo do nome uma barrinha de vida com borda preta.
    Procuramos as linhas com um trecho longo de pixels pretos (a borda de cima).
    Devolve lista de dicts: barra (x0, x1, y), nome (região), icone (região),
    vida (%), em coordenadas da janela.
    """
    a = _recorte(img, reg)
    if a is None:
        return []
    ox, oy = reg[0], reg[1]
    esc = _escuro(a)
    h, w = esc.shape
    achadas = []
    y = 0
    while y < h - 4:
        linha = esc[y]
        x0, x1 = _maior_trecho(linha)
        if x1 - x0 + 1 >= 60:
            # borda de cima; a de baixo fica 4 linhas abaixo (barra de 5 de altura)
            baixo = None
            for d in (3, 4, 5, 6):
                if y + d < h and esc[y + d, x0:x1 + 1].mean() > 0.8:
                    baixo = y + d
                    break
            if baixo is not None:
                meio = a[y + 1:baixo, x0 + 1:x1]
                cheio = (saturacao(meio) > 45).any(axis=0)
                vida = round(100.0 * cheio.sum() / max(1, cheio.size))
                bx0, bx1, by = x0 + ox, x1 + ox, y + oy
                achadas.append({
                    "barra": (bx0, bx1, by),
                    "vida": vida,
                    "nome": (bx0, by - 14, min(bx1, bx0 + 120), by - 2),
                    "icone": (bx0 - 24, by - 18, bx0 - 2, by + 5),
                    "clique": (bx0 + 30, by - 7),
                })
                y = baixo + 8
                continue
        y += 1
    return achadas


def _maior_trecho(linha):
    melhor = (0, -1)
    ini = None
    for i, v in enumerate(linha):
        if v and ini is None:
            ini = i
        elif not v and ini is not None:
            if i - 1 - ini > melhor[1] - melhor[0]:
                melhor = (ini, i - 1)
            ini = None
    if ini is not None and len(linha) - 1 - ini > melhor[1] - melhor[0]:
        melhor = (ini, len(linha) - 1)
    return melhor


def assinatura_nome(img, reg):
    """Máscara do texto do nome (pixels claros e sem cor), aparada nas bordas.

    Serve para reconhecer o mesmo monstro de novo sem precisar ler letras:
    o jogo sempre desenha o mesmo nome do mesmo jeito.
    """
    a = _recorte(img, reg)
    if a is None:
        return None
    m = (a.min(axis=-1) > 135) & (saturacao(a) < 40)
    cols = np.where(m.any(axis=0))[0]
    rows = np.where(m.any(axis=1))[0]
    if cols.size < 3 or rows.size < 3:
        return None
    return m[rows[0]:rows[-1] + 1, cols[0]:cols[-1] + 1]


def parecido(m1, m2):
    """0 a 1: quanto duas máscaras de nome batem (tolerando 1 pixel de folga)."""
    if m1 is None or m2 is None:
        return 0.0
    if abs(m1.shape[0] - m2.shape[0]) > 2 or abs(m1.shape[1] - m2.shape[1]) > 3:
        return 0.0
    h = min(m1.shape[0], m2.shape[0])
    w = min(m1.shape[1], m2.shape[1])
    a, b = m1[:h, :w], m2[:h, :w]
    uniao = (a | b).sum()
    return float((a & b).sum()) / uniao if uniao else 0.0


def esta_atacando(img, entrada):
    """A criatura atacada ganha um quadrado vermelho em volta do ícone."""
    a = _recorte(img, entrada["icone"])
    if a is None:
        return False
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    verm = (r > 170) & (g < 90) & (b < 90)
    # quadrado = linhas retas: procura uma coluna e uma linha quase todas vermelhas
    col = (verm.mean(axis=0) > 0.6).any()
    lin = (verm.mean(axis=1) > 0.6).any()
    return bool(col and lin)


# ------------------------------------------------------ mensagem laranja ---

def pixels_laranja(img, reg):
    a = _recorte(img, reg)
    if a is None:
        return 0
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    return int(((r > 200) & (g > 60) & (g < 170) & (b < 70) & (r - g > 70)).sum())


# ------------------------------------------------------------ !check ---
def _vermelho(a):
    r, g, b = a[..., 0].astype(int), a[..., 1].astype(int), a[..., 2].astype(int)
    return (r >= 180) & (g <= 140) & (b <= 150) & (r - g >= 80) & (np.abs(g - b) <= 50)


def _colorido(a):
    """Texto vermelho, rosado ou laranja (o vermelho manda)."""
    r, g, b = a[..., 0].astype(int), a[..., 1].astype(int), a[..., 2].astype(int)
    return (r >= 170) & (r - np.maximum(g, b) >= 50)


def _com_contorno(cor, a):
    """Só os pixels coloridos encostados no contorno preto que todo texto do jogo tem."""
    escuro = a.max(axis=2) < 60
    perto = escuro.copy()
    perto[1:] |= escuro[:-1]
    perto[:-1] |= escuro[1:]
    perto[:, 1:] |= escuro[:, :-1]
    perto[:, :-1] |= escuro[:, 1:]
    return cor & perto


def pixels_vermelhos(img, reg):
    """Quantos pixels de texto vermelho (mensagens do sistema) há na região."""
    a = _recorte(img, reg)
    return 0 if a is None else int(_vermelho(a).sum())


def _linhas_centradas(mask, largura_min, centro, folga, minimo=10):
    """Linhas de pixels com texto espalhado numa largura grande e centrado no personagem."""
    n = 0
    for linha in mask:
        xs = np.flatnonzero(linha)
        if len(xs) >= minimo and xs[-1] - xs[0] >= largura_min and abs((xs[0] + xs[-1]) / 2 - centro) <= folga:
            n += 1
    return n


def aviso_check(img, jogo):
    """True se na tela do jogo aparece uma frase colorida (vermelha/laranja), com contorno preto, larga e
    centrada no personagem, logo acima ou logo abaixo dele: é como o Sistema Anti-Bot escreve.
    Números de dano são estreitos; falas de monstros ficam em cima do monstro, não centradas em você."""
    a = _recorte(img, jogo)
    if a is None:
        return False
    h, w = a.shape[:2]
    th = h / 11.0
    cy = h / 2.0
    faixa = a[int(max(0, cy - th * 3)):int(min(h, cy + th * 3))]
    mask = _com_contorno(_colorido(faixa), faixa)
    return _linhas_centradas(mask, w * 0.22, w / 2.0, w * 0.12) >= 4
