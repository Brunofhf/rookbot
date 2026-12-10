"""A janela do bot, no estilo do Tibia: menu de botões à esquerda e um painel por parte."""

import tkinter as tk
from tkinter import ttk, messagebox

from . import VERSAO, atualizar, config, itens, vision, win

from . import estilo
from .estilo import Botao

# Cores do cliente do Tibia
PEDRA = estilo.FUNDO
PEDRA_ESC = estilo.FUNDO_ESC
LISTA = estilo.CAMPO
BOTAO = "#5a5a5a"
BOTAO_ATIVO = "#707070"
TEXTO = estilo.TEXTO
APAGADO = estilo.APAGADO
VERDE, VERMELHO, LARANJA = estilo.VERDE, estilo.VERMELHO, estilo.LARANJA
F = ("Verdana", 8, "bold")
F_PEQ = ("Verdana", 7)
F_TIT = ("Verdana", 10, "bold")

SECOES = [("healing", "Healing", "health potion"), ("food", "Food", "ham"),
          ("spells", "Spells", "spellbook"), ("runes", "Runes", "blank rune"),
          ("targeting", "Targeting", "sword"), ("cavebot", "CaveBot", "map"),
          ("settings", "Settings", "backpack")]

KEYSYM = {"Prior": "Page Up", "Next": "Page Down", "Scroll_Lock": "Scroll Lock"}
KEYSYM.update({f"KP_{i}": f"Num {i}" for i in range(10)})
KEYSYM.update({"KP_Insert": "Num 0", "KP_End": "Num 1", "KP_Down": "Num 2", "KP_Next": "Num 3",
               "KP_Left": "Num 4", "KP_Begin": "Num 5", "KP_Right": "Num 6", "KP_Home": "Num 7",
               "KP_Up": "Num 8", "KP_Prior": "Num 9"})


def botao(pai, texto, cmd, largura=None, altura=22, **_):
    """Botão de pedra do Tibia; 'largura' em letras (mínimo)."""
    return Botao(pai, texto, cmd, minimo=(largura or 0) * 7 + 14, altura=altura)


def rotulo(pai, texto, cor=TEXTO, fonte=F, **kw):
    lb = tk.Label(pai, text=texto, bg=kw.pop("bg", PEDRA), fg=cor, font=fonte, **kw)
    if kw.get("justify") == "left" and "wraplength" not in kw:  # texto longo: quebra na largura que tiver
        lb.config(anchor="w")
        lb.bind("<Configure>", lambda e: lb.config(wraplength=max(60, e.width - 4)))
    return lb


def painel(pai, **kw):
    """Moldura afundada, como as listas do Tibia: borda escura em cima/esquerda, clara embaixo/direita."""
    fora = tk.Frame(pai, bg="#5c5c5c", **kw)
    dentro = tk.Frame(fora, bg=LISTA, highlightthickness=1, highlightbackground="#111111",
                      highlightcolor="#111111")
    dentro.pack(fill="both", expand=True, padx=(0, 1), pady=(0, 1))
    fora.dentro = dentro
    return fora


MODOS = ["Default", "Client", "Chase", "Stand", "Keep distance"]


class SetKey(Botao):
    """Botão 'Set Key': clique e aperte a tecla desejada (Esc = nenhuma)."""

    def __init__(self, pai, dic, chave, ao_mudar=None):
        super().__init__(pai, "Set Key", largura=92)
        self.config(command=self._esperar)
        self.dic, self.chave, self.ao_mudar = dic, chave, ao_mudar
        self._mostrar()

    def _mostrar(self):
        v = self.dic.get(self.chave, "Nenhum")
        self.config(text="Set Key" if v in ("", "Nenhum") else v, fg=TEXTO)

    def _esperar(self):
        self.config(text="press a key…", fg=LARANJA)
        top = self.winfo_toplevel()
        self._id = top.bind("<KeyPress>", self._tecla)
        self.focus_set()

    def _tecla(self, ev):
        self.winfo_toplevel().unbind("<KeyPress>", self._id)
        ks = ev.keysym
        if ks in ("Escape", "BackSpace"):
            nome = "Nenhum"
        else:
            base = KEYSYM.get(ks, ks if ks in win.TECLAS or ks.startswith("F") else None)
            if ks in ("Insert", "Delete", "Home", "End", "Pause"):
                base = ks
            if not base or ks in ("Shift_L", "Shift_R", "Control_L", "Control_R"):
                self._mostrar()
                return "break"
            pref = ("Ctrl+" if ev.state & 0x4 else "") + ("Shift+" if ev.state & 0x1 else "")
            nome = pref + base
            if nome not in win.ATALHOS:
                nome = base if base in win.ATALHOS else "Nenhum"
        self.dic[self.chave] = nome
        self._mostrar()
        if self.ao_mudar:
            self.ao_mudar()
        return "break"


class Janela:
    def __init__(self, motor):
        self.m = motor
        self.motores = {}             # personagem -> Motor (todos rodam ao mesmo tempo)
        self._alarmado = None
        self.root = tk.Tk()
        self.root.title(f"Rookbot {VERSAO}")
        self.root.attributes("-topmost", True)
        self.root.configure(bg=PEDRA)
        self.root.resizable(True, True)
        self.root.minsize(190, 50)
        try:  # sem minimizar/maximizar: só puxar as bordas
            self.root.attributes("-toolwindow", True)
        except tk.TclError:
            pass
        self.root.geometry(self._geometria_salva() or "520x560")
        estilo.definir_escala(self.root)
        self._estilo()
        self._fotos = {}
        self._salvar_id = None
        self._compacto = False
        self._vm = {}
        self._secao = "healing"

        # ---- topo: liga/desliga, personagem, o que está ligado
        topo = tk.Frame(self.root, bg=PEDRA)
        topo.pack(fill="x", padx=5, pady=(5, 0))
        botao(topo, "–", self._encolher, altura=20).pack(side="right")  # primeiro, para nunca sumir
        self.bt_liga = Botao(topo, "OFF", lambda: self.m.alternar(), largura=46, altura=20, cor=VERMELHO)
        self.bt_liga.pack(side="left")
        self.pers = ttk.Combobox(topo, state="readonly", width=13, style="T.TCombobox", font=F)
        self.pers.pack(side="left", padx=(5, 0))
        self.pers.bind("<<ComboboxSelected>>", lambda e: self._escolher())
        botao(topo, "↻", self._listar, altura=20).pack(side="left", padx=(3, 0))

        self.lb_status = rotulo(self.root, "", VERDE, F_PEQ, anchor="w", justify="left", wraplength=540)
        self.lb_status.pack(fill="x", padx=7, pady=(3, 0))
        self.alarme = tk.Frame(self.root, bg=LARANJA)
        self.lb_alarme = rotulo(self.alarme, "", "black", F, bg=LARANJA)
        self.lb_alarme.pack(side="left", padx=6, pady=4)
        botao(self.alarme, "Já respondi", lambda: (self._alarmado or self.m).ja_respondi()).pack(side="right", padx=6, pady=3)
        tk.Frame(self.root, bg="#2a2a2a", height=1).pack(fill="x", padx=5, pady=(4, 0))
        tk.Frame(self.root, bg="#5a5a5a", height=1).pack(fill="x", padx=5)

        # ---- corpo: menu + painel
        self.corpo = tk.Frame(self.root, bg=PEDRA)
        self.corpo.pack(fill="both", expand=True, padx=5, pady=5)
        menu = tk.Frame(self.corpo, bg=PEDRA)
        menu.pack(side="left", fill="y")
        self.bt_secao = {}
        for chave, nome, icone in SECOES:
            b = Botao(menu, nome, lambda c=chave: self._mostrar(c), largura=118, altura=28,
                      icone=self._icone_pil(icone, 20), alinhar="left")
            b.pack(pady=(0, 2))
            self.bt_secao[chave] = b
        rotulo(menu, f"Rookbot\n{VERSAO}", APAGADO, F_PEQ).pack(side="bottom", pady=4)
        self.menu, self.lb_versao = menu, menu.winfo_children()[-1]
        self.area = tk.Frame(self.corpo, bg=PEDRA)
        self.area.pack(side="left", fill="both", expand=True, padx=(5, 0))
        self._estreito = None
        self.root.bind("<Configure>", self._redimensionou)

        self._listar()
        self._mostrar("healing")
        self.root.after(4000, self._listar_sempre)
        self.root.after(200, self._atualizar)
        atualizar.limpar_antigo()
        self.root.after(15000, atualizar.limpar_antigo)  # o .exe velho pode ainda estar fechando
        self.atu = atualizar.Atualizador()
        self.root.after(3000, self._ver_atualizacao)
        self.root.protocol("WM_DELETE_WINDOW", self._fechar)

    # ------------------------------------------------------ tamanho livre ---
    _ARQ_GEO = property(lambda self: __import__("os").path.join(config.PASTA, "_janela.txt"))

    def _geometria_salva(self):
        try:
            with open(self._ARQ_GEO, encoding="utf-8") as f:
                g = f.read().strip()
            return g or None
        except OSError:
            return None

    def _guardar_geometria(self):
        if self._compacto:
            return
        self.root.update_idletasks()
        try:
            __import__("os").makedirs(config.PASTA, exist_ok=True)
            with open(self._ARQ_GEO, "w", encoding="utf-8") as f:
                f.write(self.root.geometry())
        except OSError:
            pass

    def _redimensionou(self, ev):
        if ev.widget is not self.root:
            return
        self.lb_status.config(wraplength=max(150, ev.width - 20))
        estreito = ev.width < 470
        if estreito != self._estreito:  # janela estreita: menu só com ícones
            self._estreito = estreito
            for chave, nome, _ in SECOES:
                self.bt_secao[chave].config(text="" if estreito else nome, largura=34 if estreito else 118)
            if estreito:
                self.lb_versao.pack_forget()
            else:
                self.lb_versao.pack(side="bottom", pady=4)

    # ----------------------------------------------------------- visual ---
    def _estilo(self):
        s = ttk.Style(self.root)
        s.theme_use("clam")
        escuro, borda = "#1e1e1e", "#111111"
        s.configure(".", background=PEDRA, foreground=TEXTO, font=F, bordercolor=borda,
                    lightcolor=PEDRA, darkcolor=PEDRA, troughcolor=LISTA, focuscolor=PEDRA)
        s.configure("T.Treeview", background=LISTA, fieldbackground=LISTA, foreground=TEXTO,
                    rowheight=estilo.px(36), font=F, borderwidth=0, relief="flat")
        s.layout("T.Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
        s.map("T.Treeview", background=[("selected", "#555555")], foreground=[("selected", "white")])
        s.configure("T.Treeview.Heading", background="#3e3e3e", foreground=TEXTO, font=F, relief="raised",
                    borderwidth=1, lightcolor="#6a6a6a", darkcolor="#262626", padding=(4, 2))
        s.map("T.Treeview.Heading", background=[("active", "#4a4a4a")])
        for nome in ("T.TCombobox", "T.TSpinbox", "T.TEntry"):
            s.configure(nome, fieldbackground=escuro, background="#555555", foreground=TEXTO,
                        arrowcolor=TEXTO, bordercolor=borda, lightcolor=escuro, darkcolor=escuro,
                        insertcolor=TEXTO, selectbackground="#555555", selectforeground="white",
                        padding=(3, 1), arrowsize=estilo.px(12))
            s.map(nome, fieldbackground=[("readonly", escuro)], foreground=[("readonly", TEXTO)],
                  background=[("active", "#666666")], lightcolor=[("focus", escuro)])
        s.configure("T.TCheckbutton", background=PEDRA, foreground=TEXTO, font=F, indicatorbackground=escuro,
                    indicatorforeground=VERDE, indicatorrelief="sunken", indicatormargin=(0, 0, 5, 0),
                    upperbordercolor=borda, lowerbordercolor="#6a6a6a", indicatorsize=estilo.px(13))
        s.map("T.TCheckbutton", background=[("active", PEDRA)], foreground=[("active", "white")],
              indicatorbackground=[("active", "#2a2a2a")])
        s.configure("Rec.TCheckbutton", background=PEDRA, foreground=TEXTO, font=F, indicatorbackground=escuro,
                    indicatorforeground=VERMELHO, indicatorrelief="sunken", indicatormargin=(0, 0, 5, 0),
                    upperbordercolor=borda, lowerbordercolor="#6a6a6a", indicatorsize=estilo.px(13))
        s.map("Rec.TCheckbutton", background=[("active", PEDRA)], foreground=[("selected", "#ff7070"),
                                                                            ("active", "white")])
        s.configure("Vertical.TScrollbar", background="#555555", troughcolor="#1b1b1b", arrowcolor=TEXTO,
                    bordercolor=borda, lightcolor="#727272", darkcolor="#333333", arrowsize=estilo.px(13),
                    gripcount=0)
        s.map("Vertical.TScrollbar", background=[("active", "#666666")])
        self.root.option_add("*TCombobox*Listbox.background", escuro)
        self.root.option_add("*TCombobox*Listbox.foreground", TEXTO)
        self.root.option_add("*TCombobox*Listbox.selectBackground", "#555555")
        self.root.option_add("*TCombobox*Listbox.font", F)

    def _icone_pil(self, nome, tam):
        """Ícone recortado (sem a sobra transparente do sprite) e reduzido com suavidade."""
        from PIL import Image
        img = itens.icone(nome, 32)
        if img is None:
            return None
        img = img.convert("RGBA")
        caixa = img.getchannel("A").getbbox()
        if caixa:
            img = img.crop(caixa)
        lado = estilo.px(tam)
        img.thumbnail((lado, lado), Image.LANCZOS)
        quad = Image.new("RGBA", (lado, lado), (0, 0, 0, 0))
        quad.paste(img, ((lado - img.width) // 2, (lado - img.height) // 2))
        return quad

    def _foto(self, nome, tam=24):
        chave = (nome, tam)
        if chave not in self._fotos:
            from PIL import ImageTk
            img = itens.icone(nome, tam)
            self._fotos[chave] = ImageTk.PhotoImage(img) if img else tk.PhotoImage(width=tam, height=tam)
        return self._fotos[chave]

    def _foto_mascara(self, linhas):
        from PIL import Image, ImageTk
        mk = config.texto_para_mascara(linhas)
        if mk is None:
            return ""
        h, w = mk.shape
        img = Image.new("RGBA", (max(w, 1), 26), (0, 0, 0, 0))
        txt = Image.fromarray((mk * 200).astype("uint8"))
        img.paste(Image.merge("RGBA", (txt, txt, txt, txt)), (0, max(0, (26 - h) // 2)))
        foto = ImageTk.PhotoImage(img)
        self._fotos[("masc", id(foto))] = foto
        return foto

    # ------------------------------------------- ligar widgets ao config ---
    def _var(self, d, k, tipo=str):
        if tipo is bool:
            v = tk.BooleanVar(value=d[k])
        else:
            v = tk.StringVar(value=str(d[k]))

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

    def _check(self, pai, d, k, texto):
        return ttk.Checkbutton(pai, text=texto, variable=self._var(d, k, bool), style="T.TCheckbutton")

    def _numero(self, pai, d, k, largura=5, ate=100000):
        return ttk.Spinbox(pai, from_=0, to=ate, width=largura, textvariable=self._var(d, k, int),
                           style="T.TSpinbox", font=F)

    def _escolha(self, pai, d, k, opcoes, largura=9):
        return ttk.Combobox(pai, values=opcoes, state="readonly", width=largura, style="T.TCombobox",
                            textvariable=self._var(d, k), font=F)

    def _salvar_depois(self):
        if self._salvar_id:
            self.root.after_cancel(self._salvar_id)
        self._salvar_id = self.root.after(600, self.m.salvar)

    # ------------------------------------------------------------ seções ---
    def _mostrar(self, chave):
        self._secao = chave
        self._encher_cave = None
        self._ao_vivo = None
        for c, b in self.bt_secao.items():
            b.selecionar(c == chave)
        for w in self.area.winfo_children():
            w.destroy()
        nome = dict((c, n) for c, n, _ in SECOES)[chave]
        if self.m.personagem:  # deixa claro de quem é a configuração aberta
            nome = f"{nome} — {self.m.personagem}"
        icone = dict((c, i) for c, _, i in SECOES)[chave]
        estilo.barra_titulo(self.area, nome, self._icone_pil(icone, 16)).pack(fill="x")
        corpo = tk.Frame(self.area, bg=PEDRA)
        corpo.pack(fill="both", expand=True, pady=(4, 0))
        getattr(self, "_sec_" + chave)(corpo)

    def _rodape(self, pai, mod):
        """'Enable X' + 'Set Key' no rodapé de cada parte."""
        f = tk.Frame(pai, bg=PEDRA)
        f.pack(side="bottom", fill="x", pady=(6, 0))
        v = self._var(self.m.cfg["ligado"], mod, bool)
        self._vm[mod] = v
        ttk.Checkbutton(f, text=f"Enable {config.NOMES_MODULOS[mod]}", variable=v,
                        style="T.TCheckbutton").pack(side="left")
        SetKey(f, self.m.cfg["atalhos"], mod, self._salvar_depois).pack(side="left", padx=6)
        return f

    # -- listas de regras (Healing, Food, Spells, Runes)
    def _lista_regras(self, pai, regras, tipo, altura=6):
        bar = tk.Frame(pai, bg=PEDRA)  # embaixo da lista, sempre visível
        bar.pack(side="bottom", fill="x", pady=(4, 0))
        moldura = painel(pai)
        moldura.pack(fill="both", expand=True)
        caixa = moldura.dentro
        tv = ttk.Treeview(caixa, style="T.Treeview", columns=("cond", "agora"), show="tree headings",
                          height=altura, selectmode="browse")
        tv.heading("#0", text="Action", anchor="w")
        tv.heading("cond", text="Condition", anchor="w")
        tv.heading("agora", text="Now", anchor="w")
        tv.column("#0", width=170, minwidth=80, stretch=True)
        tv.column("cond", width=110, minwidth=60, stretch=False)
        tv.column("agora", width=110, minwidth=50, stretch=False)
        sb = ttk.Scrollbar(caixa, orient="vertical", command=tv.yview)
        tv.configure(yscrollcommand=sb.set)
        tv.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        tv.tag_configure("off", foreground="#777777")

        def encher():
            tv.delete(*tv.get_children())
            for i, r in enumerate(regras):
                a = r["acao"]
                img = self._foto(a["item"], 32) if a["tipo"] == "item" else (
                    self._foto("spellbook", 32) if a["tipo"] == "magia" else "")
                marca = "✔ " if r["ativo"] else "✘ "
                tv.insert("", "end", iid=str(i), text=" " + marca + config.descrever_acao(a), image=img,
                          values=(self._condicao(r, tipo), ""), tags=() if r["ativo"] else ("off",))
        self._ao_vivo = (tv, regras)

        def sel():
            s = tv.selection()
            return int(s[0]) if s else None

        def editar(nova=False):
            i = sel()
            if not nova and i is None:
                return
            base = self._nova_regra(tipo) if nova else regras[i]
            Editor(self.root, self, base, tipo, lambda r: salvo(r, None if nova else i))

        def salvo(r, i):
            if i is None:
                regras.append(r)
            else:
                regras[i] = r
            self._salvar_depois()
            encher()

        def apagar():
            i = sel()
            if i is not None:
                del regras[i]
                self._salvar_depois()
                encher()

        def alternar():
            i = sel()
            if i is not None:
                regras[i]["ativo"] = not regras[i]["ativo"]
                self._salvar_depois()
                encher()
                tv.selection_set(str(i))

        def mover(d):
            i = sel()
            if i is None or not (0 <= i + d < len(regras)):
                return
            regras[i], regras[i + d] = regras[i + d], regras[i]
            self._salvar_depois()
            encher()
            tv.selection_set(str(i + d))

        tv.bind("<Double-1>", lambda e: editar())
        botao(bar, "Add", lambda: editar(True), 5).pack(side="left", padx=1)
        botao(bar, "Edit", editar, 5).pack(side="left", padx=1)
        botao(bar, "On/Off", alternar, 6).pack(side="left", padx=1)
        botao(bar, "Delete", apagar, 6).pack(side="left", padx=1)
        botao(bar, "▲", lambda: mover(-1), 2).pack(side="left", padx=1)
        botao(bar, "▼", lambda: mover(1), 2).pack(side="left", padx=1)
        encher()
        return bar

    @staticmethod
    def _condicao(r, tipo):
        if tipo == "healing":
            return f"{r['cond']} {r['op']} {r['valor']}%"
        if tipo == "spells":
            return f"MP {r['op']} {r['valor']}{'%' if r['unidade'] == '%' else ''} · {r['espera_ms'] / 1000:g}s"
        if tipo == "runes":
            return f"attacking · {r['espera_ms'] / 1000:g}s"
        return ""

    @staticmethod
    def _nova_regra(tipo):
        if tipo == "healing":
            return {"ativo": True, "cond": "HP", "op": "<=", "valor": 60,
                    "acao": config.acao("item", "small health potion"), "espera_ms": 1000}
        if tipo == "spells":
            return {"ativo": True, "cond": "MP", "op": ">=", "valor": 100, "unidade": "pontos",
                    "acao": config.acao("magia", texto="adori min vis"), "espera_ms": 2000}
        if tipo == "runes":
            return {"ativo": True, "acao": config.acao("item", "light magic missile rune"), "espera_ms": 500}
        return {"ativo": True, "acao": config.acao("item", "ham")}

    def _sec_healing(self, f):
        self._rodape(f, "healing")
        rotulo(f, "Usa sozinho quando a barra passar do valor (a de cima tem prioridade).",
               APAGADO, F_PEQ, justify="left").pack(side="bottom", anchor="w", fill="x")
        self._lista_regras(f, self.m.cfg["healing"], "healing")

    def _sec_food(self, f):
        self._rodape(f, "food")
        lin = tk.Frame(f, bg=PEDRA)
        lin.pack(side="bottom", fill="x", pady=(6, 0))
        self._escolha(lin, self.m.cfg["food"], "modo", ["When hungry", "Every N min"], 12).pack(side="left")
        rotulo(lin, "N =").pack(side="left", padx=(8, 0))
        self._numero(lin, self.m.cfg["food"], "minutos", 4, 120).pack(side="left", padx=4)
        rotulo(lin, "min").pack(side="left")
        rotulo(f, "When hungry: lê o 'Food' da janela Skills (deixe aberta). Em 00:00 come até ficar cheio "
                  "(o tempo para de subir). Se não achar a janela Skills, come a cada N min.",
               APAGADO, F_PEQ, justify="left").pack(side="bottom", anchor="w", fill="x")
        self._lista_regras(f, self.m.cfg["food"]["regras"], "food", 4)

    def _sec_spells(self, f):
        self._rodape(f, "spells")
        lin = tk.Frame(f, bg=PEDRA)
        lin.pack(side="bottom", fill="x", pady=(6, 0))
        rotulo(lin, "Max mana:").pack(side="left")
        self._numero(lin, self.m.cfg["spells"], "mana_max", 6).pack(side="left", padx=4)
        rotulo(lin, "(lido sozinho da barra de mana)", APAGADO, F_PEQ).pack(side="left")
        lin2 = tk.Frame(f, bg=PEDRA)
        lin2.pack(side="bottom", fill="x", pady=(4, 0), before=lin)
        rotulo(lin2, "Minimized: every").pack(side="left")
        self._numero(lin2, self.m.cfg["spells"], "minimizado_seg", 5, 3600).pack(side="left", padx=4)
        rotulo(lin2, "s (0 = aprende sozinho)", APAGADO, F_PEQ).pack(side="left")
        self._lista_regras(f, self.m.cfg["spells"]["regras"], "spells")

    def _sec_runes(self, f):
        self._rodape(f, "runes")
        rotulo(f, "Enquanto você ataca, usa a runa assim que ela sai do cooldown na barra de ações "
                  "(Delay = tempo mínimo; 0.5 s é bom). Na barra a runa tem que estar como 'Use on target'.",
               APAGADO, F_PEQ, justify="left").pack(side="bottom", anchor="w", fill="x")
        self._lista_regras(f, self.m.cfg["runes"]["regras"], "runes", 4)

    def _sec_cavebot(self, f):
        from . import cavebot
        cv = self.m.cfg["cavebot"]
        self._rodape(f, "cavebot")

        op = tk.Frame(f, bg=PEDRA)
        op.pack(side="bottom", fill="x", pady=(6, 0))
        rotulo(op, "Rope key:").pack(side="left")
        SetKey(op, cv, "corda", self._salvar_depois).pack(side="left", padx=(4, 10))
        self._check(op, cv, "parar_atacar", "Stop to kill").pack(side="left")

        op2 = tk.Frame(f, bg=PEDRA)
        op2.pack(side="bottom", fill="x", pady=(6, 0))
        rotulo(op2, "Waypoint every").pack(side="left")
        self._numero(op2, cv, "distancia", 3, 20).pack(side="left", padx=4)
        rotulo(op2, "sqm").pack(side="left")

        bar = tk.Frame(f, bg=PEDRA)
        bar.pack(side="bottom", fill="x", pady=(4, 0))

        # gravador + rota salva
        topo = tk.Frame(f, bg=PEDRA)
        topo.pack(fill="x", pady=(0, 4))
        self._v_grava = tk.BooleanVar(value=cv["gravando"])

        def gravar(*_):
            cv["gravando"] = bool(self._v_grava.get())
            self.m.cave._antes = None
            win.bip(1500 if cv["gravando"] else 700, 90)

        self._v_grava.trace_add("write", gravar)
        ttk.Checkbutton(topo, text="Auto Recorder", variable=self._v_grava, style="Rec.TCheckbutton").pack(side="left")
        self._lb_pos = rotulo(topo, "", APAGADO, F_PEQ)
        self._lb_pos.pack(side="right")

        lin = tk.Frame(f, bg=PEDRA)
        lin.pack(fill="x", pady=(0, 4))
        rotulo(lin, "Route:").pack(side="left")
        nome = ttk.Combobox(lin, width=6, style="T.TCombobox", font=F, values=cavebot.rotas_salvas())
        nome.set(cv.get("nome", ""))
        nome.pack(side="left", padx=4, fill="x", expand=True)

        moldura = painel(f)
        moldura.pack(fill="both", expand=True)
        caixa = moldura.dentro
        tv = ttk.Treeview(caixa, style="T.Treeview", columns=("pos",), show="tree headings", height=6,
                          selectmode="browse")
        tv.heading("#0", text="Waypoint", anchor="w")
        tv.heading("pos", text="Position", anchor="w")
        tv.column("#0", width=170, minwidth=80, stretch=True)
        tv.column("pos", width=130, minwidth=80, stretch=False)
        sb = ttk.Scrollbar(caixa, orient="vertical", command=tv.yview)
        tv.configure(yscrollcommand=sb.set)
        tv.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        tv.tag_configure("atual", foreground=VERDE)
        tv.tag_configure("andar", foreground="#e8c860")
        corda = self._icone_pil("rope", 16)
        from PIL import Image, ImageTk
        lado = estilo.px(16)
        self._foto_corda = ImageTk.PhotoImage(corda) if corda else ""
        self._foto_vazia = ImageTk.PhotoImage(Image.new("RGBA", (lado, lado), (0, 0, 0, 0)))

        def encher():
            rota = cv["rota"]
            tv.delete(*tv.get_children())
            for k, wp in enumerate(rota):
                tags = (("atual",) if k == self.m.cave.indice and self.m.modulo_ligado("cavebot") else ()) + \
                       (("andar",) if wp["tipo"] != "walk" else ())
                img = self._foto_corda if wp["tipo"] == "rope" and self._foto_corda else self._foto_vazia
                tv.insert("", "end", iid=str(k), text=f" {k + 1:>3}  {cavebot.descrever(wp)}", image=img,
                          values=(f"{wp['x']}, {wp['y']}, {wp['z']}",), tags=tags)
            if rota and cv["gravando"]:
                tv.see(str(len(rota) - 1))
            self._cave_n = (len(rota), self.m.cave.indice)

        self._encher_cave = encher

        def sel():
            s_ = tv.selection()
            return int(s_[0]) if s_ else None

        def salvar():
            n = nome.get().strip()
            if not n:
                messagebox.showinfo("Rookbot", "Escreva um nome para a rota (ex.: Troll Cave).", parent=self.root)
                return
            if not cv["rota"]:
                messagebox.showinfo("Rookbot", "A rota está vazia.", parent=self.root)
                return
            cv["nome"] = n
            cavebot.salvar_rota(n, self.m.rota_limpa())
            nome["values"] = cavebot.rotas_salvas()
            self._salvar_depois()
            messagebox.showinfo("Rookbot", f"Rota '{n}' salva ({len(cv['rota'])} waypoints).", parent=self.root)

        def carregar():
            n = nome.get().strip()
            if n not in cavebot.rotas_salvas():
                messagebox.showinfo("Rookbot", "Escolha uma rota salva na lista.", parent=self.root)
                return
            try:
                rota = cavebot.carregar_rota(n)
            except (OSError, ValueError):
                messagebox.showwarning("Rookbot", "Não consegui abrir essa rota.", parent=self.root)
                return
            with self.m.trava:
                cv["rota"] = rota
                cv["nome"] = n
                self._v_grava.set(False)
                self.m.cave.reiniciar()
            self._salvar_depois()
            encher()

        def limpar():
            if cv["rota"] and not messagebox.askyesno(
                    "Rookbot", "Apagar todos os waypoints da tela?\n(a rota salva continua guardada)",
                    parent=self.root):
                return
            with self.m.trava:
                cv["rota"] = []
                self.m.cave.reiniciar()
            self._salvar_depois()
            encher()

        def apagar():
            k = sel()
            if k is not None:
                with self.m.trava:
                    del cv["rota"][k]
                self._salvar_depois()
                encher()

        def tipo():
            k = sel()
            if k is None or cv["rota"][k]["tipo"] == "walk":
                return
            wp = cv["rota"][k]
            ordem = cavebot.ORDEM_ANDAR
            wp["tipo"] = ordem[(ordem.index(wp["tipo"]) + 1) % len(ordem)] if wp["tipo"] in ordem else "step"
            wp.pop("alvo", None)
            self._salvar_depois()
            encher()
            tv.selection_set(str(k))

        def aqui():
            pos = self.m.cave.pos
            if pos is None:
                messagebox.showinfo("Rookbot", "Ainda não sei onde você está (minimapa).", parent=self.root)
                return
            k = sel()
            wp = {"tipo": "walk", "x": pos[0], "y": pos[1], "z": pos[2]}
            with self.m.trava:
                if k is None:
                    cv["rota"].append(wp)
                    k = len(cv["rota"]) - 1
                else:
                    k += 1
                    cv["rota"].insert(k, wp)
            self._salvar_depois()
            encher()
            tv.selection_set(str(k))

        def comecar():
            k = sel()
            if k is not None:
                self.m.cave.reiniciar()
                self.m.cave.indice = k
                encher()

        botao(lin, "Load", carregar, 4).pack(side="left", padx=1)
        botao(lin, "Save", salvar, 4).pack(side="left", padx=1)
        botao(bar, "Clear", limpar, 5).pack(side="left", padx=1)
        botao(bar, "Delete", apagar, 6).pack(side="left", padx=1)
        botao(bar, "Type", tipo, 4).pack(side="left", padx=1)
        botao(bar, "Start here", comecar, 9).pack(side="left", padx=1)
        botao(bar, "Add here", aqui, 8).pack(side="left", padx=1)
        tv.bind("<Double-1>", lambda e: comecar())
        encher()

    def _sec_settings(self, f):
        cfg = self.m.cfg
        g = tk.Frame(f, bg=PEDRA)
        g.pack(fill="x", anchor="w")
        rotulo(g, "Bot on/off:").grid(row=0, column=0, sticky="w", pady=4)
        SetKey(g, cfg["atalhos"], "bot", self._salvar_depois).grid(row=0, column=1, sticky="w", padx=6)
        self._check(g, cfg["geral"], "alarme", "Alarme do !check (Sistema Anti-Bot)").grid(
            row=1, column=0, columnspan=2, sticky="w", pady=4)
        self._check(g, cfg["targeting"], "clicar_atras", "Clicar com o jogo atrás de outra janela").grid(
            row=2, column=0, columnspan=2, sticky="w", pady=4)
        al = tk.Frame(f, bg=PEDRA)
        al.pack(fill="x", anchor="w")
        g = cfg["geral"]
        self._check(al, g, "al_jogador", "Alarme: jogador/desconhecido na Battle List").grid(
            row=0, column=0, columnspan=3, sticky="w", pady=2)
        self._check(al, g, "al_parado", "Alarme: CaveBot parado 2 min").grid(row=1, column=0, columnspan=3,
                                                                           sticky="w", pady=2)
        self._check(al, g, "al_jogo", "Alarme: o jogo fechou/caiu").grid(row=2, column=0, columnspan=3,
                                                                         sticky="w", pady=2)
        self._check(al, g, "auto_update", "Atualizar o bot sozinho").grid(row=4, column=0, columnspan=3,
                                                                          sticky="w", pady=2)
        rotulo(al, "Alarme: vida abaixo de").grid(row=3, column=0, sticky="w", pady=2)
        self._numero(al, g, "al_vida", 3, 99).grid(row=3, column=1, sticky="w", padx=4)
        rotulo(al, "% (0 = desligado)", APAGADO, F_PEQ).grid(row=3, column=2, sticky="w")
        bts = tk.Frame(f, bg=PEDRA)
        bts.pack(fill="x", pady=8, anchor="w")
        botao(bts, "Test sound", lambda: win.bip(1800, 300), 22).pack(anchor="w", pady=2)

        def agora():
            if self.atu.pronto:
                self._instalar_se_pode(forcar=True)
            elif not atualizar.eh_exe():
                messagebox.showinfo("Rookbot", "Atualização só funciona no Rookbot.exe.", parent=self.root)
            else:
                self.atu.conferir()
                messagebox.showinfo("Rookbot", "Procurando versão nova… se tiver, aparece no topo e instala "
                                               "sozinho quando o bot estiver OFF.", parent=self.root)
        botao(bts, "Update now", agora, 22).pack(anchor="w", pady=2)
        botao(bts, "Adjust positions", self._posicoes, 22).pack(anchor="w", pady=2)
        botao(bts, "Save print for Claude", self._print, 22).pack(anchor="w", pady=2)
        self._telegram(f)
        rotulo(f, f"Configurações e prints ficam em:\n{config.PASTA}", APAGADO, F_PEQ,
               justify="left").pack(anchor="w", fill="x", pady=8)

    def _telegram(self, f):
        """Aviso do !check no celular (Telegram)."""
        from . import notificar
        g = self.m.cfg["geral"]
        caixa = tk.Frame(f, bg=PEDRA)
        caixa.pack(fill="x", anchor="w", pady=(4, 0))
        self._check(caixa, g, "telegram", "Avisar no celular (Telegram)").grid(row=0, column=0, columnspan=3,
                                                                              sticky="w", pady=(0, 4))
        rotulo(caixa, "Token:").grid(row=1, column=0, sticky="w")
        ttk.Entry(caixa, textvariable=self._var(g, "tg_token"), show="•", width=22, style="T.TEntry",
                  font=F).grid(row=1, column=1, columnspan=2, sticky="we", padx=4, pady=2)
        rotulo(caixa, "Chat ID:").grid(row=2, column=0, sticky="w")
        v_chat = self._var(g, "tg_chat")
        ttk.Entry(caixa, textvariable=v_chat, width=12, style="T.TEntry", font=F).grid(
            row=2, column=1, sticky="w", padx=4, pady=2)
        resultado = rotulo(caixa, "", APAGADO, F_PEQ, justify="left")

        def achar():
            if not g.get("tg_token"):
                resultado.config(text="Cole o token primeiro.", fg=LARANJA)
                return
            try:
                chat = notificar.achar_chat(g["tg_token"])
            except Exception as e:
                resultado.config(text=f"Erro: {e}", fg=VERMELHO)
                return
            if chat:
                v_chat.set(chat)
                resultado.config(text="Achei! Agora clique em Test.", fg=VERDE)
            else:
                resultado.config(text="Mande um 'oi' para o seu bot no Telegram e tente de novo.", fg=LARANJA)

        def testar():
            if not (g.get("tg_token") and g.get("tg_chat")):
                resultado.config(text="Falta o token ou o chat ID.", fg=LARANJA)
                return
            resultado.config(text="Enviando…", fg=APAGADO)

            def fim(erro):
                self.root.after(0, lambda: resultado.config(
                    text=f"Erro: {erro}" if erro else "Chegou no celular? Então está pronto.",
                    fg=VERMELHO if erro else VERDE))
            notificar.enviar_depois(g["tg_token"], g["tg_chat"], "Rookbot: teste do aviso do !check ✅",
                                    None, fim)

        bts = tk.Frame(caixa, bg=PEDRA)
        bts.grid(row=3, column=0, columnspan=3, sticky="w", pady=2)
        botao(bts, "Find chat ID", achar).pack(side="left", padx=(0, 2))
        botao(bts, "Test", testar).pack(side="left")
        resultado.grid(row=4, column=0, columnspan=3, sticky="we")
        rotulo(caixa, "Como criar: no Telegram, fale com @BotFather → /newbot → copie o token e cole aqui. "
                      "Mande um 'oi' para o seu bot e clique em Find chat ID.", APAGADO, F_PEQ,
               justify="left").grid(row=5, column=0, columnspan=3, sticky="we", pady=(2, 0))
        caixa.columnconfigure(2, weight=1)

    # -- Targeting
    def _sec_targeting(self, f):
        t = self.m.cfg["targeting"]
        self._rodape(f, "targeting")
        op = tk.Frame(f, bg=PEDRA)
        op.pack(side="bottom", fill="x", pady=(6, 0))
        rotulo(op, "Priority:").pack(side="left")
        self._escolha(op, t, "prioridade", ["First in list", "Lowest health", "Nearest"], 13).pack(side="left", padx=4)
        rotulo(op, "Mode:").pack(side="left", padx=(6, 0))
        self._escolha(op, t, "modo", MODOS[1:], 12).pack(side="left", padx=4)

        tec = tk.Frame(f, bg=PEDRA)
        tec.pack(side="bottom", fill="x", pady=(4, 0))
        rotulo(tec, "Chase key:").pack(side="left")
        for k, txt in (("tecla_chase", None), ("tecla_stand", "Stand:")):
            if txt:
                rotulo(tec, txt).pack(side="left", padx=(6, 0))
            ttk.Combobox(tec, values=["Nenhum"] + win.NOMES_TECLAS, state="readonly", width=8,
                         style="T.TCombobox", textvariable=self._var(t, k), font=F).pack(side="left", padx=4)
        rotulo(tec, "Distance:").pack(side="left", padx=(6, 0))
        self._numero(tec, t, "distancia", 2, 6).pack(side="left", padx=4)
        dica = tk.Frame(f, bg=PEDRA)
        dica.pack(side="bottom", fill="x")
        rotulo(dica, "Client = o bot não mexe no modo. Chase/Stand: ponha as mesmas teclas no Hotkeys do jogo. "
                     "Keep distance = Stand + dá passos (setas) se o alvo chegar mais perto que Distance.",
               APAGADO, F_PEQ, justify="left").pack(side="left", fill="x", expand=True)

        add = tk.Frame(f, bg=PEDRA)
        add.pack(side="bottom", fill="x", pady=(6, 0))
        rotulo(add, "Name:").pack(side="left")
        nome = ttk.Combobox(add, width=17, style="T.TCombobox", font=F, values=itens.CRIATURAS)
        nome.pack(side="left", padx=4)

        def filtrar(ev):
            txt = nome.get().lower()
            nome["values"] = [c for c in itens.CRIATURAS if txt in c][:200] if txt else itens.CRIATURAS

        nome.bind("<KeyRelease>", filtrar)

        bar = tk.Frame(f, bg=PEDRA)
        bar.pack(side="bottom", fill="x", pady=(4, 0))
        info = tk.Frame(f, bg=PEDRA)
        info.pack(side="bottom", fill="x", pady=(4, 0))
        self._lb_desc = rotulo(info, "", APAGADO, F_PEQ)
        self._lb_desc.pack(side="left")
        botao(info, "Ver", lambda: Desconhecidos(self.root, self), 4).pack(side="left", padx=4)

        moldura = painel(f)
        moldura.pack(fill="both", expand=True)
        caixa = moldura.dentro
        tv = ttk.Treeview(caixa, style="T.Treeview", show="tree", height=5, selectmode="browse")
        tv.column("#0", width=300)
        sb = ttk.Scrollbar(caixa, orient="vertical", command=tv.yview)
        tv.configure(yscrollcommand=sb.set)
        tv.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        tv.tag_configure("off", foreground="#e07070")
        tv.tag_configure("on", foreground=VERDE)
        cri = t["criaturas"]

        def encher():
            tv.delete(*tv.get_children())
            tv.insert("", "end", iid="todos", text=("  ✔ " if t["todos"] else "  ✘ ") + "All Creatures",
                      tags=("on" if t["todos"] else "off",))
            for i, c in enumerate(cri):
                img = self._foto_mascara(c.get("mascara")) if c.get("mascara") else ""
                txt = c["nome"] + ("" if c.get("mascara") else "  · ainda não visto")
                if c.get("modo", "Default") != "Default":
                    txt += f"  [{c['modo']}]"
                tv.insert("", "end", iid=str(i), text=("  ✔ " if c["atacar"] else "  ✘ ") + txt, image=img,
                          tags=("on" if c["atacar"] else "off",))
            n = len(self.m.desconhecidos)
            self._lb_desc.config(text=f"Jogadores/NPCs ignorados: {n}" if n else
                                 "Jogadores e NPCs não entram no Targeting.")

        self._encher_criaturas = encher

        def sel():
            s = tv.selection()
            return s[0] if s else None

        def mudou():
            self.m.lista_mudou()
            self._salvar_depois()
            encher()

        def adicionar(atacar):
            n = nome.get().strip()
            if not n:
                return
            existente = self.m.criatura(n.lower())
            with self.m.trava:
                if existente:
                    existente["atacar"] = atacar
                else:
                    cri.append({"nome": n.title(), "atacar": atacar, "mascara": []})
            nome.set("")
            mudou()

        def alternar():
            s = sel()
            if s == "todos":
                t["todos"] = not t["todos"]
            elif s is not None:
                cri[int(s)]["atacar"] = not cri[int(s)]["atacar"]
            else:
                return
            self._salvar_depois()
            encher()
            tv.selection_set(s)

        def trocar_modo():
            s = sel()
            if s in (None, "todos"):
                return
            c = cri[int(s)]
            m = c.get("modo", "Default")
            c["modo"] = MODOS[(MODOS.index(m) + 1) % len(MODOS)] if m in MODOS else "Default"
            self._salvar_depois()
            encher()
            tv.selection_set(s)

        def apagar():
            s = sel()
            if s not in (None, "todos"):
                with self.m.trava:
                    del cri[int(s)]
                mudou()

        tv.bind("<Double-1>", lambda e: alternar())
        botao(add, "Attack", lambda: adicionar(True), 6).pack(side="left", padx=1)
        botao(add, "Ignore", lambda: adicionar(False), 6).pack(side="left", padx=1)
        botao(bar, "✔/✘", alternar, 5).pack(side="left", padx=1)
        botao(bar, "Delete", apagar, 6).pack(side="left", padx=1)
        botao(bar, "Mode", trocar_modo, 5).pack(side="left", padx=1)
        rotulo(bar, "All Creatures ✔: ataca todo monstro novo", APAGADO, F_PEQ).pack(side="left", padx=4)
        encher()

    # ------------------------------------------------------------ ações ---
    def _listar(self):
        self._janelas = win.janelas_tibia()
        nomes = [n for _, n in self._janelas]
        if list(self.pers["values"]) != nomes:
            self.pers["values"] = nomes
        # o jogo foi reaberto: o mesmo personagem ganhou outra janela
        for h, n in self._janelas:
            m = self.motores.get(n)
            if m is not None and m.hwnd != h:
                m.trocar_janela(h)
        if nomes and self.pers.get() not in nomes and self.m.personagem not in nomes:
            self.pers.set(nomes[0])
            self._escolher()

    def _ver_atualizacao(self):
        """A cada 30 min confere a versão nova; instala sozinho quando nenhum bot está ligado."""
        if self.m.cfg["geral"].get("auto_update", True):
            self.atu.conferir()
        self.root.after(30 * 60 * 1000, self._ver_atualizacao)

    def _instalar_se_pode(self, forcar=False):
        if not self.atu.pronto:
            return
        ligados = [m for m in set(self.motores.values()) | {self.m} if m.ligado]
        if ligados and not forcar:
            return
        for m in set(self.motores.values()) | {self.m}:
            m.salvar()
        self._guardar_geometria()
        if self.atu.instalar():
            for m in set(self.motores.values()) | {self.m}:
                m.parar = True
            self.root.destroy()

    def _listar_sempre(self):
        try:
            self._listar()
        except Exception:
            pass
        self.root.after(4000, self._listar_sempre)

    def _escolher(self):
        """Só troca o personagem que aparece aqui: os outros continuam rodando."""
        for h, n in self._janelas:
            if n == self.pers.get():
                if self._salvar_id:  # mudança pendente do personagem anterior
                    self.root.after_cancel(self._salvar_id)
                    self._salvar_id = None
                    self.m.salvar()
                m = self.motores.get(n)
                if m is None:
                    if self.m.personagem is None:
                        m = self.m
                    else:
                        from .motor import Motor
                        m = Motor()
                        m.iniciar()
                    m.escolher(h, n)
                    self.motores[n] = m
                self.m.visivel = False
                self.m = m
                m.visivel = True
                self._estado_liga = None
                self.root.title(f"Rookbot · {n}")
                self._vm = {}
                self._mostrar(self._secao)
                return

    def _encolher(self):
        """Botão '–': só a barra de cima (ON/OFF e o que está ligado). Clique de novo para abrir."""
        self._compacto = not self._compacto
        if self._compacto:
            self._geo_aberta = self.root.geometry()
            self.corpo.pack_forget()
            self.root.update_idletasks()
            self.root.geometry(f"{self.root.winfo_width()}x{self.root.winfo_reqheight()}")
        else:
            self.corpo.pack(fill="both", expand=True, padx=5, pady=5)
            self.root.geometry(getattr(self, "_geo_aberta", "520x560"))

    def _print(self):
        nome = self.m.salvar_print()
        if nome:
            messagebox.showinfo("Rookbot", f"Print salvo em:\n{nome}", parent=self.root)
        else:
            messagebox.showwarning("Rookbot", "Ainda não consegui ver o jogo.", parent=self.root)

    def _posicoes(self):
        if self.m.ultima_img is None:
            messagebox.showwarning("Rookbot", "Ainda não consegui ver o jogo.", parent=self.root)
            return
        Posicoes(self.root, self.m)

    def _atualizar(self):
        st = self.m.status
        estado = ("● ON", VERDE) if self.m.ligado else ("● OFF", VERMELHO)
        if getattr(self, "_estado_liga", None) != estado:
            self._estado_liga = estado
            self.bt_liga.config(text=estado[0], fg=estado[1])
        for m in list(self.motores.values()) or [self.m]:
            while not m.pedidos.empty():
                mod = m.pedidos.get()
                v = self._vm.get(mod) if m is self.m else None
                if v is not None:
                    v.set(not v.get())
                else:
                    m.cfg["ligado"][mod] = not m.cfg["ligado"][mod]
                    m.salvar()
                win.bip(1500 if m.modulo_ligado(mod) else 700, 90)
        ativos = [n for k, n in config.NOMES_MODULOS.items() if self.m.modulo_ligado(k)]
        msg = st.get("msg", "")
        problema = "vida" not in st and msg  # jogo não achado, minimizado, erro...
        linhas = [problema] if problema else []
        linhas.append("✔ " + "  ✔ ".join(ativos) if ativos else "nada ligado")
        linhas += list(self.m.avisos.values())
        if self.m.alerta:
            linhas.append("Alarme: " + self.m.alerta)
        if self.atu.pronto:
            if any(m.ligado for m in set(self.motores.values()) | {self.m}):
                linhas.append(f"Versão {self.atu.nova} pronta: instala quando o bot ficar OFF "
                              f"(ou Settings → Update now).")
            else:
                self.root.after(1500, self._instalar_se_pode)
        elif self.atu.estado:
            linhas.append(self.atu.estado)
        if (st.get("laco") or 0) > 0.6:
            linhas.append(f"Bot lento: {st['laco']:.1f} s por volta (feche janelas pesadas / use um personagem só)")
        outros = [n for n, m in self.motores.items() if m is not self.m and m.ligado]
        if outros:
            linhas.append("Também rodando: " + ", ".join(outros))
        self.lb_status.config(text="\n".join(linhas),
                              fg=LARANJA if problema else (VERDE if ativos and self.m.ligado else APAGADO))
        self._alarmado = self.m if self.m.alarme else next(
            (m for m in self.motores.values() if m.alarme), None)
        if self._alarmado:
            am = self._alarmado
            falta = am.tempo_check() or 0
            cor = VERMELHO if falta <= 30 else LARANJA
            self.alarme.config(bg=cor)
            extra = f"\n{am.aviso_celular}" if am.aviso_celular else ""
            quem = "" if am is self.m else f" ({am.personagem})"
            self.lb_alarme.config(bg=cor, justify="left",
                                  text=f"!check{quem} — responda no jogo · {falta // 60}:{falta % 60:02d}{extra}")
            self.alarme.pack(fill="x", padx=6, pady=2, after=self.lb_status)
        else:
            self.alarme.pack_forget()
        if self._secao == "cavebot" and getattr(self, "_encher_cave", None):
            try:
                pos = st.get("pos")
                self._lb_pos.config(text=f"Pos: {pos[0]}, {pos[1]}, {pos[2]}" if pos else "Pos: ?",
                                    fg=VERDE if pos else LARANJA)
                rota = self.m.cfg["cavebot"]["rota"]
                if self.m.novidades_cave or getattr(self, "_cave_n", None) != (len(rota), self.m.cave.indice):
                    self.m.novidades_cave = False
                    self._encher_cave()
                if bool(self._v_grava.get()) != bool(self.m.cfg["cavebot"]["gravando"]):
                    self._v_grava.set(self.m.cfg["cavebot"]["gravando"])
            except tk.TclError:
                pass
        if getattr(self, "_ao_vivo", None):  # coluna "Now": próxima em X s / mana baixa / esperando a runa
            tv, regras = self._ao_vivo
            try:
                for i, r in enumerate(regras):
                    if tv.exists(str(i)):
                        tv.set(str(i), "agora", self.m.info_regras.get(id(r), "") if r["ativo"] else "")
            except tk.TclError:
                self._ao_vivo = None
        if self.m.novidades:
            self.m.novidades = False
            if self._secao == "targeting" and getattr(self, "_encher_criaturas", None):
                try:
                    self._encher_criaturas()
                except tk.TclError:
                    pass
        self.root.after(250, self._atualizar)

    def _fechar(self):
        self._guardar_geometria()
        for m in set(self.motores.values()) | {self.m}:
            m.salvar()
            m.parar = True
        self.root.destroy()

    def rodar(self):
        self.root.mainloop()


class Desconhecidos:
    """Nomes vistos na Battle List que o bot achou que NÃO são monstros (jogadores/NPCs).

    Se algum for monstro de verdade, dá para dizer o nome dele aqui.
    """

    def __init__(self, pai, janela):
        self.j, self.m = janela, janela.m
        top = self.top = tk.Toplevel(pai)
        top.title("Not recognized")
        top.configure(bg=PEDRA)
        top.attributes("-topmost", True)
        rotulo(top, "O bot não considera estes nomes (jogadores/NPCs).\n"
                    "Se algum for monstro, escreva o nome e clique 'É monstro'.",
               APAGADO, F_PEQ, justify="left").pack(anchor="w", fill="x", padx=8, pady=6)
        g = tk.Frame(top, bg=PEDRA)
        g.pack(padx=8, pady=(0, 8))
        if not self.m.desconhecidos:
            rotulo(g, "(nenhum ainda)", APAGADO).pack()
        for i, sig in enumerate(list(self.m.desconhecidos)[:15]):
            linha = tk.Frame(g, bg=PEDRA)
            linha.pack(fill="x", pady=1)
            foto = janela._foto_mascara(config.mascara_para_texto(sig))
            tk.Label(linha, image=foto, bg=PEDRA_ESC, width=130, anchor="w").pack(side="left")
            v = tk.StringVar()
            ttk.Combobox(linha, textvariable=v, values=itens.CRIATURAS, width=16, style="T.TCombobox",
                         font=F).pack(side="left", padx=4)
            botao(linha, "É monstro", lambda sig=sig, v=v: self._monstro(sig, v.get())).pack(side="left")

    def _monstro(self, sig, nome):
        nome = nome.strip()
        if not nome:
            return
        with self.m.trava:
            c = self.m.criatura(nome.lower())
            if c:
                c["mascara"] = config.mascara_para_texto(sig)
            else:
                self.m.cfg["targeting"]["criaturas"].append(
                    {"nome": nome.title(), "atacar": True, "mascara": config.mascara_para_texto(sig)})
        self.m.lista_mudou()
        self.m.salvar()
        self.m.novidades = True
        self.top.destroy()


class Editor:
    """Janelinha 'Add/Edit' de uma regra (Healing, Food, Spells, Runes)."""

    def __init__(self, pai, janela, regra, tipo, ao_salvar):
        import copy
        self.r = copy.deepcopy(regra)
        self.tipo = tipo
        self.j = janela
        self.ao_salvar = ao_salvar
        top = self.top = tk.Toplevel(pai)
        top.title({"healing": "Edit Healing", "food": "Edit Food", "spells": "Edit Spell",
                   "runes": "Edit Rune"}[tipo])
        top.configure(bg=PEDRA)
        top.attributes("-topmost", True)
        top.resizable(False, False)
        top.transient(pai)
        g = tk.Frame(top, bg=PEDRA)
        g.pack(padx=10, pady=10)
        lin = 0
        if tipo in ("healing", "spells"):
            rotulo(g, "When:").grid(row=lin, column=0, sticky="e", pady=3)
            q = tk.Frame(g, bg=PEDRA)
            q.grid(row=lin, column=1, sticky="w")
            if tipo == "healing":
                self.cond = tk.StringVar(value=self.r["cond"])
                ttk.Combobox(q, values=["HP", "MP"], state="readonly", width=4, textvariable=self.cond,
                             style="T.TCombobox", font=F).pack(side="left")
            else:
                rotulo(q, "MP").pack(side="left")
            self.op = tk.StringVar(value=self.r["op"])
            ttk.Combobox(q, values=["<=", ">="], state="readonly", width=3, textvariable=self.op,
                         style="T.TCombobox", font=F).pack(side="left", padx=3)
            self.valor = tk.StringVar(value=str(self.r["valor"]))
            ttk.Spinbox(q, from_=0, to=100000, width=6, textvariable=self.valor, style="T.TSpinbox",
                        font=F).pack(side="left")
            if tipo == "spells":
                self.unidade = tk.StringVar(value=self.r["unidade"])
                ttk.Combobox(q, values=["pontos", "%"], state="readonly", width=6, textvariable=self.unidade,
                             style="T.TCombobox", font=F).pack(side="left", padx=3)
            else:
                rotulo(q, "%").pack(side="left", padx=3)
            lin += 1

        a = self.r["acao"]
        rotulo(g, "Use:").grid(row=lin, column=0, sticky="e", pady=3)
        self.tipo_acao = tk.StringVar(value={"item": "Item", "magia": "Spell", "tecla": "Key"}[a["tipo"]])
        tr = tk.Frame(g, bg=PEDRA)
        tr.grid(row=lin, column=1, sticky="w")
        for t in ("Item", "Spell", "Key"):
            tk.Radiobutton(tr, text=t, value=t, variable=self.tipo_acao, bg=PEDRA, fg=TEXTO, selectcolor=LISTA,
                           activebackground=PEDRA, activeforeground="white", font=F, bd=0,
                           highlightthickness=0, command=self._trocar).pack(side="left")
        lin += 1

        self.linha_item = tk.Frame(g, bg=PEDRA)
        self.linha_item.grid(row=lin, column=0, columnspan=2, sticky="w", pady=3)
        rotulo(self.linha_item, "Item:").pack(side="left", padx=(16, 4))
        tipos = {"healing": None, "food": {"comida"}, "spells": None, "runes": {"runa"}}[tipo]
        self.todos_itens = itens.nomes(tipos) if tipos else itens.nomes({"potion", "comida", "runa", "ferramenta"})
        self.item = ttk.Combobox(self.linha_item, values=self.todos_itens, width=24, style="T.TCombobox", font=F)
        self.item.set(a["item"])
        self.item.pack(side="left")
        self.item.bind("<KeyRelease>", self._filtrar)
        self.item.bind("<<ComboboxSelected>>", lambda e: self._icone())
        self.ic = tk.Label(self.linha_item, bg=PEDRA_ESC, width=32, height=32, relief="sunken", bd=1)
        self.ic.pack(side="left", padx=6)
        lin += 1

        self.linha_magia = tk.Frame(g, bg=PEDRA)
        self.linha_magia.grid(row=lin, column=0, columnspan=2, sticky="w", pady=3)
        rotulo(self.linha_magia, "Spell:").pack(side="left", padx=(16, 4))
        self.magia = tk.StringVar(value=a["texto"])
        ttk.Entry(self.linha_magia, textvariable=self.magia, width=26, style="T.TEntry", font=F).pack(side="left")
        lin += 1

        self.linha_tecla = tk.Frame(g, bg=PEDRA)
        self.linha_tecla.grid(row=lin, column=0, columnspan=2, sticky="w", pady=3)
        rotulo(self.linha_tecla, "Key:").pack(side="left", padx=(16, 4))
        self.tecla = tk.StringVar(value=a["tecla"])
        ttk.Combobox(self.linha_tecla, values=win.NOMES_TECLAS, state="readonly", width=10, textvariable=self.tecla,
                     style="T.TCombobox", font=F).pack(side="left")
        lin += 1

        if "espera_ms" in self.r:
            rotulo(g, "Delay:").grid(row=lin, column=0, sticky="e", pady=3)
            d = tk.Frame(g, bg=PEDRA)
            d.grid(row=lin, column=1, sticky="w")
            self.espera = tk.StringVar(value=f"{self.r['espera_ms'] / 1000:g}")
            ttk.Spinbox(d, from_=0, to=600, increment=0.5, width=6, textvariable=self.espera,
                        style="T.TSpinbox", font=F).pack(side="left")
            rotulo(d, "s (tempo mínimo entre um uso e outro)", APAGADO, F_PEQ).pack(side="left", padx=3)
            lin += 1

        self.dica = rotulo(g, "", APAGADO, F_PEQ, wraplength=330, justify="left")
        self.dica.grid(row=lin, column=0, columnspan=2, sticky="w", pady=(6, 0))
        bts = tk.Frame(top, bg=PEDRA)
        bts.pack(fill="x", padx=10, pady=(0, 10))
        botao(bts, "Cancel", top.destroy, 8).pack(side="left")
        botao(bts, "OK", self._ok, 8).pack(side="right")
        self._trocar()
        self._icone()
        top.grab_set()

    def _filtrar(self, ev):
        txt = self.item.get().lower()
        self.item["values"] = [n for n in self.todos_itens if txt in n] if txt else self.todos_itens
        self._icone()

    def _icone(self):
        n = self.item.get().strip()
        if n in itens.ITENS:
            self.ic.config(image=self.j._foto(n, 32), width=32, height=32)
        else:
            self.ic.config(image="")

    def _trocar(self):
        t = self.tipo_acao.get()
        for w, nome in ((self.linha_item, "Item"), (self.linha_magia, "Spell"), (self.linha_tecla, "Key")):
            if nome == t:
                w.grid()
            else:
                w.grid_remove()
        self.dica.config(text={
            "Item": "O item precisa estar na barra de ações do jogo (pode ser em espaço sem tecla). "
                    "O bot acha o item pela imagem e clica nele. Potion: 'Use on yourself'. "
                    "Runa: 'Use on target'.",
            "Spell": "O bot digita a magia no chat e aperta Enter (deixe o jogo com 'Chat On').",
            "Key": "A tecla onde a magia/item está na barra de ações do jogo.",
        }[t])

    def _ok(self):
        r = self.r
        try:
            if self.tipo == "healing":
                r["cond"] = self.cond.get()
            if self.tipo in ("healing", "spells"):
                r["op"] = self.op.get()
                r["valor"] = int(float(self.valor.get()))
            if self.tipo == "spells":
                r["unidade"] = self.unidade.get()
            if "espera_ms" in r:
                r["espera_ms"] = int(round(float(self.espera.get().replace(",", ".")) * 1000))
        except ValueError:
            messagebox.showwarning("Rookbot", "Número inválido.", parent=self.top)
            return
        t = {"Item": "item", "Spell": "magia", "Key": "tecla"}[self.tipo_acao.get()]
        if t == "item" and self.item.get().strip() not in itens.ITENS:
            messagebox.showwarning("Rookbot", "Escolha um item da lista.", parent=self.top)
            return
        r["acao"] = config.acao(t, self.item.get().strip(), self.tecla.get(), self.magia.get().strip())
        self.ao_salvar(r)
        self.top.destroy()


class Posicoes:
    """Mostra o print do jogo e deixa arrastar um retângulo para cada parte."""
    CORES = {"vida": "#ff4040", "mana": "#4080ff", "battle": "#40ff70", "chat": "#ff9a20", "barra": "#ffff40",
             "minimapa": "#ff40ff", "jogo": "#40ffff"}
    NOMES = {"vida": "HP bar", "mana": "MP bar", "battle": "Battle List", "chat": "Chat (alarme)",
             "barra": "Action bars", "minimapa": "Minimap", "jogo": "Game screen"}

    def __init__(self, pai, motor):
        from PIL import Image, ImageTk
        self.m = motor
        self.img = motor.ultima_img
        h, w = self.img.shape[:2]
        self.esc = min(1.0, 1100 / w, 650 / h)
        self.top = tk.Toplevel(pai)
        self.top.title("Adjust positions")
        self.top.attributes("-topmost", True)
        self.top.configure(bg=PEDRA)
        barra = tk.Frame(self.top, bg=PEDRA)
        barra.pack(fill="x")
        self.qual = tk.StringVar(value="vida")
        for k, n in self.NOMES.items():
            tk.Radiobutton(barra, text=n, value=k, variable=self.qual, fg=self.CORES[k], bg=PEDRA,
                           selectcolor=LISTA, activebackground=PEDRA, font=F, bd=0, highlightthickness=0).pack(side="left")
        botao(barra, "Default", self._padrao).pack(side="right", padx=4, pady=2)
        self.info = rotulo(self.top, "", TEXTO, F, anchor="w")
        self.info.pack(fill="x")
        pil = Image.fromarray(self.img).resize((int(w * self.esc), int(h * self.esc)))
        self.foto = ImageTk.PhotoImage(pil)
        self.cv = tk.Canvas(self.top, width=pil.width, height=pil.height, highlightthickness=0)
        self.cv.pack()
        self.cv.create_image(0, 0, image=self.foto, anchor="nw")
        rotulo(self.top, "Escolha a parte acima e arraste um retângulo em volta dela no print.", APAGADO).pack()
        self.cv.bind("<ButtonPress-1>", self._ini)
        self.cv.bind("<B1-Motion>", self._mov)
        self.cv.bind("<ButtonRelease-1>", self._fim)
        self._p0 = None
        self._desenhar()

    def _desenhar(self):
        self.cv.delete("ret")
        e = self.esc
        for k, r in self.m.cfg["regioes"].items():
            if k in self.CORES:
                self.cv.create_rectangle(r[0] * e, r[1] * e, r[2] * e, r[3] * e,
                                         outline=self.CORES[k], width=2, tags="ret")
        reg = self.m.cfg["regioes"]
        vida = vision.porcentagem_barra(self.img, reg["vida"])
        mana = vision.porcentagem_barra(self.img, reg["mana"])
        n = len(vision.entradas_battle(self.img, reg["battle"]))
        pos, _ = self.m.mapa.localizar(self.img, reg["minimapa"], self.m.cave.pos)
        onde = f"{pos[0]}, {pos[1]}, {pos[2]}" if pos else "?"
        self.info.config(text=f"  Lendo agora: HP {vida}% · MP {mana}% · {n} criatura(s) na Battle List · "
                              f"posição {onde}")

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
        self.m.achador.onde.clear()
        self.m.salvar()
        self._desenhar()

    def _padrao(self):
        self.m.cfg["regioes"] = dict(config.REGIOES)
        self.m.achador.onde.clear()
        self.m.salvar()
        self._desenhar()
