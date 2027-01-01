"""O laço do bot: olha a tela umas 8 vezes por segundo e decide o que fazer."""

import os
import queue
import threading
import time

from . import canto, cavebot, config, distancia, itens, mapa, notificar, registro, texto, vision, win

PERIODO = 0.12


def _onde(e):
    """Arquivo e linha do erro, para o histórico."""
    tb = e.__traceback__
    while tb and tb.tb_next:
        tb = tb.tb_next
    return f"({os.path.basename(tb.tb_frame.f_code.co_filename)}:{tb.tb_lineno})" if tb else ""


class Motor:
    todos = []                        # um motor por personagem, todos rodando juntos

    def __init__(self):
        Motor.todos.append(self)
        self.visivel = True           # é o personagem mostrado na janela do bot
        self.hwnd = None
        self.personagem = None
        self.cfg = config.carregar(None)
        self.ligado = False
        self.alarme = False
        self.alarme_desde = 0.0       # quando o !check apareceu (para contar os 2 minutos)
        self.aviso_celular = ""       # resultado do último aviso no Telegram
        self._check_antes = None      # (linhas vermelhas, linhas brancas) "Sistema Anti" na última olhada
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
        self.registro = registro.Registro(self)
        self.longe = distancia.Distancia(self)
        self.canto = canto.Canto(self)
        self._teimoso = None          # (quem, menor vida, desde quando): monstro que não perde vida
        self._desisti = None          # (nome, vida, até quando): o CaveBot segue sem ele
        self.cave = cavebot.CaveBot(self)
        self.mapa.dica = self.cave.dica_andar
        self.novidades_cave = False   # rota mudou (gravando)
        self._ocupado = False         # tem monstro para matar
        self._lugar_food = None       # onde está o "Food" da janela Skills
        self._comendo = None          # comendo até encher
        self._casts = {}              # regra -> intervalos vistos (para o modo minimizado)
        self.info_regras = {}         # id da regra -> "pronta" / "em 42 s" / "mana 40 < 60" (coluna Now)
        self._conferir = {}           # chave -> (hora do uso, item): confere se a barra escureceu
        self._lento = 0.0             # tempo da última volta do laço
        self._avisado = {}            # alarme extra -> hora do último aviso (não repete a cada volta)
        self.alerta = ""              # último alarme extra (aparece na janela)
        self._atacava = False         # estava atacando na volta anterior (para o loot)
        self._fim_luta = -1e9         # quando o último alvo morreu (o CaveBot espera o loot)
        self._tinha_jogo = False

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
            self._lugar_food = self._comendo = None
            self._casts = {}
            self.info_regras = {}
            self._conferir = {}
            self.achador = itens.Achador()
            self.cave.reiniciar()
            self.cave._pasta_lida = None
        self.novidades = True
        self.novidades_cave = True

    def trocar_janela(self, hwnd):
        """O jogo foi reaberto: mesmo personagem, janela nova."""
        with self.trava:
            self.hwnd = hwnd
            self.cave._pasta_lida = None

    def dono_das_teclas(self):
        """Atalhos valem para o personagem cujo jogo está na frente; senão, o mostrado no bot."""
        vivos = [m for m in Motor.todos if not m.parar and m.hwnd]
        for m in vivos:
            if win.na_frente(m.hwnd):
                return m is self
        return self.visivel or len(vivos) <= 1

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
        ligados = [config.NOMES_MODULOS[k] for k in config.MODULOS if self.modulo_ligado(k)]
        self.registro.anotar("Bot LIGADO: " + (", ".join(ligados) or "nada") if self.ligado else "Bot DESLIGADO")
        win.bip(1500 if self.ligado else 700, 120)

    def ja_respondi(self):
        self.alarme = False
        self._laranja_antes = None

    def tempo_check(self):
        """Segundos que faltam dos 2 minutos do !check."""
        return max(0, int(120 - (time.monotonic() - self.alarme_desde))) if self.alarme else None

    def _disparar(self, img):
        self.alarme = True
        self.alarme_desde = time.monotonic()
        self.registro.anotar("ALARME: !check do servidor")
        g = self.cfg["geral"]
        if g.get("telegram") and g.get("tg_token") and g.get("tg_chat"):
            jogo = vision._recorte(img, self.cfg["regioes"]["jogo"])
            self.aviso_celular = "enviando aviso…"

            def fim(erro):
                self.aviso_celular = f"Telegram: {erro}" if erro else "aviso enviado ao celular"
            notificar.enviar_depois(g["tg_token"], g["tg_chat"],
                                    f"⚠️ {self.personagem}: !check do Sistema Anti-Bot! Você tem 2 minutos.",
                                    None if jogo is None else jogo.copy(), fim)

    def avisar(self, chave, texto, img=None, repetir=300):
        """Alarme extra (jogador na tela, vida baixa, CaveBot travado, jogo fechado): bipe + Telegram.
        Não repete o mesmo antes de `repetir` segundos."""
        agora = time.monotonic()
        if agora - self._avisado.get(chave, -1e9) < repetir:
            return
        self._avisado[chave] = agora
        self.alerta = f"{time.strftime('%H:%M')} {texto}"
        self.registro.anotar("ALARME: " + texto)

        def som():
            for _ in range(3):
                win.bip(1700, 180)
                win.bip(1100, 180)
        threading.Thread(target=som, daemon=True).start()
        g = self.cfg["geral"]
        if g.get("telegram") and g.get("tg_token") and g.get("tg_chat"):
            jogo = vision._recorte(img, self.cfg["regioes"]["jogo"]) if img is not None else None
            notificar.enviar_depois(g["tg_token"], g["tg_chat"], f"⚠️ {self.personagem}: {texto}",
                                    None if jogo is None else jogo.copy())

    def _seguir_battle(self, img, reg):
        """A Battle List muda de lugar quando o jogo abre outra janela no painel (Player Guide, Quest Tracker...).
        Confere o título "Battle List" onde ele deveria estar; se sumiu, procura na tela (no máx. a cada 5 s)
        e move a região, mantendo largura e altura."""
        if "battle" in self.avisos and time.monotonic() - self._t.get("aviso_battle", 0) > 15:
            self.avisos.pop("battle", None)
        b = reg["battle"]
        perto = [b[0] - 10, b[1] - 22, b[0] + 120, b[1] + 6]  # onde o título fica (22 px à direita, 8 acima)
        if vision.achar_rotulo(img, "Battle List", perto):
            return
        if not self._pronto("achar_battle", 5.0):
            return
        r = vision.achar_rotulo(img, "Battle List")
        if not r:
            return
        x0, y0 = r[0] - 22, r[1] + 8
        if (x0, y0) != (b[0], b[1]):
            reg["battle"] = [x0, y0, x0 + b[2] - b[0], min(img.shape[0] - 1, y0 + b[3] - b[1])]
            self.salvar()
            self.avisos["battle"] = "A Battle List mudou de lugar: achei e segui."
            self._t["aviso_battle"] = time.monotonic()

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
            dono = self.dono_das_teclas()
            for mod, nome in list(self.cfg["atalhos"].items()):
                baixo = win.atalho_baixo(nome)
                if baixo and not antes.get(mod) and dono:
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
                self.registro.anotar(f"Erro no bot: {e!r} {_onde(e)}", 60)
            self._lento = time.perf_counter() - t0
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
            estado, pos = self.achador.estado(img, acao["item"], self.cfg["regioes"].get("barra"))
            if not pos:
                self.avisos[modulo] = f"Não achei '{acao['item']}' na barra de ações"
                return False
            self.avisos.pop(modulo, None)
            if estado == "espera":  # escurecido na barra (cooldown): clicar agora só dá "exhausted"
                return False
            win.clique(hwnd, *pos, trazer_para_frente=not self.cfg["targeting"]["clicar_atras"])
            return True
        if acao["tipo"] == "magia":
            if acao["texto"].strip():
                win.escrever(hwnd, acao["texto"].strip())
                return True
            return False
        return win.tecla(hwnd, acao["tecla"])

    def _usar_cego(self, acao):
        """Ação sem enxergar a tela: item no último lugar onde foi visto na barra."""
        if acao["tipo"] == "item":
            pos = self.achador.onde.get(acao["item"])
            if not pos:
                return False
            win.clique(self.hwnd, pos[0] + 16, pos[1] + 16, trazer_para_frente=False)
            return True
        return self.usar(None, acao, "spells")

    def _regra_pronta(self, chave, r, img=None):
        """Delay da regra já passou? Se a ação é item da barra, também tem que estar sem cooldown.
        Atualiza a coluna Now."""
        falta = r["espera_ms"] / 1000 - (time.monotonic() - self._t.get(chave, -1e9))
        if falta > 0:
            self.info_regras[id(r)] = f"em {falta:.0f} s" if falta >= 1 else "já já"
            return False
        a = r["acao"]
        if img is not None and a["tipo"] == "item":
            estado, pos = self.achador.estado(img, a["item"], self.cfg["regioes"].get("barra"))
            if estado == "espera":
                self.info_regras[id(r)] = "cooldown na barra"
                return False
            if pos is None:
                self.info_regras[id(r)] = "não achei na barra"
                return False
        self.info_regras[id(r)] = "pronta"
        return True

    def _usou(self, chave, r):
        """Marca o uso; se for item, confere em 1 s se a barra escureceu (senão tenta de novo)."""
        agora = time.monotonic()
        self._t[chave] = agora
        if r["acao"]["tipo"] == "item":
            self._conferir[chave] = (agora, r["acao"]["item"])

    def _conferir_usos(self, img):
        """Item clicado que não entrou em cooldown em ~1,2 s: o clique não pegou → libera tentar de novo."""
        agora = time.monotonic()
        for chave, (hora, item) in list(self._conferir.items()):
            estado, _ = self.achador.estado(img, item, self.cfg["regioes"].get("barra"), so_lugar=True)
            if estado == "espera":
                del self._conferir[chave]
            elif agora - hora > 1.2:
                del self._conferir[chave]
                if estado == "pronto":
                    self._t.pop(chave, None)

    def _intervalo_magia(self, i):
        """Segundos entre uma magia e outra: o campo da tela, ou o aprendido com o jogo visível."""
        fixo = self.cfg["spells"].get("minimizado_seg") or 0
        if fixo > 0:
            return fixo
        hist = sorted(self._casts.get(id(i), []))
        return hist[len(hist) // 2] if len(hist) >= 2 else None

    def _minimizado(self):
        """Modo minimizado (maker): sem enxergar, só magia por tempo e comida a cada N minutos.
        Cura, ataque e CaveBot ficam parados (precisam ver a tela)."""
        lig, partes = self.cfg["ligado"], []
        if lig["spells"]:
            for i, r in enumerate(self.cfg["spells"]["regras"]):
                if not r["ativo"]:
                    continue
                seg = self._intervalo_magia(r)
                if seg is None:
                    partes.append("magia: falta aprender o tempo (deixe o jogo visível uns minutos "
                                  "ou preencha 'Minimized: every X s')")
                    break
                if self._pronto(f"spell{id(r)}", seg, False) and self._usar_cego(r["acao"]):
                    self._t[f"spell{id(r)}"] = time.monotonic()
                partes.append(f"magia a cada {int(seg)} s")
                break
        if lig["food"]:
            f = self.cfg["food"]
            if self._pronto("food", f["minutos"] * 60, False):
                for r in f["regras"]:
                    if r["ativo"] and self._usar_cego(r["acao"]):
                        self._t["food"] = time.monotonic()
                        break
            partes.append(f"comida a cada {f['minutos']} min")
        self.status = {"msg": "Jogo minimizado (às cegas): " + (", ".join(partes) or "nada a fazer")
                              + ". Cura/ataque/CaveBot parados."}

    @staticmethod
    def _compara(valor, op, alvo):
        return valor <= alvo if op == "<=" else valor >= alvo

    # ------------------------------------------------------------- passo ---
    def _passo(self):
        hwnd = self.hwnd
        if not hwnd or not win.existe(hwnd):
            if self._tinha_jogo and self.ligado and self.cfg["geral"].get("al_jogo", True):
                self.avisar("jogo", "o jogo fechou (ou caiu).", repetir=3600)
            self._tinha_jogo = False
            self.status = {"msg": "Jogo não encontrado. Escolha o personagem."}
            time.sleep(0.4)
            return
        img = win.capturar(hwnd)
        if img is None:
            if self.ligado:
                self._minimizado()
            else:
                self.status = {"msg": "Jogo minimizado: o bot não enxerga."}
            time.sleep(0.4)
            return
        self.ultima_img = img
        self._tinha_jogo = True
        cfg = self.cfg
        reg = cfg["regioes"]
        vida = vision.porcentagem_barra(img, reg["vida"])
        mana = vision.porcentagem_barra(img, reg["mana"])
        self._seguir_battle(img, reg)
        battle = vision.entradas_battle(img, reg["battle"])

        # alarme do !check: só quando aparece uma frase VERMELHA nova que começa com "Sistema Anti"
        # (letra a letra, na fonte do jogo) no chat ou na tela. A frase BRANCA "Sistema Anti-Bot:
        # verificação concluída" desliga o alarme. O bot só avisa; quem responde é você.
        verm, branco = vision.check(img, reg)
        if self._check_antes is not None:
            if cfg["geral"]["alarme"] and not self.alarme and verm > self._check_antes[0]:
                self._disparar(img)
            elif self.alarme and branco > self._check_antes[1]:
                self.ja_respondi()
        self._check_antes = (verm, branco)

        # números escritos nas barras ("148/180"): mana em pontos de verdade e Max mana sozinho
        lida = vision.ler_barra(img, reg["mana"])
        mana_pts = lida[0] if lida else None
        if lida and cfg["spells"].get("mana_max") != lida[1]:
            cfg["spells"]["mana_max"] = lida[1]
            self.salvar()
        self._conferir_usos(img)
        # a posição antiga fica até a nova sair: a janela lê isto no meio da volta (mostrava "posição: ?")
        self.status = {"pos": self.status.get("pos"), "vida": vida, "mana": mana, "battle": len(battle), "mana_pts": mana_pts,
                       "msg": "ALARME: responda o !check" if self.alarme else
                              ("Bot ligado" if self.ligado else "Bot desligado")}
        lig = cfg["ligado"]

        # CaveBot: posição pelo minimapa; o gravador funciona mesmo com o bot desligado
        cv = cfg["cavebot"]
        pos_antes = self.cave.pos
        precisa = cv.get("gravando") or self.ligado and (
            lig.get("cavebot") or lig.get("distancia") or lig.get("targeting") and cfg["targeting"].get("encostar"))
        if precisa or self._pronto("pos_tela", 1.0):  # sem CaveBot: só para mostrar, 1x por segundo
            pos = self.cave.atualizar_posicao(img)
        else:
            pos = self.cave.pos
        self.status["pos"] = pos
        self.status["laco"] = self._lento
        self.cave.ver_mana(mana_pts)
        if cv.get("gravando"):
            self.cave.gravar(pos)
            if pos is None:
                self.avisos["cavebot"] = "Gravador parado: " + self.cave.aviso
            else:
                self.avisos.pop("cavebot", None)
        elif not (lig.get("cavebot") and self.ligado):
            self.avisos.pop("cavebot", None)
        if not self.ligado:
            return

        g = cfg["geral"]
        if vida is not None and g.get("al_vida") and vida < int(g["al_vida"]):
            self.avisar("vida", f"vida baixa ({vida}%)!", img, repetir=60)

        # Healing (continua mesmo com o alarme tocando, para não morrer)
        if lig["healing"]:
            feito = set()
            for i, r in enumerate(cfg["healing"]):
                valor = vida if r["cond"] == "HP" else mana
                if not r["ativo"] or valor is None or r["cond"] in feito:
                    continue
                k = f"heal{id(r)}"
                if not self._compara(valor, r["op"], r["valor"]):
                    self.info_regras[id(r)] = f"{r['cond']} {valor}%"
                elif self._regra_pronta(k, r, img) and self.usar(img, r["acao"], "healing"):
                    self._usou(k, r)
                    feito.add(r["cond"])  # uma cura por barra a cada volta

        # Food
        if lig["food"]:
            self._comida(img, cfg["food"])

        if self.alarme:
            return  # com o alarme tocando, só cura e comida

        # Spells (treino / runas no maker)
        s = cfg["spells"]
        if lig["spells"] and mana is not None:
            usou = False
            for r in s["regras"]:
                if not r["ativo"]:
                    continue
                if r["unidade"] == "%":
                    valor = mana
                else:  # pontos: o número da barra; se não der para ler, pela porcentagem
                    valor = mana_pts if mana_pts is not None else mana * s["mana_max"] / 100.0
                k = f"spell{id(r)}"
                if not self._compara(valor, r["op"], r["valor"]):
                    self.info_regras[id(r)] = f"mana {valor:.0f}{'%' if r['unidade'] == '%' else ''}"
                    continue
                if usou:  # uma magia por volta; as outras esperam a próxima
                    continue
                if self._regra_pronta(k, r, img) and self.usar(img, r["acao"], "spells"):
                    agora = time.monotonic()
                    antes = self._t.get(k)
                    if antes and agora - antes < 900:  # aprende o tempo entre magias (modo minimizado)
                        h = self._casts.setdefault(id(r), [])
                        h.append(agora - antes)
                        del h[:-15]
                    self._usou(k, r)
                    usou = True

        # Targeting + Runes
        self._ocupado = False
        if lig["targeting"] or lig["runes"]:
            self._ataque(img, battle, lig)
        if lig.get("distancia"):
            self.longe.passo(img, battle)

        agora = time.monotonic()
        # CaveBot: segue a rota (para enquanto tem monstro para matar e espera o loot)
        if lig.get("cavebot") and not cv.get("gravando"):
            self.cave.confirmar_andar(pos_antes, pos)
            # para enquanto tem monstro para matar e mais 1 s para o loot automático do jogo
            ocupado = bool(cv.get("parar_atacar", True)) and (self._ocupado or agora - self._fim_luta < 1.0)
            self.cave.seguir(img, pos, ocupado)
            parado = self.cave.parado_ha()
            if g.get("al_parado", True) and not self._atacava and parado > 120:
                self.avisar("parado", f"CaveBot parado há {int(parado // 60)} min "
                                      f"(em {pos[0]}, {pos[1]}, {pos[2]})." if pos else
                            "CaveBot sem saber onde está há 2 min.", img, repetir=600)
            if self.cave.aviso:
                self.avisos["cavebot"] = self.cave.aviso
            else:
                self.avisos.pop("cavebot", None)

    # ------------------------------------------------------------ comida ---
    def _comer(self, img, f):
        for r in f["regras"]:
            if r["ativo"] and self.usar(img, r["acao"], "food"):
                return True
        return False

    def _comida(self, img, f):
        """'When hungry': lê o 'Food mm:ss' da janela Skills; em 00:00 come até o tempo parar de subir.
        'Every N min' (ou se não achar a janela Skills): come a cada N minutos."""
        agora = time.monotonic()
        seg = None
        if f.get("modo", "When hungry") == "When hungry":
            if self._lugar_food is None and self._pronto("achar_food", 5):
                self._lugar_food = vision.achar_rotulo(img, "Food")
            seg = vision.tempo_comida(img, self._lugar_food)
            if seg is None:
                self._lugar_food = None
        self.status["food"] = seg
        if seg is None:
            self._comendo = None
            if f.get("modo", "When hungry") == "When hungry":
                self.avisos["food"] = "Não vejo 'Food' na janela Skills: comendo a cada %d min" % f["minutos"]
            if self._pronto("food", f["minutos"] * 60, False) and self._comer(img, f):
                self._t["food"] = agora
            return
        self.avisos.pop("food", None)
        st = self._comendo
        if st is None:
            if seg > 0:
                return
            st = self._comendo = {"antes": seg, "hora": -1e9, "vezes": 0}
        if agora - st["hora"] < 1.6:
            return
        if (st["vezes"] > 0 and seg <= st["antes"]) or st["vezes"] >= 25:
            self._comendo = None  # o tempo não subiu: está cheio
            return
        if self._comer(img, f):
            st.update(antes=seg, hora=agora, vezes=st["vezes"] + 1)
        else:
            self._comendo = None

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

    # ---------------------------------------------------- modo de ataque ---
    def modo_de(self, nome):
        """Chase / Stand / Keep distance / Client (o bot não mexe) para essa criatura."""
        t = self.cfg["targeting"]
        c = self.criatura(nome) or {}
        m = c.get("modo") or "Default"
        if m == "Default" and self.cfg["ligado"].get("distancia"):
            return "Keep distance"
        return t.get("modo", "Client") if m == "Default" else m

    def _modo_ataque(self, img, modo):
        t = self.cfg["targeting"]
        if modo == "Client":
            return
        quer = "Chase" if modo == "Chase" else "Stand"
        tecla = t.get("tecla_chase" if quer == "Chase" else "tecla_stand", "Nenhum")
        agora = time.monotonic()
        # aperta a tecla do modo no cliente quando muda (e de novo a cada 30 s, caso alguém mexa no cliente)
        if tecla not in ("", "Nenhum") and (getattr(self, "_modo_cli", None) != quer
                                             or agora - getattr(self, "_modo_t", 0) > 30):
            win.tecla(self.hwnd, tecla)
            self._modo_cli, self._modo_t = quer, agora
        if modo == "Keep distance":
            d = self.cfg["distancia"]
            self.longe.manter(img, int(d.get("minima", 3) or 3), int(d.get("maxima", 6) or 6))

    def _na_tela(self, img):
        """Criaturas na tela do jogo pela barrinha de vida: [(distância, vida%)] da mais perto para a mais longe."""
        jogo = self.cfg["regioes"].get("jogo")
        if not jogo:
            return []
        bs = [(max(abs(dx), abs(dy)), v) for dx, dy, v in vision.barras_na_tela(img, jogo) if (dx, dy) != (0, 0)]
        return sorted(bs)

    def _mais_perto(self, img, alvos, nomes=None):
        """Põe na frente o alvo da Battle List que é a criatura mais perto na tela.
        Liga as duas pela vida (a barrinha da tela e a da Battle List mostram a mesma %); empate = ordem da lista
        (deixe a Battle List do jogo ordenada por distância)."""
        tela = self._na_tela(img)
        for dist, vida in tela:
            casa = min(alvos, key=lambda e: abs(e["vida"] - vida))
            if abs(casa["vida"] - vida) <= 12:
                return [casa] + [e for e in alvos if e is not casa]
        return alvos

    def _trocar_para_perto(self, img, battle, ids, alvo_atual):
        """Nearest: atacando um longe (3+ sqm) e tem um colado em você (1 sqm)? Troca para o colado."""
        jogo = self.cfg["regioes"].get("jogo")
        if not jogo or not self._pronto("troca_perto", 3.0, marcar=False):
            return
        alvo = vision.alvo_na_tela(img, jogo)
        if alvo is None or max(abs(alvo[0]), abs(alvo[1])) < 3:
            return
        colados = [v for d, v in self._na_tela(img) if d <= 1]
        if not colados:
            return
        outros = [e for e, n in zip(battle, ids) if n and e is not alvo_atual and (self.criatura(n) or {}).get("atacar")]
        for vida in colados:
            casa = min(outros, key=lambda e: abs(e["vida"] - vida), default=None)
            if casa is not None and abs(casa["vida"] - vida) <= 12:
                self._t["troca_perto"] = time.monotonic()
                x, y = casa["clique"]
                win.clique(self.hwnd, x, y, trazer_para_frente=not self.cfg["targeting"]["clicar_atras"])
                return

    def _eh_desistido(self, nome, vida):
        d = self._desisti
        return bool(d) and d[0] == nome and abs(d[1] - vida) <= 3

    def _vigiar_teimoso(self, img, battle, ids, lig):
        """Monstro que não dá para alcançar (atrás da parede, em outro buraco): se a vida do alvo não cai por
        N segundos, o CaveBot segue a rota sem ele. Devolve True enquanto está desistindo."""
        agora = time.monotonic()
        limite = int(self.cfg["cavebot"].get("desistir_s", 20) or 0)
        if not limite or not (lig.get("cavebot") and lig.get("targeting")):
            self._teimoso = self._desisti = None
            return False
        alvo = next(((n, e["vida"]) for e, n in zip(battle, ids) if vision.esta_atacando(img, e)), None)
        if alvo is None:  # tem monstro na lista, mas o ataque nem começa
            alvo = next(((n, e["vida"]) for e, n in zip(battle, ids)
                         if n and (self.criatura(n) or {}).get("atacar") and not self._eh_desistido(n, e["vida"])), None)
        if self._desisti:
            d = self._desisti
            if agora > d[2] or (alvo and alvo[0] == d[0] and alvo[1] < d[1] - 3):
                self._desisti = None  # passou o tempo, ou começou a apanhar
        if alvo is None:
            self._teimoso = None
            return self._desisti is not None
        t = self._teimoso
        if t is None or t[0] != alvo[0] or alvo[1] < t[1] or alvo[1] > t[1] + 25:
            self._teimoso = (alvo[0], alvo[1], agora)
        elif agora - t[2] > limite and not self._desisti:
            self._desisti = (alvo[0], alvo[1], agora + 15)
            self._teimoso = None
            nome = (alvo[0] or "monstro").title()
            self.registro.anotar(f"Desisti de {nome} ({alvo[1]}% de vida): não perde vida há {limite} s")
        return self._desisti is not None

    def _ataque(self, img, battle, lig):
        t = self.cfg["targeting"]
        cri = t["criaturas"]
        ids = [self._conhecer(img, e) for e in battle]
        atacando = any(vision.esta_atacando(img, e) for e in battle)
        if self._atacava and not atacando:  # o alvo morreu (ou saiu): pausa curta para o loot do jogo
            self._fim_luta = time.monotonic()
        self._atacava = atacando
        jog = sum(1 for e, n in zip(battle, ids) if n is None and vision.assinatura_nome(img, e["nome"]) is not None)
        if jog and self.cfg["geral"].get("al_jogador"):
            self.avisar("jogador", f"{jog} jogador(es)/desconhecido(s) na Battle List.", img, repetir=180)
        assinatura = tuple(ids)
        self.status["monstros"] = sum(1 for i in ids if i)
        desisti = self._vigiar_teimoso(img, battle, ids, lig)

        if lig["runes"] and not atacando:
            for r in self.cfg["runes"]["regras"]:
                if r["ativo"]:
                    self.info_regras[id(r)] = "sem alvo"
        if atacando:
            self._ocupado = bool(lig["targeting"]) and not desisti
            self.avisos.pop("targeting", None)
            self._clique = None
            self._falhas = 0
            if lig["targeting"]:
                atual = next((e for e in battle if vision.esta_atacando(img, e)), None)
                alvo = next((n for e, n in zip(battle, ids) if e is atual), None)
                modo = self.modo_de(alvo)
                if t.get("encostar") and modo != "Keep distance":
                    self.canto.passo(img, len(battle))
                    if self.canto.ativo and modo == "Chase" and t.get("tecla_stand", "Nenhum") in win.TECLAS:
                        modo = "Stand"  # no canto: não sai correndo atrás de quem está longe
                self._modo_ataque(img, modo)
                if t["prioridade"] == "Nearest" and len(battle) > 1:
                    self._trocar_para_perto(img, battle, ids, atual)
            if lig["runes"]:
                # a barra é o relógio: usa assim que a runa sai do cooldown (Delay = tempo mínimo)
                for r in self.cfg["runes"]["regras"]:
                    if not r["ativo"]:
                        continue
                    k = f"rune{id(r)}"
                    if self._regra_pronta(k, r, img) and self.usar(img, r["acao"], "runes"):
                        self._usou(k, r)
                    break
            return
        if not lig["targeting"]:
            self.avisos.pop("targeting", None)
            return
        alvos = [e for e, n in zip(battle, ids) if n and (self.criatura(n) or {}).get("atacar")
                 and not (desisti and self._eh_desistido(n, e["vida"]))]
        self._ocupado = bool(alvos)

        agora = time.monotonic()
        if self._clique:
            hora, sig_antes = self._clique
            if agora - hora < 1.5:
                return
            if sig_antes == assinatura and agora - hora < 2.5:
                return
            if sig_antes == assinatura:  # o clique não pegou: tenta de novo (a cada ~2,5 s)
                self._falhas = getattr(self, "_falhas", 0) + 1
                if self._falhas >= 3:
                    self.avisos["targeting"] = "Cliquei 3x e não vi o quadrado vermelho na Battle List."
            else:
                self._falhas = 0
            self._clique = None

        if t["prioridade"] == "Lowest health":
            alvos.sort(key=lambda e: e["vida"])
        elif t["prioridade"] == "Nearest" and len(alvos) > 1:
            alvos = self._mais_perto(img, alvos, dict((id(e), n) for e, n in zip(battle, ids)))
        if alvos:
            x, y = alvos[0]["clique"]
            win.clique(self.hwnd, x, y, trazer_para_frente=not t["clicar_atras"])
            self._clique = (agora, assinatura)
