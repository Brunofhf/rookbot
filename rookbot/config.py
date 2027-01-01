"""Configuração por personagem, salva em rookbot_dados/<nome>.json ao lado do programa."""

import copy
import json
import os
import re
import sys

_ONDE = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, "frozen", False) else sys.argv[0]))
# o .exe ao lado da pasta rookbot_dados; se o .exe estiver DENTRO de uma pasta rookbot_dados, usa ela mesma
PASTA = _ONDE if os.path.basename(_ONDE).lower() == "rookbot_dados" else os.path.join(_ONDE, "rookbot_dados")

VERSAO_CFG = 3

# Posições medidas no layout do Pondox (janela maximizada, 1920x1009 por dentro).
# Dá para ajustar em Settings > Adjust positions.
REGIOES = {
    "vida": [364, 4, 957, 16],
    "mana": [964, 4, 1556, 16],
    "battle": [1567, 312, 1737, 505],
    "chat": [357, 900, 1547, 984],
    "barra": [0, 600, 1919, 1008],
    "minimapa": [1753, 5, 1859, 113],
    "jogo": [450, 42, 1470, 790],
    "mochila": None,   # onde ficam as flechas na mochila aberta (só para "Arrastar")
    "quiver": None,    # o quiver aberto (só para "Arrastar")
}


def acao(tipo="item", item="", tecla="F1", texto=""):
    """O que fazer: usar um item da barra de ações, apertar uma tecla ou falar uma magia."""
    return {"tipo": tipo, "item": item, "tecla": tecla, "texto": texto}


PADRAO = {
    "versao": VERSAO_CFG,
    "regioes": REGIOES,
    "geral": {"alarme": True, "telegram": False, "tg_token": "", "tg_chat": "",
              "al_jogador": False, "al_vida": 0, "al_parado": True, "al_jogo": True,
              "auto_update": True},
    "atalhos": {"bot": "Pause", "healing": "Nenhum", "food": "Nenhum", "spells": "Nenhum",
                "runes": "Nenhum", "targeting": "Nenhum", "distancia": "Nenhum", "cavebot": "Nenhum"},
    "ligado": {"healing": False, "food": False, "spells": False, "runes": False, "targeting": False,
               "distancia": False, "cavebot": False},
    "healing": [
        {"ativo": True, "cond": "HP", "op": "<=", "valor": 60,
         "acao": acao("item", "small health potion"), "espera_ms": 1000},
    ],
    "food": {"modo": "When hungry", "minutos": 3, "regras": [{"ativo": True, "acao": acao("item", "ham")}]},
    "spells": {"mana_max": 175, "minimizado_seg": 0, "regras": [
        {"ativo": True, "cond": "MP", "op": ">=", "valor": 100, "unidade": "pontos",
         "acao": acao("magia", texto="adori min vis"), "espera_ms": 2000},
    ]},
    "runes": {"regras": [{"ativo": True, "acao": acao("item", "light magic missile rune"), "espera_ms": 2000}]},
    "targeting": {"todos": False, "prioridade": "First in list", "clicar_atras": True, "criaturas": [],
                  "modo": "Client", "tecla_chase": "Nenhum", "tecla_stand": "Nenhum", "distancia": 3,
                  "encostar": False, "encostar_n": 3},  # cercado: lutar num canto
    "cavebot": {"rota": [], "nome": "", "gravando": False, "distancia": 4, "corda": "Nenhum",
                "parar_atacar": True, "tecla_tera": "Nenhum", "tirar_corpo": True, "desistir_s": 20},
    # caçar de longe (arco/besta): mantém distância e repõe o quiver
    "distancia": {"minima": 3, "maxima": 6, "repor": "Nunca", "tecla": "Nenhum", "a_cada_s": 60},
}

MODULOS = ["healing", "food", "spells", "runes", "targeting", "distancia", "cavebot"]
NOMES_MODULOS = {"healing": "Cura", "food": "Comida", "spells": "Magias", "runes": "Runas",
                 "targeting": "Ataque", "distancia": "Distância", "cavebot": "CaveBot"}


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
            salvo = json.load(f)
        if salvo.get("versao") == VERSAO_CFG:
            cfg = _mesclar(cfg, salvo)
            if "distancia" not in salvo:  # até a 0.12 a distância ficava no Targeting
                cfg["distancia"]["minima"] = int(salvo.get("targeting", {}).get("distancia", 3) or 3)
        else:  # configuração das versões antigas: aproveita só as posições
            cfg["regioes"] = _mesclar(cfg["regioes"], salvo.get("regioes", {}))
    except (OSError, ValueError):
        pass
    cfg["cavebot"]["gravando"] = False  # nunca começa gravando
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
    if not linhas:
        return None
    return np.array([[c == "1" for c in l] for l in linhas], dtype=bool)


def descrever_acao(a):
    if a["tipo"] == "item":
        return a["item"] or "(item?)"
    if a["tipo"] == "magia":
        return a["texto"] or "(magia?)"
    return f"tecla {a['tecla']}"
