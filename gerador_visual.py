"""
gerador_visual.py — Projeto de Cálculo 2 aplicado ao Minecraft.
Explorador de relevo em blocos e derivadas, com gravação direta
em mundos do Minecraft: Java Edition.
"""

import tkinter as tk
from tkinter import ttk, messagebox
from concurrent.futures import ThreadPoolExecutor
import math
from queue import Empty, SimpleQueue
from threading import Thread

import numpy as np
from PIL import Image, ImageDraw, ImageTk

import calculo as C
import minecraft_export as M

FUNDO = "#0d151c"
PAINEL = "#16232b"
BORDA = "#30414b"
TEXTO = "#eef5f3"
SECUNDARIO = "#acbec6"
DESTAQUE = "#c9ed91"
CENA = "#101d27"

CORES_ALTURA = [(18, 35, 62), (42, 94, 126), (77, 156, 132), (232, 237, 168)]
CORES_GRADIENTE = [(25, 30, 57), (87, 59, 143), (211, 100, 129), (255, 223, 138)]
CORES_PONTOS = {"max": "#ffdd72", "min": "#84effa", "sela": "#b5f68f", "degenerado": "#eeeef0"}

AMOSTRAS = C.TAMANHO
BLOCOS = 44
CENTROS = ((np.arange(BLOCOS) + 0.5) * AMOSTRAS / BLOCOS).astype(int)
GRADE_Z, GRADE_X = np.indices((BLOCOS, BLOCOS))
CANTOS = np.array([(0, 0), (1, 0), (1, 1), (0, 1)])


def celula(indice):
    return indice * BLOCOS // AMOSTRAS


def colorir(valores, minimo, maximo, cores):
    escala = (valores - minimo) / max(maximo - minimo, 1e-9)
    cores = np.asarray(cores)
    return np.stack([
        np.interp(escala, np.linspace(0, 1, len(cores)), canal)
        for canal in cores.T
    ], axis=-1).astype(np.uint8)


class Previa:
    def __init__(self, terreno):
        self.terreno = terreno
        self.minimo, self.maximo = float(terreno.H.min()), float(terreno.H.max())
        self.pico_gradiente = float(terreno.grad.max())
        self.agua = terreno.agua
        amostras = np.ix_(CENTROS, CENTROS)
        self.blocos = terreno.superficie[amostras]
        y = terreno.Y_visual
        self.niveis = np.rint((y[amostras] - y.min()) * BLOCOS / AMOSTRAS)
        rgb = C.cores_mapa(terreno)
        self.cores = rgb[amostras]
        self.arvores = np.zeros((BLOCOS, BLOCOS), dtype=bool)
        for z, x in terreno.arvores:
            self.arvores[celula(z), celula(x)] = True

        gradiente = colorir(terreno.grad, 0, self.pico_gradiente, CORES_GRADIENTE)
        niveis = np.floor((terreno.H - self.minimo) * 12 / max(self.maximo - self.minimo, 1e-9))
        curvas = np.zeros_like(self.agua)
        curvas[:-1] |= niveis[:-1] != niveis[1:]
        curvas[:, :-1] |= niveis[:, :-1] != niveis[:, 1:]
        gradiente[curvas] = gradiente[curvas] // 2 + 65
        self.mapas = {
            "Blocos": Image.fromarray(rgb),
            "Altitude": Image.fromarray(colorir(terreno.H, self.minimo, self.maximo, CORES_ALTURA)),
            "Gradiente": Image.fromarray(gradiente),
        }


def calcular_previa(chave):
    nome, a, fx, fz, azimute, elevacao, curvas = chave
    return Previa(C.calcular_terreno(nome, a, fx, fz, sol_azimute=azimute,
                                    sol_elevacao=elevacao, curvas_nivel=curvas))


def sombrear(cor, luz):
    return tuple(int(componente * luz) for componente in cor)


class Cena:
    def __init__(self, tamanho, terreno, azimute, elevacao, zoom):
        self.imagem = Image.new("RGB", tamanho, CENA)
        self.selecao = Image.new("I", tamanho)
        desenho = ImageDraw.Draw(self.imagem)
        selecao = ImageDraw.Draw(self.selecao)
        self.cos_a, self.sen_a = math.cos(azimute), math.sin(azimute)
        self.cos_e, self.sen_e = math.cos(elevacao), math.sin(elevacao)
        self.escala, self.origem = 1, (0, 0)

        niveis = terreno.niveis
        base = -5
        celulas = np.stack((GRADE_X, GRADE_Z), axis=-1)
        cantos = celulas[:, :, None] + CANTOS
        # Enquadra as alturas reais da maquete em vez de um volume vazio acima dela.
        volume = np.vstack((
            self.projetar(CANTOS * BLOCOS, base),
            self.projetar(cantos, niveis[:, :, None]).reshape(-1, 2),
            self.projetar(cantos[terreno.arvores], niveis[terreno.arvores, None] + 3.1).reshape(-1, 2),
        ))
        largura, altura = tamanho
        extensao = np.ptp(volume, axis=0)
        self.escala = zoom * min(largura * 0.88 / extensao[0], altura * 0.87 / extensao[1])
        centro = (volume.min(axis=0) + volume.max(axis=0)) * 0.5
        self.origem = np.array((largura / 2, altura / 2)) - centro * self.escala

        for linha in range(-8, BLOCOS + 9, 4):
            for pontos in (((linha, -8), (linha, BLOCOS + 8)), ((-8, linha), (BLOCOS + 8, linha))):
                desenho.line(list(map(tuple, self.projetar(pontos, base))), fill="#1d303d")
        desenho.polygon(list(map(tuple, self.projetar(CANTOS * BLOCOS + 1, base))), fill="#0b161f")

        topos_reais = self.projetar(cantos, niveis[:, :, None])
        topos = np.rint(topos_reais).astype(int).tolist()
        ordem = np.argsort((GRADE_X * self.sen_a + GRADE_Z * self.cos_a).ravel())
        passo_x = 1 if self.sen_a >= 0 else -1
        passo_z = 1 if self.cos_a >= 0 else -1
        cantos_x = (1, 2) if passo_x == 1 else (0, 3)
        cantos_z = (3, 2) if passo_z == 1 else (0, 1)
        niveis_com_base = np.pad(niveis, 1, constant_values=base)
        faces = []
        for dx, dz, indices, luz in ((passo_x, 0, cantos_x, 0.68), (0, passo_z, cantos_z, 0.82)):
            vizinho = niveis_com_base[GRADE_Z + 1 + dz, GRADE_X + 1 + dx]
            fundo_lado = topos_reais[:, :, indices].copy()
            fundo_lado[..., 1] += ((niveis - vizinho) * self.cos_e * self.escala)[:, :, None]
            faces.append((indices, luz, vizinho, np.rint(fundo_lado).astype(int).tolist()))

        for indice in ordem:
            z, x = divmod(int(indice), BLOCOS)
            topo = [tuple(ponto) for ponto in topos[z][x]]
            y = niveis[z, x]
            material = terreno.blocos[z, x]
            cor = terreno.cores[z, x]
            codigo = z * BLOCOS + x + 1
            for (i, j), luz, vizinhos, fundos in faces:
                vizinho = vizinhos[z, x]
                if y <= vizinho:
                    continue
                fundo_i, fundo_j = map(tuple, fundos[z][x])
                aresta = [topo[i], topo[j]]
                lado = aresta + [fundo_j, fundo_i]
                queda = min(fundo_i[1] - topo[i][1], fundo_j[1] - topo[j][1])
                corte = vizinho == base
                tem_grama = material in (C.GRAMA, C.FLORES, C.ARVORE, C.MUSGO)
                solo = (117, 89, 63) if tem_grama else cor
                cor_lado = (92, 82, 73) if corte else solo
                desenho.polygon(lado, fill=sombrear(cor_lado, luz))
                selecao.polygon(lado, fill=codigo)
                if corte:
                    camada = min(queda, round(self.escala * 1.8))
                    desenho.polygon(aresta + [(px, py + camada) for px, py in reversed(aresta)],
                                    fill=sombrear(solo, luz))
                if tem_grama and queda > 3:
                    camada = min(queda, round(self.escala * 0.53))
                    desenho.polygon(aresta + [(px, py + camada) for px, py in reversed(aresta)],
                                    fill=sombrear(cor, luz))
            desenho.polygon(topo, fill=tuple(map(int, cor)))
            selecao.polygon(topo, fill=codigo)
            if terreno.arvores[z, x]:
                self.arvore(desenho, selecao, x, z, y, codigo)

        self.marcadores = self.projetar(celulas + 0.5, niveis)

    def projetar(self, pontos, y):
        x, z = np.moveaxis(np.asarray(pontos), -1, 0)
        horizontal = x * self.cos_a - z * self.sen_a
        vertical = (x * self.sen_a + z * self.cos_a) * self.sen_e - y * self.cos_e
        return np.stack((horizontal, vertical), axis=-1) * self.escala + self.origem

    def arvore(self, desenho, selecao, x, z, y, codigo):
        for largura, base, altura, cor in (
            (0.29, y, 1.65, (125, 90, 57)),
            (1.35, y + 1.15, 1.08, (72, 124, 63)),
            (0.88, y + 2.23, 0.85, (102, 155, 72)),
        ):
            cantos = CANTOS * largura + (x + (1 - largura) / 2, z + (1 - largura) / 2)
            topo = list(map(tuple, self.projetar(cantos, base + altura)))
            chao = list(map(tuple, self.projetar(cantos, base)))
            face_x = (1, 2) if self.sen_a >= 0 else (0, 3)
            face_z = (2, 3) if self.cos_a >= 0 else (0, 1)
            for (i, j), luz in ((face_x, 0.68), (face_z, 0.82)):
                lado = [topo[i], topo[j], chao[j], chao[i]]
                desenho.polygon(lado, fill=sombrear(cor, luz))
                selecao.polygon(lado, fill=codigo)
            desenho.polygon(topo, fill=cor)
            selecao.polygon(topo, fill=codigo)


def titulo(pai, texto="", *, fundo=PAINEL, cor=TEXTO, tamanho=11, peso="normal", **opcoes):
    return tk.Label(pai, text=texto, bg=fundo, fg=cor, font=("Segoe UI", tamanho, peso),
                    anchor="w", justify="left", **opcoes)


def botao(pai, texto, acao, ativo=False):
    return tk.Button(pai, text=texto, command=acao, relief="flat", borderwidth=0,
                     bg=DESTAQUE if ativo else "#22343e", fg=FUNDO if ativo else TEXTO,
                     activebackground="#ddf5b5", activeforeground=FUNDO,
                     font=("Segoe UI", 10, "bold"), padx=11, pady=7,
                     cursor="hand2", highlightthickness=1, highlightbackground=PAINEL,
                     highlightcolor=DESTAQUE)


def destacar(botoes, selecao):
    for nome, widget in botoes.items():
        widget.configure(bg=DESTAQUE if nome == selecao else "#22343e",
                         fg=FUNDO if nome == selecao else TEXTO)


def numero(valor):
    return f"{valor:.2f}".replace(".", ",")


class Explorador:
    def __init__(self, root):
        self.root = root
        self.preset = tk.StringVar(root, "Ondas")
        a, fx, fz = C.PRESETS["Ondas"]["padrao"]
        self.amplitude = tk.DoubleVar(root, a)
        self.freq_x = tk.DoubleVar(root, fx)
        self.freq_z = tk.DoubleVar(root, fz)
        self.sol_az = tk.DoubleVar(root, 45)
        self.sol_el = tk.DoubleVar(root, 35)
        self.curvas = tk.BooleanVar(root)
        self.mundo = tk.StringVar(root)
        self.status = tk.StringVar(root)
        self.modo = "Blocos 3D"
        self.azimute, self.elevacao, self.zoom = -0.68, 0.61, 1.0
        self.ponto = None
        self.cena = None
        self.area_mapa = None
        self.inicio = self.ultimo = None
        self.arrastou = False
        self.render_pendente = None
        self.chave_terreno = None
        self.tela_cheia = False
        self.execucao = ThreadPoolExecutor(max_workers=1)
        self.calculo = None
        self.exportando = False

        root.title("Atlas do Relevo 2.0 • Cálculo II")
        root.configure(bg=FUNDO)
        largura = min(1300, root.winfo_screenwidth() - 60)
        altura = min(820, root.winfo_screenheight() - 95)
        root.geometry(f"{largura}x{altura}")
        root.minsize(900, 680)
        root.bind("<F11>", lambda _: self.alternar_tela_cheia())
        root.bind("<Escape>", lambda _: self.sair_tela_cheia())
        root.protocol("WM_DELETE_WINDOW", self.fechar)
        estilo = ttk.Style(root)
        estilo.theme_use("clam")
        estilo.configure("Atlas.TCombobox", fieldbackground=PAINEL, background="#22343e", foreground=TEXTO)
        estilo.map("Atlas.TCombobox", fieldbackground=[("readonly", PAINEL)], foreground=[("readonly", TEXTO)])
        self.estilizar_escalas(estilo)

        self.montar()
        self.atualizar_mundos()
        self.atualizar_preset()

    def fechar(self):
        if self.exportando:
            messagebox.showinfo("Gravação em andamento", "Aguarde a conclusão da gravação do mundo.")
            return
        self.execucao.shutdown(wait=False, cancel_futures=True)
        self.root.destroy()

    def estilizar_escalas(self, estilo):
        def forma(tamanho, fundo, caixa, cor, raio):
            imagem = Image.new("RGBA", tamanho, fundo)
            ImageDraw.Draw(imagem).rounded_rectangle(caixa, radius=raio, fill=cor)
            return ImageTk.PhotoImage(imagem, master=self.root)

        trilho = forma((12, 15), PAINEL, (0, 5, 11, 9), "#354b56", 2)
        normal = forma((15, 15), (0, 0, 0, 0), (1, 1, 13, 13), DESTAQUE, 6)
        inativo = forma((15, 15), (0, 0, 0, 0), (2, 2, 12, 12), "#5b6f77", 5)
        foco = forma((15, 15), (0, 0, 0, 0), (0, 0, 14, 14), "#f3ffcf", 7)
        self.imagens_escala = (trilho, normal, inativo, foco)
        estilo.element_create("Atlas.Horizontal.Scale.trough", "image", trilho, border=(4, 0, 4, 0), sticky="ew")
        estilo.element_create("Atlas.Horizontal.Scale.slider", "image", normal,
                             ("disabled", inativo), ("focus", foco))
        estilo.layout("Atlas.Horizontal.TScale", [("Atlas.Horizontal.Scale.trough", {
            "sticky": "ew",
            "children": [("Atlas.Horizontal.Scale.slider", {"side": "left"})],
        })])

    def montar(self):
        cabecalho = tk.Frame(self.root, bg=FUNDO)
        cabecalho.pack(fill="x", padx=22, pady=(16, 14))
        icone = tk.Canvas(cabecalho, width=46, height=46, bg=PAINEL, highlightthickness=0)
        icone.pack(side="left", padx=(0, 12))
        icone.create_polygon(23, 8, 38, 16, 23, 24, 8, 16, fill=DESTAQUE)
        icone.create_polygon(8, 16, 23, 24, 23, 40, 8, 31, fill="#627f51")
        icone.create_polygon(23, 24, 38, 16, 38, 31, 23, 40, fill="#85a75d")
        marca = tk.Frame(cabecalho, bg=FUNDO)
        marca.pack(side="left")
        titulo(marca, "Atlas do Relevo", fundo=FUNDO, tamanho=22, peso="bold").pack(anchor="w")
        titulo(marca, "Cálculo II aplicado ao Minecraft", fundo=FUNDO, cor=SECUNDARIO, tamanho=10).pack(anchor="w")
        botao(cabecalho, "Tela cheia", self.alternar_tela_cheia).pack(side="right")

        exportacao = tk.Frame(self.root, bg=PAINEL, padx=10, pady=4)
        exportacao.pack(fill="x", padx=22, pady=(0, 12))
        titulo(exportacao, "Mundo do Minecraft", tamanho=10).pack(side="left", padx=(0, 8))
        self.combo_mundo = ttk.Combobox(exportacao, textvariable=self.mundo, width=21,
                                       style="Atlas.TCombobox", state="readonly")
        self.combo_mundo.pack(side="left", padx=(0, 5))
        botao(exportacao, "Atualizar lista", self.atualizar_mundos).pack(side="left")
        self.gerar = botao(exportacao, "Gerar no Minecraft", self.gerar_no_minecraft, ativo=True)
        self.gerar.pack(side="right")
        self.gerar.configure(state="disabled")
        titulo(exportacao, textvariable=self.status, cor=SECUNDARIO, tamanho=9,
               wraplength=315).pack(side="left", padx=9, fill="x", expand=True)

        corpo = tk.Frame(self.root, bg=FUNDO)
        corpo.pack(fill="both", expand=True, padx=22, pady=(0, 18))
        lateral = tk.Frame(corpo, bg=PAINEL, width=276, padx=16, pady=11,
                           highlightthickness=1, highlightbackground=BORDA)
        lateral.pack(side="left", fill="y", padx=(0, 14))
        lateral.pack_propagate(False)
        titulo(lateral, "Função do terreno", tamanho=13, peso="bold").pack(fill="x", pady=(0, 7))
        escolhas = tk.Frame(lateral, bg=PAINEL)
        escolhas.pack(fill="x")
        escolhas.columnconfigure((0, 1), weight=1, uniform="presets")
        self.botoes_presets = {}
        for i, nome in enumerate(C.PRESETS):
            widget = botao(escolhas, nome, lambda selecionado=nome: self.atualizar_preset(selecionado))
            widget.configure(pady=5)
            widget.grid(row=i // 2, column=i % 2, sticky="ew", padx=2, pady=2)
            self.botoes_presets[nome] = widget

        self.divisor(lateral)
        self.controle(lateral, "Amplitude (a)", self.amplitude, 5, 30)
        self.controle(lateral, "Escala em X (fx)", self.freq_x, 2, 15)
        self.controle(lateral, "Escala em Z (fz)", self.freq_z, 2, 15)
        self.controle(lateral, "Azimute do sol", self.sol_az, 0, 359, passo=5)
        self.controle(lateral, "Elevação do sol", self.sol_el, 10, 80, passo=5)
        tk.Checkbutton(lateral, text="Gravar curvas de nível no mundo", variable=self.curvas,
                       command=self.parametros_mudaram, font=("Segoe UI", 9), bg=PAINEL,
                       fg=TEXTO, activebackground=PAINEL, activeforeground=DESTAQUE,
                       selectcolor=FUNDO, highlightthickness=1, highlightbackground=BORDA,
                       highlightcolor=DESTAQUE, anchor="w").pack(fill="x")
        self.divisor(lateral)
        titulo(lateral, "Fórmula e derivadas", tamanho=13, peso="bold").pack(fill="x", pady=(0, 6))
        self.formula = titulo(lateral, cor=DESTAQUE, tamanho=10, peso="bold", wraplength=240)
        self.formula.pack(fill="x", pady=(0, 5))
        self.derivadas = titulo(lateral, tamanho=10, wraplength=240)
        self.derivadas.pack(fill="x")
        self.conceito = titulo(lateral, cor=SECUNDARIO, tamanho=10, wraplength=240)
        self.conceito.pack(fill="x", pady=(8, 0))

        painel = tk.Frame(corpo, bg=PAINEL, highlightthickness=1, highlightbackground=BORDA)
        painel.pack(side="left", fill="both", expand=True)
        barra = tk.Frame(painel, bg=PAINEL)
        barra.pack(fill="x", padx=9, pady=7)
        self.botoes_modos = {}
        for modo in ("Blocos 3D", "Blocos", "Altitude", "Gradiente"):
            widget = botao(barra, modo, lambda selecionado=modo: self.mudar_modo(selecionado))
            widget.pack(side="left", padx=2)
            self.botoes_modos[modo] = widget
        self.recentrar = botao(barra, "Centralizar", self.centrar_camera)
        self.recentrar.pack(side="right", padx=2)
        analise = tk.Frame(painel, bg=PAINEL)
        analise.pack(fill="x", padx=11, pady=(0, 6))
        self.botao_pontos = botao(analise, "Pontos críticos", self.mostrar_pontos)
        self.botao_pontos.pack(side="left", padx=(0, 4))
        botao(analise, "Legenda dos blocos", self.mostrar_materiais).pack(side="left")

        rodape = tk.Frame(painel, bg=PAINEL, padx=13)
        rodape.pack(side="bottom", fill="x")
        self.inspecao = titulo(rodape, cor=TEXTO, tamanho=10)
        self.inspecao.pack(fill="x", pady=(8, 9))
        tk.Frame(rodape, bg=BORDA, height=1).pack(fill="x")
        metricas = tk.Frame(rodape, bg=PAINEL)
        metricas.pack(fill="x", pady=(8, 8))
        self.metricas = []
        for i, nome in enumerate(("Altura mínima", "Altura máxima", "Gradiente máximo", "Área de água")):
            metricas.columnconfigure(i, weight=1, uniform="metricas")
            quadro = tk.Frame(metricas, bg=PAINEL)
            quadro.grid(row=0, column=i, sticky="ew", padx=(0, 7))
            titulo(quadro, nome, cor=SECUNDARIO, tamanho=9).pack(anchor="w")
            valor = titulo(quadro, tamanho=15, peso="bold")
            valor.pack(anchor="w")
            self.metricas.append(valor)

        legenda = tk.Frame(painel, bg=PAINEL, padx=13, pady=6)
        legenda.pack(side="bottom", fill="x")
        self.legenda = tk.Frame(legenda, bg=PAINEL)
        self.legenda.pack(side="left")
        self.ajuda = titulo(legenda, cor=SECUNDARIO, tamanho=9)
        self.ajuda.pack(side="right")
        self.viewport = tk.Canvas(painel, bg=CENA, highlightthickness=0, takefocus=True)
        self.viewport.pack(fill="both", expand=True)
        self.imagem_item = self.viewport.create_image(0, 0, anchor="nw")
        self.viewport.bind("<Configure>", self.agendar)
        self.viewport.bind("<ButtonPress-1>", self.iniciar_gesto)
        self.viewport.bind("<B1-Motion>", self.arrastar)
        self.viewport.bind("<ButtonRelease-1>", self.terminar_gesto)
        self.viewport.bind("<MouseWheel>", lambda evento: self.mudar_zoom(evento.delta / 120))
        self.viewport.bind("<Button-4>", lambda _: self.mudar_zoom(1))
        self.viewport.bind("<Button-5>", lambda _: self.mudar_zoom(-1))
        for tecla, dx, dy in (("Left", -15, 0), ("Right", 15, 0), ("Up", 0, -15), ("Down", 0, 15)):
            self.viewport.bind(f"<{tecla}>", lambda _, x=dx, y=dy: self.orbitar(x, y))
        self.mudar_modo(self.modo)

    @staticmethod
    def divisor(pai):
        tk.Frame(pai, bg=BORDA, height=1).pack(fill="x", pady=6)

    def controle(self, pai, nome, variavel, minimo, maximo, passo=0.5):
        linha = tk.Frame(pai, bg=PAINEL)
        linha.pack(fill="x", pady=3)
        rotulo = titulo(linha, nome, tamanho=9, width=15)
        rotulo.pack(side="left")
        valor = titulo(linha, cor=DESTAQUE, tamanho=9, width=4)
        valor.pack(side="right")
        variavel.trace_add("write", lambda *_: valor.configure(text=f"{variavel.get():g}".replace(".", ",")))
        valor.configure(text=f"{variavel.get():g}".replace(".", ","))

        def alterar(novo):
            novo = float(novo)
            ajustado = maximo if novo >= maximo else round(novo / passo) * passo
            variavel.set(max(minimo, min(maximo, ajustado)))
            self.parametros_mudaram()

        escala = ttk.Scale(linha, from_=minimo, to=maximo, variable=variavel, command=alterar,
                           style="Atlas.Horizontal.TScale")
        escala.pack(side="left", fill="x", expand=True, padx=(0, 5))

        def mover(delta):
            alterar(max(minimo, min(maximo, variavel.get() + delta * passo)))
            return "break"

        for tecla, delta in (("Left", -1), ("Down", -1), ("Right", 1), ("Up", 1)):
            escala.bind(f"<{tecla}>", lambda _, d=delta: mover(d))
        return escala

    def atualizar_preset(self, nome=None):
        if nome is not None:
            self.preset.set(nome)
            for variavel, valor in zip((self.amplitude, self.freq_x, self.freq_z), C.PRESETS[nome]["padrao"]):
                variavel.set(valor)
        atual = self.preset.get()
        preset = C.PRESETS[atual]
        destacar(self.botoes_presets, atual)
        self.formula.configure(text=preset["formula"])
        self.derivadas.configure(text=preset["dhdx"] + "\n" + preset["dhdz"])
        self.conceito.configure(text=preset["conceito"])
        self.parametros_mudaram()

    def mudar_modo(self, modo):
        self.modo = modo
        destacar(self.botoes_modos, modo)
        blocos = modo == "Blocos 3D"
        self.recentrar.configure(state="normal" if blocos else "disabled")
        self.viewport.configure(cursor="fleur" if blocos else "crosshair")
        self.ajuda.configure(text={
            "Blocos 3D": "Arraste para girar   ·   Role para aproximar",
            "Blocos": "Sombreado pelas encostas e pela luz do sol",
            "Altitude": "Alturas de h no domínio de 0 a 20",
            "Gradiente": "Curvas de nível e direção de maior subida",
        }[modo])
        self.agendar()

    def centrar_camera(self):
        self.azimute, self.elevacao, self.zoom = -0.68, 0.61, 1.0
        self.agendar()

    def alternar_tela_cheia(self):
        self.tela_cheia = not self.tela_cheia
        self.root.attributes("-fullscreen", self.tela_cheia)

    def sair_tela_cheia(self):
        self.tela_cheia = False
        self.root.attributes("-fullscreen", False)

    def iniciar_gesto(self, evento):
        self.viewport.focus_set()
        self.inicio = self.ultimo = (evento.x, evento.y)
        self.arrastou = False

    def arrastar(self, evento):
        if not self.inicio or self.modo != "Blocos 3D":
            return
        if not self.arrastou and math.dist(self.inicio, (evento.x, evento.y)) < 4:
            return
        x, y = self.ultimo
        self.ultimo = (evento.x, evento.y)
        self.arrastou = True
        self.orbitar(evento.x - x, evento.y - y)

    def orbitar(self, dx, dy):
        if self.modo == "Blocos 3D":
            self.azimute += dx * 0.009
            self.elevacao = min(1.38, max(0.18, self.elevacao + dy * 0.007))
            self.agendar()

    def mudar_zoom(self, passos):
        if self.modo == "Blocos 3D":
            self.zoom = min(2.4, max(0.65, self.zoom * 1.12 ** passos))
            self.agendar()

    def terminar_gesto(self, evento):
        self.inicio = None
        if self.arrastou:
            return
        x, y = evento.x, evento.y
        self.ponto = None
        if self.modo == "Blocos 3D" and self.cena:
            largura, altura = self.cena.selecao.size
            if 0 <= x < largura and 0 <= y < altura:
                codigo = self.cena.selecao.getpixel((x, y))
                if codigo:
                    z, x = divmod(codigo - 1, BLOCOS)
                    self.ponto = (CENTROS[z], CENTROS[x])
        elif self.area_mapa:
            esquerda, topo, lado = self.area_mapa
            px, py = x - esquerda, y - topo
            if 0 <= px < lado and 0 <= py < lado:
                self.ponto = (py * AMOSTRAS // lado, px * AMOSTRAS // lado)
        self.mostrar_ponto()

    def parametros(self):
        return (self.preset.get(), self.amplitude.get(), self.freq_x.get(), self.freq_z.get(),
                self.sol_az.get(), self.sol_el.get(), self.curvas.get())

    def parametros_mudaram(self):
        self.atualizar_botao_gerar()
        self.inspecao.configure(text="Calculando o terreno…")
        self.agendar()

    def atualizar_botao_gerar(self):
        pronto = self.chave_terreno == self.parametros() and not self.exportando
        self.gerar.configure(state="normal" if pronto and self.mundo.get() else "disabled")

    def iniciar_calculo(self, chave):
        self.calculo = self.execucao.submit(calcular_previa, chave)
        self.root.after(20, self.verificar_calculo, chave)

    def verificar_calculo(self, chave):
        if not self.calculo.done():
            self.root.after(20, self.verificar_calculo, chave)
            return
        futuro, self.calculo = self.calculo, None
        atual = self.parametros()
        if chave != atual:
            if atual != self.chave_terreno:
                self.iniciar_calculo(atual)
            self.atualizar_botao_gerar()
            self.agendar()
            return
        try:
            self.previa = futuro.result()
        except Exception as erro:
            self.inspecao.configure(text=f"Falha ao calcular o terreno. {erro}")
            return
        self.chave_terreno = chave
        t = self.previa
        for widget, valor in zip(self.metricas, (
            numero(t.minimo), numero(t.maximo), numero(t.pico_gradiente), f"{t.agua.mean():.0%}",
        )):
            widget.configure(text=valor)
        self.botao_pontos.configure(text=f"Pontos críticos ({len(t.terreno.pontos)})")
        self.atualizar_botao_gerar()
        self.agendar()

    def agendar(self, _=None):
        if self.render_pendente is None:
            self.render_pendente = self.root.after(16, self.renderizar)

    def renderizar(self):
        self.render_pendente = None
        largura, altura = self.viewport.winfo_width(), self.viewport.winfo_height()
        if min(largura, altura) < 64:
            return
        chave = self.parametros()
        if chave != self.chave_terreno and self.calculo is None:
            self.iniciar_calculo(chave)
        if self.chave_terreno is None:
            return

        self.viewport.delete("eixos")
        self.viewport.delete("pontos")
        self.cena = self.area_mapa = None
        if self.modo == "Blocos 3D":
            self.cena = Cena((largura, altura), self.previa, self.azimute, self.elevacao, self.zoom)
            imagem = self.cena.imagem
            self.viewport.coords(self.imagem_item, 0, 0)
        else:
            lado = min(largura - 86, altura - 58)
            if lado < 1:
                return
            esquerda, topo = (largura - lado) // 2, (altura - lado) // 2 - 4
            self.area_mapa = (esquerda, topo, lado)
            filtro = Image.Resampling.BILINEAR if self.modo == "Altitude" else Image.Resampling.NEAREST
            imagem = self.previa.mapas[self.modo].resize((lado, lado), filtro)
            self.viewport.coords(self.imagem_item, esquerda, topo)
            for valor in (0, 5, 10, 15, 20):
                posicao = lado * valor / 20
                self.eixo(esquerda + posicao, topo + lado + 14, str(valor))
                self.eixo(esquerda - 15, topo + posicao, str(valor))
            self.eixo(esquerda + lado + 22, topo + lado + 14, "X")
            self.eixo(esquerda - 15, topo - 16, "Z")
        self.foto = ImageTk.PhotoImage(imagem, master=self.root)
        self.viewport.itemconfigure(self.imagem_item, image=self.foto)
        self.marcar_pontos()
        vista = (self.modo, self.chave_terreno)
        if vista != getattr(self, "vista_anterior", None):
            self.montar_legenda()
            self.vista_anterior = vista
        self.mostrar_ponto()

    def eixo(self, x, y, texto):
        self.viewport.create_text(x, y, text=texto, fill=SECUNDARIO,
                                  font=("Segoe UI", 9), tags="eixos")

    def montar_legenda(self):
        for widget in self.legenda.winfo_children():
            widget.destroy()
        if self.modo in ("Blocos 3D", "Blocos"):
            titulo(self.legenda, "Superfície do mundo", cor=SECUNDARIO, tamanho=9).pack(side="left")
        else:
            altitude = self.modo == "Altitude"
            cores = CORES_ALTURA if altitude else CORES_GRADIENTE
            minimo = self.previa.minimo if altitude else 0
            maximo = self.previa.maximo if altitude else self.previa.pico_gradiente
            titulo(self.legenda, "h(x,z)" if altitude else "‖∇h‖", tamanho=10).pack(side="left", padx=(0, 9))
            titulo(self.legenda, numero(minimo), cor=SECUNDARIO, tamanho=9).pack(side="left", padx=(0, 5))
            faixa = tk.Canvas(self.legenda, width=96, height=8, bg=PAINEL, highlightthickness=0)
            faixa.pack(side="left")
            for i, cor in enumerate(colorir(np.linspace(0, 1, 48), 0, 1, cores)):
                faixa.create_line(2 * i + 1, 0, 2 * i + 1, 8, width=2, fill="#%02x%02x%02x" % tuple(cor))
            titulo(self.legenda, numero(maximo), cor=SECUNDARIO, tamanho=9).pack(side="left", padx=(5, 0))

    def mostrar_ponto(self):
        self.viewport.delete("marcador")
        if self.chave_terreno != self.parametros():
            self.inspecao.configure(text="Calculando o terreno…")
            return
        if self.ponto is None:
            ajuda = (
                "Clique na maquete para inspecionar uma amostra do mundo."
                if self.modo == "Blocos 3D" else "Clique no mapa para medir h e as derivadas parciais."
            )
            self.inspecao.configure(text=ajuda)
            return
        if self.chave_terreno is None:
            return
        z, x = self.ponto
        t = self.previa.terreno
        material = "Água" if self.previa.agua[z, x] else C.NOMES_SUPERFICIE[t.superficie[z, x]]
        self.inspecao.configure(text=(
            f"X {numero(t.coord[x])} · Z {numero(t.coord[z])}   |   "
            f"h {numero(t.H[z, x])} · ∂x {numero(t.Hx[z, x])} · ∂z {numero(t.Hz[z, x])} · "
            f"‖∇h‖ {numero(t.grad[z, x])}   |   {material}"
        ))
        posicao = self.posicionar(z, x)
        if posicao is None:
            return
        px, py = posicao
        if self.modo == "Gradiente" and t.grad[z, x] > 1e-8:
            escala = 27 / t.grad[z, x]
            ponta = (px + t.Hx[z, x] * escala, py + t.Hz[z, x] * escala)
            for cor, largura in ((FUNDO, 5), ("#fbffdc", 2)):
                self.viewport.create_line(px, py, *ponta, arrow="last", width=largura,
                                          fill=cor, tags="marcador")
        limites = (px - 5, py - 5, px + 5, py + 5)
        self.viewport.create_oval(*limites, outline=FUNDO, width=4, tags="marcador")
        self.viewport.create_oval(*limites, outline="#fbffdc", width=2, tags="marcador")

    def posicionar(self, z, x):
        if self.cena:
            return self.cena.marcadores[celula(z), celula(x)]
        if self.area_mapa:
            esquerda, topo, lado = self.area_mapa
            return (esquerda + (x + 0.5) * lado / AMOSTRAS, topo + (z + 0.5) * lado / AMOSTRAS)
        return None

    def marcar_pontos(self):
        t = self.previa.terreno
        if self.modo == "Gradiente":
            for z in range(16, AMOSTRAS, 32):
                for x in range(16, AMOSTRAS, 32):
                    grad = t.grad[z, x]
                    if grad < 1e-8:
                        continue
                    px, py = self.posicionar(z, x)
                    escala = 9 / grad
                    self.viewport.create_line(px, py, px + escala * t.Hx[z, x], py + escala * t.Hz[z, x],
                                              fill="#f6edf6", arrow="last", arrowshape=(4, 5, 2), tags="pontos")
        for q in t.pontos:
            px, py = self.posicionar(q.bz, q.bx)
            cor = CORES_PONTOS[q.tipo]
            self.viewport.create_polygon(px, py - 6, px + 6, py, px, py + 6, px - 6, py,
                                         fill=cor, outline=FUNDO, tags="pontos")

    def mostrar_pontos(self):
        if self.chave_terreno is None:
            return
        t = self.previa.terreno
        linhas = [
            f"Escala horizontal {numero(C.ESCALA_H)} blocos/unidade",
            f"Escala vertical {numero(t.escala_v)} blocos/unidade",
            f"Inclinação no jogo = {numero(t.escala_v / C.ESCALA_H)} × ‖∇h‖",
            "",
        ]
        for q in t.pontos:
            linhas += [
                f"{q.nome}  ·  bloco ({q.bx}, {q.by}, {q.bz})",
                f"x {numero(q.x)}   z {numero(q.z)}   h {numero(q.h)}",
                f"hₓₓ {numero(q.hxx)}   h𝓏𝓏 {numero(q.hzz)}   hₓ𝓏 {numero(q.hxz)}   D {numero(q.D)}",
                "",
            ]
        if not t.pontos:
            linhas.append("Nenhum ponto crítico no interior do domínio.")
        janela = tk.Toplevel(self.root)
        janela.title("Pontos críticos e teste da Hessiana")
        janela.configure(bg=PAINEL)
        painel = tk.Frame(janela, bg=PAINEL)
        painel.pack(fill="both", expand=True, padx=14, pady=14)
        texto = tk.Text(painel, bg=FUNDO, fg=TEXTO, font=("Segoe UI", 11), wrap="word",
                        width=53, height=min(22, len(linhas) + 1), padx=10, pady=8)
        barra = ttk.Scrollbar(painel, command=texto.yview)
        barra.pack(side="right", fill="y")
        texto.pack(side="left", fill="both", expand=True)
        texto.configure(yscrollcommand=barra.set)
        texto.insert("1.0", "\n".join(linhas))
        texto.configure(state="disabled")

    def mostrar_materiais(self):
        if self.chave_terreno is None:
            return
        janela = tk.Toplevel(self.root)
        janela.title("Legenda dos blocos")
        janela.configure(bg=PAINEL)
        lista = tk.Frame(janela, bg=PAINEL)
        lista.pack(padx=14, pady=12)
        t = self.previa.terreno
        presentes = np.unique(t.superficie[~self.previa.agua])
        materiais = [(C.NOMES_SUPERFICIE[i], C.CORES_SUPERFICIE[i]) for i in presentes]
        if self.previa.agua.any():
            materiais.insert(0, ("Água", C.COR_AGUA))
        for i, (nome, cor) in enumerate(materiais):
            tk.Frame(lista, width=13, height=13, bg="#%02x%02x%02x" % tuple(map(int, cor))).grid(
                row=i // 2, column=i % 2 * 2, padx=(0, 5), pady=3)
            titulo(lista, nome, tamanho=10).grid(row=i // 2, column=i % 2 * 2 + 1, sticky="w", padx=(0, 14))
        titulo(janela, "A inclinação no jogo define pedra (≥ 1,0) e andesito (≥ 0,7).",
               cor=SECUNDARIO, tamanho=10).pack(padx=14, pady=(0, 12))

    def atualizar_mundos(self):
        mundos = M.listar_mundos()
        self.combo_mundo["values"] = mundos
        if self.mundo.get() not in mundos:
            self.mundo.set(mundos[0] if mundos else "")
        if not self.exportando:
            self.status.set("" if mundos else "Crie um mundo Superplano e atualize a lista.")
        self.atualizar_botao_gerar()

    def gerar_no_minecraft(self):
        nome = self.mundo.get()
        if not nome or self.exportando or self.chave_terreno != self.parametros():
            return
        t = self.previa.terreno
        pasta = M.pasta_minecraft() / "saves" / nome
        if not messagebox.askyesno(
                "Gerar no Minecraft",
                f"Gravar o terreno '{t.preset}' no mundo '{nome}'?\n\n"
                "A área X,Z de 0 a 255 será substituída. Na primeira gravação, "
                "o exportador cria backups de level.dat e r.0.0.mca com o sufixo .antes_calculo2."):
            return
        self.exportando = True
        self.atualizar_botao_gerar()
        self.status.set("Gravando o mundo…")
        mensagens = SimpleQueue()

        def tarefa():
            try:
                resultado = M.exportar_mundo(pasta, t, lambda txt: mensagens.put(("progresso", txt)))
                mensagens.put(("concluido", resultado))
            except Exception as erro:
                mensagens.put(("erro", erro))

        Thread(target=tarefa, daemon=True).start()
        self.root.after(40, self.verificar_exportacao, mensagens)

    def verificar_exportacao(self, mensagens):
        while True:
            try:
                tipo, valor = mensagens.get_nowait()
            except Empty:
                self.root.after(40, self.verificar_exportacao, mensagens)
                return
            if tipo == "progresso":
                self.status.set(valor)
                continue
            self.exportando = False
            self.atualizar_botao_gerar()
            if tipo == "erro":
                self.status.set("Erro ao gravar o mundo.")
                messagebox.showerror("Erro ao gerar", str(valor))
            else:
                aviso = "" if valor["superplano"] else "\nA área gerada ficará cercada pelo terreno normal.\n"
                self.status.set(f"{valor['chunks']} chunks gravados · {valor['pontos']} pontos críticos")
                messagebox.showinfo(
                    "Mundo atualizado",
                    f"Terreno gravado em '{valor['mundo']}' (Minecraft {valor['versao']}).\n{aviso}\n"
                    "Entre no mundo e execute /function calculo2:inicio.\n"
                    "Saia do mundo antes de gerar novamente.")
            return


def main():
    root = tk.Tk()
    Explorador(root)
    root.mainloop()


if __name__ == "__main__":
    main()
