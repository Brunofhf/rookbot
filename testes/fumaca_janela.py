"""Abre a janela de verdade (no Windows, com o rookbot.win de verdade) e passa por todas as telas.

Uso: python testes/fumaca_janela.py   → sai com 1 se alguma tela der erro. Não precisa do jogo aberto.
"""
import os
import sys
import tempfile
import traceback

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
if os.name != "nt":
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import falso  # noqa: F401
from rookbot import config, janela, motor  # noqa: E402


def main():
    config.PASTA = tempfile.mkdtemp()
    erros = []
    j = janela.Janela(motor.Motor())
    j.root.report_callback_exception = lambda *a: erros.append("".join(traceback.format_exception(*a)))
    telas = 0
    for secao, _, _ in janela.SECOES:
        for aba in range(4):
            j._aba[secao] = aba
            j._mostrar(secao)
            j.root.update()
            j._atualizar()
            j.root.update()
            telas += 1
    print(f"{telas} telas abertas, {len(erros)} erro(s)")
    print("\n".join(erros[:3]))
    sys.stdout.flush()
    os._exit(1 if erros else 0)


if __name__ == "__main__":
    main()
