"""CaveBot: grava a rota enquanto você anda e depois segue os pontos (waypoints).

Waypoint = {"tipo": ..., "x", "y", "z"} e, nos de mudar de andar, "para": [x, y, z] (onde apareceu) e
"alvo": [dx, dy] (o quadrado da escada/buraco contando a partir do ponto).
- walk:  andar até lá (clique no minimapa; o próprio jogo acha o caminho).
- step:  escada/buraco: pisar no quadrado.
- use:   escada de mão (ladder): usar o quadrado (clique direito).
- rope:  usar a corda no quadrado.
- tera:  ficar EM CIMA do quadrado e falar "exani tera".
Se não mudar de andar: tira o corpo/item de cima, tenta de novo e só depois testa os outros jeitos.
"""

import json
import os
import re
import time

from . import config, win
from .mapa import LUGAR_NOVO

TIPOS = {"walk": "Caminho", "step": "Escada / Buraco", "use": "Escada de mão", "rope": "Corda", "tera": "Exani tera"}
ORDEM_ANDAR = ["step", "use", "rope", "tera"]
MAGIA_TERA, MANA_TERA = "exani tera", 20
TEMPO_WP = 25.0       # segundos tentando chegar num waypoint antes de pular
GRID = (15, 11)       # quadrados visíveis na tela do jogo
VIZINHOS = [(0, -1), (1, 0), (0, 1), (-1, 0), (1, -1), (1, 1), (-1, 1), (-1, -1)]


def pasta_rotas():
    return os.path.join(config.PASTA, "rotas")


def rotas_salvas():
    try:
        return sorted(f[:-5] for f in os.listdir(pasta_rotas()) if f.endswith(".json"))
    except OSError:
        return []


def _arquivo_rota(nome):
    return os.path.join(pasta_rotas(), re.sub(r'[\\/:*?"<>|]', "_", nome).strip() + ".json")


def salvar_rota(nome, rota):
    os.makedirs(pasta_rotas(), exist_ok=True)
    with open(_arquivo_rota(nome), "w", encoding="utf-8") as f:
        json.dump({"nome": nome, "waypoints": rota}, f, ensure_ascii=False, indent=1)


def carregar_rota(nome):
    with open(_arquivo_rota(nome), encoding="utf-8") as f:
        return json.load(f).get("waypoints", [])


def descrever(wp):
    t = TIPOS.get(wp["tipo"], wp["tipo"])
    if wp["tipo"] != "walk" and wp.get("para"):
        seta = "↑" if wp["para"][2] < wp["z"] else "↓"
        t = f"{t} {seta}"
    return t


def trechos(rota):
    """Número do trecho de cada waypoint (muda a cada troca de andar). Serve para não confundir duas passagens
    diferentes pelo mesmo andar."""
    out, n = [], 0
    for i, wp in enumerate(rota):
        if i and rota[i - 1]["tipo"] != "walk" or i and rota[i - 1]["z"] != wp["z"]:
            n += 1
        out.append(n)
    return out


def conferir(rota):
    """Problemas da rota: [(índice, "texto", dá para consertar sozinho?)]."""
    out = []
    for i, wp in enumerate(rota):
        j = (i + 1) % len(rota)
        prox = rota[j]
        sai = wp["para"] if wp["tipo"] != "walk" and wp.get("para") else (wp["x"], wp["y"], wp["z"])
        volta = " (volta ao começo)" if j == 0 else ""
        if wp["tipo"] != "walk" and not wp.get("para"):
            out.append((i, "não sei para qual andar isso leva", False))
        elif sai[2] != prox["z"]:
            perto = abs(sai[2] - prox["z"]) == 1 and _dist(sai, (prox["x"], prox["y"])) <= 6
            jeito = "subida" if prox["z"] < sai[2] else "descida"
            out.append((i, f"falta a {jeito} do andar {sai[2]} para o {prox['z']}{volta}", perto and wp["tipo"] == "walk"))
        elif _dist(sai, (prox["x"], prox["y"])) > 40:
            out.append((i, f"próximo ponto está longe demais ({_dist(sai, (prox['x'], prox['y']))} quadrados){volta}", False))
    return out


def _sinal(v):
    return (v > 0) - (v < 0)


def _dist(a, b):
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


class CaveBot:
    def __init__(self, motor):
        self.m = motor
        self.pos = None           # (x, y, z) atual
        self.info = None          # zoom/cruz do minimapa
        self.indice = 0           # waypoint atual
        self.aviso = ""
        self._antes = None        # última posição reconhecida enquanto grava (para ver mudança de andar)
        self._antes_t = 0.0
        self._marca = None        # (tipo, hora): o usuário disse como é a próxima subida/descida
        self._mudou_t = -1e9      # quando gravou a última mudança de andar
        self._mana = []           # [(hora, mana)]: exani tera gasta 20
        self._ultima_tera = -1e9
        self.fazendo = ""         # o que está fazendo agora (aparece na janela)
        self._ciclos = 0          # quantas vezes esgotou as tentativas nesta mudança de andar
        self._pausa = 0.0         # espera até esta hora antes de tentar de novo
        self._exato = None        # (desde quando, passos) indo para o quadrado exato
        self._houve_luta = False  # lutou neste andar: pode ter corpo em cima da subida
        self._desvio_wp = None    # mudança de andar fora da rota (caiu num buraco sem querer)
        self._ultima_corda = -1e9
        self._ultimo_direito = -1e9
        self._wp_desde = None     # (indice, hora) em que começou a ir para este waypoint
        self._clique = (0.0, None)   # hora e posição do último clique para andar
        self._mov = (None, 0.0)   # última posição diferente e quando mudou
        self._tentativa = 0
        self._t_acao = 0.0
        self._pasta_lida = None
        self._lutava = False      # estava parado para matar na volta anterior
        self._pulos = 0           # waypoints pulados seguidos
        self._desvio = 0          # tentativas de desviar de algo no caminho
        self._boa = None          # (posição, info) da última vez que reconheceu o minimapa
        self._perdido = None      # desde quando não reconhece o minimapa
        self._ok = None           # índice do último waypoint onde chegou (lugar conhecido)
        self._volta = None        # (índice para onde está voltando, hora do clique, tentativas)

    @property
    def cfg(self):
        return self.m.cfg["cavebot"]

    # ------------------------------------------------------------ entradas ---
    def vigiar_entradas(self):
        """Chamado pela linha das teclas: lembra quando você usou a corda ou clicou com o direito."""
        agora = time.monotonic()
        if win.atalho_baixo(self.cfg.get("corda", "Nenhum")):
            self._ultima_corda = agora
        if win.atalho_baixo(self.cfg.get("tecla_tera", "Nenhum")):
            self._ultima_tera = agora
        if win.mouse_baixo(direito=True):
            self._ultimo_direito = agora

    def parado_ha(self):
        """Segundos sem mudar de posição."""
        return time.monotonic() - self._mov[1] if self._mov[0] is not None else 0.0

    def reiniciar(self):
        self._pulos = 0
        self.indice = 0
        self._antes = None
        self._wp_desde = None
        self._tentativa = 0
        self.aviso = ""
        self._ciclos, self._pausa, self._exato, self._desvio_wp = 0, 0.0, None, None
        self._volta = None

    def ver_mana(self, mana):
        """O motor conta a mana a cada volta: uma queda de ~20 na hora de subir = exani tera."""
        agora = time.monotonic()
        if mana is not None:
            self._mana.append((agora, mana))
        self._mana = [m for m in self._mana if agora - m[0] < 3.0]

    def dica_andar(self):
        """Para o mapa: corda, exani tera e escada de mão sobem."""
        agora = time.monotonic()
        if self._marca and agora - self._marca[1] < 60 and self._marca[0] in ("rope", "tera"):
            return "sobe"
        if agora - self._ultima_corda < 6 or agora - self._ultima_tera < 6 or self._gastou_tera():
            return "sobe"
        return None

    def _gastou_tera(self):
        if len(self._mana) < 2:
            return False
        queda = max(m for _, m in self._mana) - self._mana[-1][1]
        return MANA_TERA - 4 <= queda <= MANA_TERA + 1

    def _anotar(self, texto, repetir=0):
        reg = getattr(self.m, "registro", None)
        if reg:
            reg.anotar(texto, repetir)

    def _foto(self, img, motivo):
        reg = getattr(self.m, "registro", None)
        if reg:
            reg.foto(img, motivo)

    # -------------------------------------------------------------- posição ---
    def atualizar_posicao(self, img):
        hwnd = self.m.hwnd
        if hwnd and self._pasta_lida != hwnd:
            self._pasta_lida = hwnd
            try:
                self.m.mapa.carregar(win.pasta_cliente(hwnd), forcar=True)
            except Exception:
                self.m.mapa.carregar(None, forcar=True)
        else:
            # relê a cada minuto (o jogo salva o que você explora); perdido, mais cedo
            self.m.mapa.carregar(perdido=self._perdido is not None)
        pos, info = self.m.mapa.localizar(img, self.m.cfg["regioes"]["minimapa"], self.pos)
        if pos is None:
            pos, info = self._procurar_minimapa(img, info)
        if pos is None:
            self.info = None
            if self._perdido is None:
                self._perdido = time.monotonic()
            if self._volta is not None:
                return None  # o aviso de "voltando ao waypoint" fica na tela
            if info == LUGAR_NOVO:
                self.aviso = ("Não sei onde você está: esta parte da caverna ainda não está no mapa. Volte até onde "
                              "a posição aparece e entre andando, com o bot aberto, ou saia e entre com o personagem "
                              "(o jogo costuma salvar o mapa quando você sai).")
            else:
                self.aviso = (f"Não sei onde você está ({info}). Deixe o minimapa aberto; se não resolver, "
                              f"marque o Minimap em Ajustes → Posições.")
            return None
        if self.aviso.startswith("Não sei onde"):
            self.aviso = ""
        if "minimapa" in self.m.avisos and time.monotonic() - getattr(self, "_procurou", 0) > 15:
            self.m.avisos.pop("minimapa", None)
        self.pos, self.info = pos, info
        self._boa = (pos, info)
        self._perdido = None
        if pos != self._mov[0]:
            self._mov = (pos, time.monotonic())
        return pos

    def _procurar_minimapa(self, img, motivo):
        """O minimapa não está onde o bot olha (outro layout): procura sozinho na tela, no máx. a cada 5 s."""
        agora = time.monotonic()
        if agora - getattr(self, "_procurou", -1e9) < 5:
            return None, motivo
        self._procurou = agora
        from . import vision
        reg = vision.achar_minimapa(img)
        atual = self.m.cfg["regioes"]["minimapa"]
        if not reg or all(abs(a - b) <= 2 for a, b in zip(reg, atual)):
            return None, motivo
        pos, info = self.m.mapa.localizar(img, reg, self.pos)
        if pos is None:
            return None, motivo
        self.m.cfg["regioes"]["minimapa"] = reg  # achou: guarda para as próximas vezes
        self.m.salvar()
        self.m.avisos["minimapa"] = "Achei o minimapa sozinho (posição salva)."
        return pos, info

    # ------------------------------------------------------------- gravação ---
    def marcar(self, tipo):
        """Botões da gravação: diz como foi a mudança de andar que acabou de acontecer (até 15 s, ou até 1 min se
        você ainda está ali perto) ou como vai ser a próxima (até 60 s). Devolve "ultima" ou "proxima"."""
        agora = time.monotonic()
        rota = self.cfg["rota"]
        ult = next((w for w in reversed(rota) if w["tipo"] != "walk"), None)
        perto = ult and ult.get("para") and self._antes and self._antes[2] == ult["para"][2] and \
            _dist(self._antes, ult["para"]) <= 5
        if agora - self._mudou_t < (60 if perto else 15):
            for k in range(len(rota) - 1, -1, -1):
                if rota[k]["tipo"] != "walk":
                    self.trocar_tipo(k, tipo)
                    return "ultima"
        self._marca = (tipo, agora)
        return "proxima"

    def trocar_tipo(self, k, tipo):
        """Muda o jeito de subir/descer de um waypoint e refaz o quadrado certo."""
        wp = self.cfg["rota"][k]
        if wp["tipo"] == "walk" or not wp.get("para"):
            return False
        ant, para = (wp["x"], wp["y"], wp["z"]), tuple(wp["para"])
        if wp["tipo"] == "tera" and tipo != "tera":  # o ponto estava em cima do quadrado
            ant = (wp["x"], wp["y"], wp["z"])
        self.cfg["rota"][k] = self._novo_andar(ant, para, tipo)
        self.m.novidades_cave = True
        return True

    def _de_pisar(self, z, para):
        """Escada larga, de pisar: quem sobe ou desce aparece ao norte ou ao lado da marca amarela (na corda, magia e
        escada de mão é sempre ao sul; no buraco, em cima). Devolve o quadrado dela, ou None se não der certeza."""
        amar = self._mapa("amarelos", para[0], para[1], z, 1) or []
        desce = para[2] > z
        if (para[0], para[1]) in amar or not desce and (para[0], para[1] - 1) in amar:
            return None
        lados = [a for a in amar if abs(a[0] - para[0]) + abs(a[1] - para[1]) == 1]
        norte = [a for a in lados if a[1] == para[1] + 1]
        return norte[0] if norte else lados[0] if len(lados) == 1 else None

    def _adivinhar(self, ant, pos):
        """Como mudou de andar: pelo que você apertou, pela mana gasta e por onde apareceu."""
        agora = time.monotonic()
        if self._marca and agora - self._marca[1] < 60:
            tipo, self._marca = self._marca[0], None
            return tipo
        sobe = pos[2] < ant[2]
        q = self._de_pisar(ant[2], pos)
        if q and (q[1] == pos[1] + 1 or agora - self._ultimo_direito > 4 or not sobe):
            return "step"  # o botão direito de pouco antes era para pegar o loot
        if sobe:
            if agora - self._ultima_corda < 5:
                return "rope"
            if agora - self._ultima_tera < 5:
                return "tera"
            # escada de andar joga você 2 quadrados para a frente; corda, magia e escada de mão deixam 1 ao sul
            if _dist(ant, pos) <= 1:
                if self._gastou_tera():
                    return "tera"
                if agora - self._ultimo_direito < 4:
                    return "use"
                if (pos[0], pos[1] - 1) == (ant[0], ant[1]):  # estava em cima do ponto: corda ou magia
                    return "rope" if self.cfg.get("corda", "Nenhum") != "Nenhum" else "tera"
                return "use"
        elif agora - self._ultimo_direito < 4:
            # botão direito + descer: bueiro... mas também pode ter sido o loot logo antes de pisar no buraco
            return "use" if _dist(ant, pos) == 0 or agora - self._ultimo_direito < 1.5 else "step"
        return "step"

    def _quadrado(self, tipo, ant, pos):
        """(x, y) da escada/buraco no andar de onde saiu. O minimapa marca esses quadrados em amarelo."""
        amar = self._mapa("amarelos", ant[0], ant[1], ant[2], 3) or []
        sobe = pos[2] < ant[2]
        if tipo == "step":
            q = self._de_pisar(ant[2], pos)
            if q and _dist(ant, q) <= 3:
                return q
        if tipo in ("use", "rope", "tera") and sobe:
            certo = (pos[0], pos[1] - 1)  # no Tibia você aparece 1 quadrado ao sul da corda/escada de mão
        elif not sobe and _dist(ant, pos) <= 1 and (pos[0], pos[1]) != (ant[0], ant[1]):
            certo = (pos[0], pos[1])      # buraco: cai exatamente embaixo dele
        elif tipo == "step" and (pos[0], pos[1]) != (ant[0], ant[1]):
            certo = (ant[0] + _sinal(pos[0] - ant[0]), ant[1] + _sinal(pos[1] - ant[1]))
        else:
            certo = (pos[0], pos[1])
        if certo in amar or not amar:
            return certo
        perto = [a for a in amar if _dist(a, certo) <= 1]
        return min(perto, key=lambda a: abs(a[0] - certo[0]) + abs(a[1] - certo[1])) if perto else certo

    def _mapa(self, nome, *args):
        f = getattr(self.m.mapa, nome, None) if getattr(self.m, "mapa", None) else None
        return f(*args) if f else None

    def _novo_andar(self, ant, pos, tipo):
        """Waypoint de mudar de andar: onde ficar (x, y) e em qual quadrado mexer (alvo)."""
        qx, qy = self._quadrado(tipo, ant, pos)
        x, y = ant[0], ant[1]
        if tipo == "tera":
            x, y = qx, qy  # a magia só funciona em cima do ponto
        elif _dist((x, y), (qx, qy)) > 1 or (x, y) == (qx, qy) and tipo == "step":
            # a última leitura foi longe (ou em cima): fica num vizinho livre, o mais perto de onde veio
            livres = [(qx + a, qy + b) for a, b in VIZINHOS if self._mapa("andavel", qx + a, qy + b, ant[2])
                      and self._mapa("cor", qx + a, qy + b, ant[2]) != (255, 255, 0)]
            if livres:
                x, y = min(livres, key=lambda p: (_dist(p, ant), abs(p[0] - ant[0]) + abs(p[1] - ant[1])))
        return {"tipo": tipo, "x": x, "y": y, "z": ant[2], "para": list(pos), "alvo": [qx - x, qy - y]}

    def gravar(self, pos):
        rota = self.cfg["rota"]
        if pos is None:
            return  # não enxergou agora: continua lembrando de onde estava (antes a mudança de andar sumia aqui)
        agora = time.monotonic()
        ant, lacuna = self._antes, agora - self._antes_t
        self._antes, self._antes_t = pos, agora
        if ant and pos[2] != ant[2]:
            if abs(pos[2] - ant[2]) == 1 and _dist(ant, pos) <= 3 + min(10, lacuna * 5):
                tipo = self._adivinhar(ant, pos)
                wp = self._novo_andar(ant, pos, tipo)
                if rota and rota[-1]["tipo"] == "walk" and (rota[-1]["x"], rota[-1]["y"], rota[-1]["z"]) in (
                        ant, (wp["x"], wp["y"], wp["z"])):
                    rota.pop()  # o waypoint de mudar de andar já fica neste lugar
                rota.append(wp)
                self._mudou_t = agora
                self._anotar(f"Gravei: {descrever(wp)}")
            else:
                self._anotar(f"Gravando: pulei do andar {ant[2]} para o {pos[2]} sem ver o caminho. Confira a rota.")
            rota.append({"tipo": "walk", "x": pos[0], "y": pos[1], "z": pos[2]})
            self.m.novidades_cave = True
            return
        ult = rota[-1] if rota else None
        if ult is None or ult["z"] != pos[2] and ult["tipo"] == "walk":
            novo = True
        else:
            ref = tuple(ult.get("para") or (ult["x"], ult["y"], ult["z"])) if ult["tipo"] != "walk" else \
                (ult["x"], ult["y"], ult["z"])
            novo = ref[2] == pos[2] and _dist(ref, pos) >= max(2, int(self.cfg.get("distancia", 4)))
        if novo:
            rota.append({"tipo": "walk", "x": pos[0], "y": pos[1], "z": pos[2]})
            self.m.novidades_cave = True

    def consertar(self):
        """Põe na rota as subidas/descidas que faltam (rotas gravadas em versões antigas). Devolve quantas."""
        rota, n = self.cfg["rota"], 0
        for i, _, da in reversed(conferir(rota)):
            if not da:
                continue
            a, b = rota[i], rota[(i + 1) % len(rota)]
            ant, para = (a["x"], a["y"], a["z"]), (b["x"], b["y"], b["z"])
            sobe = para[2] < ant[2]
            amar = self._mapa("amarelos", ant[0], ant[1], ant[2], 6) or []
            if sobe:  # a escada fica 1 ao norte de onde apareceu; o ponto foi gravado um pouco depois
                amar.sort(key=lambda q: _dist((q[0], q[1] + 1), para))
                tipo = "use"
                if amar:
                    para = (amar[0][0], amar[0][1] + 1, para[2])
            else:
                amar.sort(key=lambda q: _dist(q, para))
                tipo = "step"
                if amar:
                    para = (amar[0][0], amar[0][1], para[2])
            wp = self._novo_andar(ant, para, tipo)
            wp["palpite"] = True
            rota.insert(i + 1, wp)
            n += 1
        if n:
            self.m.novidades_cave = True
        return n

    # -------------------------------------------------------------- seguir ---
    def _tela(self, dx, dy):
        """Ponto na tela do jogo do quadrado (dx, dy) a partir do personagem."""
        x0, y0, x1, y1 = self.m.cfg["regioes"]["jogo"]
        tw, th = (x1 - x0) / GRID[0], (y1 - y0) / GRID[1]
        cx, cy = x0 + tw * (GRID[0] / 2.0), y0 + th * (GRID[1] / 2.0)
        return int(cx + dx * tw), int(cy + dy * th)

    def _minimapa(self, dx, dy):
        """Ponto no minimapa do quadrado (dx, dy); se estiver fora, o mais longe possível naquela direção."""
        info = self.info
        s = info["zoom"]
        cx, cy = info["cruz"]
        x0, y0, x1, y1 = info["regiao"]
        lim_x = int(min(cx - x0, x1 - cx) // s) - 2
        lim_y = int(min(cy - y0, y1 - cy) // s) - 2
        f = 1.0
        if abs(dx) > lim_x or abs(dy) > lim_y:
            f = min(lim_x / max(1, abs(dx)), lim_y / max(1, abs(dy)))
        return int(cx + dx * f * s), int(cy + dy * f * s), f >= 1.0

    def _clicar(self, x, y, direito=False):
        frente = not self.m.cfg["targeting"].get("clicar_atras", True)
        win.clique(self.m.hwnd, x, y, trazer_para_frente=frente, direito=direito)

    def _ir_exato(self, pos, alvo):
        """Últimos quadrados antes da escada/corda: clique no quadrado na tela do jogo (o minimapa erra por 1)
        e, colado, uma seta do teclado (corpo no chão não atrapalha a seta)."""
        agora = time.monotonic()
        dx, dy = alvo[0] - pos[0], alvo[1] - pos[1]
        hora, _ = self._clique
        if agora - hora < 0.8 or (agora - self._mov[1] < 0.5 and agora - hora < 2.0):
            return
        desde, n = self._exato or (agora, 0)
        self._exato = (desde, n + 1)
        setas = {(0, -1): "Up", (0, 1): "Down", (-1, 0): "Left", (1, 0): "Right"}
        if (dx, dy) in setas and n % 3 != 2:
            win.tecla(self.m.hwnd, setas[dx, dy])
        elif max(abs(dx), abs(dy)) == 1 and n % 2:  # na diagonal e o clique não foi: contorna por um lado livre
            lados = [p for p in ((dx, 0), (0, dy)) if p in setas
                     and self._mapa("andavel", pos[0] + p[0], pos[1] + p[1], pos[2]) is not False]
            win.tecla(self.m.hwnd, setas[(lados or [(dx, 0)])[0]])
        else:
            self._clicar(*self._tela(dx, dy))
        self._clique = (agora, pos)

    def _ir(self, pos, alvo, exato=False):
        """Anda até o alvo clicando no minimapa (de novo se parou no caminho)."""
        if exato and abs(alvo[0] - pos[0]) <= 5 and abs(alvo[1] - pos[1]) <= 4:
            self._ir_exato(pos, alvo)
            return
        agora = time.monotonic()
        hora, onde = self._clique
        parado = agora - self._mov[1] > 0.7
        if onde == pos and agora - hora < 1.2:
            return
        if not parado and agora - hora < 3.0:
            return  # ainda andando
        dx, dy = alvo[0] - pos[0], alvo[1] - pos[1]
        if self.info is None:
            return
        if onde == pos and agora - self._mov[1] > 3.0:
            # cliquei e não saí do lugar (monstro/jogador/caixa no caminho): um passo de lado pela tela do jogo
            self._desvio += 1
            sx, sy = _sinal(dx), _sinal(dy)
            lado = 1 if self._desvio % 2 else -1
            px, py = (sx, lado) if abs(dx) >= abs(dy) else (lado, sy)
            if self._desvio % 3 == 0:
                px, py = -sx or lado, -sy or lado  # às vezes volta um passo
            self._clicar(*self._tela(px, py))
            self._clique = (agora, pos)
            return
        self._desvio = 0
        x, y, _ = self._minimapa(dx, dy)
        self._clicar(x, y)
        self._clique = (agora, pos)

    def _retomar(self, pos):
        """Depois de uma luta: segue para o waypoint mais perto entre os próximos (não volta atrás à toa)."""
        rota = self.cfg["rota"]
        atual = rota[self.indice] if self.indice < len(rota) else None
        if not atual or atual["z"] != pos[2] or atual["tipo"] != "walk":
            return
        melhor = (_dist(pos, (atual["x"], atual["y"])), self.indice)
        for k in range(1, 8):
            j = (self.indice + k) % len(rota)
            wp = rota[j]
            if wp["z"] != pos[2]:
                break  # não pula mudança de andar
            d = _dist(pos, (wp["x"], wp["y"]))
            if d < melhor[0]:
                melhor = (d, j)
            if wp["tipo"] != "walk":
                break
        if melhor[1] != self.indice:
            self.indice = melhor[1]
            self._wp_desde = None

    def _proximo(self):
        self.indice += 1
        if self.indice >= len(self.cfg["rota"]):
            self.indice = 0  # rota em círculo: volta para o começo
        self._wp_desde = None
        self._tentativa = 0
        self._ciclos, self._exato = 0, None

    def _reencontrar(self, pos):
        """Onde retomar a rota: um ponto deste andar aonde dá para chegar ANDANDO (sem parede no meio), de
        preferência do trecho onde o bot estava ou do vizinho, e não só o mais perto em linha reta."""
        rota = self.cfg["rota"]
        cands = [j for j, wp in enumerate(rota) if wp["z"] == pos[2]]
        if not cands:
            return None
        passos = self._mapa("distancias", pos, [(rota[j]["x"], rota[j]["y"]) for j in cands])
        t = trechos(rota)
        total = t[-1] + 1
        aqui = t[min(self.indice, len(rota) - 1)]
        melhor = None
        for j in cands:
            reta = _dist((rota[j]["x"], rota[j]["y"]), pos)
            d = passos.get((rota[j]["x"], rota[j]["y"])) if passos else reta
            if d is None:
                if passos:
                    continue  # tem parede no meio
                d = reta
            salto = abs(t[j] - aqui)
            salto = min(salto, total - salto)
            atras = (self.indice - j) % len(rota) < (j - self.indice) % len(rota) and j != self.indice
            nota = d + 12 * salto + (2 if atras else 0)
            if melhor is None or nota < melhor[0]:
                melhor = (nota, j)
        return melhor[1] if melhor else None

    def _mais_perto(self, pos):
        """Waypoint mais perto no andar atual (de preferência os próximos)."""
        rota = self.cfg["rota"]
        melhor = None
        for k in range(len(rota)):
            j = (self.indice + k) % len(rota)
            wp = rota[j]
            if wp["z"] != pos[2]:
                continue
            d = _dist((wp["x"], wp["y"]), pos)
            if melhor is None or d < melhor[0] - 2:
                melhor = (d, j)
        return melhor[1] if melhor else None

    def seguir(self, img, pos, ocupado):
        rota = self.cfg["rota"]
        if not rota:
            self.aviso = self.fazendo = "CaveBot: nenhuma rota. Grave ou carregue uma."
            return
        agora = time.monotonic()
        if ocupado:
            self._lutava = self._houve_luta = True
            self._wp_desde = None  # o tempo da luta não conta para pular o waypoint
            self.fazendo = "Lutando"
            return
        if pos is None:
            self.fazendo = "Procurando onde estou no minimapa"
            if agora - self._t_acao > 8:  # acabou de mexer na escada? espera o minimapa do outro andar
                self._voltar_conhecido()
            return
        if self._volta is not None:  # reconheceu de novo: segue a rota do waypoint mais perto
            self._volta = None
            self._pular_para(self._reencontrar(pos), pos)
            self.aviso = f"CaveBot: me achei de novo em {pos[0]}, {pos[1]}. Seguindo a rota."
        if self._lutava:
            self._lutava = False
            self._exato = None
            self._retomar(pos)
        if self.indice >= len(rota):
            self.indice = 0
        if agora < self._pausa:
            return
        wp = rota[self.indice]
        if self._wp_desde is None or self._wp_desde[0] != self.indice:
            self._wp_desde = (self.indice, agora)
        alvo = (wp["x"], wp["y"], wp["z"])
        self.fazendo = f"Indo ao {self.indice + 1} de {len(rota)}: {descrever(wp)}"

        if wp["tipo"] != "walk" and wp.get("para") and pos[2] == wp["para"][2] \
                and _dist(pos, wp["para"]) <= 4:
            self.aviso = ""
            self._proximo()  # já subiu/desceu
            return
        if pos[2] != wp["z"]:
            self._andar_errado(img, pos)
            return
        self._desvio_wp = None

        if wp["tipo"] != "walk":
            alvo = self._posto(wp)
        d = _dist(pos, alvo)
        if wp["tipo"] == "walk":
            if d <= 1:
                self._pulos = 0
                self._ok = self.indice
                self.aviso = ""
                self._proximo()
                return
            if agora - self._wp_desde[1] > TEMPO_WP:
                self._pulos += 1
                self._anotar(f"Não cheguei no ponto {self.indice + 1} ({alvo[0]}, {alvo[1]}) em {TEMPO_WP:.0f} s")
                if self._pulos >= 3:  # pulou 3 seguidos: algo errado, volta para o waypoint mais perto
                    self._pulos = 0
                    self._foto(img, "travou")
                    self.aviso = f"CaveBot: travei em {pos[0]}, {pos[1]}. Voltei ao ponto mais perto."
                    j = self._reencontrar(pos)
                    if j is not None and j != self.indice:
                        self._pular_para(j, pos)
                        return
                else:
                    self.aviso = f"CaveBot: não cheguei em {alvo[0]}, {alvo[1]}. Pulei."
                self._proximo()
                return
            self._ir(pos, alvo)
            return

        # mudar de andar: primeiro chegar no lugar exato
        if d > 0 and agora - self._wp_desde[1] > TEMPO_WP * 2:
            self._nao_deu(img, pos, wp, "não consegui chegar na subida/descida")
            return
        travado = self._exato and agora - self._exato[0] > 6
        if d > 0 and not (d == 1 and not alvo[3] and travado):
            self._ir(pos, alvo, exato=True)
            return
        self._agir(img, pos, wp)

    def _pular_para(self, j, pos):
        if j is None or j == self.indice:
            return
        self._anotar(f"Retomei a rota no ponto {j + 1} (estava no {self.indice + 1})")
        self.indice = j
        self._wp_desde = None
        self._tentativa = self._ciclos = 0
        self._exato = None

    def _andar_errado(self, img, pos):
        """Está num andar diferente do que a rota espera."""
        j = self._reencontrar(pos)
        if j is not None:
            self._desvio_wp = None
            self._pular_para(j, pos)
            return
        # caiu num buraco (ou subiu uma escada) fora da rota: tenta voltar por onde veio
        rota = self.cfg["rota"]
        quer = rota[self.indice]["z"]
        if self._desvio_wp is None or self._desvio_wp["z"] != pos[2]:
            amar = self._mapa("amarelos", pos[0], pos[1], pos[2], 6) or []
            q = amar[0] if amar else (pos[0], pos[1])
            sobe = quer < pos[2]
            tipo = ("tera" if self.cfg.get("corda", "Nenhum") == "Nenhum" else "rope") if sobe else "step"
            para = [q[0], q[1] + 1, pos[2] - 1] if sobe else [q[0], q[1], pos[2] + 1]
            self._desvio_wp = self._novo_andar(pos, tuple(para), tipo)
            self._tentativa = self._ciclos = 0
            self._exato = None
            self._anotar(f"Estou no andar {pos[2]}, fora da rota: tentando voltar")
            self._foto(img, "fora_da_rota")
        wp = self._desvio_wp
        posto = self._posto(wp)
        self.aviso = self.fazendo = f"CaveBot: estou no andar {pos[2]}, fora da rota. Tentando voltar."
        travado = self._exato and time.monotonic() - self._exato[0] > 6
        if _dist(pos, posto) > 0 and not (not posto[3] and travado):
            self._ir(pos, posto, exato=True)
            return
        self._agir(img, pos, wp)

    def _posto(self, wp):
        """(x, y, andar, tem que ser exato?) onde ficar para a próxima tentativa: exani tera é em cima do quadrado."""
        plano = self._tentativas(wp)
        if self._tentativa < len(plano):
            tipo, a = plano[self._tentativa]
            if tipo == "tera" or tipo == "limpar" and wp["tipo"] == "tera":
                return wp["x"] + a[0], wp["y"] + a[1], wp["z"], tipo == "tera"
        return wp["x"], wp["y"], wp["z"], False

    def _agir(self, img, pos, wp):
        agora = time.monotonic()
        if agora - self._t_acao < self._espera_acao:
            return
        self._t_acao = agora
        self._espera_acao = 1.6
        self._mudar_andar(img, pos, wp)

    _espera_acao = 0.0

    def _nao_deu(self, img, pos, wp, motivo):
        """Esgotou as tentativas: anota com print, afasta um pouco e volta a tentar; na 2ª vez, toca o alarme."""
        self._ciclos += 1
        self._tentativa = 0
        self._exato = None
        self._wp_desde = None
        quem = f"{descrever(wp)} no ponto {self.indice + 1}"
        self.aviso = f"CaveBot: {motivo}: {quem}. Tentando de novo."
        self._anotar(f"{motivo}: {quem} ({wp['x']}, {wp['y']}, {wp['z']}), {self._ciclos}ª vez")
        self._foto(img, "nao_mudou_de_andar")
        if self._ciclos >= 2 and hasattr(self.m, "avisar"):
            self.m.avisar("andar", f"CaveBot não conseguiu: {quem}.", img, repetir=300)
        # sai de perto e volta (outro jogador ou monstro pode estar em cima)
        longe = [(wp["x"] + a * 2, wp["y"] + b * 2) for a, b in VIZINHOS
                 if self._mapa("andavel", wp["x"] + a * 2, wp["y"] + b * 2, pos[2])
                 and self._mapa("andavel", wp["x"] + a, wp["y"] + b, pos[2])]
        if longe:
            x, y = longe[self._ciclos % len(longe)]
            self._clicar(*self._tela(x - pos[0], y - pos[1]))
            self._clique = (time.monotonic(), pos)
        self._pausa = time.monotonic() + min(20, 3 * self._ciclos)

    def _voltar_conhecido(self):
        """Não reconheço o minimapa aqui: em vez de parar, volto para o último waypoint onde cheguei
        (um lugar que o bot conhece), contando a partir da última posição reconhecida. Se não der,
        tenta os waypoints de antes."""
        if self._boa is None or self._perdido is None:
            return
        agora = time.monotonic()
        if agora - self._perdido < 3.0:
            return  # pode ser só um instante (minimapa coberto, tela carregando)
        rota = self.cfg["rota"]
        ultima, info = self._boa
        if self._volta is None:
            j = self._ok if self._ok is not None else (self._mais_perto(ultima) or 0)
            self._volta = (j % len(rota), 0.0, 0)
            self._anotar("Não reconheço este lugar no minimapa: voltando a um ponto conhecido", 30)
        j, hora, tent = self._volta
        if agora - hora < 3.0:
            return
        if tent >= 4:  # 4 cliques e nada: tenta o waypoint de antes, no mesmo andar
            for k in range(1, len(rota)):
                i = (j - k) % len(rota)
                if rota[i]["z"] == ultima[2]:
                    j = i
                    break
            tent = 0
        wp = rota[j]
        if wp["z"] != ultima[2]:
            i = self._mais_perto(ultima)
            if i is None:
                return
            j, wp = i, rota[i]
        guardado = self.info
        self.info = info  # o minimapa não muda de lugar nem de zoom
        x, y, _ = self._minimapa(wp["x"] - ultima[0], wp["y"] - ultima[1])
        self.info = guardado
        self._clicar(x, y)
        self._volta = (j, agora, tent + 1)
        self.aviso = (f"CaveBot: não reconheço este lugar no minimapa. Voltando ao ponto {j + 1} "
                      f"({wp['x']}, {wp['y']}), que eu conheço.")

    def _alvos(self, tipo, wp):
        """Quadrados (dx, dy) onde a escada/buraco pode estar, do mais provável para o menos."""
        para = wp["para"]
        sobe = para[2] < wp["z"]
        d = (_sinal(para[0] - wp["x"]), _sinal(para[1] - wp["y"]))
        lad = (para[0] - wp["x"], para[1] - 1 - wp["y"])  # corda, magia e escada de mão: 1 ao norte de onde apareceu
        amar = [(a[0] - wp["x"], a[1] - wp["y"]) for a in
                self._mapa("amarelos", wp["x"], wp["y"], wp["z"], 1) or []]
        todos = VIZINHOS + [(0, 0)]
        if tipo == "step":
            lista = [d] + amar + VIZINHOS
        elif tipo == "tera":
            lista = [lad, (0, 0)] + amar
        elif sobe:
            lista = [lad] + amar + [d, (0, 0)] + todos
        else:
            lista = [(para[0] - wp["x"], para[1] - wp["y"])] + amar + [d, (0, 0)] + todos
        if wp.get("alvo") and tipo == wp["tipo"]:
            lista.insert(0, tuple(wp["alvo"]))
        out = []
        for a in lista:
            if a not in out and abs(a[0]) <= 1 and abs(a[1]) <= 1 and not (tipo == "step" and a == (0, 0)):
                out.append(a)
        return out

    def _tentativas(self, wp):
        """Plano para mudar de andar: [(jeito, quadrado)]. "limpar" = tirar o corpo de cima do quadrado."""
        t = wp["tipo"]
        sobe = wp["para"][2] < wp["z"]
        meus = self._alvos(t, wp)
        if not meus:
            meus = [(0, 0)]
        certo = meus[0]
        plano = [(t, certo)]
        # cair no buraco leva o corpo junto: limpar só interessa para subir (ou usar bueiro)
        if self.cfg.get("tirar_corpo", True) and t != "step":
            if self._houve_luta and t == "tera":
                plano.insert(0, ("limpar", certo))  # arrastar é de graça; a magia gasta mana
            plano += [("limpar", certo), (t, certo), ("limpar", certo), (t, certo)]
        else:
            plano += [(t, certo)]
        if t != "step" and not wp.get("ok"):
            q = self._de_pisar(wp["z"], wp["para"])
            if q and _dist(q, (wp["x"], wp["y"])) <= 1:
                plano.insert(0, ("step", (q[0] - wp["x"], q[1] - wp["y"])))  # gravada com o jeito errado
            elif t == "use" and certo != (0, 0):
                plano.insert(1, ("step", certo))  # escada de pisar que joga para o sul é igualzinha no mapa
        if wp.get("ok", 0) >= 2:
            return plano  # já funcionou antes aqui: não inventa outro jeito
        plano += [(t, a) for a in meus[1:4]]
        outros = ["use", "rope", "tera", "step"] if sobe else ["step", "use"]
        for o in outros:
            if o != t:
                plano += [(o, a) for a in self._alvos(o, wp)[:2 if o != "tera" else 1]]
        plano += [(t, a) for a in meus[4:]]
        return plano

    def _tem_corda(self, img):
        tecla = self.cfg.get("corda", "Nenhum")
        if tecla and tecla != "Nenhum" and tecla in win.TECLAS:
            return True
        return bool(self.m.achador.achar(img, "rope", self.m.cfg["regioes"].get("barra")))

    def _limpar(self, pos, quad):
        """Arrasta o corpo/item que está em cima do quadrado para um vizinho livre."""
        livres = []
        for a, b in VIZINHOS:
            x, y = quad[0] + a, quad[1] + b
            if (x, y) == (pos[0], pos[1]) or self._mapa("andavel", x, y, pos[2]) is False \
                    or self._mapa("cor", x, y, pos[2]) == (255, 255, 0):
                continue
            livres.append((x, y))
        if not livres:
            return
        x, y = livres[self._tentativa % len(livres)]
        de, ate = self._tela(quad[0] - pos[0], quad[1] - pos[1]), self._tela(x - pos[0], y - pos[1])
        # primeiro sem mexer no seu mouse; na segunda vez, com o jogo na frente, usa o mouse de verdade
        real = self._tentativa >= 3 and win.na_frente(self.m.hwnd)
        win.arrastar(self.m.hwnd, *de, *ate, real=real)
        self._anotar("Tirando o corpo de cima" + (" (com o mouse)" if real else ""))

    def _mudar_andar(self, img, pos, wp):
        plano = self._tentativas(wp)
        if self._tentativa >= len(plano):
            self._nao_deu(img, pos, wp, "não consegui mudar de andar")
            return
        tipo, (dx, dy) = plano[self._tentativa]
        quad = (wp["x"] + dx, wp["y"] + dy)
        self.fazendo = f"{descrever(wp)}: " + {"limpar": "tirando o corpo de cima", "tera": "falando exani tera",
                                               "rope": "usando a corda", "use": "usando a escada",
                                               "step": "pisando"}[tipo]
        if tipo == "tera":
            if (pos[0], pos[1]) != quad:  # só funciona em cima do ponto
                self._espera_acao = 0.0
                return
            mana = self._mana[-1][1] if self._mana else None
            if mana is not None and mana < MANA_TERA:
                self.aviso = f"CaveBot: esperando mana para o exani tera ({mana}/{MANA_TERA})."
                return
        self._tentativa += 1
        if tipo == "rope" and wp["tipo"] != "rope" and not self._tem_corda(img):
            self._espera_acao = 0.0  # sem corda: nem tenta, vai para o próximo jeito
            return
        if tipo == "limpar":
            self._limpar(pos, quad)
            self._espera_acao = 0.9
            return
        wp["_tentado"] = [tipo, [dx, dy]]
        x, y = self._tela(quad[0] - pos[0], quad[1] - pos[1])
        if tipo == "step":
            self._clicar(x, y)
        elif tipo == "use":
            self._clicar(x, y, direito=True)
        elif tipo == "tera":
            self._espera_acao = 2.2  # a magia tem 2 s de espera
            tecla = self.cfg.get("tecla_tera", "Nenhum")
            if tecla in win.TECLAS:
                win.tecla(self.m.hwnd, tecla)
            else:
                win.escrever(self.m.hwnd, MAGIA_TERA)
        else:  # rope
            tecla = self.cfg.get("corda", "Nenhum")
            if tecla and tecla != "Nenhum" and tecla in win.TECLAS:
                win.tecla(self.m.hwnd, tecla)
            else:
                onde = self.m.achador.achar(img, "rope", self.m.cfg["regioes"].get("barra"))
                if not onde:
                    self.aviso = "CaveBot: ponha a corda (rope) na barra de ações."
                    return
                self._clicar(*onde)
            time.sleep(0.25)
            self._clicar(x, y)

    def confirmar_andar(self, pos_antes, pos):
        """Se mudou de andar depois de uma tentativa, guarda o jeito que funcionou."""
        rota = self.cfg["rota"]
        if not rota or pos is None or pos_antes is None or pos[2] == pos_antes[2]:
            return
        self._exato = None
        self._houve_luta = False
        if self._desvio_wp:
            self._desvio_wp = None
            self._tentativa = self._ciclos = 0
            self._anotar(f"Voltei para o andar {pos[2]}")
            return
        wp = rota[self.indice] if self.indice < len(rota) else None
        if not wp or wp["tipo"] == "walk" or not wp.get("para") or not wp.get("_tentado"):
            return
        if pos[2] != wp["para"][2]:
            return
        tipo, alvo = wp.pop("_tentado")
        igual = wp["tipo"] == tipo and wp.get("alvo") == alvo
        if not igual and wp.get("ok"):
            wp["ok"] = 0
        if tipo == "tera":  # o ponto passa a ser o próprio quadrado
            wp["x"], wp["y"], alvo = wp["x"] + alvo[0], wp["y"] + alvo[1], [0, 0]
        wp["tipo"], wp["alvo"] = tipo, alvo
        wp["ok"] = wp.get("ok", 0) + 1
        wp.pop("palpite", None)
        if _dist(pos, wp["para"]) <= 2:
            wp["para"] = list(pos)
        self._anotar(f"{descrever(wp)}: consegui na {self._tentativa}ª tentativa")
        if wp["ok"] <= 2 or not igual:
            self.m.salvar_rota_atual()
