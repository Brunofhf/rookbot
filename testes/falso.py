"""Troca o rookbot.win (Windows) por um de mentira, para testar no Linux. Importe antes de qualquer rookbot.*"""
import os
import sys
import types

sys.path.insert(0, os.environ.get("REPO") or os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

win = types.ModuleType("rookbot.win")
win.SETAS = {"Up": 0x26, "Down": 0x28, "Left": 0x25, "Right": 0x27}
win.TECLAS = {**{f"F{i}": 0x6F + i for i in range(1, 13)}, "Pause": 0x13, **win.SETAS}
win.NOMES_TECLAS = [t for t in win.TECLAS if t not in win.SETAS]
win.ATALHOS = ["Nenhum"] + win.NOMES_TECLAS
win.mundo = None      # quem recebe as ações
win.apertadas = set()
win.direito = False


def _manda(nome, *a):
    if win.mundo is not None:
        getattr(win.mundo, nome)(*a)
    return True


win.clique = lambda h, x, y, trazer_para_frente=False, direito=False: _manda("clique", x, y, direito)
win.tecla = lambda h, n: _manda("tecla", n)
win.escrever = lambda h, t: _manda("escrever", t)
win.arrastar = lambda h, x0, y0, x1, y1, real=False: _manda("arrastar", x0, y0, x1, y1)
win.apertar_enter = lambda h: True
win.atalho_baixo = lambda n: n in win.apertadas
win.mouse_baixo = lambda direito=False: win.direito
win.bip = lambda *a: None
win.existe = lambda h: True
win.na_frente = lambda h: False
win.minimizada = lambda h: False
win.capturar = lambda h: None
win.janelas_tibia = lambda: []
win.pasta_cliente = lambda h: None
win.ligar_dpi = lambda: None
win.titulo = lambda h: ""

import rookbot  # noqa: E402

sys.modules["rookbot.win"] = rookbot.win = win
