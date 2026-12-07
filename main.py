from rookbot import win
from rookbot.janela import Janela
from rookbot.motor import Motor


def main():
    win.ligar_dpi()
    motor = Motor()
    motor.iniciar()
    Janela(motor).rodar()


if __name__ == "__main__":
    main()
