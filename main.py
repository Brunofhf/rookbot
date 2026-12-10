from rookbot import win
from rookbot.janela import Janela
from rookbot.motor import Motor


def main():
    win.ligar_dpi()
    from rookbot import config
    config.juntar_pasta_duplicada()
    motor = Motor()
    motor.iniciar()
    Janela(motor).rodar()


if __name__ == "__main__":
    main()
