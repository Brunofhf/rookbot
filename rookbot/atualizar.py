"""Atualização automática: confere a versão nova nos Releases do GitHub, baixa o Rookbot.exe e troca o próprio .exe.

No Windows dá para RENOMEAR um .exe que está rodando (não dá para sobrescrever): o atual vira Rookbot.old.exe,
o novo entra no lugar e o bot reabre. O .old é apagado na próxima vez que abrir.
Só funciona no .exe (PyInstaller); rodando pelo Python não faz nada.
"""

import os
import subprocess
import sys
import threading
import urllib.request

from . import VERSAO

BASE = "https://github.com/Brunofhf/rookbot/releases/download/rookbot/"
URL_VERSAO = BASE + "versao.txt"
URL_EXE = BASE + "Rookbot.exe"
CABECALHO = {"User-Agent": "Rookbot-updater"}


def _num(v):
    try:
        return tuple(int(p) for p in str(v).strip().split("."))
    except ValueError:
        return ()


def eh_exe():
    return bool(getattr(sys, "frozen", False)) and sys.executable.lower().endswith(".exe")


def limpar_antigo():
    """Apaga o Rookbot.old.exe que sobrou da última atualização."""
    if not eh_exe():
        return
    velho = os.path.splitext(sys.executable)[0] + ".old.exe"
    try:
        if os.path.exists(velho):
            os.remove(velho)
    except OSError:
        pass


class Atualizador:
    def __init__(self):
        self.estado = ""          # texto para a janela
        self.nova = None          # versão nova encontrada
        self.pronto = None        # caminho do .exe novo já baixado
        self._ocupado = False

    def conferir(self):
        """Em segundo plano: vê se tem versão nova e já baixa."""
        if not eh_exe() or self._ocupado or self.pronto:
            return
        self._ocupado = True
        threading.Thread(target=self._conferir, daemon=True).start()

    def _conferir(self):
        try:
            req = urllib.request.Request(URL_VERSAO, headers=CABECALHO)
            with urllib.request.urlopen(req, timeout=8) as r:
                remota = r.read(64).decode("utf-8", "ignore").strip()
            if not _num(remota) or _num(remota) <= _num(VERSAO):
                self.estado = ""
                return
            self.nova = remota
            self.estado = f"Baixando a versão {remota}…"
            destino = os.path.splitext(sys.executable)[0] + ".new.exe"
            req = urllib.request.Request(URL_EXE, headers=CABECALHO)
            with urllib.request.urlopen(req, timeout=60) as r, open(destino, "wb") as f:
                while True:
                    bloco = r.read(1 << 16)
                    if not bloco:
                        break
                    f.write(bloco)
            with open(destino, "rb") as f:
                ok = f.read(2) == b"MZ"
            if not ok or os.path.getsize(destino) < 1_000_000:
                os.remove(destino)
                self.estado = "Atualização: download veio quebrado (tento de novo mais tarde)."
                return
            self.pronto = destino
            self.estado = f"Versão {remota} pronta."
        except Exception as e:
            self.estado = f"Atualização: sem conexão com o GitHub ({type(e).__name__})."
        finally:
            self._ocupado = False

    def instalar(self):
        """Troca o .exe e reabre. Devolve False se não deu (aí segue com a versão atual)."""
        if not self.pronto or not eh_exe():
            return False
        atual = sys.executable
        velho = os.path.splitext(atual)[0] + ".old.exe"
        if not os.path.exists(atual):  # o .exe foi movido de pasta com o bot aberto
            try:
                os.remove(self.pronto)
            except OSError:
                pass
            self.pronto = None
            self.estado = "O Rookbot.exe mudou de pasta com o bot aberto: feche e abra de novo para atualizar."
            return False
        try:
            if os.path.exists(velho):
                os.remove(velho)
            os.replace(atual, velho)
            os.replace(self.pronto, atual)
        except OSError as e:
            self.estado = f"Não consegui trocar o .exe ({e}). Baixe pelo link."
            try:
                if not os.path.exists(atual) and os.path.exists(velho):
                    os.replace(velho, atual)
            except OSError:
                pass
            self.pronto = None
            return False
        amb = {k: v for k, v in os.environ.items() if not k.startswith(("_MEI", "_PYI"))}
        amb["PYINSTALLER_RESET_ENVIRONMENT"] = "1"  # o novo .exe abre a própria pasta temporária
        self.pronto = None
        subprocess.Popen([atual], env=amb, cwd=os.path.dirname(atual), close_fds=True)
        return True
