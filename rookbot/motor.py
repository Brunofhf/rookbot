"""O laço do bot: olha a tela umas 8 vezes por segundo e decide o que apertar."""

import os
import queue
import threading
import time

from . import config, texto, vision, win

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
        self.ultima_img = None
        self.trava = threading.Lock()
        self._t = {}                  # quando cada coisa foi feita pela última vez
        self._laranja_antes = None
        self._mascaras = []           # cache das máscaras dos monstros conhecidos
        self._clique = None           # (hora, assinatura da battle no clique)
        self._fonte, self._fonte_pares = None, -1
        self._aviso_ataque = ""
        self.novidades = False        # a lista de monstros mudou (para a janela redesenhar)
        self.pedidos = queue.Queue()  # atalhos apertados: a janela liga/desliga o módulo

    # --------------------------------------------------------- controle ---
    def escolher(self, hwnd, personagem):
        with self.trava:
            self.hwnd, self.personagem = hwnd, personagem
            self.cfg = config.carregar(personagem)
            self._mascaras = [config.texto_para_mascara(m.get("mascara"))
                              for m in self.cfg["ataque"]["monstros"]]
            self._laranja_antes = None
            self._t.clear()
        self.novidades = True

    def salvar(self):
        if self.personagem:
            config.salvar(self.personagem, self.cfg)

    def alternar(self):
        self.ligado = not self.ligado
        self._t.pop("comida", None)   # come logo ao ligar
        win.bip(1500 if self.ligado else 700, 120)

    def ja_respondi(self):
        self.alarme = False
        self._laranja_antes = None

    def iniciar(self):
        threading.Thread(target=self._laco, daemon=True).start()
        threading.Thread(target=self._teclas, daemon=True).start()
        threading.Thread(target=self._som, daemon=True).start()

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
                    if mod == "geral":
                        if self.alarme:
                            self.ja_respondi()
                        else:
                            self.alternar()
                    else:
                        self.pedidos.put(mod)
                antes[mod] = baixo
            time.sleep(0.03)

    def modulo_ligado(self, mod):
        sec, chave = config.MODULOS[mod]
        return bool(self.cfg[sec][chave])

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
                self.status["msg"] = f"Erro: {e!r}"
            time.sleep(max(0.0, PERIODO - (time.perf_counter() - t0)))

    def _pronto(self, chave, segundos):
        agora = time.monotonic()
        if agora - self._t.get(chave, -1e9) >= segundos:
            self._t[chave] = agora
            return True
        return False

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

        # ---- alarme do !check: texto laranja novo no chat
        laranja = vision.pixels_laranja(img, reg["chat"])
        if self._laranja_antes is not None and laranja - self._laranja_antes >= 15 \
                and cfg["geral"]["alarme"] and not self.alarme:
            self.alarme = True
        self._laranja_antes = laranja

        self.status = {"vida": vida, "mana": mana, "battle": len(battle),
                       "msg": "ALARME: responda o !check" if self.alarme else
                              ("Ligado" if self.ligado else "Desligado"),
                       "aviso": self._aviso_ataque}
        if not self.ligado:
            return

        # ---- cura (continua mesmo com o alarme tocando, para não morrer)
        for tipo, valor in (("Vida", vida), ("Mana", mana)):
            if valor is None or not cfg["modulos"]["cura"]:
                continue
            regras = [(i, r) for i, r in enumerate(cfg["cura"]) if r["ativo"] and r["tipo"] == tipo]
            for i, r in sorted(regras, key=lambda x: x[1]["abaixo"]):
                if valor < r["abaixo"] and self._pronto(f"cura{i}", r["espera_ms"] / 1000):
                    win.tecla(hwnd, r["tecla"])
                    break

        # ---- comida
        c = cfg["comida"]
        if c["ativo"] and self._pronto("comida", c["minutos"] * 60):
            win.tecla(hwnd, c["tecla"])

        if self.alarme:
            return  # com o alarme tocando, só cura e comida

        # ---- magias / runas (treino)
        for i, m in enumerate(cfg["magias"]):
            if not cfg["modulos"]["magias"] or not m["ativo"] or mana is None:
                continue
            atual = mana if m["unidade"] == "%" else mana * m["mana_max"] / 100.0
            if atual >= m["mana_acima"] and self._pronto(f"magia{i}", m["espera_s"]):
                if m["modo"] == "Texto" and m["texto"].strip():
                    win.escrever(hwnd, m["texto"].strip())
                else:
                    win.tecla(hwnd, m["tecla"])

        # ---- ataque
        a = cfg["ataque"]
        if a["ativo"] or a["runa_ativa"]:
            self._ataque(hwnd, img, battle, a)

    def _conhecer(self, img, entrada):
        """Índice do monstro na lista (aprende monstros novos sozinho)."""
        sig = vision.assinatura_nome(img, entrada["nome"])
        if sig is None:
            return None
        for i, m in enumerate(self._mascaras):
            if m is not None and vision.parecido(sig, m) >= 0.85:
                return i
        monstros = self.cfg["ataque"]["monstros"]
        # nomes digitados que o bot ainda não viu na tela
        digitados = {m["nome"].strip(): i for i, m in enumerate(monstros)
                     if self._mascaras[i] is None and m["nome"].strip()}
        # nomes que o bot já viu e sabe escrever ensinam qual é a fonte do jogo
        pares = [(m["nome"].strip(), self._mascaras[i]) for i, m in enumerate(monstros)
                 if m["nome"].strip() and self._mascaras[i] is not None]
        if len(pares) != self._fonte_pares:
            self._fonte_pares = len(pares)
            self._fonte = texto.calibrar(pares)
        # Os outros nomes conhecidos entram na disputa: se a tela parece mais com
        # um deles, não é o nome digitado.
        conhecidos = [n for n, _ in pares if n not in digitados]
        nome, _ = texto.melhor_nome(sig, list(digitados) + conhecidos, self._fonte)
        if nome not in digitados:
            nome = None
        with self.trava:
            if nome:
                i = digitados[nome]
                monstros[i]["mascara"] = config.mascara_para_texto(sig)
                self._mascaras[i] = sig
            else:
                so_lista = self.cfg["ataque"]["quem"] != "Todos menos os ignorados"
                monstros.append({"nome": "", "ignorar": so_lista,
                                 "mascara": config.mascara_para_texto(sig)})
                self._mascaras.append(sig)
                i = len(monstros) - 1
        self.novidades = True
        self.salvar()
        return i

    def _ataque(self, hwnd, img, battle, a):
        monstros = a["monstros"]
        ids = [self._conhecer(img, e) for e in battle]
        atacando = any(vision.esta_atacando(img, e) for e in battle)
        assinatura = tuple(ids)

        if atacando:
            self._aviso_ataque = ""
            if self._clique:
                self._clique = None
            if a["runa_ativa"] and self._pronto("runa", a["runa_ms"] / 1000):
                win.tecla(hwnd, a["tecla_runa"])
            return
        if not a["ativo"]:
            return

        agora = time.monotonic()
        if self._clique:
            hora, sig_antes = self._clique
            if agora - hora < 1.5:
                return  # dá tempo do quadrado vermelho aparecer
            if sig_antes == assinatura:
                # Cliquei e não vi o quadrado vermelho. Clicar de novo poderia
                # DESLIGAR o ataque, então espera a Battle List mudar.
                self._aviso_ataque = "Não vi o quadrado vermelho do ataque. Mande um print para o Claude."
                return
            self._clique = None

        alvos = [e for e, i in zip(battle, ids)
                 if i is not None and i < len(monstros) and not monstros[i]["ignorar"]]
        if a["prioridade"] == "Menor vida":
            alvos.sort(key=lambda e: e["vida"])  # sort estável: empate fica na ordem da lista
        for e in alvos:
            x, y = e["clique"]
            win.clique(hwnd, x, y, trazer_para_frente=not a["clicar_atras"])
            self._clique = (agora, assinatura)
            break
