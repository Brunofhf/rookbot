"""Aprende os glifos da fonte do jogo a partir de um print PNG com textos conhecidos."""
import sys, json, collections
import numpy as np
from PIL import Image

img = np.array(Image.open(sys.argv[1]).convert('RGB')).astype(int)

def mascara(x0, x1, y0, y1, modo):
    a = img[y0:y1 + 1, x0:x1 + 1]
    if modo == 'cinza':
        return (a.max(2) > 150) & ((a.max(2) - a.min(2)) < 40)
    return a.max(2) > 130  # qualquer cor clara (chat amarelo)

def grupos_colunas(m):
    cols = m.any(0)
    out, ini = [], None
    for i, v in enumerate(list(cols) + [False]):
        if v and ini is None: ini = i
        if not v and ini is not None: out.append((ini, i - 1)); ini = None
    return out

def palavras(m, espaco):
    gs = grupos_colunas(m)
    if not gs: return []
    ws, atual = [], [gs[0]]
    for g in gs[1:]:
        if g[0] - atual[-1][1] - 1 >= espaco: ws.append(atual); atual = [g]
        else: atual.append(g)
    ws.append(atual)
    return ws

# (x0, x1, y0, y1, modo, tokens, prefixo)
LINHAS = []
def L(x0, x1, y0, y1, texto, modo='cinza', prefixo=False):
    LINHAS.append((x0, x1, y0, y1, modo, texto.split(), prefixo))

S = (0, 160)
for y0, y1, t in [(25,33,"Level 26"),(47,56,"Experience 235,163"),(61,68,"XP Gain Rate"),(92,99,"Hit Points 197"),
                  (106,113,"Mana 47"),(119,127,"Soul Points 89"),(134,143,"Capacity 161"),(147,157,"Speed 135"),
                  (161,169,"Food 00:19"),(176,183,"Stamina 41:53"),(196,206,"Offline Training 12:00"),(229,238,"Magic 5"),
                  (254,261,"Fist 10"),(278,286,"Club 10"),(303,311,"Sword 12"),(329,336,"Axe 25"),(354,361,"Distance 25"),
                  (378,388,"Shielding 21"),(403,413,"Fishing 10"),(441,451,"Damage/Healing 6"),(455,463,"Attack Value 37")]:
    L(S[0], S[1], y0 - 3, y1 + 3, t, prefixo=t.startswith("Attack"))
H = (178, 340)
for y0, y1, t in [(19,29,"Session: 00:24h"),(38,47,"XP Gain: 2,360"),(55,65,"XP/h: 5,748"),(74,81,"Loot: 134"),
                  (91,101,"Supplies: 668"),(109,117,"Balance:"),(128,137,"Damage: 1,668"),(145,155,"Damage/h: 7,004"),
                  (163,173,"Healing: 1,046"),(181,191,"Healing/h: 4,392"),(199,207,"Killed Monsters:"),
                  (217,227,"2x Centipede"),(230,238,"14x Crocodile"),(244,251,"2x Rat"),(261,269,"Looted Items:"),
                  (279,289,"57x gold coin"),(292,300,"1x cheese"),(305,315,"5x piece of")]:
    L(H[0], H[1], y0 - 3, y1 + 3, t, prefixo=t.startswith("5x"))
for y0, t in [(320, "Rat")] + [(y, "Crocodile") for y in (341, 363, 385, 407, 429, 451)]:
    L(1585, 1715, y0 - 2, y0 + 9, t)
L(1585, 1660, 302, 314, "Battle List")
C = (357, 800)
for y0, y1, t in [(908,918,"22:41 Pondox [26]: aaaaori min vis"),(921,931,"22:41 Pondox [26]: adori min vis"),
                  (934,944,"22:43 Pondox [26]: ssadori min vis"),(947,957,"22:43 Pondox [26]: adori min vis"),
                  (960,970,"22:44 Pondox [26]: adori min vis"),(973,983,"22:46 Pondox [26]: adori min vis")]:
    L(C[0], C[1], y0 - 1, y1 + 1, t, modo='clara')

obs = collections.defaultdict(list)   # char -> [(bitmap rows, cima)]
depois = collections.defaultdict(list)
espacos = []
usadas = 0
pares = []
for x0, x1, y0, y1, modo, toks, prefixo in LINHAS:
    m = mascara(x0, x1, y0, y1, modo)
    ws = palavras(m, 4)
    if len(ws) != len(toks) and not (prefixo and len(ws) > len(toks)):
        print('linha ignorada', toks, len(ws)); continue
    usadas += 1
    for wi, (w, tok) in enumerate(zip(ws, toks)):
        if wi > 0 and w[0][0] - ws[wi - 1][-1][1] - 1 < 12: espacos.append(w[0][0] - ws[wi - 1][-1][1] - 1)
        if len(w) != len(tok):
            print('  palavra ignorada', tok, len(w)); continue
        # linha de base: fundo mais comum entre os glifos
        fundos = []
        for g in w:
            rows = np.where(m[:, g[0]:g[1] + 1].any(1))[0]; fundos.append(rows[-1])
        base = collections.Counter(fundos).most_common(1)[0][0]
        for k, (g, ch) in enumerate(zip(w, tok)):
            sub = m[:, g[0]:g[1] + 1]
            rows = np.where(sub.any(1))[0]
            bm = sub[rows[0]:rows[-1] + 1]
            obs[ch].append((tuple(''.join('1' if v else '0' for v in r) for r in bm), int(base - rows[0])))
            if k + 1 < len(w): depois[ch].append(w[k + 1][0] - g[1] - 1); pares.append((ch, tok[k+1], w[k + 1][0] - g[1] - 1))
glifos = {}
for ch, lst in obs.items():
    (bm, cima), n = collections.Counter(lst).most_common(1)[0]
    glifos[ch] = {"bm": list(bm), "cima": cima, "depois": int(np.median(depois[ch])) if depois[ch] else 1,
                  "n": len(lst), "variantes": len(set(lst))}
out = {"espaco": int(np.median(espacos)) if espacos else 4, "glifos": glifos}
json.dump(out, open('fonte.json', 'w'), indent=0)  # depois: copiar para rookbot/dados (com 'pares')
print('linhas usadas', usadas, 'glifos', ''.join(sorted(glifos)), 'espaço', out['espaco'])
print('com variantes', {c: g['variantes'] for c, g in glifos.items() if g['variantes'] > 1})

