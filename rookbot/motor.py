"""O laço do bot: olha a tela umas 8 vezes por segundo e decide o que fazer."""

import os
import queue
import threading
import time

from . import config, itens, texto, vision, win

PERIODO = 0.12


class Motor:
    def __init__(self):
        self.hwnd = None
        self.personagem = None
        self.cfg = config.carregar(None)
        self.ligado = False
        self.alarme = False
        self.parar = False
        self.status = {"msg": "Escolha o personagem."}
        self.avisos = {}              # módulo -> aviso (ex.: item não achado na barra)
        self.ultima_img = None
        self.trava = threading.Lock()
        self.achador = itens.Achador()
        self.pedidos = queue.Queue()  # atalhos apertados: a janela liga/desliga o módulo
        self.novidades = False        # lista de criaturas mudou
        self._t = {}
        self._laranja_antes = None
        self._mascaras = []
        self._clique = None
        self._fonte, self._fonte_pares = None, -1

    # --------------------------------------------------------- controle ---
    def escolher(self, hwnd, personagem):
        with self.trava:
            self.hwnd, self.personagem = hwnd, personagem
            self.cfg = config.carregar(personagem)
            self._mascaras = [config.texto_para_mascara(c.get("mascara"))
                              for c in self.cfg["targeting"]["criaturas"]]
            self._laranja_antes = None
            self._t.clear()
            self.achador = itens.Achador()
        self.novidades = True

    def salvar(self):
        if self.personagem:
            config.salvar(self.personagem, self.cfg)

    def alternar(self):
        self.ligado = not self.ligado
        self._t.pop("food", None)  # come logo ao ligar
        win.bip(1500 if self.ligado else 700, 120)

    def ja_respondi(self):
        self.alarme = False
        self._laranja_antes = None

    def modulo_ligado(self, mod):
        return bool(self.cfg["ligado"].get(mod))

    def iniciar(self):
        for alvo in (self._laco, self._teclas, self._som):
            threading.Thread(target=alvo, daemon=True).start()

    def salvar_print(self):
        img = self.ultima_img
        if img is None:
            return None
        from PIL import Image
        pasta = os.path.join(config.PASTA, "prints")
        os.makedirs(pasta, exist_ok=True)
        nome = os.path.join(pasta, time.strftime("print_%Y%m%d_%H%M%S.png"))
        Image.fromarray(img).save(nome)
        return nome

    # ----------------------------------------------------------- linhas ---
    def _teclas(self):
        antes = {}
        while not self.parar:
            for mod, nome in list(self.cfg["atalhos"].items()):
                baixo = win.atalho_baixo(nome)
                if baixo and not antes.get(mod):
                    if mod == "bot":
                        if self.alarme:
                            self.ja_respondi()
                        else:
                            self.alternar()
                    else:
                        self.pedidos.put(mod)
                antes[mod] = baixo
            time.sleep(0.03)

    def _som(self):
        while not self.parar:
            if self.alarme:
                win.bip(1800, 250)
                win.bip(1200, 250)
                time.sleep(0.3)
            else:
                time.sleep(0.2)

    def _laco(self):
        while not self.parar:
            t0 = time.perf_counter()
            try:
                self._passo()
            except Exception as e:  # nunca deixa o bot morrer por um erro bobo
                self.status = {"msg": f"Erro: {e!r}"}
            time.sleep(max(0.0, PERIODO - (time.perf_counter() - t0)))

    def _pronto(self, chave, segundos, marcar=True):
        agora = time.monotonic()
        if agora - self._t.get(chave, -1e9) >= segundos:
            if marcar:
                self._t[chave] = agora
            return True
        return False

    # ----------------------------------------------------------- ações ---
    def usar(self, img, acao, modulo):
        """Faz a ação. Devolve True se conseguiu."""
        hwnd = self.hwnd
        if acao["tipo"] == "item":
            pos = self.achador.achar(img, acao["item"], self.cfg["regioes"].get("barra"))
            if not pos:
                self.avisos[modulo] = f"Não achei '{acao['item']}' na barra de ações"
                return False
            self.avisos.pop(modulo, None)
            win.clique(hwnd, *pos, trazer_para_frente=not self.cfg["targeting"]["clicar_atras"])
            return True
        if acao["tipo"] == "magia":
            if acao["texto"].strip():
                win.escrever(hwnd, acao["texto"].strip())
                return True
            return False
        return win.tecla(hwnd, acao["tecla"])

    @staticmethod
    def _compara(valor, op, alvo):
        return valor <= alvo if op == "<=" else valor >= alvo

    # ------------------------------------------------------------- passo ---
    def _passo(self):
        hwnd = self.hwnd
        if not hwnd or not win.existe(hwnd):
            self.status = {"msg": "Jogo não encontrado. Escolha o personagem."}
            time.sleep(0.4)
            return
        img = win.capturar(hwnd)
        if img is None:
            self.status = {"msg": "Jogo minimizado: o bot não enxerga."}
            time.sleep(0.4)
            return
        self.ultima_img = img
        cfg = self.cfg
        reg = cfg["regioes"]
        vida = vision.porcentagem_barra(img, reg["vida"])
        mana = vision.porcentagem_barra(img, reg["mana"])
        battle = vision.entradas_battle(img, reg["battle"])

        # alarme do !check: texto laranja novo no chat
        laranja = vision.pixels_laranja(img, reg["chat"])
        if self._laranja_antes is not None and laranja - self._laranja_antes >= 15 \
                and cfg["geral"]["alarme"] and not self.alarme:
            self.alarme = True
        self._laranja_antes = laranja

        self.status = {"vida": vida, "mana": mana, "battle": len(battle),
                       "msg": "ALARME: responda o !check" if self.alarme else
                              ("Bot ligado" if self.ligado else "Bot desligado")}
        if not self.ligado:
            return
        lig = cfg["ligado"]

        # Healing (continua mesmo com o alarme tocando, para não morrer)
        if lig["healing"]:
            feito = set()
            for i, r in enumerate(cfg["healing"]):
                valor = vida if r["cond"] == "HP" else mana
                if not r["ativo"] or valor is None or r["cond"] in feito:
                    continue
                if self._compara(valor, r["op"], r["valor"]) and self._pronto(f"heal{i}", r["espera_ms"] / 1000, False):
                    if self.usar(img, r["acao"], "healing"):
                        self._t[f"heal{i}"] = time.monotonic()
                        feito.add(r["cond"])  # uma cura por barra a cada volta

        # Food
        f = cfg["food"]
        if lig["food"] and self._pronto("food", f["minutos"] * 60, False):
            for r in f["regras"]:
                if r["ativo"] and self.usar(img, r["acao"], "food"):
                    self._t["food"] = time.monotonic()
                    break

        if self.alarme:
            return  # com o alarme tocando, só cura e comida

        # Spells (treino / runas no maker)
        s = cfg["spells"]
        if lig["spells"] and mana is not None:
            for i, r in enumerate(s["regras"]):
                if not r["ativo"]:
                    continue
                valor = mana if r["unidade"] == "%" else mana * s["mana_max"] / 100.0
                if self._compara(valor, r["op"], r["valor"]) and self._pronto(f"spell{i}", r["espera_ms"] / 1000, False):
                    if self.usar(img, r["acao"], "spells"):
                        self._t[f"spell{i}"] = time.monotonic()
                        break

        # Targeting + Runes
        if lig["targeting"] or lig["runes"]:
            self._ataque(img, battle, lig)

    # ------------------------------------------------------------ ataque ---
    def _conhecer(self, img, entrada):
        sig = vision.assinatura_nome(img, entrada["nome"])
        if sig is None:
            return None
        for i, m in enumerate(self._mascaras):
            if m is not None and vision.parecido(sig, m) >= 0.85:
                return i
        cri = self.cfg["targeting"]["criaturas"]
        digitados = {c["nome"].strip(): i for i, c in enumerate(cri)
                     if self._mascaras[i] is None and c["nome"].strip()}
        pares = [(c["nome"].strip(), self._mascaras[i]) for i, c in enumerate(cri)
                 if c["nome"].strip() and self._mascaras[i] is not None]
        if len(pares) != self._fonte_pares:
            self._fonte_pares = len(pares)
            self._fonte = texto.calibrar(pares)
        conhecidos = [n for n, _ in pares if n not in digitados]
        nome, _ = texto.melhor_nome(sig, list(digitados) + conhecidos, self._fonte) if digitados else (None, 0)
        if nome not in digitados:
            nome = None
        with self.trava:
            if nome:
                i = digitados[nome]
                cri[i]["mascara"] = config.mascara_para_texto(sig)
                self._mascaras[i] = sig
            else:
                cri.append({"nome": "", "atacar": bool(self.cfg["targeting"]["todos"]),
                            "mascara": config.mascara_para_texto(sig)})
                self._mascaras.append(sig)
                i = len(cri) - 1
        self.novidades = True
        self.salvar()
        return i

    def _ataque(self, img, battle, lig):
        t = self.cfg["targeting"]
        cri = t["criaturas"]
        ids = [self._conhecer(img, e) for e in battle]
        atacando = any(vision.esta_atacando(img, e) for e in battle)
        assinatura = tuple(ids)

        if atacando:
            self.avisos.pop("targeting", None)
            self._clique = None
            if lig["runes"]:
                for i, r in enumerate(self.cfg["runes"]["regras"]):
                    if r["ativo"] and self._pronto(f"rune{i}", r["espera_ms"] / 1000, False):
                        if self.usar(img, r["acao"], "runes"):
                            self._t[f"rune{i}"] = time.monotonic()
                        break
            return
        if not lig["targeting"]:
            return

        agora = time.monotonic()
        if self._clique:
            hora, sig_antes = self._clique
            if agora - hora < 1.5:
                return
            if sig_antes == assinatura:
                self.avisos["targeting"] = "Cliquei mas não vi o quadrado vermelho. Mande um print."
                return
            self._clique = None

        alvos = [e for e, i in zip(battle, ids) if i is not None and i < len(cri) and cri[i]["atacar"]]
        if t["prioridade"] == "Lowest health":
            alvos.sort(key=lambda e: e["vida"])
        if alvos:
            x, y = alvos[0]["clique"]
            win.clique(self.hwnd, x, y, trazer_para_frente=not t["clicar_atras"])
            self._clique = (agora, assinatura)
