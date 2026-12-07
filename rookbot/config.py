"""Configuração por personagem, salva em rookbot_dados/<nome>.json ao lado do programa."""

import copy
import json
import os
import re
import sys

PASTA = os.path.join(
    os.path.dirname(os.path.abspath(sys.executable if getattr(sys, "frozen", False) else sys.argv[0])),
    "rookbot_dados")

# Posições medidas no layout do Pondox (janela maximizada 1920x1009 por dentro).
# Mudam se os painéis do jogo forem mexidos: dá para ajustar na aba Posições.
PADRAO = {
    "regioes": {
        "vida": [364, 4, 957, 16],
        "mana": [964, 4, 1556, 16],
        "battle": [1567, 312, 1737, 505],
        "chat": [357, 900, 1547, 984],
    },
    "geral": {"tecla_liga": "Pause", "alarme": True},
    "cura": [
        {"ativo": False, "tipo": "Vida", "abaixo": 60, "tecla": "F1", "espera_ms": 1000},
        {"ativo": False, "tipo": "Vida", "abaixo": 40, "tecla": "F2", "espera_ms": 1000},
        {"ativo": False, "tipo": "Mana", "abaixo": 30, "tecla": "F3", "espera_ms": 1000},
        {"ativo": False, "tipo": "Vida", "abaixo": 80, "tecla": "F4", "espera_ms": 1000},
    ],
    "comida": {"ativo": False, "tecla": "F5", "minutos": 3},
    "magias": [
        {"ativo": False, "modo": "Tecla", "tecla": "F6", "texto": "adori min vis",
         "mana_acima": 100, "unidade": "pontos", "mana_max": 175, "espera_s": 2},
        {"ativo": False, "modo": "Tecla", "tecla": "F7", "texto": "",
         "mana_acima": 90, "unidade": "%", "mana_max": 175, "espera_s": 2},
    ],
    "ataque": {"ativo": False, "runa_ativa": False, "tecla_runa": "F8", "runa_ms": 2000,
               "clicar_atras": True, "monstros": []},
}


def _arquivo(personagem):
    nome = re.sub(r"[^\w\- ]", "_", personagem or "padrao").strip() or "padrao"
    return os.path.join(PASTA, nome + ".json")


def _mesclar(base, novo):
    if isinstance(base, dict) and isinstance(novo, dict):
        out = dict(base)
        for k, v in novo.items():
            out[k] = _mesclar(base.get(k), v) if k in base else v
        return out
    return novo if novo is not None else base


def carregar(personagem):
    cfg = copy.deepcopy(PADRAO)
    try:
        with open(_arquivo(personagem), encoding="utf-8") as f:
            cfg = _mesclar(cfg, json.load(f))
    except FileNotFoundError:
        pass
    except Exception:
        pass
    return cfg


def salvar(personagem, cfg):
    os.makedirs(PASTA, exist_ok=True)
    tmp = _arquivo(personagem) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=1)
    os.replace(tmp, _arquivo(personagem))


def mascara_para_texto(m):
    return ["".join("1" if v else "0" for v in linha) for linha in m]


def texto_para_mascara(linhas):
    import numpy as np
    return np.array([[c == "1" for c in l] for l in linhas], dtype=bool)
