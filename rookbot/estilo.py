"""Botões e barras desenhados no estilo do cliente do Tibia: pedra cinza com textura, borda em relevo
(clara em cima/esquerda, escura embaixo/direita, contorno preto) e texto claro com sombra."""

import os
import tkinter as tk

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageTk

# Paleta tirada do cliente (print do Pondox)
FUNDO = "#474747"       # painéis do cliente
FUNDO_ESC = "#363636"
CAMPO = "#262626"       # listas e campos de texto (afundados)
TEXTO = "#c8c8c8"
TEXTO_CLARO = "#f0f0f0"
APAGADO = "#8a8a8a"
VERDE, VERMELHO, LARANJA = "#4fd04f", "#e05050", "#ff9a20"

_FONTES = ["verdanab.ttf", "tahomabd.ttf", "arialbd.ttf", "segoeuib.ttf"]
_LINUX = ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]
_cache_fonte = {}
_escala = [1.0]


def definir_escala(root):
    """Acompanha o zoom do Windows (125%, 150%...)."""
    try:
        _escala[0] = max(1.0, root.winfo_fpixels("1i") / 96.0)
    except tk.TclError:
        pass


def px(v):
    return int(round(v * _escala[0]))


def fonte(tam=11):
    tam = px(tam)
    if tam not in _cache_fonte:
        pasta = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
        f = None
        for nome in [os.path.join(pasta, n) for n in _FONTES] + _LINUX:
            try:
                f = ImageFont.truetype(nome, tam)
                break
            except OSError:
                continue
        _cache_fonte[tam] = f or ImageFont.load_default()
    return _cache_fonte[tam]


def _textura():
    """Pedra: manchas grandes e suaves + granulado fino, em volta do cinza 74."""
    rng = np.random.default_rng(7)
    larg, alt = 640, 128
    grosso = rng.normal(0, 1, (alt // 8 + 2, larg // 8 + 2)).astype("float32")
    grosso = np.array(Image.fromarray(grosso).resize((larg + 16, alt + 16), Image.BILINEAR))[8:-8, 8:-8]
    fino = rng.normal(0, 1, (alt, larg)).astype("float32")
    return 74 + grosso * 5 + fino * 3


_TEX = None


def pedra(w, h, brilho=0):
    global _TEX
    if _TEX is None:
        _TEX = _textura()
    reps = (h // _TEX.shape[0] + 1, w // _TEX.shape[1] + 1)
    t = np.tile(_TEX, reps)[:h, :w] + brilho
    g = np.clip(t, 0, 255).astype("uint8")
    return Image.merge("RGB", [Image.fromarray(g)] * 3)


def relevo(img, afundado=False):
    """Borda do Tibia: contorno preto, luz em cima/esquerda e sombra embaixo/direita (invertido se afundado)."""
    d = ImageDraw.Draw(img)
    w, h = img.size
    claro, escuro = (118, 118, 118), (38, 38, 38)
    if afundado:
        claro, escuro = escuro, (92, 92, 92)
    d.rectangle([0, 0, w - 1, h - 1], outline=(16, 16, 16))
    d.line([(1, 1), (w - 2, 1)], fill=claro)
    d.line([(1, 1), (1, h - 2)], fill=claro)
    d.line([(1, h - 2), (w - 2, h - 2)], fill=escuro)
    d.line([(w - 2, 1), (w - 2, h - 2)], fill=escuro)
    return img


SIMBOLOS = set("↻▲▼✔✘")   # a Verdana não tem: vêm da fonte de símbolos do Windows
_cache_simb = {}


def fonte_simbolo(tam=11):
    tam = px(tam)
    if tam not in _cache_simb:
        pasta = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
        f = None
        for nome in [os.path.join(pasta, n) for n in ("seguisym.ttf", "segoeuisymbol.ttf", "arialuni.ttf")] \
                + ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]:
            try:
                f = ImageFont.truetype(nome, tam)
                break
            except OSError:
                continue
        _cache_simb[tam] = f or fonte(tam)
    return _cache_simb[tam]


def _pedacos(texto, tam):
    """[(trecho, fonte)]: símbolos com a fonte de símbolos, o resto com a normal."""
    out = []
    for c in texto:
        f = fonte_simbolo(tam) if c in SIMBOLOS else fonte(tam)
        if out and out[-1][1] is f:
            out[-1][0] += c
        else:
            out.append([c, f])
    return out


def escrever(img, x, y, texto, cor, tam=11):
    """Texto com sombra preta, como os rótulos do cliente."""
    d = ImageDraw.Draw(img)
    base = fonte(tam)
    for trecho, f in _pedacos(texto, tam):
        dy = 0
        if f is not base:  # alinha o símbolo no meio da altura do texto normal
            dy = (base.getbbox("Ag")[1] + base.getbbox("Ag")[3]) // 2 - (f.getbbox(trecho)[1] + f.getbbox(trecho)[3]) // 2
        d.text((x + 1, y + dy + 1), trecho, font=f, fill=(0, 0, 0))
        d.text((x, y + dy), trecho, font=f, fill=cor)
        x += f.getlength(trecho)


def medir(texto, tam=11):
    if not texto:
        return 0, 0
    larg = sum(f.getlength(t) for t, f in _pedacos(texto, tam))
    l, t, r, b = fonte(tam).getbbox(texto)
    return int(round(larg)), b - t


def _rgb(cor):
    cor = cor.lstrip("#")
    return tuple(int(cor[i:i + 2], 16) for i in (0, 2, 4))


class Botao(tk.Label):
    """Botão de pedra. Aceita .config(text=..., fg=..., command=...) como um tk.Button."""

    def __init__(self, pai, texto="", comando=None, largura=None, altura=22, icone=None, cor=TEXTO,
                 alinhar="center", preencher=False, tam=11, clicavel=True, minimo=0, brilho=0):
        try:
            fundo = pai.cget("bg")
        except tk.TclError:
            fundo = FUNDO
        super().__init__(pai, bd=0, highlightthickness=0, bg=fundo, cursor="hand2" if clicavel else "")
        self._t, self._cmd, self._cor, self._icone = texto, comando, cor, icone
        self._larg, self._alt, self._alinhar, self._tam = largura, px(altura), alinhar, tam
        self._minimo, self._brilho, self._preencher = px(minimo), brilho, preencher
        self._estado, self._sel, self._w_atual = "normal", False, None
        if clicavel:
            self.bind("<Enter>", lambda e: self._ir("hover"))
            self.bind("<Leave>", lambda e: self._ir("normal"))
            self.bind("<ButtonPress-1>", lambda e: self._ir("baixo"))
            self.bind("<ButtonRelease-1>", self._soltou)
        if preencher:
            self.bind("<Configure>", self._mudou_tamanho)
        self._desenhar()

    # ---- compatibilidade com tk.Button
    def configure(self, cnf=None, **kw):
        mudou = False
        for chave, attr in (("text", "_t"), ("fg", "_cor"), ("command", "_cmd")):
            if chave in kw:
                setattr(self, attr, kw.pop(chave))
                mudou = True
        for chave in ("bg", "activebackground", "activeforeground", "relief", "width"):
            kw.pop(chave, None)  # o visual é desenhado aqui
        if "icone" in kw:
            self._icone = kw.pop("icone")
            mudou = True
        if "largura" in kw:
            self._larg = kw.pop("largura")
            mudou = True
        r = super().configure(cnf, **kw) if (cnf or kw) else None
        if mudou:
            self._desenhar()
        return r

    config = configure

    def selecionar(self, sim):
        if sim != self._sel:
            self._sel = sim
            self._desenhar()

    # ---- interação
    def _ir(self, estado):
        self._estado = estado
        self._desenhar()

    def _soltou(self, ev):
        dentro = 0 <= ev.x < self.winfo_width() and 0 <= ev.y < self.winfo_height()
        self._estado = "hover" if dentro else "normal"
        self._desenhar()
        if dentro and self._cmd:
            self._cmd()

    def _mudou_tamanho(self, ev):
        if ev.width != self._w_atual and ev.width > 4:
            self._w_atual = ev.width
            self._desenhar()

    # ---- desenho
    def _largura(self):
        if self._preencher:
            return self._w_atual or px(60)
        if self._larg:
            return px(self._larg)
        tw, _ = medir(self._t, self._tam)
        iw = self._icone.width + px(6) if self._icone is not None else 0
        return max(self._minimo, tw + iw + px(18))

    def _desenhar(self):
        w, h = self._largura(), self._alt
        baixo = self._estado == "baixo" or self._sel
        brilho = self._brilho + (8 if self._estado == "hover" and not baixo else 0) - (10 if baixo else 0)
        img = relevo(pedra(w, h, brilho), afundado=baixo)
        desl = 1 if baixo else 0
        tw, th = medir(self._t, self._tam)
        iw = self._icone.width if self._icone is not None else 0
        esp = px(5) if iw and self._t else 0
        total = iw + esp + tw
        x = px(7) if self._alinhar == "left" else max(px(3), (w - total) // 2)
        x += desl
        if self._icone is not None:
            ic = self._icone
            img.paste(ic, (x, (h - ic.height) // 2 + desl), ic if ic.mode == "RGBA" else None)
            x += iw + esp
        if self._t:
            f = fonte(self._tam)
            tt = "".join("A" if c in SIMBOLOS else c for c in self._t)  # altura pelo texto normal
            t0, t1 = f.getbbox(tt)[1], f.getbbox(tt)[3]
            y = (h - (t1 - t0)) // 2 - t0 + desl
            cor = TEXTO_CLARO if (self._sel or self._estado == "hover") and self._cor == TEXTO else self._cor
            escrever(img, x, y, self._t, _rgb(cor), self._tam)
        self._foto = ImageTk.PhotoImage(img)
        if self._preencher:
            super().configure(image=self._foto, width=1, height=h)
        else:
            super().configure(image=self._foto, width=w, height=h)


def barra_titulo(pai, texto, icone=None):
    """Barra de título de janela do Tibia (pedra mais escura, texto claro centrado)."""
    return Botao(pai, texto, icone=icone, altura=22, preencher=True, clicavel=False, brilho=-8,
                 cor=TEXTO_CLARO)
