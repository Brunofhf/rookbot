"""CaveBot: grava a rota enquanto você anda (Auto Recorder) e depois segue os waypoints.

Waypoint = {"tipo": ..., "x", "y", "z"} e, nos de mudar de andar, "para": [x, y, z].
- walk:  andar até lá (clique no minimapa; o próprio jogo acha o caminho).
- step:  escada/buraco: pisar no quadrado (clique nele na tela do jogo).
- use:   escada de mão (ladder): usar o quadrado (clique direito).
- rope:  corda: usar a corda no buraco.
Na hora de seguir, se o jeito gravado não funcionar, tenta os outros sozinho e guarda o que deu certo.
"""

import json
import os
import re
import time

from . import config, win

TIPOS = {"walk": "Walk", "step": "Stairs / Hole", "use": "Ladder", "rope": "Rope"}
ORDEM_ANDAR = ["step", "use", "rope"]
TEMPO_WP = 25.0       # segundos tentando chegar num waypoint antes de pular
GRID = (15, 11)       # quadrados visíveis na tela do jogo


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
        self._antes = None        # posição na volta anterior (para ver mudança de andar)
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
            self.m.mapa.carregar()  # relê a cada minuto (o jogo salva o que você explora)
        pos, info = self.m.mapa.localizar(img, self.m.cfg["regioes"]["minimapa"], self.pos)
        if pos is None:
            pos, info = self._procurar_minimapa(img, info)
        if pos is None:
            self.info = None
            if self._perdido is None:
                self._perdido = time.monotonic()
            if self._volta is not None:
                return None  # o aviso de "voltando ao waypoint" fica na tela
            self.aviso = (f"Não sei onde você está ({info}). Deixe o minimapa aberto; se não resolver, "
                          f"marque o Minimap em Settings → Posições.")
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
    def gravar(self, pos):
        rota = self.cfg["rota"]
        ant = self._antes
        self._antes = pos
        if pos is None:
            return
        if ant and pos[2] != ant[2]:
            agora = time.monotonic()
            if agora - self._ultima_corda < 5:
                tipo = "rope"
            elif agora - self._ultimo_direito < 4:
                tipo = "use"
            else:
                tipo = "step"
            if rota and rota[-1]["tipo"] == "walk" and tuple((rota[-1]["x"], rota[-1]["y"], rota[-1]["z"])) == ant:
                rota.pop()  # o waypoint de mudar de andar já fica neste lugar
            rota.append({"tipo": tipo, "x": ant[0], "y": ant[1], "z": ant[2], "para": list(pos)})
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

    def _ir(self, pos, alvo):
        """Anda até o alvo clicando no minimapa (de novo se parou no caminho)."""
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
            self.aviso = "CaveBot: nenhuma rota. Grave ou carregue uma."
            return
        if ocupado:
            self._lutava = True
            self._wp_desde = None  # o tempo da luta não conta para pular o waypoint
            return
        if pos is None:
            self._voltar_conhecido()
            return
        if self._volta is not None:  # reconheceu de novo: segue a rota do waypoint mais perto
            self._volta = None
            j = self._mais_perto(pos)
            if j is not None:
                self.indice = j
                self._wp_desde = None
            self.aviso = f"CaveBot: me achei de novo em {pos[0]}, {pos[1]}. Seguindo a rota."
        if self._lutava:
            self._lutava = False
            self._retomar(pos)
        if self.indice >= len(rota):
            self.indice = 0
        wp = rota[self.indice]
        agora = time.monotonic()
        if self._wp_desde is None or self._wp_desde[0] != self.indice:
            self._wp_desde = (self.indice, agora)
        alvo = (wp["x"], wp["y"], wp["z"])

        if wp["tipo"] != "walk" and wp.get("para") and pos[2] == wp["para"][2] \
                and _dist(pos, wp["para"]) <= 3:
            self._proximo()  # já subiu/desceu
            return
        if pos[2] != wp["z"]:
            j = self._mais_perto(pos)
            if j is None:
                self.aviso = f"CaveBot: estou no andar {pos[2]}, fora da rota."
                return
            self.indice = j
            self._wp_desde = None
            return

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
                if self._pulos >= 3:  # pulou 3 seguidos: algo errado, volta para o waypoint mais perto
                    j = self._mais_perto(pos)
                    self._pulos = 0
                    self.aviso = f"CaveBot: travei em {pos[0]}, {pos[1]}. Voltei ao waypoint mais perto."
                    if j is not None:
                        self.indice = j
                        self._wp_desde = None
                        return
                else:
                    self.aviso = f"CaveBot: não cheguei em {alvo[0]}, {alvo[1]}. Pulei."
                self._proximo()
                return
            self._ir(pos, alvo)
            return

        # mudar de andar: primeiro chegar no lugar exato
        if d > 0 and not (d == 1 and agora - self._mov[1] > 2.5):
            self._ir(pos, alvo)
            return
        if agora - self._t_acao < 1.6:
            return
        self._t_acao = agora
        self._mudar_andar(img, pos, wp)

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
        self.aviso = (f"CaveBot: não reconheço este lugar no minimapa. Voltando ao waypoint {j + 1} "
                      f"({wp['x']}, {wp['y']}), que eu conheço.")

    def _tentativas(self, wp):
        para = wp["para"]
        d = (_sinal(para[0] - wp["x"]), _sinal(para[1] - wp["y"]))
        lista = []
        tipos = [wp["tipo"]] + [t for t in ORDEM_ANDAR if t != wp["tipo"]]
        # escada de mão (ladder): no Tibia você sobe e aparece 1 quadrado ao sul dela → ela fica em "para" - (0, 1)
        lad = (para[0] - wp["x"], para[1] - 1 - wp["y"])
        vizinhos = [(x, y) for y in (-1, 0, 1) for x in (-1, 0, 1)]
        for t in tipos:
            if t == "step":
                alvos = [d]
            elif t == "use" and wp["tipo"] == "use":  # clica com o direito em volta (a escada pode estar em qualquer lado)
                alvos = [lad, d, (d[0], 0), (0, d[1]), (0, 0)] + vizinhos
                alvos = [a for a in alvos if abs(a[0]) <= 1 and abs(a[1]) <= 1]
            else:
                alvos = [d, (0, 0)]
            if wp.get("alvo") and t == wp["tipo"]:
                alvos = [tuple(wp["alvo"])] + [a for a in alvos if a != tuple(wp["alvo"])]
            for a in alvos:
                if t == "step" and a == (0, 0):
                    continue
                if (t, a) not in lista:
                    lista.append((t, a))
        if wp["tipo"] == "use" and ("step", d) in lista:  # gravado errado? tenta pisar logo no começo
            lista.remove(("step", d))
            lista.insert(min(2, len(lista)), ("step", d))
        return lista

    def _tem_corda(self, img):
        tecla = self.cfg.get("corda", "Nenhum")
        if tecla and tecla != "Nenhum" and tecla in win.TECLAS:
            return True
        return bool(self.m.achador.achar(img, "rope", self.m.cfg["regioes"].get("barra")))

    def _mudar_andar(self, img, pos, wp):
        lista = self._tentativas(wp)
        if not lista:
            return
        if self._tentativa >= len(lista) * 2:
            self.aviso = f"CaveBot: não consegui {descrever(wp)} em {wp['x']}, {wp['y']}, {wp['z']}."
            self._tentativa = 0
            return
        tipo, (dx, dy) = lista[self._tentativa % len(lista)]
        self._tentativa += 1
        if tipo == "rope" and wp["tipo"] != "rope" and not self._tem_corda(img):
            self._t_acao = 0.0  # sem corda: nem tenta, vai para o próximo jeito
            return
        wp["_tentado"] = [tipo, [dx, dy]]
        x, y = self._tela(wp["x"] + dx - pos[0], wp["y"] + dy - pos[1])
        if tipo == "step":
            self._clicar(x, y)
        elif tipo == "use":
            self._clicar(x, y, direito=True)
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
        wp = rota[self.indice] if self.indice < len(rota) else None
        if wp and wp.get("_tentado") and wp["tipo"] != "walk":
            wp["tipo"], wp["alvo"] = wp["_tentado"][0], wp["_tentado"][1]
            wp.pop("_tentado", None)
            self.m.salvar_rota_atual()
