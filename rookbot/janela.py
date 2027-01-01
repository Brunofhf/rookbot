"""A janela do bot, no estilo do Tibia: menu de botões à esquerda (com luz de ligado) e um painel por parte."""

import copy
import os
import subprocess

import tkinter as tk
from tkinter import ttk, messagebox

from . import VERSAO, atualizar, cavebot, config, distancia, itens, registro, vision, win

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

SECOES = [("healing", "Cura", "health potion"), ("food", "Comida", "ham"),
          ("spells", "Magias", "spellbook"), ("runes", "Runas", "blank rune"),
          ("targeting", "Ataque", "sword"), ("distancia", "Distância", "bow"), ("cavebot", "CaveBot", "map"),
          ("settings", "Ajustes", "backpack")]
LUZ_ON, LUZ_ESPERA, LUZ_OFF = "#3fe03f", "#2f7a2f", "#7a2626"   # ligado / ligado mas o bot está OFF / desligado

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


MODOS = {"Default": "Padrão", "Client": "Não mexer", "Chase": "Perseguir", "Stand": "Parado",
         "Keep distance": "Manter distância"}
PRIORIDADES = {"First in list": "Primeiro da lista", "Lowest health": "Menos vida", "Nearest": "Mais perto"}


class SetKey(Botao):
    """Botão da tecla: clique e aperte a tecla desejada (Esc = nenhuma)."""

    def __init__(self, pai, dic, chave, ao_mudar=None):
        super().__init__(pai, "Sem tecla", largura=92)
        self.config(command=self._esperar)
        self.dic, self.chave, self.ao_mudar = dic, chave, ao_mudar
        self._mostrar()

    def _mostrar(self):
        v = self.dic.get(self.chave, "Nenhum")
        self.config(text="Sem tecla" if v in ("", "Nenhum") else v, fg=TEXTO)

    def _esperar(self):
        self.config(text="aperte a tecla…", fg=LARANJA)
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
        self.root.geometry(self._geometria_salva() or "560x620")
        estilo.definir_escala(self.root)
        self._estilo()
        self._fotos = {}
        self._salvar_id = None
        self._compacto = False
        self._vm = {}
        self._secao = "healing"
        self._aba = {}                # seção -> aba aberta
        self._digitado = {}           # personagem -> nome de rota digitado e ainda não salvo
        self._passado = []            # rotas antes de cada mudança (Desfazer)

        # ---- topo: liga/desliga, personagem, o que está ligado
        topo = tk.Frame(self.root, bg=PEDRA)
        topo.pack(fill="x", padx=5, pady=(5, 0))
        botao(topo, "–", self._encolher, altura=20).pack(side="right")  # primeiro, para nunca sumir
        self.bt_liga = Botao(topo, "● DESLIGADO", lambda: self.m.alternar(), largura=108, altura=24, cor=VERMELHO)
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
            b = Botao(menu, nome, lambda c=chave: self._mostrar(c), largura=124, altura=30,
                      icone=self._icone_pil(icone, 20), alinhar="left",
                      comando_luz=(lambda c=chave: self._trocar_modulo(c)) if chave in config.MODULOS else None)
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
                self.bt_secao[chave].config(text="" if estreito else nome, largura=36 if estreito else 124)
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
        self.root.bind_class("TCombobox", "<MouseWheel>", lambda e: "break")  # a rodinha trocava a escolha sem querer
        s.configure("Rota.Treeview", background=LISTA, fieldbackground=LISTA, foreground=TEXTO,
                    rowheight=estilo.px(21), font=F, borderwidth=0, relief="flat", indent=4)
        s.layout("Rota.Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
        s.map("Rota.Treeview", background=[("selected", "#555555")], foreground=[("selected", "white")])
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

    def _escolha(self, pai, d, k, opcoes, largura=9, ao_mudar=None):
        """Lista de opções. Com um dicionário {valor guardado: texto na tela}, mostra o texto."""
        if isinstance(opcoes, dict):
            volta = {t: v for v, t in opcoes.items()}
            cb = ttk.Combobox(pai, values=list(opcoes.values()), state="readonly", width=largura,
                              style="T.TCombobox", font=F)
            cb.set(opcoes.get(d.get(k), next(iter(opcoes.values()))))

            def mudou(ev):
                d[k] = volta[cb.get()]
                cb.selection_clear()
                self._salvar_depois()
                if ao_mudar:
                    ao_mudar()
            cb.bind("<<ComboboxSelected>>", mudou)
            return cb
        return ttk.Combobox(pai, values=opcoes, state="readonly", width=largura, style="T.TCombobox",
                            textvariable=self._var(d, k), font=F)

    def _salvar_depois(self):
        if self._salvar_id:
            self.root.after_cancel(self._salvar_id)
        self._salvar_id = self.root.after(600, self.m.salvar)

    def _trocar_modulo(self, mod):
        """Liga/desliga uma parte (luz do menu ou atalho)."""
        v = self._vm.get(mod)
        if v is not None:
            v.set(not v.get())
        else:
            self.m.cfg["ligado"][mod] = not self.m.cfg["ligado"].get(mod)
            self.m.salvar()
        win.bip(1500 if self.m.modulo_ligado(mod) else 700, 60)
        self._luzes()

    def _ligar_modulo(self, mod, sim):
        if self.m.modulo_ligado(mod) != sim:
            self._trocar_modulo(mod)

    def _luzes(self):
        for mod in config.MODULOS:
            cor = LUZ_OFF if not self.m.modulo_ligado(mod) else LUZ_ON if self.m.ligado else LUZ_ESPERA
            self.bt_secao[mod].config(luz=cor)

    def _abas(self, pai, lista):
        """Abas de pedra: [(nome, função que monta o conteúdo)]. Lembra a última aberta em cada seção."""
        sec = self._secao
        linha = tk.Frame(pai, bg=PEDRA)
        linha.pack(fill="x", pady=(0, 5))
        corpo = tk.Frame(pai, bg=PEDRA)
        corpo.pack(fill="both", expand=True)
        bts = []

        def abrir(i):
            self._aba[sec] = i
            self._encher_cave = self._desenhar_mapa = self._encher_hist = None
            for j, b in enumerate(bts):
                b.selecionar(i == j)
            for w in corpo.winfo_children():
                w.destroy()
            lista[i][1](corpo)
        for i, (nome, _) in enumerate(lista):
            b = Botao(linha, nome, lambda i=i: abrir(i), minimo=78, altura=23)
            b.pack(side="left", padx=(0, 2))
            bts.append(b)
        abrir(min(self._aba.get(sec, 0), len(lista) - 1))

    def _linha(self, pai, texto, *partes, dica=None):
        """Uma opção: rótulo à esquerda e os campos ao lado. partes = funções que recebem a linha."""
        f = tk.Frame(pai, bg=PEDRA)
        f.pack(fill="x", pady=3)
        if texto:
            rotulo(f, texto).pack(side="left", padx=(0, 5))
        for p in partes:
            if isinstance(p, str):
                rotulo(f, p).pack(side="left", padx=4)
            else:
                p(f).pack(side="left", padx=(0, 4))
        if dica:
            rotulo(pai, dica, APAGADO, F_PEQ, justify="left").pack(fill="x", pady=(0, 4))
        return f

    def _titulo(self, pai, texto):
        f = tk.Frame(pai, bg=PEDRA)
        f.pack(fill="x", pady=(8, 2))
        rotulo(f, texto, "#e8c860").pack(side="left")
        tk.Frame(f, bg="#5e5e5e", height=1).pack(side="left", fill="x", expand=True, padx=(6, 0))

    # ------------------------------------------------------------ seções ---
    def _mostrar(self, chave):
        self._secao = chave
        self._encher_cave = self._desenhar_mapa = self._encher_hist = None
        self._ao_vivo = None
        self._vm.clear()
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
        """Ligar + tecla de atalho no rodapé de cada parte."""
        f = tk.Frame(pai, bg=PEDRA)
        f.pack(side="bottom", fill="x", pady=(6, 0))
        v = self._var(self.m.cfg["ligado"], mod, bool)
        self._vm[mod] = v
        ttk.Checkbutton(f, text=f"Ligar {config.NOMES_MODULOS[mod]}", variable=v,
                        style="T.TCheckbutton").pack(side="left")
        SetKey(f, self.m.cfg["atalhos"], mod, self._salvar_depois).pack(side="right")
        rotulo(f, "Atalho:", APAGADO, F_PEQ).pack(side="right", padx=4)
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
        tv.heading("#0", text="Ação", anchor="w")
        tv.heading("cond", text="Quando", anchor="w")
        tv.heading("agora", text="Agora", anchor="w")
        tv.column("#0", width=170, minwidth=80, stretch=True)
        tv.column("cond", width=estilo.px(105), minwidth=60, stretch=False)
        tv.column("agora", width=estilo.px(80), minwidth=50, stretch=False)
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
                tv.insert("", "end", iid=str(i), text=" " + marca + config.descrever_acao(a).removesuffix(" rune"), image=img,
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
        botao(bar, "Novo", lambda: editar(True), 5).pack(side="left", padx=1)
        botao(bar, "Editar", editar, 5).pack(side="left", padx=1)
        botao(bar, "Liga/Desl.", alternar, 6).pack(side="left", padx=1)
        botao(bar, "Apagar", apagar, 6).pack(side="left", padx=1)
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
            return f"atacando · {r['espera_ms'] / 1000:g}s"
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
        self._escolha(lin, self.m.cfg["food"], "modo",
                      {"When hungry": "Quando tiver fome", "Every N min": "De tempo em tempo"}, 18).pack(side="left")
        rotulo(lin, "a cada").pack(side="left", padx=(8, 0))
        self._numero(lin, self.m.cfg["food"], "minutos", 4, 120).pack(side="left", padx=4)
        rotulo(lin, "min").pack(side="left")
        rotulo(f, "Com fome: lê o 'Food' da janela Skills (deixe aberta) e come até ficar cheio. "
                  "Sem a janela Skills, come de tempo em tempo.",
               APAGADO, F_PEQ, justify="left").pack(side="bottom", anchor="w", fill="x")
        self._lista_regras(f, self.m.cfg["food"]["regras"], "food", 4)

    def _sec_spells(self, f):
        self._rodape(f, "spells")
        lin = tk.Frame(f, bg=PEDRA)
        lin.pack(side="bottom", fill="x", pady=(6, 0))
        rotulo(lin, "Mana máxima:").pack(side="left")
        self._numero(lin, self.m.cfg["spells"], "mana_max", 6).pack(side="left", padx=4)
        rotulo(lin, "(o bot lê sozinho)", APAGADO, F_PEQ).pack(side="left")
        lin2 = tk.Frame(f, bg=PEDRA)
        lin2.pack(side="bottom", fill="x", pady=(4, 0), before=lin)
        rotulo(lin2, "Jogo minimizado: a cada").pack(side="left")
        self._numero(lin2, self.m.cfg["spells"], "minimizado_seg", 5, 3600).pack(side="left", padx=4)
        rotulo(lin2, "s (0 = aprende sozinho)", APAGADO, F_PEQ).pack(side="left")
        self._lista_regras(f, self.m.cfg["spells"]["regras"], "spells")

    def _sec_runes(self, f):
        self._rodape(f, "runes")
        rotulo(f, "Enquanto você ataca, usa a runa assim que ela sai do cooldown na barra de ações "
                  "(0.5 s de espera é bom). Na barra, a runa tem que estar como 'Use on target'.",
               APAGADO, F_PEQ, justify="left").pack(side="bottom", anchor="w", fill="x")
        self._lista_regras(f, self.m.cfg["runes"]["regras"], "runes", 4)

    def _sec_cavebot(self, f):
        self._rodape(f, "cavebot")

        # os três botões grandes, sempre à mão
        topo = tk.Frame(f, bg=PEDRA)
        topo.pack(fill="x", pady=(0, 4))
        self._bt_gravar = Botao(topo, "● Gravar", self._cave_gravar, largura=112, altura=32, cor="#ff7070", tam=12)
        self._bt_seguir = Botao(topo, "▶ Seguir", self._cave_seguir, largura=112, altura=32, cor=VERDE, tam=12)
        bt_parar = Botao(topo, "■ Parar", self._cave_parar, largura=92, altura=32, tam=12)
        for b in (self._bt_gravar, self._bt_seguir, bt_parar):
            b.pack(side="left", padx=(0, 3))
        self._lb_pos = rotulo(topo, "", APAGADO, F_PEQ)
        self._lb_pos.pack(side="right")
        topo.bind("<Configure>", lambda e: self._lb_pos.pack(side="right") if e.width > estilo.px(395)
                  else self._lb_pos.pack_forget())
        mold = painel(f)
        mold.pack(fill="x", pady=(0, 5))
        self._lb_faz = rotulo(mold.dentro, "", TEXTO, F_PEQ, bg=LISTA, justify="left")
        self._lb_faz.pack(fill="x", padx=5, pady=3)
        self._abas(f, [("Rota", self._cave_rota), ("Mapa", self._cave_mapa), ("Opções", self._cave_opcoes)])

    # ---- gravar / seguir / parar
    def _cave_guardar(self):
        """Lembra a rota para o Desfazer."""
        cv = self.m.cfg["cavebot"]
        self._passado.append((self.m, copy.deepcopy(cv["rota"]), cv.get("nome", "")))
        del self._passado[:-40]

    def _cave_gravar(self):
        cv = self.m.cfg["cavebot"]
        if cv["gravando"]:
            self._cave_parar()
            return
        r = "nova"
        if cv["rota"]:
            qual = f"A rota '{cv['nome']}'" if cv.get("nome") else "Uma rota sem nome"
            r = self._perguntar(f"{qual} está na tela ({len(cv['rota'])} pontos). O que você quer gravar?",
                                [("Rota nova", "nova"), ("Continuar esta", "continuar"), ("Cancelar", None)])
            if r is None:
                return
        if r == "nova":
            self._cave_guardar()
            if self._digitado.get(self.m.personagem, "").lower() in self._nomes_de_rota():
                self._digitado.pop(self.m.personagem, None)  # era o nome da rota antiga
            with self.m.trava:
                cv["rota"], cv["nome"] = [], ""
                self.m.cave.reiniciar()
        self._ligar_modulo("cavebot", False)
        self.m.cave._antes = None
        cv["gravando"] = True
        self.m.novidades_cave = True
        self.m.registro.anotar("Comecei a gravar")
        win.bip(1500, 90)
        self._mostrar("cavebot")

    def _cave_seguir(self):
        cv = self.m.cfg["cavebot"]
        if not cv["rota"]:
            messagebox.showinfo("Rookbot", "Ainda não tem rota: grave uma ou abra uma salva.", parent=self.root)
            return
        if not self._cave_conferir(quieto=True):
            return
        cv["gravando"] = False
        pos = self.m.cave.pos
        self.m.cave.reiniciar()
        if pos:  # começa do ponto mais perto aonde dá para chegar andando
            self.m.cave.indice = self.m.cave._reencontrar(pos) or 0
        self._ligar_modulo("cavebot", True)
        if not self.m.ligado:
            self.m.alternar()
        self.m.registro.anotar(f"Seguindo a rota '{cv.get('nome') or 'sem nome'}' ({len(cv['rota'])} pontos)")
        self.m.novidades_cave = True

    def _cave_parar(self):
        cv = self.m.cfg["cavebot"]
        if cv["gravando"]:
            cv["gravando"] = False
            self.m.cave._marca = None
            self.m.registro.anotar(f"Parei de gravar ({len(cv['rota'])} pontos)")
            self._salvar_depois()
            if cv["rota"] and not cv.get("nome"):
                self._cave_dar_nome()
            if self._aba.get("cavebot", 0) == 0:
                self._mostrar("cavebot")
            if cavebot.conferir(cv["rota"]):
                self._cave_conferir(quieto=True, seguir=False)
        self._ligar_modulo("cavebot", False)
        win.bip(700, 90)

    @staticmethod
    def _nomes_de_rota():
        return {n.lower() for n in cavebot.rotas_salvas()}

    def _cave_dar_nome(self):
        """Terminou de gravar uma rota nova: salva com o nome digitado, ou pergunta. Nunca por cima de outra."""
        cv = self.m.cfg["cavebot"]
        n = self._digitado.get(self.m.personagem, "").strip()
        while not n or n.lower() in self._nomes_de_rota():
            texto = f"Já existe uma rota '{n}'. Escolha outro nome:" if n else \
                f"Gravei {len(cv['rota'])} pontos. Que nome quer dar para esta rota?"
            n = self._perguntar(texto, [("Salvar", "ok"), ("Agora não", None)], campo=n)
            if n is None:
                return
            n = n.strip()
        try:
            cavebot.salvar_rota(n, self.m.rota_limpa())
        except OSError as e:
            messagebox.showwarning("Rookbot", f"Não consegui salvar a rota: {e}", parent=self.root)
            return
        cv["nome"] = n
        self._digitado.pop(self.m.personagem, None)
        self._salvar_depois()
        self.m.registro.anotar(f"Rota nova salva: '{n}' ({len(cv['rota'])} pontos)")

    def _perguntar(self, texto, botoes, campo=None):
        """Perguntinha no estilo do bot. Devolve o valor do botão (ou o texto digitado, se tiver campo)."""
        top = tk.Toplevel(self.root, bg=PEDRA)
        top.title("Rookbot")
        top.transient(self.root)
        top.resizable(False, False)
        top.attributes("-topmost", True)
        resp = [None]
        tk.Label(top, text=texto, bg=PEDRA, fg=TEXTO, font=F, wraplength=estilo.px(330), justify="left").pack(
            padx=14, pady=(12, 8), anchor="w")
        v = tk.StringVar(value=campo or "")

        def fechar(valor):
            resp[0] = v.get() if campo is not None and valor is not None else valor
            top.destroy()
        if campo is not None:
            e = tk.Entry(top, textvariable=v, bg=LISTA, fg=TEXTO, insertbackground=TEXTO, font=F, relief="flat", bd=4)
            e.pack(fill="x", padx=14, pady=(0, 8))
            e.focus_set()
            e.bind("<Return>", lambda ev: fechar(botoes[0][1]))
        bts = tk.Frame(top, bg=PEDRA)
        bts.pack(padx=14, pady=(0, 12), anchor="e")
        for nome, valor in botoes:
            botao(bts, nome, lambda valor=valor: fechar(valor)).pack(side="left", padx=2)
        top.bind("<Escape>", lambda ev: fechar(None))
        top.update_idletasks()
        top.geometry(f"+{self.root.winfo_rootx() + 40}+{self.root.winfo_rooty() + 120}")
        top.grab_set()
        self.root.wait_window(top)
        return resp[0]

    def _cave_conferir(self, quieto=False, seguir=True):
        """Mostra os problemas da rota e conserta as subidas/descidas que faltam. True = pode seguir."""
        cv = self.m.cfg["cavebot"]
        probs = cavebot.conferir(cv["rota"])
        if not probs:
            if not quieto:
                messagebox.showinfo("Rookbot", f"Rota certinha: {len(cv['rota'])} pontos, sem buraco no caminho."
                                    if cv["rota"] else "A rota está vazia.", parent=self.root)
            return True
        texto = "\n".join(f"• Ponto {i + 1}: {t}" for i, t, _ in probs[:8])
        da = sum(1 for p in probs if p[2])
        if da and messagebox.askyesno("Rookbot", f"Achei {len(probs)} problema(s) na rota:\n\n{texto}\n\n"
                                      f"Quer que eu tente consertar {da}? (dá para desfazer)", parent=self.root):
            self._cave_guardar()
            with self.m.trava:
                n = self.m.cave.consertar()
            self._salvar_depois()
            self.m.registro.anotar(f"Consertei {n} mudança(s) de andar que faltavam")
            probs = cavebot.conferir(cv["rota"])
            if not probs:
                messagebox.showinfo("Rookbot", f"Consertei {n}. Os pontos novos aparecem com '?' na lista: o bot "
                                    "confirma quando passar por eles.", parent=self.root)
                return True
            texto = "\n".join(f"• Ponto {i + 1}: {t}" for i, t, _ in probs[:8])
        if not seguir or not quieto:
            if not da or probs:
                messagebox.showwarning("Rookbot", f"Para conferir na rota:\n\n{texto}", parent=self.root)
            return False
        return messagebox.askyesno("Rookbot", f"A rota ainda tem isto:\n\n{texto}\n\nSeguir mesmo assim?",
                                   parent=self.root)

    # ---- aba Rota
    def _foto_ponto(self, tipo, sobe=False):
        from PIL import ImageTk
        chave = ("ponto", tipo, sobe)
        if chave not in self._fotos:
            self._fotos[chave] = ImageTk.PhotoImage(estilo.icone_ponto(tipo, sobe, estilo.px(15)))
        return self._fotos[chave]

    def _cave_rota(self, f):
        cv = self.m.cfg["cavebot"]
        lin = tk.Frame(f, bg=PEDRA)
        lin.pack(fill="x", pady=(0, 5))
        rotulo(lin, "Rota:").pack(side="left")
        bts = tk.Frame(lin, bg=PEDRA)
        bts.pack(side="right")
        v_nome = tk.StringVar(value=self._digitado.get(self.m.personagem) or cv.get("nome", ""))
        nome = ttk.Combobox(lin, width=6, style="T.TCombobox", font=F, values=cavebot.rotas_salvas(),
                            textvariable=v_nome)
        nome._v = v_nome
        dono_nome = self.m.personagem

        def digitou():  # não perde o nome quando a tela é refeita (ex.: ao parar de gravar)
            if v_nome.get().strip() and v_nome.get().strip() != cv.get("nome", ""):
                self._digitado[dono_nome] = v_nome.get()
            else:
                self._digitado.pop(dono_nome, None)
        v_nome.trace_add("write", lambda *a: digitou())

        def por_nome(n):
            v_nome.set(n)
            self._digitado.pop(dono_nome, None)
        nome.pack(side="left", padx=4, fill="x", expand=True)

        bar2 = tk.Frame(f, bg=PEDRA)
        bar2.pack(side="bottom", fill="x", pady=(3, 0))
        bar = tk.Frame(f, bg=PEDRA)
        bar.pack(side="bottom", fill="x", pady=(5, 0))

        # jeito de subir/descer: gravando, marca a próxima (ou a que acabou de acontecer); parado, muda o selecionado
        jeito = tk.Frame(f, bg=PEDRA)
        jeito.pack(fill="x", pady=(0, 4))
        lb_jeito = rotulo(jeito, "", APAGADO, F_PEQ, justify="left")
        lb_jeito.pack(fill="x")
        b_jeitos = {}
        grade = tk.Frame(jeito, bg=PEDRA)
        grade.pack(fill="x")
        for i, (t, n) in enumerate((("step", "Escada / Buraco"), ("use", "Escada de mão"), ("rope", "Corda"),
                                    ("tera", "Exani tera"))):
            b = Botao(grade, n, lambda t=t: marcar(t), altura=24, preencher=True,
                      icone=estilo.icone_ponto(t, False, estilo.px(15)))
            b.grid(row=i // 2, column=i % 2, sticky="we", padx=(0, 2), pady=(0, 2))
            grade.columnconfigure(i % 2, weight=1, uniform="j")
            b_jeitos[t] = b

        moldura = painel(f)
        moldura.pack(fill="both", expand=True)
        caixa = moldura.dentro
        tv = ttk.Treeview(caixa, style="Rota.Treeview", columns=("pos",), show="tree", height=6, selectmode="browse")
        tv.column("#0", width=200, minwidth=110, stretch=True)
        tv.column("pos", width=estilo.px(100), minwidth=70, stretch=False, anchor="e")
        sb = ttk.Scrollbar(caixa, orient="vertical", command=tv.yview)
        tv.configure(yscrollcommand=sb.set)
        tv.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        tv.tag_configure("andar", foreground="#e8c860")
        tv.tag_configure("cab", foreground="#9ab4cc", background="#303030")
        tv.tag_configure("atual", foreground="#101010", background="#4fd04f")
        visto = {"chave": None, "indice": None}

        def tags(k, atual):
            wp = cv["rota"][k]
            return ("atual",) if atual else ("andar",) if wp["tipo"] != "walk" else ()

        def encher():
            rota = cv["rota"]
            escolhido = tv.selection()
            topo = tv.yview()[0]
            tv.delete(*tv.get_children())
            andar = None
            for k, wp in enumerate(rota):
                if wp["z"] != andar:
                    andar = wp["z"]
                    onde = "térreo" if andar == 7 else f"{abs(andar - 7)} {'abaixo' if andar > 7 else 'acima'} do térreo"
                    tv.insert("", "end", iid=f"h{k}", text=f"  Andar {andar}  ·  {onde}", tags=("cab",))
                sobe = bool(wp.get("para")) and wp["para"][2] < wp["z"]
                tv.insert("", "end", iid=str(k), image=self._foto_ponto(wp["tipo"], sobe),
                          text=f" {k + 1:>3}  {cavebot.descrever(wp)}{' ?' if wp.get('palpite') else ''}",
                          values=(f"{wp['x']}, {wp['y']}",), tags=tags(k, False))
            if cv["gravando"] and rota:
                tv.see(str(len(rota) - 1))
            else:
                tv.yview_moveto(topo)
            if escolhido and tv.exists(escolhido[0]):
                tv.selection_set(escolhido[0])
            visto["indice"] = None

        def atualizar_lista():
            rota = cv["rota"]
            chave = (len(rota), id(rota))
            if self.m.novidades_cave or visto["chave"] != chave:
                self.m.novidades_cave = False
                visto["chave"] = chave
                encher()
            i = self.m.cave.indice if self.m.modulo_ligado("cavebot") and not cv["gravando"] else None
            if i != visto["indice"]:
                for k, sim in ((visto["indice"], False), (i, True)):
                    if k is not None and k < len(rota) and tv.exists(str(k)):
                        tv.item(str(k), tags=tags(k, sim))
                        if sim:
                            tv.see(str(k))
                visto["indice"] = i
            marca = self.m.cave._marca
            txt = ("Vai subir ou descer? Se quiser, diga como (ou clique logo depois):" if cv["gravando"]
                   else "Jeito de subir/descer do ponto selecionado:")
            if lb_jeito.cget("text") != txt:
                lb_jeito.config(text=txt)
            k = sel()
            agora = marca[0] if cv["gravando"] and marca else \
                (rota[k]["tipo"] if k is not None and k < len(rota) and not cv["gravando"] else None)
            for t, b in b_jeitos.items():
                b.selecionar(t == agora)
            self._cave_estado()

        def sel():
            s_ = tv.selection()
            return int(s_[0]) if s_ and not s_[0].startswith("h") else None

        def mexeu(k=None):
            self._salvar_depois()
            self.m.novidades_cave = True
            atualizar_lista()
            if k is not None and tv.exists(str(k)):
                tv.selection_set(str(k))
                tv.see(str(k))

        def marcar(t):
            if cv["gravando"]:
                k = sel()
                if k is not None and k < len(cv["rota"]) and cv["rota"][k]["tipo"] != "walk":
                    with self.m.trava:  # escolheu uma subida/descida na lista: é essa que quer trocar
                        self.m.cave.trocar_tipo(k, t)
                    tv.selection_remove(tv.selection())
                else:
                    self.m.cave.marcar(t)
                win.bip(1300, 60)
                atualizar_lista()
                return
            k = sel()
            if k is None or cv["rota"][k]["tipo"] == "walk":
                messagebox.showinfo("Rookbot", "Selecione na lista um ponto amarelo (subida ou descida).",
                                    parent=self.root)
                return
            self._cave_guardar()
            with self.m.trava:
                self.m.cave.trocar_tipo(k, t)
            mexeu(k)

        def salvar():
            n = nome.get().strip()
            if not n:
                messagebox.showinfo("Rookbot", "Escreva um nome para a rota (ex.: Troll Cave).", parent=self.root)
                return
            if not cv["rota"]:
                messagebox.showinfo("Rookbot", "A rota está vazia.", parent=self.root)
                return
            if n.lower() != cv.get("nome", "").lower() and n.lower() in self._nomes_de_rota() and not messagebox.askyesno(
                    "Rookbot", f"Já existe uma rota '{n}'. Trocar por esta?", parent=self.root):
                return
            cv["nome"] = n
            cavebot.salvar_rota(n, self.m.rota_limpa())
            por_nome(n)
            nome["values"] = cavebot.rotas_salvas()
            self._salvar_depois()
            messagebox.showinfo("Rookbot", f"Rota '{n}' salva ({len(cv['rota'])} pontos).", parent=self.root)

        def carregar(ev=None):
            n = nome.get().strip()
            if cv["gravando"]:
                por_nome(cv.get("nome", ""))
                messagebox.showinfo("Rookbot", "Você está gravando. Clique em Parar antes de abrir outra rota.",
                                    parent=self.root)
                return
            if n not in cavebot.rotas_salvas():
                messagebox.showinfo("Rookbot", "Escolha uma rota salva na lista.", parent=self.root)
                return
            try:
                rota = cavebot.carregar_rota(n)
            except (OSError, ValueError):
                messagebox.showwarning("Rookbot", "Não consegui abrir essa rota.", parent=self.root)
                return
            self._cave_guardar()
            with self.m.trava:
                cv["rota"], cv["nome"], cv["gravando"] = rota, n, False
                self.m.cave.reiniciar()
            por_nome(n)
            mexeu()

        def limpar():
            if cv["rota"] and not messagebox.askyesno(
                    "Rookbot", "Limpar a lista?\n(a rota salva continua guardada, e dá para desfazer)",
                    parent=self.root):
                return
            self._cave_guardar()
            with self.m.trava:
                cv["rota"], cv["nome"] = [], ""  # lista vazia = rota nova: não pode herdar o nome da antiga
                self.m.cave.reiniciar()
            por_nome("")
            mexeu()

        def apagar():
            k = sel()
            if k is not None:
                self._cave_guardar()
                with self.m.trava:
                    del cv["rota"][k]
                    if k < self.m.cave.indice:
                        self.m.cave.indice -= 1
                mexeu(min(k, len(cv["rota"]) - 1))

        def mover(d):
            k = sel()
            if k is None or not 0 <= k + d < len(cv["rota"]):
                return
            self._cave_guardar()
            with self.m.trava:
                r = cv["rota"]
                r[k], r[k + d] = r[k + d], r[k]
            mexeu(k + d)

        def desfazer():
            if cv["gravando"]:
                if cv["rota"]:
                    with self.m.trava:
                        cv["rota"].pop()
                    mexeu()
                return
            while self._passado:
                dono, rota, antigo = self._passado.pop()
                if dono is self.m:
                    with self.m.trava:
                        cv["rota"], cv["nome"] = rota, antigo
                        self.m.cave.reiniciar()
                    por_nome(antigo)
                    mexeu()
                    return
            win.bip(500, 60)

        def aqui():
            pos = self.m.cave.pos
            if pos is None:
                messagebox.showinfo("Rookbot", "Ainda não sei onde você está (minimapa).", parent=self.root)
                return
            k = sel()
            k = len(cv["rota"]) if k is None else k + 1
            self._cave_guardar()
            with self.m.trava:
                cv["rota"].insert(k, {"tipo": "walk", "x": pos[0], "y": pos[1], "z": pos[2]})
            mexeu(k)

        def comecar(ev=None):
            k = sel()
            if k is not None:
                self.m.cave.reiniciar()
                self.m.cave.indice = k
                atualizar_lista()

        nome.bind("<<ComboboxSelected>>", carregar)
        botao(bts, "Abrir", carregar, 4).pack(side="left", padx=1)
        botao(bts, "Salvar", salvar, 4).pack(side="left", padx=1)
        for txt, cmd in (("↶ Desfazer", desfazer), ("▲", lambda: mover(-1)), ("▼", lambda: mover(1)),
                         ("Apagar", apagar), ("Limpar tudo", limpar)):
            botao(bar, txt, cmd, 2).pack(side="left", padx=1)
        for txt, cmd in (("Ponto aqui", aqui), ("Começar deste", comecar), ("Conferir rota", self._cave_conferir)):
            botao(bar2, txt, cmd, 2).pack(side="left", padx=1)
        tv.bind("<Double-1>", comecar)
        tv.bind("<Delete>", lambda e: apagar())
        self._encher_cave = atualizar_lista
        atualizar_lista()

    def _cave_estado(self):
        """Linha de estado e posição no alto do CaveBot."""
        m, cv = self.m, self.m.cfg["cavebot"]
        pos = m.status.get("pos")
        self._lb_pos.config(text=f"{pos[0]}, {pos[1]}\nandar {pos[2]}" if pos else "posição: ?", justify="right",
                            fg=VERDE if pos else LARANJA)
        if cv["gravando"]:
            ult = next((w for w in reversed(cv["rota"]) if w["tipo"] != "walk"), None)
            txt, cor = f"Gravando: {len(cv['rota'])} pontos" + (
                f" · última mudança de andar: {cavebot.descrever(ult)}" if ult else ""), "#ff8080"
            if not pos:
                txt, cor = "Gravando, mas não estou enxergando o minimapa agora", LARANJA
        elif m.modulo_ligado("cavebot") and m.ligado:
            txt, cor = m.cave.aviso or m.cave.fazendo or "Começando…", LARANJA if m.cave.aviso else VERDE
        elif m.modulo_ligado("cavebot"):
            txt, cor = "Pronto: falta ligar o bot lá em cima", APAGADO
        else:
            n = len(cv["rota"])
            txt, cor = f"Parado · {n} pontos na rota" if n else "Parado · aperte Gravar e ande pela caverna", APAGADO
        if self._lb_faz.cget("text") != txt:
            self._lb_faz.config(text=txt)
        self._lb_faz.config(fg=cor)
        self._bt_gravar.selecionar(bool(cv["gravando"]))
        self._bt_seguir.selecionar(bool(m.modulo_ligado("cavebot") and m.ligado and not cv["gravando"]))

    # ---- aba Mapa
    def _cave_mapa(self, f):
        """A rota desenhada em cima do mapa explorado, andar por andar."""
        from PIL import Image, ImageDraw, ImageTk
        cv = self.m.cfg["cavebot"]
        est = {"z": None, "chave": None}
        barra = tk.Frame(f, bg=PEDRA)
        barra.pack(fill="x", pady=(0, 4))
        lb = rotulo(barra, "")

        def andar(d):
            est["z"] = max(0, min(15, (est["z"] if est["z"] is not None else 7) + d))
            desenhar()
        botao(barra, "◀ Subir", lambda: andar(-1), 2).pack(side="left")
        lb.pack(side="left", padx=8)
        botao(barra, "Descer ▶", lambda: andar(1), 2).pack(side="left")
        botao(barra, "Onde estou", lambda: (est.update(z=None), desenhar()), 2).pack(side="right")
        moldura = painel(f)
        moldura.pack(fill="both", expand=True)
        tela = tk.Label(moldura.dentro, bg="#101010", bd=0)
        tela.pack(fill="both", expand=True)
        tela.pack_propagate(False)
        rotulo(f, "Amarelo = pontos da rota · azul = subida/descida · branco = você", APAGADO, F_PEQ).pack(anchor="w")

        def desenhar():
            rota, pos = cv["rota"], self.m.cave.pos
            auto = pos[2] if pos else rota[0]["z"] if rota else 7
            z = est["z"] if est["z"] is not None else auto
            lw, lh = max(40, moldura.winfo_width() - 4), max(40, moldura.winfo_height() - 4)
            chave = (z, pos, len(rota), lw, lh, self.m.cave.indice)
            if chave == est["chave"]:
                return
            est["chave"] = chave
            lb.config(text=f"Andar {z}")
            pts = [(w["x"], w["y"]) for w in rota if w["z"] == z]
            vistos = pts or ([pos[:2]] if pos else [])
            img = Image.new("RGB", (lw, lh), (16, 16, 16))
            d = ImageDraw.Draw(img)
            if not vistos:
                d.text((10, 10), "Nada da rota neste andar.", font=estilo.fonte(10), fill=(140, 140, 140))
            else:
                cx = (min(p[0] for p in vistos) + max(p[0] for p in vistos)) / 2
                cy = (min(p[1] for p in vistos) + max(p[1] for p in vistos)) / 2
                larg = max(p[0] for p in vistos) - min(p[0] for p in vistos) + 14
                alt = max(p[1] for p in vistos) - min(p[1] for p in vistos) + 14
                e = max(2, min(12, int(min(lw / larg, lh / alt))))
                x0, y0 = int(cx - lw / e / 2), int(cy - lh / e / 2)
                andares = self.m.mapa.andares.get(z)
                if andares:
                    ax, ay, ref = andares
                    fundo = Image.fromarray(ref).crop((x0 - ax, y0 - ay, x0 - ax + lw // e + 1, y0 - ay + lh // e + 1))
                    img.paste(fundo.resize((fundo.width * e, fundo.height * e), Image.NEAREST).point(lambda v: v * 0.6))

                def px_(x, y):
                    return (x - x0) * e + e / 2, (y - y0) * e + e / 2
                for a, b in zip(rota, rota[1:] + rota[:1]):
                    ini = a.get("para") or (a["x"], a["y"], a["z"])
                    if ini[2] == z == b["z"]:
                        d.line([px_(*ini[:2]), px_(b["x"], b["y"])], fill=(255, 226, 90), width=2)
                for k, w in enumerate(rota):
                    if w["z"] != z:
                        continue
                    x, y = px_(w["x"], w["y"])
                    if w["tipo"] == "walk":
                        d.ellipse([x - 3, y - 3, x + 3, y + 3], fill=(255, 226, 90), outline=(0, 0, 0))
                    else:
                        a = w.get("alvo") or [0, 0]
                        x, y = px_(w["x"] + a[0], w["y"] + a[1])
                        sobe = w.get("para") and w["para"][2] < w["z"]
                        t = 7
                        tri = [(x, y - t), (x - t, y + t), (x + t, y + t)] if sobe else \
                            [(x, y + t), (x - t, y - t), (x + t, y - t)]
                        d.polygon(tri, fill=(90, 170, 255), outline=(0, 0, 0))
                if pos and pos[2] == z:
                    x, y = px_(pos[0], pos[1])
                    d.ellipse([x - 5, y - 5, x + 5, y + 5], fill=(255, 255, 255), outline=(200, 0, 0), width=2)
            tela.foto = ImageTk.PhotoImage(img)
            tela.config(image=tela.foto)

        def vivo():
            desenhar()
            self._cave_estado()
        if not self.m.mapa.andares:
            try:
                self.m.mapa.carregar()
            except Exception:
                pass
        self._desenhar_mapa = vivo
        self.root.after(50, lambda: self._desenhar_mapa and self._desenhar_mapa())

    # ---- aba Opções
    def _cave_opcoes(self, f):
        cv = self.m.cfg["cavebot"]
        self._titulo(f, "Gravar")
        self._linha(f, "Um ponto a cada", lambda l: self._numero(l, cv, "distancia", 3, 20), "quadrados")
        self._titulo(f, "Subir")
        self._linha(f, "Tecla da corda:", lambda l: SetKey(l, cv, "corda", self._salvar_depois),
                    dica="Sem tecla, o bot procura a corda na barra de ações e clica nela.")
        self._linha(f, "Tecla do exani tera:", lambda l: SetKey(l, cv, "tecla_tera", self._salvar_depois),
                    dica="Sem tecla, o bot escreve a magia no chat.")
        self._linha(f, "", lambda l: self._check(l, cv, "tirar_corpo", "Tirar corpos de cima do lugar de subir"))
        self._titulo(f, "Monstros no caminho")
        self._linha(f, "", lambda l: self._check(l, cv, "parar_atacar", "Parar para matar"))
        self._linha(f, "Desistir se não perder vida em", lambda l: self._numero(l, cv, "desistir_s", 3, 300),
                    "segundos", dica="Para monstro atrás da parede. 0 = nunca desiste.")
        self._encher_cave = self._cave_estado

    # -- Distância (arco, besta, lança)
    def _sec_distancia(self, f):
        d, t = self.m.cfg["distancia"], self.m.cfg["targeting"]
        teclas = ["Nenhum"] + win.NOMES_TECLAS
        self._rodape(f, "distancia")
        self._titulo(f, "Caçar de longe")
        self._linha(f, "Ficar de", lambda l: self._numero(l, d, "minima", 2, 6), "a",
                    lambda l: self._numero(l, d, "maxima", 2, 7), "quadrados dos monstros",
                    dica="O Ataque também precisa estar ligado. O bot olha todos os monstros da tela e recua com as "
                         "setas, sem entrar em beco, parede ou buraco.")
        self._linha(f, "Tecla de Parado (Stand):", lambda l: self._escolha(l, t, "tecla_stand", teclas, 9),
                    dica="A mesma do Hotkeys do jogo: sem ela, o personagem pode correr atrás do monstro.")
        self._titulo(f, "Flechas no quiver")
        extra = tk.Frame(f, bg=PEDRA)

        def mostrar():
            for w in extra.winfo_children():
                w.destroy()
            modo = d.get("repor", "Nunca")
            if modo == "Nunca":
                rotulo(extra, "O bot não mexe nas flechas.", APAGADO, F_PEQ).pack(anchor="w")
                return
            if modo == "Tecla":
                self._linha(extra, "Tecla das flechas:", lambda l: self._escolha(l, d, "tecla", teclas, 9),
                            dica="No jogo, ponha a flecha (ou bolt) na barra de ações como 'Equip', com esta tecla.")
            else:
                self._linha(extra, "", lambda l: botao(l, "Marcar mochila e quiver", self._posicoes),
                            dica="Deixe a mochila das flechas e o quiver abertos no jogo e marque um quadradinho "
                                 "em cima das flechas e outro dentro do quiver.")
            self._linha(extra, "Puxar a cada", lambda l: self._numero(l, d, "a_cada_s", 4, 600), "segundos de luta",
                        lambda l: botao(l, "Testar agora", testar),
                        dica="Também puxa na hora se o monstro parar de perder vida. Se mesmo assim não resolver, "
                             "toca o alarme: devem ter acabado as flechas.")
            lb = rotulo(extra, "", VERDE, F_PEQ)
            lb.pack(anchor="w")

            def vivo():
                txt = self.m.avisos.get("distancia") or self.m.longe.estado
                if lb.cget("text") != txt:
                    lb.config(text=txt)
            self._encher_hist = vivo

        def testar():
            if not self.m.hwnd:
                messagebox.showinfo("Rookbot", "Escolha o personagem primeiro.", parent=self.root)
                return
            if self.m.longe.repor(d.get("repor", "Nunca")):
                self.m.longe.estado = "Teste feito: veja no jogo se as flechas entraram no quiver."

        self._linha(f, "Repor:", lambda l: self._escolha(l, d, "repor", {
            "Nunca": "Não repor", "Tecla": "Com uma tecla do jogo", "Arrastar": "Arrastando da mochila"}, 22, mostrar))
        extra.pack(fill="x")
        mostrar()

    def _sec_settings(self, f):
        self._abas(f, [("Geral", self._aj_geral), ("Alarmes", self._aj_alarmes), ("Celular", self._telegram),
                       ("Histórico", self._aj_historico)])

    def _aj_geral(self, f):
        cfg = self.m.cfg
        self._titulo(f, "Bot")
        self._linha(f, "Atalho para ligar/desligar tudo:",
                    lambda l: SetKey(l, cfg["atalhos"], "bot", self._salvar_depois))
        self._linha(f, "", lambda l: self._check(l, cfg["targeting"], "clicar_atras",
                                                 "Clicar com o jogo atrás de outra janela"))
        self._titulo(f, "O que o bot enxerga")
        self._linha(f, "", lambda l: botao(l, "Ajustar posições", self._posicoes),
                    dica="Use se o bot não achar a vida, a Battle List, o minimapa ou a tela do jogo.")
        self._titulo(f, "Atualização")

        def agora():
            if self.atu.pronto:
                self._instalar_se_pode(forcar=True)
            elif not atualizar.eh_exe():
                messagebox.showinfo("Rookbot", "Atualização só funciona no Rookbot.exe.", parent=self.root)
            else:
                self.atu.conferir()
                messagebox.showinfo("Rookbot", "Procurando versão nova… se tiver, aparece no topo e instala "
                                               "sozinho quando o bot estiver desligado.", parent=self.root)
        self._linha(f, "", lambda l: self._check(l, cfg["geral"], "auto_update", "Atualizar sozinho"),
                    lambda l: botao(l, "Atualizar agora", agora))
        rotulo(f, f"Versão {VERSAO} · tudo fica guardado em:\n{config.PASTA}", APAGADO, F_PEQ,
               justify="left").pack(side="bottom", anchor="w", fill="x", pady=6)

    def _aj_alarmes(self, f):
        g = self.m.cfg["geral"]
        self._titulo(f, "Tocar o alarme quando")
        for k, t in (("alarme", "Aparecer o !check do servidor (você responde)"),
                     ("al_jogador", "Jogador ou nome desconhecido na Battle List"),
                     ("al_parado", "CaveBot ficar parado 2 minutos"), ("al_jogo", "O jogo fechar ou cair")):
            self._linha(f, "", lambda l, k=k, t=t: self._check(l, g, k, t))
        self._linha(f, "A vida ficar abaixo de", lambda l: self._numero(l, g, "al_vida", 3, 99), "%  (0 = nunca)")
        self._linha(f, "", lambda l: botao(l, "Testar o som", lambda: win.bip(1800, 300)))

    def _aj_historico(self, f):
        """O que o bot andou fazendo + o pacote para mandar para o Claude."""
        rotulo(f, "Travou ou fez besteira? Clique em 'Juntar para o Claude' e mande o arquivo .zip na conversa. Vai "
                  "junto: histórico, rotas, mapa, configurações e prints da hora do problema (o print mostra o "
                  "seu jogo e o chat). O token do Telegram não vai.",
               APAGADO, F_PEQ, justify="left").pack(fill="x", pady=(0, 4))
        bts = tk.Frame(f, bg=PEDRA)
        bts.pack(side="bottom", fill="x", pady=(5, 0))
        moldura = painel(f)
        moldura.pack(fill="both", expand=True)
        tx = tk.Text(moldura.dentro, bg=LISTA, fg=TEXTO, font=F_PEQ, bd=0, highlightthickness=0, wrap="word", height=6,
                     state="disabled", padx=6, pady=4)
        sb = ttk.Scrollbar(moldura.dentro, orient="vertical", command=tx.yview)
        tx.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        tx.pack(side="left", fill="both", expand=True)
        visto = [None]

        def encher():
            linhas = list(self.m.registro.ultimos)
            chave = (len(linhas), linhas[-1] if linhas else None)
            if chave == visto[0]:
                return
            visto[0] = chave
            tx.config(state="normal")
            tx.delete("1.0", "end")
            tx.insert("end", "\n".join(linhas) or "Nada ainda: o histórico começa quando você ligar o bot.")
            tx.config(state="disabled")
            tx.see("end")
        self._encher_hist = encher
        encher()

        def juntar():
            for m in set(self.motores.values()) | {self.m}:
                m.salvar()
            try:
                self.m.mapa.salvar_aprendido()
                arq = registro.pacote(set(self.motores.values()) | {self.m})
            except OSError as e:
                messagebox.showwarning("Rookbot", f"Não consegui juntar: {e}", parent=self.root)
                return
            abrir(arq)
            messagebox.showinfo("Rookbot", f"Pronto! Mande este arquivo:\n{arq}", parent=self.root)

        def abrir(arq=None):
            if os.name == "nt":
                os.makedirs(config.PASTA, exist_ok=True)
                subprocess.Popen(f'explorer /select,"{arq}"' if arq else f'explorer "{config.PASTA}"')
        botao(bts, "Juntar para o Claude", juntar).pack(side="left", padx=(0, 2))
        botao(bts, "Salvar print", self._print).pack(side="left", padx=2)
        botao(bts, "Abrir a pasta", abrir).pack(side="left", padx=2)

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
                resultado.config(text="Achei! Agora clique em Testar.", fg=VERDE)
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
        botao(bts, "Achar Chat ID", achar).pack(side="left", padx=(0, 2))
        botao(bts, "Testar", testar).pack(side="left")
        resultado.grid(row=4, column=0, columnspan=3, sticky="we")
        rotulo(caixa, "Como criar: no Telegram, fale com @BotFather → /newbot → copie o token e cole aqui. "
                      "Mande um 'oi' para o seu bot e clique em Achar Chat ID.", APAGADO, F_PEQ,
               justify="left").grid(row=5, column=0, columnspan=3, sticky="we", pady=(2, 0))
        caixa.columnconfigure(2, weight=1)

    # -- Targeting
    def _sec_targeting(self, f):
        self._rodape(f, "targeting")
        self._abas(f, [("Monstros", self._atq_monstros), ("Opções", self._atq_opcoes)])

    def _atq_opcoes(self, f):
        t = self.m.cfg["targeting"]
        teclas = ["Nenhum"] + win.NOMES_TECLAS
        self._titulo(f, "Quem atacar primeiro")
        self._linha(f, "Prioridade:", lambda l: self._escolha(l, t, "prioridade", PRIORIDADES, 17))
        self._titulo(f, "Jeito de lutar")
        self._linha(f, "Modo:", lambda l: self._escolha(l, t, "modo", {k: v for k, v in MODOS.items()
                                                                      if k != "Default"}, 17),
                    dica="Vale para todos os monstros; na aba Monstros, o botão Modo muda só para um. "
                         "Com 'Distância' ligada no menu, o padrão vira manter distância.")
        self._linha(f, "", lambda l: self._check(l, t, "encostar", "Cercado, lutar num canto: a partir de"),
                    lambda l: self._numero(l, t, "encostar_n", 2, 8), "monstros",
                    dica="Anda até 4 quadrados para um canto, beirada ou corredor, onde menos monstros alcançam você. "
                         "Combina com a prioridade 'Mais perto'.")
        self._linha(f, "Tecla de Perseguir (Chase):", lambda l: self._escolha(l, t, "tecla_chase", teclas, 9))
        self._linha(f, "Tecla de Parado (Stand):", lambda l: self._escolha(l, t, "tecla_stand", teclas, 9),
                    dica="Ponha as mesmas teclas no Hotkeys do jogo.")

    def _atq_monstros(self, f):
        t = self.m.cfg["targeting"]
        add = tk.Frame(f, bg=PEDRA)
        add.pack(side="bottom", fill="x", pady=(6, 0))
        rotulo(add, "Nome:").pack(side="left")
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
            tv.insert("", "end", iid="todos", text=("  ✔ " if t["todos"] else "  ✘ ") + "Todos os monstros novos",
                      tags=("on" if t["todos"] else "off",))
            for i, c in enumerate(cri):
                img = self._foto_mascara(c.get("mascara")) if c.get("mascara") else ""
                txt = c["nome"] + ("" if c.get("mascara") else "  · ainda não visto")
                if c.get("modo", "Default") != "Default":
                    txt += f"  [{MODOS.get(c['modo'], c['modo'])}]"
                tv.insert("", "end", iid=str(i), text=("  ✔ " if c["atacar"] else "  ✘ ") + txt, image=img,
                          tags=("on" if c["atacar"] else "off",))
            n = len(self.m.desconhecidos)
            self._lb_desc.config(text=f"Jogadores/NPCs ignorados: {n}" if n else
                                 "Jogadores e NPCs nunca são atacados.")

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
            ordem = list(MODOS)
            c["modo"] = ordem[(ordem.index(m) + 1) % len(ordem)] if m in ordem else "Default"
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
        botao(add, "Atacar", lambda: adicionar(True), 6).pack(side="left", padx=1)
        botao(add, "Ignorar", lambda: adicionar(False), 6).pack(side="left", padx=1)
        botao(bar, "✔/✘ Ataca", alternar, 5).pack(side="left", padx=1)
        botao(bar, "Apagar", apagar, 6).pack(side="left", padx=1)
        botao(bar, "Modo", trocar_modo, 5).pack(side="left", padx=1)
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
            self.root.geometry(getattr(self, "_geo_aberta", "560x620"))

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
        estado = ("● LIGADO", VERDE) if self.m.ligado else ("● DESLIGADO", VERMELHO)
        if getattr(self, "_estado_liga", None) != estado:
            self._estado_liga = estado
            self.bt_liga.config(text=estado[0], fg=estado[1])
        for m in list(self.motores.values()) or [self.m]:
            while not m.pedidos.empty():
                mod = m.pedidos.get()
                if m is self.m:
                    self._trocar_modulo(mod)
                else:
                    m.cfg["ligado"][mod] = not m.cfg["ligado"][mod]
                    m.salvar()
                    win.bip(1500 if m.modulo_ligado(mod) else 700, 90)
        self._luzes()
        ativos = [n for k, n in config.NOMES_MODULOS.items() if self.m.modulo_ligado(k)]
        msg = st.get("msg", "")
        problema = "vida" not in st and msg  # jogo não achado, minimizado, erro...
        linhas = [problema] if problema else []
        if self.m.cfg["cavebot"].get("gravando"):
            linhas.append("● Gravando a rota")
        elif self.m.ligado and self.m.modulo_ligado("cavebot") and self.m.cave.fazendo:
            linhas.append(self.m.cave.fazendo)
        if not ativos:
            linhas.append("Nenhuma parte ligada: clique na luz ao lado do nome, no menu.")
        elif not self.m.ligado:
            linhas.append("Pronto: " + ", ".join(ativos) + ". Clique em DESLIGADO para começar.")
        linhas += list(self.m.avisos.values())
        if self.m.alerta:
            linhas.append("Alarme: " + self.m.alerta)
        if self.atu.pronto:
            if any(m.ligado for m in set(self.motores.values()) | {self.m}):
                linhas.append(f"Versão {self.atu.nova} pronta: instala quando o bot estiver desligado "
                              f"(ou Ajustes → Atualizar agora).")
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
        for nome in ("_encher_cave", "_desenhar_mapa", "_encher_hist"):
            f = getattr(self, nome, None)
            if f:
                try:
                    f()
                except tk.TclError:
                    setattr(self, nome, None)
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
        top.title("Não reconhecidos")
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
        top.title({"healing": "Cura", "food": "Comida", "spells": "Magia",
                   "runes": "Runa"}[tipo])
        top.configure(bg=PEDRA)
        top.attributes("-topmost", True)
        top.resizable(False, False)
        top.transient(pai)
        g = tk.Frame(top, bg=PEDRA)
        g.pack(padx=10, pady=10)
        lin = 0
        if tipo in ("healing", "spells"):
            rotulo(g, "Quando:").grid(row=lin, column=0, sticky="e", pady=3)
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
        rotulo(g, "Usar:").grid(row=lin, column=0, sticky="e", pady=3)
        self.tipo_acao = tk.StringVar(value={"item": "Item", "magia": "Magia", "tecla": "Tecla"}[a["tipo"]])
        tr = tk.Frame(g, bg=PEDRA)
        tr.grid(row=lin, column=1, sticky="w")
        for t in ("Item", "Magia", "Tecla"):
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
        rotulo(self.linha_magia, "Magia:").pack(side="left", padx=(16, 4))
        self.magia = tk.StringVar(value=a["texto"])
        ttk.Entry(self.linha_magia, textvariable=self.magia, width=26, style="T.TEntry", font=F).pack(side="left")
        lin += 1

        self.linha_tecla = tk.Frame(g, bg=PEDRA)
        self.linha_tecla.grid(row=lin, column=0, columnspan=2, sticky="w", pady=3)
        rotulo(self.linha_tecla, "Tecla:").pack(side="left", padx=(16, 4))
        self.tecla = tk.StringVar(value=a["tecla"])
        ttk.Combobox(self.linha_tecla, values=win.NOMES_TECLAS, state="readonly", width=10, textvariable=self.tecla,
                     style="T.TCombobox", font=F).pack(side="left")
        lin += 1

        if "espera_ms" in self.r:
            rotulo(g, "Espera:").grid(row=lin, column=0, sticky="e", pady=3)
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
        botao(bts, "Cancelar", top.destroy, 8).pack(side="left")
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
        for w, nome in ((self.linha_item, "Item"), (self.linha_magia, "Magia"), (self.linha_tecla, "Tecla")):
            if nome == t:
                w.grid()
            else:
                w.grid_remove()
        self.dica.config(text={
            "Item": "O item precisa estar na barra de ações do jogo (pode ser em espaço sem tecla). "
                    "O bot acha o item pela imagem e clica nele. Potion: 'Use on yourself'. "
                    "Runa: 'Use on target'.",
            "Magia": "O bot digita a magia no chat e aperta Enter (deixe o jogo com 'Chat On').",
            "Tecla": "A tecla onde a magia/item está na barra de ações do jogo.",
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
        t = {"Item": "item", "Magia": "magia", "Tecla": "tecla"}[self.tipo_acao.get()]
        if t == "item" and self.item.get().strip() not in itens.ITENS:
            messagebox.showwarning("Rookbot", "Escolha um item da lista.", parent=self.top)
            return
        r["acao"] = config.acao(t, self.item.get().strip(), self.tecla.get(), self.magia.get().strip())
        self.ao_salvar(r)
        self.top.destroy()


class Posicoes:
    """Mostra o print do jogo e deixa arrastar um retângulo para cada parte."""
    CORES = {"vida": "#ff4040", "mana": "#4080ff", "battle": "#40ff70", "chat": "#ff9a20", "barra": "#ffff40",
             "minimapa": "#ff40ff", "jogo": "#40ffff", "mochila": "#c8ff90", "quiver": "#ffc8ff"}
    NOMES = {"vida": "Vida", "mana": "Mana", "battle": "Battle List", "chat": "Chat (alarme)",
             "barra": "Barras de ação", "minimapa": "Minimapa", "jogo": "Tela do jogo",
             "mochila": "Flechas (mochila)", "quiver": "Quiver"}

    def __init__(self, pai, motor):
        from PIL import Image, ImageTk
        self.m = motor
        self.img = motor.ultima_img
        h, w = self.img.shape[:2]
        self.esc = min(1.0, 1100 / w, 650 / h)
        self.top = tk.Toplevel(pai)
        self.top.title("Ajustar posições")
        self.top.attributes("-topmost", True)
        self.top.configure(bg=PEDRA)
        barra = tk.Frame(self.top, bg=PEDRA)
        barra.pack(fill="x")
        self.qual = tk.StringVar(value="vida")
        for k, n in self.NOMES.items():
            tk.Radiobutton(barra, text=n, value=k, variable=self.qual, fg=self.CORES[k], bg=PEDRA,
                           selectcolor=LISTA, activebackground=PEDRA, font=F, bd=0, highlightthickness=0).pack(side="left")
        botao(barra, "Voltar ao padrão", self._padrao).pack(side="right", padx=4, pady=2)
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
            if k in self.CORES and r:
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
