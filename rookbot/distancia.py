"""Caçar de longe (arco, besta, lança): mantém distância dos monstros e repõe as flechas no quiver.

Distância: a cada passo olha TODOS os monstros da tela (barrinhas de vida), não só o alvo, e escolhe entre ficar
parado e os 4 passos das setas. Usa o mapa para não recuar para a parede, para um beco sem saída, nem pisar
numa escada/buraco.

Quiver: uma tecla do jogo com a flecha em "Equip" (o jogo puxa da mochila para o quiver) ou arrastar da mochila
aberta para o quiver aberto. Repõe de tempos em tempos lutando e também quando o alvo para de perder vida.
"""

import time

from . import vision, win

SETAS = {(1, 0): "Right", (-1, 0): "Left", (0, 1): "Down", (0, -1): "Up"}
REPOR = ["Nunca", "Tecla", "Arrastar"]


def _d(a, b):
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


def escolher_passo(alvo, monstros, minima, maxima, livre, espaco, evitar=()):
    """Melhor passo (dx, dy), ou (0, 0) para ficar. Posições em quadrados a partir do personagem.
    livre(dx, dy) -> dá para pisar? espaco(dx, dy) -> quantos quadrados livres tem dali para fugir (0 a 20)."""
    todos = [m for m in monstros if m != (0, 0)]
    if alvo and alvo not in todos:
        todos.append(alvo)
    if not todos:
        return 0, 0

    def nota(p):
        perto = min(_d(m, p) for m in todos)
        n = min(perto, minima) * 10.0
        if perto <= 1:
            n -= 8  # colado apanha
        n += sum(min(_d(m, p), minima + 1) for m in todos) * 0.8
        if alvo and _d(alvo, p) > maxima:
            n -= (_d(alvo, p) - maxima) * 12  # longe demais: a flecha não alcança
        n += min(espaco(*p), 12) * 0.5        # foge para onde tem espaço, não para um beco
        if p in evitar:
            n -= 15                           # acabou de tentar e não saiu do lugar
        return n

    def com_proximo(p):
        """Olha um passo além: de lado, encostado na parede, só compensa por causa do passo seguinte."""
        depois = [(p[0] + a, p[1] + b) for a, b in SETAS]
        return (nota(p) + max([nota(p)] + [nota(q) for q in depois if q not in todos and livre(*q)])) / 2

    parado = nota((0, 0))
    opcoes = [(com_proximo(p), p) for p in SETAS if p not in todos and livre(*p)]
    if not opcoes:
        return 0, 0
    melhor = max(opcoes, key=lambda o: o[0])
    return melhor[1] if melhor[0] > parado + 2 else (0, 0)


class Distancia:
    def __init__(self, motor):
        self.m = motor
        self._passo_t = 0.0
        self._ultimo = None       # (posição antes do passo, passo, hora)
        self._ruins = {}          # passo que não funcionou -> até quando
        self._repos_t = -1e9
        self._vida = None         # (nome/índice do alvo, vida, desde quando)
        self._seguidas = 0        # reposições seguidas sem o alvo perder vida
        self.estado = ""

    # ---------------------------------------------------------- distância ---
    def _livre(self, pos):
        mapa = self.m.mapa

        def f(dx, dy):
            if pos is None:
                return True
            x, y = pos[0] + dx, pos[1] + dy
            return mapa.andavel(x, y, pos[2]) is not False and mapa.cor(x, y, pos[2]) != (255, 255, 0)
        return f

    def manter(self, img, minima, maxima):
        """Dá no máximo um passo para ficar entre a distância mínima e a máxima."""
        m = self.m
        jogo = m.cfg["regioes"].get("jogo")
        agora = time.monotonic()
        if not jogo or agora - self._passo_t < 0.45:
            return
        alvo = vision.alvo_na_tela(img, jogo)
        monstros = [(dx, dy) for dx, dy, _ in vision.barras_na_tela(img, jogo) if (dx, dy) != (0, 0)]
        m.status["distancia"] = _d(alvo, (0, 0)) if alvo else None
        if alvo is None:
            return
        pos = m.cave.pos
        u = self._ultimo
        if u and agora - u[2] < 2.0 and pos is not None and u[0] == pos:
            self._ruins[u[1]] = agora + 2.0  # mandou andar e não saiu do lugar
        self._ruins = {p: t for p, t in self._ruins.items() if t > agora}
        livre = self._livre(pos)
        ocupado = set(monstros)

        def espaco(dx, dy, limite=20):
            """Quantos quadrados livres dá para alcançar dali sem passar por monstro (até 4 passos)."""
            vistos, fila = {(dx, dy)}, [(dx, dy, 0)]
            while fila and len(vistos) < limite:
                x, y, n = fila.pop(0)
                if n >= 4:
                    continue
                for a, b in SETAS:
                    p = (x + a, y + b)
                    if p not in vistos and p not in ocupado and p != (0, 0) and livre(*p):
                        vistos.add(p)
                        fila.append((p[0], p[1], n + 1))
            return len(vistos) - 1

        passo = escolher_passo(alvo, monstros, minima, maxima, livre, espaco, set(self._ruins))
        if passo == (0, 0):
            return
        win.tecla(m.hwnd, SETAS[passo])
        self._passo_t = agora
        self._ultimo = (pos, passo, agora)

    # ------------------------------------------------------------- quiver ---
    def passo(self, img, battle):
        """Chamado a cada volta com o módulo ligado: vê se está na hora de puxar flechas."""
        cfg = self.m.cfg["distancia"]
        modo = cfg.get("repor", "Nunca")
        agora = time.monotonic()
        if modo == "Nunca":
            self.estado = ""
            return
        alvo = next((e for e in battle if vision.esta_atacando(img, e)), None)
        if alvo is None:
            self._vida = None
            return
        v = self._vida
        if v is None or alvo["vida"] != v[0]:
            if v is not None and alvo["vida"] < v[0]:
                self._seguidas = 0
            self._vida = v = (alvo["vida"], agora)
        sem_dano = agora - v[1] > 6 and agora - self._repos_t > 8
        de_tempo = agora - self._repos_t > max(10, int(cfg.get("a_cada_s", 60) or 60))
        if not (sem_dano or de_tempo):
            return
        self._repos_t = agora
        if not self.repor(modo):
            return
        if sem_dano:
            self._seguidas += 1
            self.m.registro.anotar("O alvo não perde vida: puxei flechas para o quiver", 30)
            if self._seguidas == 4:
                self.m.avisar("municao", "atirando e o monstro não perde vida: veja se acabaram as flechas.",
                              img, repetir=600)
        self.estado = f"flechas: puxei às {time.strftime('%H:%M:%S')}"

    def repor(self, modo):
        m, cfg = self.m, self.m.cfg["distancia"]
        if modo == "Tecla":
            tecla = cfg.get("tecla", "Nenhum")
            if tecla not in win.TECLAS:
                m.avisos["distancia"] = "Distância: escolha a tecla das flechas."
                return False
            m.avisos.pop("distancia", None)
            return bool(win.tecla(m.hwnd, tecla))
        de, ate = m.cfg["regioes"].get("mochila"), m.cfg["regioes"].get("quiver")
        if not de or not ate:
            m.avisos["distancia"] = "Distância: marque 'Flechas (mochila)' e 'Quiver' em Ajustes → Posições."
            return False
        m.avisos.pop("distancia", None)

        def meio(r):
            return (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
        win.arrastar(m.hwnd, *meio(de), *meio(ate))
        time.sleep(0.25)
        win.apertar_enter(m.hwnd)  # confirma a janelinha "quantas?", se o jogo abrir
        return True
