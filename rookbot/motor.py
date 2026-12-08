"""O laço do bot: olha a tela umas 8 vezes por segundo e decide o que fazer."""

import os
import queue
import threading
import time

from . import cavebot, config, itens, mapa, notificar, texto, vision, win

PERIODO = 0.12


class Motor:
    def __init__(self):
        self.hwnd = None
        self.personagem = None
        self.cfg = config.carregar(None)
        self.ligado = False
        self.alarme = False
        self.alarme_desde = 0.0       # quando o !check apareceu (para contar os 2 minutos)
        self.aviso_celular = ""       # resultado do último aviso no Telegram
        self._sinal_antes = False
        self._vermelho_antes = None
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
        self._clique = None
        self._vistos = []             # (máscara do nome, nome do monstro ou None)
        self.desconhecidos = []       # máscaras de nomes que não são monstros (jogadores/NPCs)
        self.rec = texto.Reconhecedor(itens.CRIATURAS)
        self.mapa = mapa.Mapa()
        self.cave = cavebot.CaveBot(self)
        self.novidades_cave = False   # rota mudou (gravando)
        self._ocupado = False         # tem monstro para matar

    # --------------------------------------------------------- controle ---
    def escolher(self, hwnd, personagem):
        with self.trava:
            self.hwnd, self.personagem = hwnd, personagem
            self.cfg = config.carregar(personagem)
            # versões antigas guardavam jogadores sem nome: fora
            self.cfg["targeting"]["criaturas"] = [c for c in self.cfg["targeting"]["criaturas"]
                                                  if c.get("nome", "").strip()]
            self._vistos, self.desconhecidos = [], []
            self.rec = texto.Reconhecedor(itens.CRIATURAS)
            self.rec.adicionar([c["nome"] for c in self.cfg["targeting"]["criaturas"]])
            self._laranja_antes = None
            self._t.clear()
            self.achador = itens.Achador()
            self.cave.reiniciar()
            self.cave._pasta_lida = None
        self.novidades = True
        self.novidades_cave = True

    def salvar_rota_atual(self):
        cv = self.cfg["cavebot"]
        if cv.get("nome"):
            try:
                cavebot.salvar_rota(cv["nome"], self.rota_limpa())
            except OSError:
                pass
        self.salvar()

    def rota_limpa(self):
        return [{k: v for k, v in wp.items() if not k.startswith("_")} for wp in self.cfg["cavebot"]["rota"]]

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
        self._vermelho_antes = None

    def tempo_check(self):
        """Segundos que faltam dos 2 minutos do !check."""
        return max(0, int(120 - (time.monotonic() - self.alarme_desde))) if self.alarme else None

    def _disparar(self, img):
        self.alarme = True
        self.alarme_desde = time.monotonic()
        g = self.cfg["geral"]
        if g.get("telegram") and g.get("tg_token") and g.get("tg_chat"):
            jogo = vision._recorte(img, self.cfg["regioes"]["jogo"])
            self.aviso_celular = "enviando aviso…"

            def fim(erro):
                self.aviso_celular = f"Telegram: {erro}" if erro else "aviso enviado ao celular"
            notificar.enviar_depois(g["tg_token"], g["tg_chat"],
                                    f"⚠️ {self.personagem}: !check do Sistema Anti-Bot! Você tem 2 minutos.",
                                    None if jogo is None else jogo.copy(), fim)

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
            # respondeu o !check: apertou Enter com o jogo na frente
            enter = win.atalho_baixo("Enter")
            if enter and not antes.get("_enter") and self.alarme and self.hwnd and win.na_frente(self.hwnd) \
                    and time.monotonic() - self.alarme_desde > 3:
                self.ja_respondi()
            antes["_enter"] = enter
            if self.cfg["cavebot"].get("gravando"):
                try:
                    self.cave.vigiar_entradas()
                except Exception:
                    pass
            time.sleep(0.03)

    def _som(self):
        while not self.parar:
            if self.alarme:
                falta = self.tempo_check() or 0
                if falta <= 30:  # perto do fim: mais forte
                    win.bip(2200, 150)
                    win.bip(1400, 150)
                    time.sleep(0.05)
                else:
                    win.bip(1800, 250)
                    win.bip(1200, 250)
                    time.sleep(0.6 if falta < 90 else 1.0)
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

        # alarme do !check: a frase do Sistema Anti-Bot aparece no meio da tela (vermelha/laranja,
        # centrada no personagem) ou uma linha vermelha nova no chat. O bot só avisa; quem responde é você.
        sinal = vision.aviso_check(img, reg["jogo"])
        vermelho = vision.pixels_vermelhos(img, reg["chat"])
        novo_chat = self._vermelho_antes is not None and vermelho - self._vermelho_antes >= 25
        self._vermelho_antes = vermelho
        if cfg["geral"]["alarme"] and not self.alarme and ((sinal and not self._sinal_antes) or novo_chat):
            self._disparar(img)
        self._sinal_antes = sinal

        self.status = {"vida": vida, "mana": mana, "battle": len(battle),
                       "msg": "ALARME: responda o !check" if self.alarme else
                              ("Bot ligado" if self.ligado else "Bot desligado")}
        lig = cfg["ligado"]

        # CaveBot: posição pelo minimapa; o gravador funciona mesmo com o bot desligado
        cv = cfg["cavebot"]
        pos_antes = self.cave.pos
        pos = self.cave.atualizar_posicao(img)
        self.status["pos"] = pos
        if cv.get("gravando"):
            self.cave.gravar(pos)
        if not self.ligado:
            return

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
        self._ocupado = False
        if lig["targeting"] or lig["runes"]:
            self._ataque(img, battle, lig)

        # CaveBot: segue a rota (para enquanto tem monstro para matar)
        if lig.get("cavebot") and not cv.get("gravando"):
            self.cave.confirmar_andar(pos_antes, pos)
            ocupado = self._ocupado and cv.get("parar_atacar", True)
            self.cave.seguir(img, pos, ocupado)
            if self.cave.aviso:
                self.avisos["cavebot"] = self.cave.aviso
            else:
                self.avisos.pop("cavebot", None)
        else:
            self.avisos.pop("cavebot", None)

    # ------------------------------------------------------------ ataque ---
    def lista_mudou(self):
        """A pessoa mexeu na lista de criaturas: reavalia os nomes vistos."""
        with self.trava:
            self.rec.adicionar([c["nome"] for c in self.cfg["targeting"]["criaturas"]])
            self._vistos = []
            self.desconhecidos = []

    def criatura(self, nome):
        if not nome:
            return None
        for c in self.cfg["targeting"]["criaturas"]:
            if c["nome"].strip().lower() == nome:
                return c
        return None

    def _conhecer(self, img, entrada):
        """Nome do monstro (minúsculo) ou None se for jogador/NPC/desconhecido."""
        sig = vision.assinatura_nome(img, entrada["nome"])
        if sig is None:
            return None
        for m, nome in self._vistos:
            if vision.parecido(sig, m) >= 0.85:
                return nome
        nome = None
        for c in self.cfg["targeting"]["criaturas"]:
            m = config.texto_para_mascara(c.get("mascara"))
            if m is not None and vision.parecido(sig, m) >= 0.85:
                nome = c["nome"].strip().lower()
                break
        if nome is None:
            nome, _ = self.rec.reconhecer(sig)
        with self.trava:
            if nome:
                c = self.criatura(nome)
                if c is None:
                    self.cfg["targeting"]["criaturas"].append(
                        {"nome": nome.title(), "atacar": bool(self.cfg["targeting"]["todos"]),
                         "mascara": config.mascara_para_texto(sig)})
                elif not c.get("mascara"):
                    c["mascara"] = config.mascara_para_texto(sig)
                self.salvar()
            elif len(self.desconhecidos) < 40:
                self.desconhecidos.append(sig)
            self._vistos.append((sig, nome))
            del self._vistos[:-300]
        self.novidades = True
        return nome

    def _ataque(self, img, battle, lig):
        t = self.cfg["targeting"]
        cri = t["criaturas"]
        ids = [self._conhecer(img, e) for e in battle]
        atacando = any(vision.esta_atacando(img, e) for e in battle)
        assinatura = tuple(ids)
        self.status["monstros"] = sum(1 for i in ids if i)

        if atacando:
            self._ocupado = bool(lig["targeting"])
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
        alvos = [e for e, n in zip(battle, ids) if n and (self.criatura(n) or {}).get("atacar")]
        self._ocupado = bool(alvos)

        agora = time.monotonic()
        if self._clique:
            hora, sig_antes = self._clique
            if agora - hora < 1.5:
                return
            if sig_antes == assinatura:
                self.avisos["targeting"] = "Cliquei mas não vi o quadrado vermelho. Mande um print."
                return
            self._clique = None

        if t["prioridade"] == "Lowest health":
            alvos.sort(key=lambda e: e["vida"])
        if alvos:
            x, y = alvos[0]["clique"]
            win.clique(self.hwnd, x, y, trazer_para_frente=not t["clicar_atras"])
            self._clique = (agora, assinatura)
