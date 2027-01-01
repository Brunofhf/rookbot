"""Conversa com o Windows: achar o jogo, tirar print da janela, mandar teclas e cliques.

Testado no Rookzera (cliente 15.25): teclas mandadas direto para a janela
funcionam mesmo com outra janela na frente, e o print da janela também.
"""

import ctypes
import ctypes.wintypes as wt
import time

import numpy as np

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)

WM_KEYDOWN, WM_KEYUP, WM_CHAR = 0x0100, 0x0101, 0x0102
WM_MOUSEMOVE, WM_LBUTTONDOWN, WM_LBUTTONUP = 0x0200, 0x0201, 0x0202
MK_LBUTTON, MK_RBUTTON = 0x0001, 0x0002
WM_RBUTTONDOWN, WM_RBUTTONUP = 0x0204, 0x0205
PW_RENDERFULLCONTENT = 0x00000002
INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
VK_MENU, VK_RETURN = 0x12, 0x0D
EXTENDIDAS = {0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x2D, 0x2E}

TECLAS = {f"F{i}": 0x6F + i for i in range(1, 13)}
TECLAS.update({"Insert": 0x2D, "Delete": 0x2E, "Home": 0x24, "End": 0x23,
               "Page Up": 0x21, "Page Down": 0x22, "Pause": 0x13,
               "Scroll Lock": 0x91})
NOMES_TECLAS = list(TECLAS)
SETAS = {"Up": 0x26, "Down": 0x28, "Left": 0x25, "Right": 0x27}
TECLAS.update(SETAS)

WNDENUMPROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
user32.EnumWindows.argtypes = [WNDENUMPROC, wt.LPARAM]
user32.IsWindow.argtypes = [wt.HWND]
user32.IsWindowVisible.argtypes = [wt.HWND]
user32.IsIconic.argtypes = [wt.HWND]
user32.GetWindowTextLengthW.argtypes = [wt.HWND]
user32.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
user32.GetClientRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
user32.ClientToScreen.argtypes = [wt.HWND, ctypes.POINTER(wt.POINT)]
user32.GetForegroundWindow.restype = wt.HWND
user32.SetForegroundWindow.argtypes = [wt.HWND]
user32.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.PostMessageW.restype = wt.BOOL
user32.MapVirtualKeyW.argtypes = [wt.UINT, wt.UINT]
user32.MapVirtualKeyW.restype = wt.UINT
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = ctypes.c_short
user32.GetCursorPos.argtypes = [ctypes.POINTER(wt.POINT)]
user32.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
user32.mouse_event.argtypes = [wt.DWORD, wt.DWORD, wt.DWORD, wt.DWORD, ctypes.c_size_t]
user32.mouse_event.restype = None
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


class _U(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wt.DWORD), ("u", _U)]


user32.SendInput.argtypes = [wt.UINT, ctypes.POINTER(INPUT), ctypes.c_int]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", wt.DWORD), ("biWidth", wt.LONG), ("biHeight", wt.LONG),
                ("biPlanes", wt.WORD), ("biBitCount", wt.WORD),
                ("biCompression", wt.DWORD), ("biSizeImage", wt.DWORD),
                ("biXPelsPerMeter", wt.LONG), ("biYPelsPerMeter", wt.LONG),
                ("biClrUsed", wt.DWORD), ("biClrImportant", wt.DWORD)]


def ligar_dpi():
    try:
        user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
        return
    except Exception:
        pass
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass


def titulo(hwnd):
    n = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(n + 1)
    user32.GetWindowTextW(hwnd, buf, n + 1)
    return buf.value


def janelas_tibia():
    """Lista [(hwnd, nome do personagem)] dos jogos abertos."""
    achadas = []

    def cb(hwnd, _):
        if user32.IsWindowVisible(hwnd):
            t = titulo(hwnd)
            if t.lower().startswith("tibia"):
                nome = t.split("-", 1)[1].strip() if "-" in t else t
                achadas.append((hwnd, nome))
        return True

    user32.EnumWindows(WNDENUMPROC(cb), 0)
    return achadas


def existe(hwnd):
    return bool(hwnd) and bool(user32.IsWindow(hwnd))


def minimizada(hwnd):
    return bool(user32.IsIconic(hwnd))


def na_frente(hwnd):
    return user32.GetForegroundWindow() == hwnd


def capturar(hwnd):
    """Print da área de dentro da janela (sem título) como numpy RGB, mesmo atrás de outra."""
    if not existe(hwnd) or minimizada(hwnd):
        return None
    wr = wt.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(wr))
    w, h = wr.right - wr.left, wr.bottom - wr.top
    if w <= 0 or h <= 0:
        return None
    hdc = user32.GetDC(hwnd)
    mdc = gdi32.CreateCompatibleDC(hdc)
    bmp = gdi32.CreateCompatibleBitmap(hdc, w, h)
    old = gdi32.SelectObject(mdc, bmp)
    try:
        if not user32.PrintWindow(hwnd, mdc, PW_RENDERFULLCONTENT):
            return None
        bih = BITMAPINFOHEADER()
        bih.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bih.biWidth, bih.biHeight = w, -h
        bih.biPlanes, bih.biBitCount = 1, 32
        buf = ctypes.create_string_buffer(w * h * 4)
        gdi32.GetDIBits(mdc, bmp, 0, h, buf, ctypes.byref(bih), 0)
    finally:
        gdi32.SelectObject(mdc, old)
        gdi32.DeleteObject(bmp)
        gdi32.DeleteDC(mdc)
        user32.ReleaseDC(hwnd, hdc)
    img = np.frombuffer(buf, dtype=np.uint8).reshape(h, w, 4)[..., 2::-1]
    # recorta a área de dentro
    p = wt.POINT(0, 0)
    user32.ClientToScreen(hwnd, ctypes.byref(p))
    cr = wt.RECT()
    user32.GetClientRect(hwnd, ctypes.byref(cr))
    ox, oy = p.x - wr.left, p.y - wr.top
    return np.ascontiguousarray(img[oy:oy + cr.bottom, ox:ox + cr.right])


def _lp_tecla(vk, soltar):
    lp = 1 | (user32.MapVirtualKeyW(vk, 0) << 16)
    if vk in EXTENDIDAS:
        lp |= 1 << 24
    if soltar:
        lp |= (1 << 30) | (1 << 31)
    return lp


def tecla(hwnd, nome):
    vk = TECLAS.get(nome)
    if not vk:
        return False
    a = user32.PostMessageW(hwnd, WM_KEYDOWN, vk, _lp_tecla(vk, False))
    time.sleep(0.03)
    b = user32.PostMessageW(hwnd, WM_KEYUP, vk, _lp_tecla(vk, True))
    return bool(a and b)


def escrever(hwnd, texto):
    """Digita um texto no chat e aperta Enter (o jogo precisa estar com Chat On)."""
    for ch in texto:
        user32.PostMessageW(hwnd, WM_CHAR, ord(ch), 1)
        time.sleep(0.01)
    user32.PostMessageW(hwnd, WM_KEYDOWN, VK_RETURN, _lp_tecla(VK_RETURN, False))
    time.sleep(0.03)
    user32.PostMessageW(hwnd, WM_KEYUP, VK_RETURN, _lp_tecla(VK_RETURN, True))


def clique(hwnd, x, y, trazer_para_frente=False, direito=False):
    """Clique (esquerdo ou direito) em (x, y) dentro da janela."""
    if trazer_para_frente and not na_frente(hwnd):
        antes = user32.GetForegroundWindow()
        _frente(hwnd)
        _post_clique(hwnd, x, y, direito)
        time.sleep(0.08)
        _frente(antes)
        return True
    return _post_clique(hwnd, x, y, direito)


def _post_clique(hwnd, x, y, direito=False):
    lp = ((int(y) & 0xFFFF) << 16) | (int(x) & 0xFFFF)
    desce, sobe, mk = (WM_RBUTTONDOWN, WM_RBUTTONUP, MK_RBUTTON) if direito else \
        (WM_LBUTTONDOWN, WM_LBUTTONUP, MK_LBUTTON)
    ok = user32.PostMessageW(hwnd, WM_MOUSEMOVE, 0, lp)
    time.sleep(0.02)
    ok &= user32.PostMessageW(hwnd, desce, mk, lp)
    time.sleep(0.05)
    ok &= user32.PostMessageW(hwnd, sobe, 0, lp)
    return bool(ok)


def mouse_baixo(direito=False):
    """True enquanto o botão do mouse está apertado (em qualquer janela)."""
    return _baixo(0x02 if direito else 0x01)


kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
kernel32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
kernel32.OpenProcess.restype = wt.HANDLE
kernel32.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD)]
kernel32.CloseHandle.argtypes = [wt.HANDLE]


def pasta_cliente(hwnd):
    """Pasta 'Client' do jogo (onde fica a pasta 'minimap'), a partir da janela."""
    import os
    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    h = kernel32.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return None
    try:
        buf = ctypes.create_unicode_buffer(1024)
        n = wt.DWORD(1024)
        if not kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)):
            return None
        pasta = os.path.dirname(buf.value)          # ...\Client\bin
        for p in (os.path.dirname(pasta), pasta):   # ...\Client
            if os.path.isdir(os.path.join(p, "minimap")):
                return p
        return os.path.dirname(pasta)
    finally:
        kernel32.CloseHandle(h)


def _frente(hwnd):
    if not hwnd:
        return
    arr = (INPUT * 2)()
    arr[0].type = arr[1].type = INPUT_KEYBOARD
    arr[0].u.ki = KEYBDINPUT(VK_MENU, 0, 0, 0, 0)
    arr[1].u.ki = KEYBDINPUT(VK_MENU, 0, KEYEVENTF_KEYUP, 0, 0)
    user32.SendInput(2, arr, ctypes.sizeof(INPUT))
    user32.SetForegroundWindow(hwnd)
    time.sleep(0.03)


# Atalhos do bot (liga/desliga). Funcionam em qualquer janela.
_BASE_ATALHO = dict(TECLAS)
_BASE_ATALHO.update({f"Num {i}": 0x60 + i for i in range(10)})
_BASE_ATALHO["Enter"] = 0x0D
ATALHOS = ["Nenhum"] + [f"F{i}" for i in range(1, 13)] + [f"Shift+F{i}" for i in range(1, 13)] + \
          [f"Ctrl+F{i}" for i in range(1, 13)] + \
          ["Insert", "Delete", "Home", "End", "Page Up", "Page Down", "Pause", "Scroll Lock"] + \
          [f"Num {i}" for i in range(10)]
VK_SHIFT, VK_CONTROL = 0x10, 0x11


def _baixo(vk):
    return bool(user32.GetAsyncKeyState(vk) & 0x8000)


def atalho_baixo(nome):
    """True enquanto o atalho (ex.: 'Ctrl+F3') está pressionado."""
    if not nome or nome == "Nenhum":
        return False
    partes = nome.split("+")
    vk = _BASE_ATALHO.get(partes[-1])
    if not vk:
        return False
    shift = "Shift" in partes[:-1]
    ctrl = "Ctrl" in partes[:-1]
    return _baixo(vk) and _baixo(VK_SHIFT) == shift and _baixo(VK_CONTROL) == ctrl


def bip(freq=1200, ms=200):
    try:
        import winsound
        winsound.Beep(freq, ms)
    except Exception:
        pass


def arrastar(hwnd, x0, y0, x1, y1, real=False):
    """Arrasta com o botão esquerdo de (x0, y0) até (x1, y1) dentro da janela (corpo no chão, flechas).
    real=True usa o mouse de verdade e devolve ele para onde estava: só com o jogo na frente."""
    if real:
        if not na_frente(hwnd):
            return False
        antes = wt.POINT()
        user32.GetCursorPos(ctypes.byref(antes))

        def ir(x, y):
            p = wt.POINT(int(x), int(y))
            user32.ClientToScreen(hwnd, ctypes.byref(p))
            user32.SetCursorPos(p.x, p.y)
            time.sleep(0.03)
        ir(x0, y0)
        user32.mouse_event(0x0002, 0, 0, 0, 0)
        try:
            for k in (0.3, 0.7, 1.0):
                ir(x0 + (x1 - x0) * k, y0 + (y1 - y0) * k)
        finally:
            user32.mouse_event(0x0004, 0, 0, 0, 0)
            user32.SetCursorPos(antes.x, antes.y)
        return True

    def lp(x, y):
        return ((int(y) & 0xFFFF) << 16) | (int(x) & 0xFFFF)
    ok = user32.PostMessageW(hwnd, WM_MOUSEMOVE, 0, lp(x0, y0))
    time.sleep(0.02)
    ok &= user32.PostMessageW(hwnd, WM_LBUTTONDOWN, MK_LBUTTON, lp(x0, y0))
    for k in (0.15, 0.5, 0.85, 1.0):  # vários passos: o jogo só entende como "arrastar" se o mouse andar
        time.sleep(0.03)
        ok &= user32.PostMessageW(hwnd, WM_MOUSEMOVE, MK_LBUTTON, lp(x0 + (x1 - x0) * k, y0 + (y1 - y0) * k))
    time.sleep(0.05)
    ok &= user32.PostMessageW(hwnd, WM_LBUTTONUP, 0, lp(x1, y1))
    return bool(ok)


def apertar_enter(hwnd):
    user32.PostMessageW(hwnd, WM_KEYDOWN, VK_RETURN, _lp_tecla(VK_RETURN, False))
    time.sleep(0.03)
    user32.PostMessageW(hwnd, WM_KEYUP, VK_RETURN, _lp_tecla(VK_RETURN, True))
