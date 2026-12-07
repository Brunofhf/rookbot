"""
Teste de janela do Rookbot.

Descobre se o cliente do Rookzera aceita teclas e cliques mandados direto
para a janela (com outra janela na frente) e se dá para tirar print da
janela do jogo mesmo quando ela está atrás de outra.

Tudo o que acontece vai para resultado.txt, na mesma pasta do programa.
"""

import ctypes
import ctypes.wintypes as wt
import os
import sys
import time
import traceback

try:
    from PIL import Image, ImageGrab
except ImportError:  # o .exe sempre leva o Pillow; isto é só para rodar o .py
    Image = ImageGrab = None

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

# ---------------------------------------------------------------- Win32 ---

WM_KEYDOWN, WM_KEYUP = 0x0100, 0x0101
WM_MOUSEMOVE, WM_LBUTTONDOWN, WM_LBUTTONUP = 0x0200, 0x0201, 0x0202
MK_LBUTTON = 0x0001
VK_LEFT, VK_UP, VK_RIGHT, VK_DOWN = 0x25, 0x26, 0x27, 0x28
PW_RENDERFULLCONTENT = 0x00000002
INPUT_KEYBOARD = 1
KEYEVENTF_EXTENDEDKEY, KEYEVENTF_KEYUP = 0x0001, 0x0002
VK_MENU = 0x12
SW_RESTORE = 9

WNDENUMPROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)

user32.EnumWindows.argtypes = [WNDENUMPROC, wt.LPARAM]
user32.EnumChildWindows.argtypes = [wt.HWND, WNDENUMPROC, wt.LPARAM]
user32.IsWindowVisible.argtypes = [wt.HWND]
user32.IsIconic.argtypes = [wt.HWND]
user32.GetWindowTextLengthW.argtypes = [wt.HWND]
user32.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
user32.GetClientRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
user32.ScreenToClient.argtypes = [wt.HWND, ctypes.POINTER(wt.POINT)]
user32.GetCursorPos.argtypes = [ctypes.POINTER(wt.POINT)]
user32.GetForegroundWindow.restype = wt.HWND
user32.SetForegroundWindow.argtypes = [wt.HWND]
user32.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
user32.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.PostMessageW.restype = wt.BOOL
user32.MapVirtualKeyW.argtypes = [wt.UINT, wt.UINT]
user32.MapVirtualKeyW.restype = wt.UINT
user32.WindowFromPoint.argtypes = [wt.POINT]
user32.WindowFromPoint.restype = wt.HWND
user32.GetAncestor.argtypes = [wt.HWND, wt.UINT]
user32.GetAncestor.restype = wt.HWND
user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
user32.GetWindowThreadProcessId.restype = wt.DWORD
user32.GetDC.argtypes = [wt.HWND]
user32.GetDC.restype = wt.HDC
user32.ReleaseDC.argtypes = [wt.HWND, wt.HDC]
user32.PrintWindow.argtypes = [wt.HWND, wt.HDC, wt.UINT]
user32.PrintWindow.restype = wt.BOOL
gdi32.CreateCompatibleDC.argtypes = [wt.HDC]
gdi32.CreateCompatibleDC.restype = wt.HDC
gdi32.CreateCompatibleBitmap.argtypes = [wt.HDC, ctypes.c_int, ctypes.c_int]
gdi32.CreateCompatibleBitmap.restype = wt.HBITMAP
gdi32.SelectObject.argtypes = [wt.HDC, wt.HGDIOBJ]
gdi32.SelectObject.restype = wt.HGDIOBJ
gdi32.DeleteObject.argtypes = [wt.HGDIOBJ]
gdi32.DeleteDC.argtypes = [wt.HDC]
gdi32.GetDIBits.argtypes = [wt.HDC, wt.HBITMAP, wt.UINT, wt.UINT,
                            ctypes.c_void_p, ctypes.c_void_p, wt.UINT]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wt.WORD), ("wScan", wt.WORD), ("dwFlags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wt.LONG), ("dy", wt.LONG), ("mouseData", wt.DWORD),
                ("dwFlags", wt.DWORD), ("time", wt.DWORD),
                ("dwExtraInfo", ctypes.c_size_t)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wt.DWORD), ("u", _INPUTUNION)]


user32.SendInput.argtypes = [wt.UINT, ctypes.POINTER(INPUT), ctypes.c_int]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", wt.DWORD), ("biWidth", wt.LONG), ("biHeight", wt.LONG),
                ("biPlanes", wt.WORD), ("biBitCount", wt.WORD),
                ("biCompression", wt.DWORD), ("biSizeImage", wt.DWORD),
                ("biXPelsPerMeter", wt.LONG), ("biYPelsPerMeter", wt.LONG),
                ("biClrUsed", wt.DWORD), ("biClrImportant", wt.DWORD)]


# ------------------------------------------------------------- utilidades ---

PASTA = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, "frozen", False) else __file__))
LOG = os.path.join(PASTA, "resultado.txt")
_log = open(LOG, "w", encoding="utf-8")


def log(msg="", tela=True):
    _log.write(msg + "\n")
    _log.flush()
    if tela:
        print(msg)


def pergunta(texto):
    resp = input(texto + " ").strip()
    _log.write(f"{texto} -> {resp}\n")
    _log.flush()
    return resp


def sim(texto):
    while True:
        r = pergunta(texto + " (s/n)").lower()
        if r in ("s", "n"):
            return r == "s"


def beep():
    try:
        import winsound
        winsound.Beep(1000, 150)
    except Exception:
        pass


def titulo(hwnd):
    n = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(n + 1)
    user32.GetWindowTextW(hwnd, buf, n + 1)
    return buf.value


def classe(hwnd):
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def retangulo(hwnd):
    r = wt.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    return r.left, r.top, r.right, r.bottom


def tamanho_cliente(hwnd):
    r = wt.RECT()
    user32.GetClientRect(hwnd, ctypes.byref(r))
    return r.right, r.bottom


def ligar_dpi():
    # Coordenadas em pixels reais, mesmo com zoom do Windows em 125%, 150%...
    try:
        user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
        return "per-monitor v2"
    except Exception:
        pass
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
        return "per-monitor"
    except Exception:
        pass
    try:
        user32.SetProcessDPIAware()
        return "system"
    except Exception:
        return "nenhum"


def janelas_tibia():
    achadas = []

    def cb(hwnd, _):
        if user32.IsWindowVisible(hwnd):
            t = titulo(hwnd)
            if t.lower().startswith("tibia"):
                achadas.append(hwnd)
        return True

    user32.EnumWindows(WNDENUMPROC(cb), 0)
    return achadas


def filhas(hwnd):
    lista = []

    def cb(h, _):
        lista.append(h)
        return True

    user32.EnumChildWindows(hwnd, WNDENUMPROC(cb), 0)
    return lista


def lparam_tecla(vk, soltar):
    scan = user32.MapVirtualKeyW(vk, 0)
    lp = 1 | (scan << 16)
    if vk in (VK_LEFT, VK_UP, VK_RIGHT, VK_DOWN):
        lp |= 1 << 24  # tecla estendida
    if soltar:
        lp |= (1 << 30) | (1 << 31)
    return lp


def post_tecla(hwnd, vk):
    a = user32.PostMessageW(hwnd, WM_KEYDOWN, vk, lparam_tecla(vk, False))
    time.sleep(0.05)
    b = user32.PostMessageW(hwnd, WM_KEYUP, vk, lparam_tecla(vk, True))
    return bool(a and b)


def post_clique(hwnd, ponto_tela):
    p = wt.POINT(*ponto_tela)
    user32.ScreenToClient(hwnd, ctypes.byref(p))
    lp = ((p.y & 0xFFFF) << 16) | (p.x & 0xFFFF)
    ok = user32.PostMessageW(hwnd, WM_MOUSEMOVE, 0, lp)
    time.sleep(0.03)
    ok &= user32.PostMessageW(hwnd, WM_LBUTTONDOWN, MK_LBUTTON, lp)
    time.sleep(0.06)
    ok &= user32.PostMessageW(hwnd, WM_LBUTTONUP, 0, lp)
    return bool(ok), (p.x, p.y)


def sendinput_tecla(vk):
    scan = user32.MapVirtualKeyW(vk, 0)
    flags = KEYEVENTF_EXTENDEDKEY if vk in (VK_LEFT, VK_UP, VK_RIGHT, VK_DOWN) else 0
    arr = (INPUT * 2)()
    arr[0].type = arr[1].type = INPUT_KEYBOARD
    arr[0].u.ki = KEYBDINPUT(vk, scan, flags, 0, 0)
    arr[1].u.ki = KEYBDINPUT(vk, scan, flags | KEYEVENTF_KEYUP, 0, 0)
    return user32.SendInput(2, arr, ctypes.sizeof(INPUT))


def trazer_para_frente(hwnd):
    # Truque comum: um "Alt" falso libera o Windows a trocar a janela da frente.
    arr = (INPUT * 2)()
    arr[0].type = arr[1].type = INPUT_KEYBOARD
    arr[0].u.ki = KEYBDINPUT(VK_MENU, 0, 0, 0, 0)
    arr[1].u.ki = KEYBDINPUT(VK_MENU, 0, KEYEVENTF_KEYUP, 0, 0)
    user32.SendInput(2, arr, ctypes.sizeof(INPUT))
    user32.SetForegroundWindow(hwnd)
    time.sleep(0.05)
    return user32.GetForegroundWindow() == hwnd


def print_janela(hwnd, arquivo):
    """Print da janela pelo PrintWindow (funciona com ela atrás de outra?)."""
    if Image is None:
        return "Pillow ausente"
    x0, y0, x1, y1 = retangulo(hwnd)
    w, h = x1 - x0, y1 - y0
    if w <= 0 or h <= 0:
        return "janela sem tamanho (minimizada?)"
    hdc = user32.GetDC(hwnd)
    mdc = gdi32.CreateCompatibleDC(hdc)
    bmp = gdi32.CreateCompatibleBitmap(hdc, w, h)
    old = gdi32.SelectObject(mdc, bmp)
    ok = user32.PrintWindow(hwnd, mdc, PW_RENDERFULLCONTENT)
    bih = BITMAPINFOHEADER()
    bih.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    bih.biWidth, bih.biHeight = w, -h
    bih.biPlanes, bih.biBitCount = 1, 32
    buf = ctypes.create_string_buffer(w * h * 4)
    gdi32.GetDIBits(mdc, bmp, 0, h, buf, ctypes.byref(bih), 0)
    gdi32.SelectObject(mdc, old)
    gdi32.DeleteObject(bmp)
    gdi32.DeleteDC(mdc)
    user32.ReleaseDC(hwnd, hdc)
    img = Image.frombuffer("RGBA", (w, h), buf, "raw", "BGRA", 0, 1).convert("RGB")
    img.save(arquivo)
    return f"PrintWindow ok={bool(ok)}, {descrever(img)}"


def print_tela(hwnd, arquivo):
    """Print do pedaço da tela onde a janela está (precisa estar visível)."""
    if ImageGrab is None:
        return "Pillow ausente"
    img = ImageGrab.grab(bbox=retangulo(hwnd), all_screens=True)
    img.save(arquivo)
    return descrever(img)


def descrever(img):
    pequena = img.resize((64, 64))
    cores = len(set(pequena.getdata()))
    ext = img.getextrema()
    preta = all(hi < 10 for _, hi in ext)
    return f"{img.size[0]}x{img.size[1]}, {cores} cores na miniatura" + (", TODA PRETA" if preta else "")


# ------------------------------------------------------------------ teste ---

def esperar_enter(texto):
    pergunta(texto + "\n   Aperte Enter aqui quando estiver pronto.")


def passo(nome):
    log("")
    log("=" * 60)
    log(nome)
    log("=" * 60)


def main():
    log("Teste de janela do Rookbot")
    log(f"DPI: {ligar_dpi()}")
    log(f"Windows: {sys.getwindowsversion()}")

    passo("Procurando a janela do jogo")
    jan = janelas_tibia()
    while not jan:
        esperar_enter("Não achei o jogo. Abra o Rookzera e entre com um personagem.")
        jan = janelas_tibia()
    if len(jan) > 1:
        for i, h in enumerate(jan, 1):
            log(f"  {i}) {titulo(h)}")
        while True:
            r = pergunta("Qual janela usar no teste? Digite o número:")
            if r.isdigit() and 1 <= int(r) <= len(jan):
                jogo = jan[int(r) - 1]
                break
    else:
        jogo = jan[0]
    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(jogo, ctypes.byref(pid))
    log(f"Janela: classe={classe(jogo)!r} rect={retangulo(jogo)} cliente={tamanho_cliente(jogo)} minimizada={bool(user32.IsIconic(jogo))}")
    fs = filhas(jogo)
    log(f"Janelas filhas: {len(fs)}")
    for h in fs[:30]:
        log(f"   filha {int(h):#x} classe={classe(h)!r} rect={retangulo(h)} visivel={bool(user32.IsWindowVisible(h))}", tela=False)

    log("")
    log("ANTES DE COMEÇAR:")
    log(" - Deixe o personagem num lugar calmo e aberto (cidade, sem monstros),")
    log("   com espaço livre para andar 1 quadrado para cada lado.")
    log(" - Deixe o jogo visível (pode ser no outro monitor), não minimizado.")
    log(" - Esta janela preta fica na frente: ela é a 'outra janela' do teste.")
    log("   Cada passo começa quando você aperta Enter aqui, e aí olhe o jogo.")

    # Ponto para o teste de clique: a pessoa coloca o mouse sobre um piso livre.
    passo("Preparação do clique")
    log("Coloque o mouse em cima de um piso livre no jogo, a 2 ou 3 quadrados")
    log("do personagem, SEM CLICAR, e deixe o mouse parado ali.")
    log("Daqui a 8 segundos eu guardo a posição do mouse (vai apitar).")
    for s in range(8, 0, -1):
        print(f"   {s}...", end="\r")
        time.sleep(1)
    cur = wt.POINT()
    user32.GetCursorPos(ctypes.byref(cur))
    beep()
    log("Posição guardada. Pode mexer o mouse e clicar nesta janela preta.")
    ponto = (cur.x, cur.y)
    sob = user32.WindowFromPoint(cur)
    raiz = user32.GetAncestor(sob, 2) if sob else None
    log(f"Mouse guardado em {ponto}; janela embaixo do mouse: classe={classe(sob)!r}, é o jogo? {raiz == jogo}")
    alvo_clique = sob if (sob and raiz == jogo) else jogo

    resultados = {}

    # 1) Print da janela com o jogo atrás desta.
    passo("Passo 1: print da janela do jogo (com ela atrás)")
    esperar_enter("Vou tirar dois prints do jogo.")
    log("frente agora: " + repr(titulo(user32.GetForegroundWindow())))
    try:
        log("  print_janela.png: " + print_janela(jogo, os.path.join(PASTA, "print_janela.png")))
    except Exception as e:
        log(f"  print_janela falhou: {e!r}")
    try:
        log("  print_tela.png: " + print_tela(jogo, os.path.join(PASTA, "print_tela.png")))
    except Exception as e:
        log(f"  print_tela falhou: {e!r}")
    log("Os dois arquivos ficaram na pasta do programa.")

    # 2) Tecla para a janela principal, com o jogo atrás.
    passo("Passo 2: seta para a DIREITA mandada direto para a janela do jogo")
    esperar_enter("Olhe o personagem no jogo.")
    beep()
    log("frente agora: " + repr(titulo(user32.GetForegroundWindow())))
    log(f"  PostMessage aceito: {post_tecla(jogo, VK_RIGHT)}")
    time.sleep(1)
    resultados["tecla_janela"] = sim("O personagem andou 1 quadrado para a DIREITA?")

    # 2b) Mesma coisa para cada janela filha, se a principal não funcionou.
    if not resultados["tecla_janela"] and fs:
        for i, h in enumerate(fs[:5], 1):
            passo(f"Passo 2.{i}: seta para a DIREITA na parte {i} da janela")
            esperar_enter("Olhe o personagem no jogo.")
            beep()
            log(f"  filha {classe(h)!r}: PostMessage aceito: {post_tecla(h, VK_RIGHT)}")
            time.sleep(1)
            if sim("O personagem andou para a DIREITA?"):
                resultados["tecla_janela"] = f"filha {i} ({classe(h)})"
                break

    # 3) Clique no ponto guardado, com o jogo atrás.
    passo("Passo 3: clique no piso que você marcou, mandado direto para a janela")
    esperar_enter("Olhe o personagem no jogo.")
    beep()
    ok, local = post_clique(alvo_clique, ponto)
    log(f"  PostMessage aceito: {ok}; ponto dentro da janela: {local}; alvo={classe(alvo_clique)!r}")
    time.sleep(2)
    resultados["clique_janela"] = sim("O personagem andou até o piso marcado?")
    if not resultados["clique_janela"] and alvo_clique != jogo:
        passo("Passo 3b: mesmo clique, agora na janela principal")
        esperar_enter("Olhe o personagem no jogo.")
        beep()
        ok, local = post_clique(jogo, ponto)
        log(f"  PostMessage aceito: {ok}; ponto: {local}")
        time.sleep(2)
        resultados["clique_janela"] = "principal" if sim("O personagem andou até o piso marcado?") else False

    # 4) Plano B: trazer o jogo para frente rapidinho, apertar e voltar.
    passo("Passo 4 (plano B): trazer o jogo para frente, seta para a ESQUERDA, voltar")
    esperar_enter("Olhe o personagem no jogo. A janela do jogo vai piscar na frente.")
    beep()
    antes = user32.GetForegroundWindow()
    foi = trazer_para_frente(jogo)
    inicio = time.perf_counter()
    if foi:
        sendinput_tecla(VK_LEFT)
        time.sleep(0.05)
    voltou = trazer_para_frente(antes)
    log(f"  jogo veio para frente: {foi}; voltou para esta janela: {voltou}; tempo: {(time.perf_counter() - inicio) * 1000:.0f} ms")
    time.sleep(1)
    resultados["plano_b"] = sim("O personagem andou 1 quadrado para a ESQUERDA?")

    passo("Resumo")
    for k, v in resultados.items():
        log(f"  {k}: {v}")
    obs = pergunta("Quer anotar alguma coisa que viu? (escreva e aperte Enter, ou só Enter)")
    log(f"  observação: {obs}")
    log("")
    log("Pronto! Mande para o Claude o arquivo resultado.txt e os dois prints")
    log("(print_janela.png e print_tela.png), que estão nesta pasta:")
    log("  " + PASTA)


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        log("\nTeste interrompido.")
    except Exception:
        log("\nERRO:\n" + traceback.format_exc())
    finally:
        try:
            input("\nAperte Enter para fechar.")
        except Exception:
            pass
