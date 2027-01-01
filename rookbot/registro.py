"""Histórico do que o bot fez (rookbot_dados/registro/<personagem>_<data>.txt) e o pacote "Mandar para o Claude".

Uma linha por acontecimento importante: ligou/desligou, mudou de andar, travou, ficou perdido, desistiu de um
monstro, puxou flechas... Quando trava, guarda também um print. Fica só no computador do usuário.
"""

import copy
import json
import os
import re
import threading
import time
import zipfile
from collections import deque

from . import VERSAO, config

DIAS = 14          # apaga o que for mais velho
MAX_FOTOS = 40
SEGREDOS = ("tg_token", "tg_chat")


def _limpo(nome):
    return re.sub(r"[^\w\- ]", "_", nome or "padrao").strip() or "padrao"


def pasta():
    return os.path.join(config.PASTA, "registro")


class Registro:
    def __init__(self, motor):
        self.m = motor
        self.ultimos = deque(maxlen=200)   # para mostrar na janela
        self._trava = threading.Lock()
        self._ult_foto = -1e9
        self._rep = {}

    def anotar(self, texto, repetir=0):
        """repetir > 0: a mesma frase não entra de novo antes de tantos segundos."""
        agora = time.monotonic()
        if repetir and agora - self._rep.get(texto, -1e9) < repetir:
            return
        self._rep[texto] = agora
        if len(self._rep) > 300:
            self._rep = {k: v for k, v in self._rep.items() if agora - v < 600}
        pos = getattr(getattr(self.m, "cave", None), "pos", None)
        onde = f" [{pos[0]}, {pos[1]}, {pos[2]}]" if pos else ""
        linha = f"{time.strftime('%H:%M:%S')}{onde} {texto}"
        self.ultimos.append(linha)
        if not self.m.personagem:
            return
        try:
            with self._trava:
                os.makedirs(pasta(), exist_ok=True)
                arq = os.path.join(pasta(), f"{_limpo(self.m.personagem)}_{time.strftime('%Y-%m-%d')}.txt")
                novo = not os.path.exists(arq)
                with open(arq, "a", encoding="utf-8") as f:
                    f.write(linha + "\n")
            if novo:
                self._faxina()
        except OSError:
            pass

    def foto(self, img, motivo):
        """Print do jogo na hora do problema (no máx. um por minuto)."""
        agora = time.monotonic()
        if img is None or agora - self._ult_foto < 60 or not self.m.personagem:
            return None
        self._ult_foto = agora
        try:
            from PIL import Image
            os.makedirs(pasta(), exist_ok=True)
            nome = f"{_limpo(self.m.personagem)}_{time.strftime('%Y%m%d_%H%M%S')}_{_limpo(motivo)}.png"
            Image.fromarray(img).save(os.path.join(pasta(), nome))
            fotos = sorted((f for f in os.listdir(pasta()) if f.endswith(".png")),
                           key=lambda f: os.path.getmtime(os.path.join(pasta(), f)))
            for f in fotos[:-MAX_FOTOS]:
                os.remove(os.path.join(pasta(), f))
            return nome
        except OSError:
            return None

    @staticmethod
    def _faxina():
        limite = time.time() - DIAS * 86400
        for f in os.listdir(pasta()):
            c = os.path.join(pasta(), f)
            if f.endswith((".txt", ".png")) and os.path.getmtime(c) < limite:
                os.remove(c)


def sem_segredos(cfg):
    """Cópia da configuração sem o token e o chat do Telegram."""
    c = copy.deepcopy(cfg)
    for k in SEGREDOS:
        if c.get("geral", {}).get(k):
            c["geral"][k] = ""
    return c


def pacote(motores):
    """Junta histórico, prints de travamento, rotas, mapa e configurações (sem os dados do Telegram) num .zip."""
    destino = os.path.join(config.PASTA, time.strftime("para_claude_%Y%m%d_%H%M%S.zip"))
    os.makedirs(config.PASTA, exist_ok=True)
    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("versao.txt", VERSAO)
        for sub in ("registro", "rotas", "mapa_explorado", "mapa_provisorio"):
            p = os.path.join(config.PASTA, sub)
            if os.path.isdir(p):
                for f in sorted(os.listdir(p)):
                    if f.endswith((".txt", ".png", ".json")) and not f.endswith(".tmp.png"):
                        z.write(os.path.join(p, f), f"{sub}/{f}")
        for m in motores:
            if m.personagem:
                cfg = json.dumps(sem_segredos(m.cfg), ensure_ascii=False, indent=1, default=str)
                z.writestr(f"config/{_limpo(m.personagem)}.json", cfg)
    return destino
