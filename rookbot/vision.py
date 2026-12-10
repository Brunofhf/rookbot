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
    """Máscara do texto do nome (pixels claros de qualquer cor: cinza ou verde), aparada nas bordas.

    Serve para reconhecer o mesmo monstro de novo sem precisar ler letras:
    o jogo sempre desenha o mesmo nome do mesmo jeito.
    """
    a = _recorte(img, reg)
    if a is None:
        return None
    a = a.astype(np.int16)
    vermelho = (a[..., 0] - np.maximum(a[..., 1], a[..., 2])) > 50  # quadrado vermelho do ataque
    m = (a.max(axis=-1) > 135) & ~vermelho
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
    """A criatura atacada ganha um quadrado vermelho em volta do ícone.

    No Rookzera o vermelho é escuro (~145, 45, 45), não o vermelho vivo do Tibia original.
    """
    a = _recorte(img, entrada["icone"])
    if a is None:
        return False
    a = a.astype(np.int16)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    verm = (r > 110) & (r - np.maximum(g, b) > 55)
    # quadrado = linhas retas: procura uma coluna e uma linha quase todas vermelhas
    col = (verm.mean(axis=0) > 0.6).any()
    lin = (verm.mean(axis=1) > 0.6).any()
    return bool(col and lin)


# ------------------------------------------------------ texto na tela ---
def mascara_cor(a, cor):
    """Pixels de texto de uma cor: 'vermelho' (vermelho a laranja) ou 'branco'."""
    a = a.astype(np.int16)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    if cor == "branco":
        return a.min(axis=-1) >= 200
    return (r >= 170) & (b <= 140) & (r - g >= 60) & (r - b >= 80)


_moldes = {}


def _molde(texto):
    """Máscara do texto na fonte do jogo + o anel de 1 px em volta (que não pode ter a cor)."""
    if texto not in _moldes:
        import cv2
        from .fonte import fonte
        m = fonte().compor(texto)
        if m is None:
            _moldes[texto] = None
        else:
            m = np.pad(m, 1).astype(np.uint8)
            anel = cv2.dilate(m, np.ones((3, 3), np.uint8)) - m
            _moldes[texto] = (m.astype(np.float32), anel.astype(np.float32), int(m.sum()))
    return _moldes[texto]


def _acertos(m, mo, folga=0.0):
    """Onde o molde bate. folga=0: exato (±2 px); folga=0.15: aceita 15% de diferença (tela suavizada)."""
    import cv2
    if m.shape[0] < mo[0].shape[0] or m.shape[1] < mo[0].shape[1]:
        return []
    on = cv2.matchTemplate(m, mo[0], cv2.TM_CCORR)
    fora = cv2.matchTemplate(m, mo[1], cv2.TM_CCORR)
    if folga:
        ok = (on >= mo[2] * (1 - folga)) & (fora <= mo[1].sum() * folga)
    else:
        ok = (on >= mo[2] - 2) & (fora <= 3)
    ys, xs = np.where(ok)
    vistos = []  # vários acertos colados (1 px) contam como um
    for y, x in zip(ys, xs):
        if all(abs(y - y2) > 3 or abs(x - x2) > 3 for y2, x2 in vistos):
            vistos.append((int(y), int(x)))
    return vistos


def achar_texto(img, reg, texto, cor):
    """Quantas vezes o texto aparece (letra a letra, fonte do jogo) na região, na cor pedida.

    Cada palavra é procurada sozinha e a seguinte tem que estar logo à direita
    (com 2 px de folga no espaço), para não depender do espaço exato.
    """
    from .fonte import fonte
    palavras = texto.split()
    moldes = [_molde(p) for p in palavras]
    a = _recorte(img, reg)
    if a is None or any(mo is None for mo in moldes):
        return 0
    m = mascara_cor(a, cor).astype(np.float32)
    esp = fonte().espaco
    n = 0
    for y, x in _acertos(m, moldes[0]):
        ok, fim = True, x + moldes[0][0].shape[1] - 2
        for mo in moldes[1:]:
            x0 = fim + esp - 3
            jan = m[max(0, y - 3):y + mo[0].shape[0] + 3, max(0, x0):x0 + mo[0].shape[1] + 6]
            ach = _acertos(jan, mo)
            if not ach:
                ok = False
                break
            fim = max(0, x0) + ach[0][1] + mo[0].shape[1] - 2
        n += ok
    return n


FRASE_CHECK = "Sistema Anti"


def check(img, regs):
    """(vermelhos, brancos): quantas linhas 'Sistema Anti...' vermelhas e brancas há no chat e na tela."""
    verm = branco = 0
    for nome in ("chat", "jogo"):
        reg = regs.get(nome)
        if reg:
            verm += achar_texto(img, reg, FRASE_CHECK, "vermelho")
            branco += achar_texto(img, reg, FRASE_CHECK, "branco")
    return verm, branco


# ------------------------------------------------------ tempo de comida ---
def mascara_clara(a):
    return a.max(axis=-1) > 150


def achar_rotulo(img, texto, reg=None):
    """(x, y, largura, altura) do rótulo cinza (fonte do jogo), ou None. Procura na tela toda se reg=None."""
    mo = _molde(texto)
    a = img if reg is None else _recorte(img, reg)
    if mo is None or a is None:
        return None
    m = ((a.max(axis=-1) > 150) & (saturacao(a) < 40)).astype(np.float32)
    ach = _acertos(m, mo)
    if not ach:
        return None
    y, x = ach[0]
    dx, dy = (0, 0) if reg is None else (reg[0], reg[1])
    return x + 1 + dx, y + 1 + dy, mo[0].shape[1] - 2, mo[0].shape[0] - 2


def ler_numero(img, x0, y0, x1, y1, branco=False, letras="0123456789:"):
    """Lê dígitos e ':' (fonte do jogo) na faixa; devolve o texto ou None."""
    from .fonte import fonte
    f = fonte()
    a = img[max(0, y0):y1, max(0, x0):x1]
    if a.size == 0:
        return None
    m = a.min(axis=-1) >= 180 if branco else mascara_clara(a)
    rows = np.where(m.any(axis=1))[0]
    if rows.size == 0:
        return None
    gs = f._grupos(m)
    for k in range(1, len(gs)):  # só o primeiro número (o que vem depois já é outra janela)
        if gs[k][0] - gs[k - 1][1] > 8:
            gs = gs[:k]
            break
    texto = ""
    for g in gs:
        sub = m[:, g[0]:g[1] + 1]
        r = np.where(sub.any(axis=1))[0]
        bm = sub[r[0]:r[-1] + 1]
        achou = None
        for c in letras:
            gl = f.glifos.get(c)
            if gl is not None and gl[0].shape == bm.shape and np.array_equal(gl[0], bm):
                achou = c
                break
        if achou is None:
            return None
        texto += achou
    return texto or None


def tempo_comida(img, lugar):
    """Segundos do 'Food mm:ss' da janela Skills. lugar = achar_rotulo(img, 'Food')."""
    if not lugar:
        return None
    x, y, w, h = lugar
    # o valor fica à direita, alinhado na mesma linha (até ~170 px)
    t = ler_numero(img, x + w + 6, y - 2, x + w + 175, y + h + 3)
    if not t or t.count(":") != 1:
        return None
    mm, ss = t.split(":")
    if not mm or len(ss) != 2:
        return None
    return int(mm) * 60 + int(ss)


# ------------------------------------------------------ números das barras ---
def ler_barra(img, reg):
    """(atual, máximo) do texto '148/180' escrito no meio da barra de vida/mana, ou None."""
    if not reg:
        return None
    x0, y0, x1, y1 = reg
    t = ler_numero(img, x0, y0 - 3, x1 + 1, y1 + 4, branco=True, letras="0123456789/")
    if not t or t.count("/") != 1:
        return None
    a, b = t.split("/")
    if not a or not b:
        return None
    a, b = int(a), int(b)
    return (a, b) if 0 <= a <= b and b > 0 else None


# ------------------------------------------------------ achar o minimapa ---
def achar_minimapa(img):
    """Região [x0, y0, x1, y1] do minimapa, procurada sozinha.

    O minimapa usa só as cores do mapa do Tibia (cada canal múltiplo de 51) e é um
    quadrado de ~100 px no lado direito da tela. Procura o maior bloco quadrado assim.
    """
    h, w = img.shape[:2]
    x_ini = w // 2
    a = img[:, x_ini:].astype(np.int16)
    pal = ((a % 51) == 0).all(axis=-1)               # preto (não explorado) também é do mapa
    cor = pal & (a.max(axis=-1) - a.min(axis=-1) > 0)  # chão/parede coloridos
    ok = pal
    B = 8
    hh, ww = (ok.shape[0] // B) * B, (ok.shape[1] // B) * B
    blocos = ok[:hh, :ww].reshape(hh // B, B, ww // B, B).mean(axis=(1, 3)) > 0.9
    corb = cor[:hh, :ww].reshape(hh // B, B, ww // B, B).mean(axis=(1, 3))
    # maior quadrado de blocos cheios terminando em cada bloco (programação dinâmica)
    d = np.zeros(blocos.shape, np.int32)
    for i in range(blocos.shape[0]):
        for j in range(blocos.shape[1]):
            if blocos[i, j]:
                d[i, j] = 1 + (min(d[i - 1, j], d[i, j - 1], d[i - 1, j - 1]) if i and j else 0)
    melhor = None
    for i, j in zip(*np.where(d >= 8)):
        n = min(int(d[i, j]), 34)  # minimapa: ~64 a ~270 px
        c = corb[i - n + 1:i + 1, j - n + 1:j + 1].mean()
        if c >= 0.04 and (melhor is None or (n, c) > melhor[0]):
            melhor = ((n, c), i, j, n)
    if melhor is None:
        return None
    _, i, j, n = melhor
    y1, x1 = (i + 1) * B, (j + 1) * B
    y0, x0 = y1 - n * B, x1 - n * B
    # cresce até a borda real (pixels de paleta) em cada lado
    def cheio_l(xx):
        return ok[y0:y1, xx].mean() > 0.9

    def cheio_c(yy):
        return ok[yy, x0:x1].mean() > 0.9
    while x0 > 0 and cheio_l(x0 - 1):
        x0 -= 1
    while x1 < ok.shape[1] and cheio_l(x1):
        x1 += 1
    while y0 > 0 and cheio_c(y0 - 1):
        y0 -= 1
    while y1 < ok.shape[0] and cheio_c(y1):
        y1 += 1
    return [int(x0 + x_ini), int(y0), int(x1 - 1 + x_ini), int(y1 - 1)]


# ------------------------------------------------------ alvo na tela do jogo ---
def _tamanho_sqm(jogo):
    return (jogo[2] - jogo[0] + 1) / 15.0, (jogo[3] - jogo[1] + 1) / 11.0


def alvo_na_tela(img, jogo):
    """(dx, dy) em sqm do monstro atacado em relação ao personagem, pelo quadrado vermelho escuro
    em volta dele na tela do jogo; None se não vê. O quadrado é oco (lava e sangue não contam)."""
    a = _recorte(img, jogo)
    if a is None:
        return None
    tw, th = _tamanho_sqm(jogo)
    a = a.astype(np.int16)
    # quadrado na tela: vermelho puro (~180, 3, 3); chão de terra avermelhada (~145, 52, 34) não conta
    verm = (a[..., 0] > 130) & (a[..., 1] < 45) & (a[..., 2] < 45)
    h, w = verm.shape
    lado = int(round(min(tw, th)))
    minimo = int(lado * 0.7)
    # lados verticais do quadrado: trechos de coluna do tamanho de um sqm (lava é bem maior)
    melhor = None
    for x in range(w):
        d = np.diff(np.concatenate(([0], verm[:, x].astype(np.int8), [0])))
        for ya, yb in zip(np.where(d == 1)[0], np.where(d == -1)[0] - 1):
            n = yb - ya + 1
            if not (minimo <= n <= lado + 6):
                continue
            for sentido in (1, -1):  # 1: é o lado esquerdo; -1: é o lado direito
                # largura: o trecho do lado de cima/baixo que sai desta coluna (o quadrado pode não ser
                # exatamente quadrado quando a tela do jogo está esticada)
                larg = 0
                for yy in (ya, ya + 1, yb - 1, yb):
                    lin = verm[yy, x:] if sentido == 1 else verm[yy, :x + 1][::-1]
                    k = int(np.argmin(lin)) if not lin.all() else len(lin)
                    larg = max(larg, k)
                if not (minimo <= larg <= lado + 6):
                    larg = n
                xa, xb = (x, min(w, x + larg)) if sentido == 1 else (max(0, x - larg + 1), x + 1)
                topo = verm[ya:ya + 3, xa:xb].any(axis=0).mean()
                base = verm[yb - 2:yb + 1, xa:xb].any(axis=0).mean()
                outro = verm[ya:yb + 1, (xb - 3 if sentido == 1 else xa):(xb if sentido == 1 else xa + 3)]
                outro = outro.any(axis=1).mean() if outro.size else 0
                if int(topo >= 0.75) + int(base >= 0.75) + int(outro >= 0.5) < 2:  # 3 lados (um pode estar coberto)
                    continue
                m = max(4, min(n, larg) // 4)
                miolo = verm[ya + m:yb - m, xa + m:xb - m]
                if not miolo.size or miolo.mean() > 0.65:
                    continue
                nota = 1 + topo + base + outro - miolo.mean()
                if melhor is None or nota > melhor[0]:
                    melhor = (nota, (xa + xb) / 2.0, (ya + yb) / 2.0)
    if melhor is None:
        return None
    _, cx, cy = melhor
    return int(cx // tw) - 7, int(cy // th) - 5


def nomes_na_tela(img, jogo, texto):
    """[(dx, dy)] em sqm de cada criatura com esse nome na tela do jogo (nome em cima dela, com contorno)."""
    mo = _molde(texto)
    a = _recorte(img, jogo)
    if mo is None or a is None:
        return []
    tw, th = _tamanho_sqm(jogo)
    a = a.astype(np.int16)
    # nome colorido (verde, amarelo, vermelho conforme a vida); o chão cinza não conta
    m = ((a.max(axis=-1) > 80) & (a.max(axis=-1) - a.min(axis=-1) > 70)).astype(np.float32)
    out = []
    for y, x in _acertos(m, mo, 0.12):
        cx = x + mo[0].shape[1] / 2.0
        cy = y + mo[0].shape[0] + th * 0.55  # o nome fica um pouco acima do sqm da criatura
        p = (int(cx // tw) - 7, int(cy // th) - 5)
        if p != (0, 0) and p not in out:
            out.append(p)
    return out


def barras_na_tela(img, jogo):
    """Barrinhas de vida em cima das criaturas na tela do jogo: [(dx, dy, vida%)] em sqm a partir do personagem.

    A barra tem borda preta de 1 px, ~31 px de largura e 4 de altura (não escala com a tela); a criatura fica
    logo embaixo dela. O próprio personagem dá (0, 0)."""
    a = _recorte(img, jogo)
    if a is None:
        return []
    tw, th = _tamanho_sqm(jogo)
    esc = a.max(axis=-1) < 45
    h, w = esc.shape
    out = []
    usados = set()
    for y in range(h - 3):
        linha = esc[y]
        if linha.sum() < 27:
            continue
        x = 0
        while x < w:
            if not linha[x]:
                x += 1
                continue
            x1 = x
            while x1 < w and linha[x1]:
                x1 += 1
            n = x1 - x
            if 27 <= n <= 35 and (y, x) not in usados:
                # borda de baixo 3 px abaixo, quase igual
                baixo = esc[y + 3, x:x1].mean() > 0.85 and esc[y + 1:y + 3, x].all() and esc[y + 1:y + 3, x1 - 1].all()
                if baixo:
                    miolo = a[y + 1:y + 3, x + 1:x1 - 1].astype(np.int16)
                    cor = (miolo.max(axis=-1) - miolo.min(axis=-1) > 60) & (miolo.max(axis=-1) > 90)
                    vida = int(round(100 * cor.any(axis=0).mean()))
                    cx = (x + x1) / 2.0
                    cy = y + 8 + th / 2.0
                    out.append((int(cx // tw) - 7, int(cy // th) - 5, vida))
                    for yy in range(y, y + 4):
                        usados.add((yy, x))
            x = x1
    # a mesma barra pode aparecer 2x (borda grossa): junta; sem cor nenhuma = pedra escura, não barra
    final = []
    for b in out:
        if b[2] < 3:
            continue
        if not any(abs(b[0] - c[0]) + abs(b[1] - c[1]) == 0 for c in final):
            final.append(b)
    return final
