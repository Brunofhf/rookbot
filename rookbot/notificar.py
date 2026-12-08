"""Aviso no celular pelo Telegram (um bot do Telegram que só manda mensagem para você).

Como criar: no Telegram fale com @BotFather → /newbot → copie o token. Depois mande um "oi" para o
seu bot e clique em "Find chat ID" no Rookbot. O token fica só no seu computador.
"""

import io
import json
import threading
import urllib.parse
import urllib.request
import uuid

API = "https://api.telegram.org/bot{token}/{metodo}"


def _chamar(token, metodo, dados=None, arquivos=None, timeout=15):
    url = API.format(token=token.strip(), metodo=metodo)
    if arquivos:
        limite = uuid.uuid4().hex
        corpo = io.BytesIO()
        for k, v in (dados or {}).items():
            corpo.write(f'--{limite}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
        for k, (nome, conteudo, tipo) in arquivos.items():
            corpo.write(f'--{limite}\r\nContent-Disposition: form-data; name="{k}"; filename="{nome}"\r\n'
                        f"Content-Type: {tipo}\r\n\r\n".encode())
            corpo.write(conteudo)
            corpo.write(b"\r\n")
        corpo.write(f"--{limite}--\r\n".encode())
        req = urllib.request.Request(url, data=corpo.getvalue(),
                                     headers={"Content-Type": f"multipart/form-data; boundary={limite}"})
    else:
        req = urllib.request.Request(url, data=urllib.parse.urlencode(dados or {}).encode())
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def achar_chat(token):
    """Id da conversa de quem mandou mensagem para o bot por último, ou None."""
    r = _chamar(token, "getUpdates")
    for u in reversed(r.get("result", [])):
        msg = u.get("message") or u.get("edited_message")
        if msg and msg.get("chat", {}).get("id"):
            return str(msg["chat"]["id"])
    return None


def enviar(token, chat, texto, imagem=None):
    """Manda o texto (e uma imagem numpy RGB, se tiver). Devolve None se deu certo, ou o erro."""
    try:
        if imagem is not None:
            from PIL import Image
            buf = io.BytesIO()
            Image.fromarray(imagem).save(buf, "PNG")
            _chamar(token, "sendPhoto", {"chat_id": chat, "caption": texto},
                    {"photo": ("tela.png", buf.getvalue(), "image/png")})
        else:
            _chamar(token, "sendMessage", {"chat_id": chat, "text": texto})
        return None
    except Exception as e:  # sem internet, token errado...
        return str(e)


def enviar_depois(token, chat, texto, imagem=None, ao_terminar=None):
    """Manda sem travar o bot."""
    def ir():
        erro = enviar(token, chat, texto, imagem)
        if ao_terminar:
            ao_terminar(erro)
    threading.Thread(target=ir, daemon=True).start()
