"""A janelinha do bot (fica por cima do jogo, dá para arrastar e encolher)."""

import tkinter as tk
from tkinter import ttk, messagebox

from . import VERSAO, config, vision, win

FUNDO, CARTAO, TEXTO, APAGADO = "#1b1b1f", "#26262c", "#ececf0", "#9a9aa5"
VERDE, VERMELHO, LARANJA = "#2fbf55", "#d94040", "#ff8a1f"


class Janela:
    def __init__(self, motor):
        self.m = motor
        self.root = tk.Tk()
        self.root.title(f"Rookbot {VERSAO}")
        self.root.attributes("-topmost", True)
        self.root.configure(bg=FUNDO)
        self.root.resizable(False, False)
        self._estilo()
        self._salvar_id = None
        self._compacto = False
        self._fotos = []

        topo = tk.Frame(self.root, bg=FUNDO)
        topo.pack(fill="x", padx=6, pady=(6, 2))
        self.pers = ttk.Combobox(topo, state="readonly", width=16)
        self.pers.pack(side="left")
        self.pers.bind("<<ComboboxSelected>>", lambda e: self._escolher())
        ttk.Button(topo, text="↻", width=2, command=self._listar).pack(side="left", padx=2)
        self.bt_liga = tk.Button(topo, text="DESLIGADO", width=11, relief="flat", fg="white",
                                 bg=VERMELHO, activebackground=VERMELHO, font=("Segoe UI", 9, "bold"),
                                 command=self._alternar)
        self.bt_liga.pack(side="left", padx=4)
        ttk.Button(topo, text="–", width=2, command=self._encolher).pack(side="left")

        self.lb_status = tk.Label(self.root, text="", bg=FUNDO, fg=APAGADO, anchor="w",
                                  font=("Segoe UI", 8), wraplength=330, justify="left")
        self.lb_status.pack(fill="x", padx=8)
        self.alarme = tk.Frame(self.root, bg=LARANJA)
        tk.Label(self.alarme, text="!check: responda a pergunta no jogo", bg=LARANJA,
                 fg="black", font=("Segoe UI", 9, "bold")).pack(side="left", padx=6, pady=4)
        tk.Button(self.alarme, text="Já respondi", command=self.m.ja_respondi).pack(side="right", padx=6)

        self.abas = ttk.Notebook(self.root)
        self.abas.pack(fill="both", expand=True, padx=6, pady=6)
        self.aba = {}
        for nome in ("Cura", "Comida", "Magias", "Ataque", "Ajustes"):
            f = tk.Frame(self.abas, bg=CARTAO)
            self.abas.add(f, text=nome)
            self.aba[nome] = f

        self._listar()
        self._montar()
        self.root.after(200, self._atualizar)
        self.root.protocol("WM_DELETE_WINDOW", self._fechar)

    # ------------------------------------------------------------ visual ---
    def _estilo(self):
        s = ttk.Style(self.root)
        s.theme_use("clam")
        s.configure(".", background=CARTAO, foreground=TEXTO, fieldbackground="#33333b")
        s.configure("TNotebook", background=FUNDO, borderwidth=0)
        s.configure("TNotebook.Tab", background="#2c2c33", foreground=APAGADO, padding=(7, 3))
        s.map("TNotebook.Tab", background=[("selected", CARTAO)], foreground=[("selected", TEXTO)])
        s.configure("TCheckbutton", background=CARTAO, foreground=TEXTO)
        s.configure("TLabel", background=CARTAO, foreground=TEXTO)
        s.configure("TButton", padding=2)
        s.map("TCombobox", fieldbackground=[("readonly", "#33333b")], foreground=[("readonly", TEXTO)])

    def _lbl(self, pai, texto, **kw):
        return ttk.Label(pai, text=texto, **kw)

    # ------------------------------------------- ligar widgets ao config ---
    def _var(self, d, k, tipo=str):
        if tipo is bool:
            v = tk.BooleanVar(value=d[k])
        elif tipo is int:
            v = tk.StringVar(value=str(d[k]))
        else:
            v = tk.StringVar(value=d[k])

        def mudou(*_):
            try:
                val = v.get()
                if tipo is int:
                    val = int(float(val))
                d[k] = val
                self._salvar_depois()
            except (ValueError, tk.TclError):
                pass

        v.trace_add("write", mudou)
        return v

    def _check(self, pai, d, k, texto=""):
        return ttk.Checkbutton(pai, text=texto, variable=self._var(d, k, bool))

    def _numero(self, pai, d, k, largura=5):
        return ttk.Spinbox(pai, from_=0, to=100000, width=largura, textvariable=self._var(d, k, int))

    def _escolha(self, pai, d, k, opcoes, largura=9):
        return ttk.Combobox(pai, values=opcoes, state="readonly", width=largura,
                            textvariable=self._var(d, k))

    def _salvar_depois(self):
        if self._salvar_id:
            self.root.after_cancel(self._salvar_id)
        self._salvar_id = self.root.after(600, self.m.salvar)

    # ------------------------------------------------------------- abas ---
    def _montar(self):
        for f in self.aba.values():
            for w in f.winfo_children():
                w.destroy()
        cfg = self.m.cfg
        teclas = win.NOMES_TECLAS

        # Cura
        f = self.aba["Cura"]
        self._lbl(f, "Usa a tecla quando a barra ficar abaixo da %.\n"
                     "Coloque a potion/magia na barra de ações do jogo nessa tecla.",
                  foreground=APAGADO, wraplength=300).grid(row=0, column=0, columnspan=6, sticky="w", padx=4, pady=4)
        for c, t in enumerate(("", "Barra", "Abaixo %", "Tecla", "Espera ms")):
            self._lbl(f, t, foreground=APAGADO).grid(row=1, column=c, sticky="w", padx=2)
        for i, r in enumerate(cfg["cura"]):
            self._check(f, r, "ativo").grid(row=2 + i, column=0)
            self._escolha(f, r, "tipo", ["Vida", "Mana"], 5).grid(row=2 + i, column=1, padx=2, pady=2)
            self._numero(f, r, "abaixo", 4).grid(row=2 + i, column=2, padx=2)
            self._escolha(f, r, "tecla", teclas, 8).grid(row=2 + i, column=3, padx=2)
            self._numero(f, r, "espera_ms", 5).grid(row=2 + i, column=4, padx=2)

        # Comida
        f = self.aba["Comida"]
        c = cfg["comida"]
        self._check(f, c, "ativo", "Comer automaticamente").grid(row=0, column=0, columnspan=3, sticky="w", padx=4, pady=6)
        self._lbl(f, "Tecla da comida:").grid(row=1, column=0, sticky="w", padx=4)
        self._escolha(f, c, "tecla", teclas, 8).grid(row=1, column=1, sticky="w")
        self._lbl(f, "A cada (minutos):").grid(row=2, column=0, sticky="w", padx=4, pady=4)
        self._numero(f, c, "minutos", 4).grid(row=2, column=1, sticky="w")
        self._lbl(f, "Arraste a comida para a barra de ações do jogo, nessa tecla.\n"
                     "Ele também come assim que o bot é ligado.",
                  foreground=APAGADO, wraplength=300).grid(row=3, column=0, columnspan=3, sticky="w", padx=4, pady=6)

        # Magias
        f = self.aba["Magias"]
        self._lbl(f, "Treino / runas: solta a magia quando a mana passar do valor.",
                  foreground=APAGADO, wraplength=300).grid(row=0, column=0, columnspan=4, sticky="w", padx=4, pady=4)
        linha = 1
        for i, m in enumerate(cfg["magias"]):
            self._check(f, m, "ativo", f"Magia {i + 1}").grid(row=linha, column=0, sticky="w", padx=4, pady=(6, 0))
            self._escolha(f, m, "modo", ["Tecla", "Texto"], 6).grid(row=linha, column=1, sticky="w")
            self._escolha(f, m, "tecla", teclas, 8).grid(row=linha, column=2, sticky="w", padx=2)
            linha += 1
            self._lbl(f, "Texto:").grid(row=linha, column=0, sticky="e")
            ttk.Entry(f, width=22, textvariable=self._var(m, "texto")).grid(row=linha, column=1, columnspan=2, sticky="w")
            linha += 1
            self._lbl(f, "Mana acima de:").grid(row=linha, column=0, sticky="e")
            self._numero(f, m, "mana_acima", 5).grid(row=linha, column=1, sticky="w")
            self._escolha(f, m, "unidade", ["pontos", "%"], 6).grid(row=linha, column=2, sticky="w", padx=2)
            linha += 1
            self._lbl(f, "Mana máxima:").grid(row=linha, column=0, sticky="e")
            self._numero(f, m, "mana_max", 5).grid(row=linha, column=1, sticky="w")
            esp = tk.Frame(f, bg=CARTAO)
            esp.grid(row=linha, column=2, sticky="w", padx=2)
            self._lbl(esp, "espera s").pack(side="left")
            self._numero(esp, m, "espera_s", 3).pack(side="left")
            linha += 1
        self._lbl(f, "Mana máxima = o segundo número da barra (ex.: 44/175 → 175).\n"
                     "Texto: digita a magia no chat (o jogo precisa estar com Chat On).",
                  foreground=APAGADO, wraplength=300).grid(row=linha, column=0, columnspan=4, sticky="w", padx=4, pady=6)

        # Ataque
        f = self.aba["Ataque"]
        a = cfg["ataque"]
        self._check(f, a, "ativo", "Atacar monstros da Battle List").grid(row=0, column=0, columnspan=3, sticky="w", padx=4, pady=(6, 0))
        self._check(f, a, "runa_ativa", "Usar runa no alvo:").grid(row=1, column=0, sticky="w", padx=4)
        self._escolha(f, a, "tecla_runa", teclas, 8).grid(row=1, column=1, sticky="w")
        self._numero(f, a, "runa_ms", 5).grid(row=1, column=2, sticky="w", padx=2)
        self._check(f, a, "clicar_atras", "Clicar com o jogo atrás de outra janela").grid(row=2, column=0, columnspan=3, sticky="w", padx=4)
        self._lbl(f, "Monstros que o bot já viu (marque Ignorar para não atacar):",
                  foreground=APAGADO, wraplength=300).grid(row=3, column=0, columnspan=3, sticky="w", padx=4, pady=(6, 2))
        self.lista_monstros = tk.Frame(f, bg=CARTAO)
        self.lista_monstros.grid(row=4, column=0, columnspan=3, sticky="we", padx=4)
        self._desenhar_monstros()
        self._lbl(f, "Na runa: coloque a runa na barra de ações com 'usar no alvo'.",
                  foreground=APAGADO, wraplength=300).grid(row=5, column=0, columnspan=3, sticky="w", padx=4, pady=6)

        # Ajustes
        f = self.aba["Ajustes"]
        g = cfg["geral"]
        self._lbl(f, "Tecla liga/desliga:").grid(row=0, column=0, sticky="w", padx=4, pady=6)
        self._escolha(f, g, "tecla_liga", teclas, 10).grid(row=0, column=1, sticky="w")
        self._check(f, g, "alarme", "Alarme do !check (mensagem laranja no chat)").grid(row=1, column=0, columnspan=2, sticky="w", padx=4)
        ttk.Button(f, text="Testar som", command=lambda: win.bip(1800, 300)).grid(row=2, column=0, sticky="w", padx=4, pady=4)
        ttk.Button(f, text="Ajustar posições", command=self._posicoes).grid(row=3, column=0, sticky="w", padx=4, pady=4)
        ttk.Button(f, text="Salvar print para o Claude", command=self._print).grid(row=4, column=0, columnspan=2, sticky="w", padx=4, pady=4)
        self._lbl(f, f"Configurações ficam em:\n{config.PASTA}", foreground=APAGADO,
                  wraplength=300).grid(row=5, column=0, columnspan=2, sticky="w", padx=4, pady=6)

    def _desenhar_monstros(self):
        from PIL import Image, ImageTk
        f = self.lista_monstros
        for w in f.winfo_children():
            w.destroy()
        self._fotos = []
        monstros = self.m.cfg["ataque"]["monstros"]
        if not monstros:
            self._lbl(f, "(nenhum ainda: chegue perto de monstros com o bot ligado)",
                      foreground=APAGADO).pack(anchor="w")
            return
        for i, mon in enumerate(monstros):
            linha = tk.Frame(f, bg=CARTAO)
            linha.pack(fill="x", pady=1)
            mk = config.texto_para_mascara(mon["mascara"])
            img = Image.fromarray((mk * 255).astype("uint8"))
            img = img.resize((img.width * 2, img.height * 2), Image.NEAREST)
            foto = ImageTk.PhotoImage(img)
            self._fotos.append(foto)
            tk.Label(linha, image=foto, bg="#000000", width=130, anchor="w").pack(side="left")
            ttk.Entry(linha, width=10, textvariable=self._var(mon, "nome")).pack(side="left", padx=3)
            self._check(linha, mon, "ignorar", "Ignorar").pack(side="left")
            ttk.Button(linha, text="x", width=2, command=lambda i=i: self._apagar_monstro(i)).pack(side="left", padx=2)

    def _apagar_monstro(self, i):
        with self.m.trava:
            del self.m.cfg["ataque"]["monstros"][i]
            del self.m._mascaras[i]
        self.m.salvar()
        self._desenhar_monstros()

    # ----------------------------------------------------------- ações ---
    def _listar(self):
        self._janelas = win.janelas_tibia()
        nomes = [n for _, n in self._janelas]
        self.pers["values"] = nomes
        if nomes and self.pers.get() not in nomes:
            self.pers.set(nomes[0])
            self._escolher()

    def _escolher(self):
        nome = self.pers.get()
        for h, n in self._janelas:
            if n == nome:
                self.m.escolher(h, n)
                self.root.title(f"Rookbot · {n}")
                self._montar()
                return

    def _alternar(self):
        self.m.alternar()

    def _encolher(self):
        self._compacto = not self._compacto
        if self._compacto:
            self.abas.pack_forget()
        else:
            self.abas.pack(fill="both", expand=True, padx=6, pady=6)

    def _print(self):
        nome = self.m.salvar_print()
        if nome:
            messagebox.showinfo("Rookbot", f"Print salvo em:\n{nome}")
        else:
            messagebox.showwarning("Rookbot", "Ainda não consegui ver o jogo.")

    def _posicoes(self):
        if self.m.ultima_img is None:
            messagebox.showwarning("Rookbot", "Ainda não consegui ver o jogo.")
            return
        Posicoes(self.root, self.m)

    def _atualizar(self):
        st = self.m.status
        if self.m.ligado:
            self.bt_liga.config(text="LIGADO", bg=VERDE, activebackground=VERDE)
        else:
            self.bt_liga.config(text="DESLIGADO", bg=VERMELHO, activebackground=VERMELHO)
        partes = []
        if st.get("vida") is not None:
            partes.append(f"Vida {st['vida']:.0f}%  Mana {st['mana']:.0f}%  Battle {st['battle']}")
        partes.append(st.get("msg", ""))
        if st.get("aviso"):
            partes.append(st["aviso"])
        self.lb_status.config(text=" · ".join(p for p in partes if p))
        if self.m.alarme:
            self.alarme.pack(fill="x", padx=6, pady=2, after=self.lb_status)
        else:
            self.alarme.pack_forget()
        if self.m.novidades:
            self.m.novidades = False
            self._desenhar_monstros()
        self.root.after(250, self._atualizar)

    def _fechar(self):
        self.m.salvar()
        self.m.parar = True
        self.root.destroy()

    def rodar(self):
        self.root.mainloop()


class Posicoes:
    """Mostra o print do jogo e deixa arrastar um retângulo para cada parte."""
    CORES = {"vida": "#ff4040", "mana": "#4080ff", "battle": "#40ff70", "chat": "#ff9a20"}
    NOMES = {"vida": "Barra de vida", "mana": "Barra de mana", "battle": "Battle List", "chat": "Chat (alarme)"}

    def __init__(self, pai, motor):
        from PIL import Image, ImageTk
        self.m = motor
        self.img = motor.ultima_img
        h, w = self.img.shape[:2]
        self.esc = min(1.0, 1100 / w, 650 / h)
        self.top = tk.Toplevel(pai)
        self.top.title("Ajustar posições")
        self.top.attributes("-topmost", True)
        barra = tk.Frame(self.top)
        barra.pack(fill="x")
        self.qual = tk.StringVar(value="vida")
        for k, n in self.NOMES.items():
            tk.Radiobutton(barra, text=n, value=k, variable=self.qual, fg=self.CORES[k]).pack(side="left")
        tk.Button(barra, text="Voltar ao padrão", command=self._padrao).pack(side="right")
        self.info = tk.Label(self.top, anchor="w")
        self.info.pack(fill="x")
        pil = Image.fromarray(self.img).resize((int(w * self.esc), int(h * self.esc)))
        self.foto = ImageTk.PhotoImage(pil)
        self.cv = tk.Canvas(self.top, width=pil.width, height=pil.height, highlightthickness=0)
        self.cv.pack()
        self.cv.create_image(0, 0, image=self.foto, anchor="nw")
        tk.Label(self.top, text="Escolha a parte acima e arraste um retângulo em volta dela no print.").pack()
        self.cv.bind("<ButtonPress-1>", self._ini)
        self.cv.bind("<B1-Motion>", self._mov)
        self.cv.bind("<ButtonRelease-1>", self._fim)
        self._p0 = None
        self._desenhar()

    def _desenhar(self):
        self.cv.delete("ret")
        e = self.esc
        for k, r in self.m.cfg["regioes"].items():
            self.cv.create_rectangle(r[0] * e, r[1] * e, r[2] * e, r[3] * e,
                                     outline=self.CORES[k], width=2, tags="ret")
        reg = self.m.cfg["regioes"]
        vida = vision.porcentagem_barra(self.img, reg["vida"])
        mana = vision.porcentagem_barra(self.img, reg["mana"])
        n = len(vision.entradas_battle(self.img, reg["battle"]))
        self.info.config(text=f"Lendo agora: vida {vida}% · mana {mana}% · {n} criatura(s) na Battle List")

    def _ini(self, ev):
        self._p0 = (ev.x, ev.y)

    def _mov(self, ev):
        if self._p0:
            self.cv.delete("novo")
            self.cv.create_rectangle(*self._p0, ev.x, ev.y, outline="white", dash=(3, 2), tags="novo")

    def _fim(self, ev):
        if not self._p0:
            return
        x0, y0 = self._p0
        self._p0 = None
        self.cv.delete("novo")
        e = self.esc
        r = [int(min(x0, ev.x) / e), int(min(y0, ev.y) / e), int(max(x0, ev.x) / e), int(max(y0, ev.y) / e)]
        if r[2] - r[0] < 4 or r[3] - r[1] < 2:
            return
        self.m.cfg["regioes"][self.qual.get()] = r
        self.m.salvar()
        self._desenhar()

    def _padrao(self):
        self.m.cfg["regioes"] = dict(config.PADRAO["regioes"])
        self.m.salvar()
        self._desenhar()
