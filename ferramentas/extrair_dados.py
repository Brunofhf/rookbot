"""Tira do cliente do Rookzera os nomes/imagens dos itens e os nomes das criaturas.

Uso: python ferramentas/extrair_dados.py <pasta Client do jogo, ou o Rookzera.zip>
Gera rookbot/dados/itens.json e rookbot/dados/criaturas.json.

Formatos (cliente 15.x):
- appearances-*.dat: protobuf. Appearances.object(1) -> Appearance{id 1, frame_group 2, flags 3, name 4}.
  flags.market(36){category 1}. frame_group.sprite_info(3){pattern_width 1, pattern_height 2, sprite_id 5}.
- catalog-content.json: folhas de sprites (bmp.lzma, 384x384), firstspriteid/lastspriteid, spritetype 0=32x32.
- *.lzma da CIP: bytes zero + 70 0A FA 80 + tamanho varint + LZMA-alone a partir de 5D 00 00.
- staticdata-*.dat: protobuf com a lista do bestiário (nomes das criaturas).
"""

import base64
import io
import json
import lzma
import os
import sys
import zipfile

from PIL import Image

CATEGORIAS = {6: "comida", 10: "potion", 12: "runa"}
FERRAMENTAS = {"rope", "shovel", "pick", "machete", "fishing rod", "light shovel"}
ICONES = {"spellbook", "sword", "wrench", "map", "backpack", "bow", "magic light wand", "skull"}


def _varint(b, i):
    r = s = 0
    while True:
        c = b[i]
        i += 1
        r |= (c & 0x7F) << s
        s += 7
        if c < 0x80:
            return r, i


def campos(b):
    i, out = 0, []
    while i < len(b):
        k, i = _varint(b, i)
        f, t = k >> 3, k & 7
        if t == 0:
            v, i = _varint(b, i)
        elif t == 2:
            n, i = _varint(b, i)
            v = b[i:i + n]
            i += n
        elif t == 5:
            v, i = b[i:i + 4], i + 4
        elif t == 1:
            v, i = b[i:i + 8], i + 8
        else:
            raise ValueError(f"tipo protobuf {t}")
        out.append((f, t, v))
    return out


def cip_lzma(dados):
    i = 0
    while dados[i] == 0:
        i += 1
    assert dados[i:i + 4] == b"\x70\x0a\xfa\x80", "não é um lzma da CIP"
    i += 4
    if dados[i] == 0x24:
        i += 1
    _, i = _varint(dados, i)                    # tamanho
    props = dados[i]
    dict_size = int.from_bytes(dados[i + 1:i + 5], "little")
    i += 5 + 8                                  # propriedades + tamanho (que a CIP preenche do jeito dela)
    lc, resto = props % 9, props // 9
    lp, pb = resto % 5, resto // 5
    dec = lzma.LZMADecompressor(format=lzma.FORMAT_RAW, filters=[
        {"id": lzma.FILTER_LZMA1, "dict_size": dict_size, "lc": lc, "lp": lp, "pb": pb}])
    try:
        return dec.decompress(dados[i:])
    except lzma.LZMAError:
        # sem marcador de fim: pega o que deu para descomprimir
        dec = lzma.LZMADecompressor(format=lzma.FORMAT_RAW, filters=[
            {"id": lzma.FILTER_LZMA1, "dict_size": dict_size, "lc": lc, "lp": lp, "pb": pb}])
        return dec.decompress(dados[i:], max_length=64 * 1024 * 1024)


class Fonte:
    def __init__(self, caminho):
        if caminho.lower().endswith(".zip"):
            self.z = zipfile.ZipFile(caminho)
            nomes = [n for n in self.z.namelist() if "/assets/" in n]
            self.base = nomes[0].split("/assets/")[0] + "/assets/"
        else:
            self.z = None
            self.base = os.path.join(caminho, "assets")

    def ler(self, nome):
        if self.z:
            return self.z.read(self.base + nome)
        with open(os.path.join(self.base, nome), "rb") as f:
            return f.read()


def main(caminho):
    fonte = Fonte(caminho)
    catalogo = json.loads(fonte.ler("catalog-content.json"))
    arq = {e["type"]: e["file"] for e in catalogo if e["type"] != "sprite"}
    folhas = [e for e in catalogo if e["type"] == "sprite"]

    # ---- itens
    itens, vistos = [], set()
    for f, t, v in campos(fonte.ler(arq["appearances"])):
        if f != 1:
            continue
        d = {}
        for ff, tt, vv in campos(v):
            d.setdefault(ff, []).append(vv)
        nome = d.get(4, [b""])[0].decode("utf-8", "replace").strip()
        if not nome or nome in vistos:
            continue
        cat = None
        for ff, tt, vv in campos(d[3][0]) if 3 in d else []:
            if ff == 36:
                cat = dict((a, c) for a, _, c in campos(vv)).get(1)
        tipo = CATEGORIAS.get(cat) or ("ferramenta" if nome in FERRAMENTAS else None) or \
            ("icone" if nome in ICONES else None)
        if not tipo or 2 not in d:
            continue
        info = [vv for ff, tt, vv in campos(d[2][0]) if ff == 3][0]
        sprites = [vv for ff, tt, vv in campos(info) if ff == 5]
        vistos.add(nome)
        itens.append({"id": d[1][0], "nome": nome, "tipo": tipo, "sprites": list(dict.fromkeys(sprites))[:8]})

    # ---- imagens
    precisa = {s for it in itens for s in it["sprites"]}
    cache = {}
    for e in folhas:
        if e["spritetype"] != 0:
            continue
        ids = [s for s in precisa if e["firstspriteid"] <= s <= e["lastspriteid"]]
        if not ids:
            continue
        folha = Image.open(io.BytesIO(cip_lzma(fonte.ler(e["file"])))).convert("RGBA")
        for s in ids:
            k = s - e["firstspriteid"]
            x, y = (k % 12) * 32, (k // 12) * 32
            png = io.BytesIO()
            folha.crop((x, y, x + 32, y + 32)).save(png, "PNG")
            cache[s] = base64.b64encode(png.getvalue()).decode()
    for it in itens:
        it["imagens"] = [cache[s] for s in it["sprites"] if s in cache]
        del it["sprites"]
    itens = [it for it in itens if it["imagens"]]

    # ---- criaturas (bestiário): strings curtas em minúsculas dentro do staticdata
    criaturas = set()
    def varrer(b, prof=0):
        try:
            cs = campos(b)
        except Exception:
            return
        for f, t, v in cs:
            if t == 2 and prof < 4:
                try:
                    s = v.decode("utf-8")
                    if 2 < len(s) <= 30 and s == s.lower() and all(c.isalpha() or c in " '-" for c in s):
                        criaturas.add(s)
                        continue
                except UnicodeDecodeError:
                    pass
                varrer(v, prof + 1)
    varrer(fonte.ler(arq["staticdata"]))

    pasta = os.path.join(os.path.dirname(__file__), "..", "rookbot", "dados")
    os.makedirs(pasta, exist_ok=True)
    with open(os.path.join(pasta, "itens.json"), "w", encoding="utf-8") as f:
        json.dump(itens, f, ensure_ascii=False)
    with open(os.path.join(pasta, "criaturas.json"), "w", encoding="utf-8") as f:
        json.dump(sorted(criaturas), f, ensure_ascii=False, indent=0)
    from collections import Counter
    print(len(itens), "itens", Counter(i["tipo"] for i in itens), len(criaturas), "criaturas")


if __name__ == "__main__":
    main(sys.argv[1])
