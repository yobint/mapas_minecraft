"""
gerador_visual.py — Projeto de Cálculo 2 aplicado ao Minecraft.

Interface para escolher a função h(x, z), ajustar parâmetros, ver a
pré-visualização (que é EXATAMENTE o que vai para o jogo) e gravar o
terreno direto num mundo do Minecraft: Java Edition — sem mods.

    python gerador_visual.py
"""

import threading
import tkinter as tk
from tkinter import ttk, messagebox

import matplotlib
matplotlib.use("TkAgg")
import numpy as np
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure
from matplotlib.patches import Patch

import calculo as C
import minecraft_export as M

# ============================================================
# JANELA E VARIÁVEIS
# ============================================================
root = tk.Tk()
root.title("Gerador de Terreno — Cálculo 2 no Minecraft")
root.geometry("1420x900")

preset_var = tk.StringVar(master=root, value="Ondas")
amplitude = tk.DoubleVar(master=root, value=C.PRESETS["Ondas"]["padrao"][0])
freq_x = tk.DoubleVar(master=root, value=C.PRESETS["Ondas"]["padrao"][1])
freq_z = tk.DoubleVar(master=root, value=C.PRESETS["Ondas"]["padrao"][2])
sol_az = tk.DoubleVar(master=root, value=45.0)
sol_el = tk.DoubleVar(master=root, value=35.0)
curvas_var = tk.BooleanVar(master=root, value=False)
mundo_var = tk.StringVar(master=root, value="")
status_var = tk.StringVar(master=root, value="")

terreno_atual: C.Terreno | None = None
_agendado = None


# ============================================================
# CÁLCULO + DESENHO
# ============================================================
def recalcular():
    global terreno_atual, _agendado
    _agendado = None
    terreno_atual = C.calcular_terreno(
        preset_var.get(), amplitude.get(), freq_x.get(), freq_z.get(),
        sol_azimute=sol_az.get(), sol_elevacao=sol_el.get(),
        curvas_nivel=curvas_var.get())
    atualizar_textos(terreno_atual)
    desenhar(terreno_atual)


def agendar(*_):
    """Espera o usuário parar de mexer no slider antes de recalcular."""
    global _agendado
    if _agendado is not None:
        root.after_cancel(_agendado)
    _agendado = root.after(200, recalcular)


def ao_trocar_preset(*_):
    a, fx, fz = C.PRESETS[preset_var.get()]["padrao"]
    amplitude.set(a)
    freq_x.set(fx)
    freq_z.set(fz)
    agendar()


def atualizar_textos(t: C.Terreno):
    p = C.PRESETS[t.preset]
    razao = t.escala_v / C.ESCALA_H

    def br(v, casas=2):          # número no formato brasileiro
        return f"{v:.{casas}f}".replace(".", ",")

    lbl_math.config(text=(
        f"{p['formula']}\n{p['dhdx']}\n{p['dhdz']}\n\n"
        f"Escala: x,z → 12,8 blocos/unid.   h → {br(t.escala_v)} blocos/unid.\n"
        f"Regra da cadeia: inclinação no jogo = ({br(t.escala_v)}/12,8)·‖∇h‖ = {br(razao, 3)}·‖∇h‖\n\n"
        f"Inclinação ≥ {br(C.LIMIAR_PEDRA, 1)} (45°) → pedra | ≥ {br(C.LIMIAR_ANDESITO, 1)} (35°) → andesito\n"
        f"Mínimo local (D>0, h_xx>0) → lago | perto da água → areia\n"
        f"N̂·L̂ > {br(t.ilum_plano + C.DELTA_LUZ)} → flores/árvores | "
        f"N̂·L̂ < {br(t.ilum_plano - C.DELTA_LUZ)} → musgo/podzol (neve no alto)\n"
        f"(terreno plano recebe N̂·L̂ = sen(elevação) = {br(t.ilum_plano)})\n\n"
        f"Comportamento: {p['conceito']}"
    ))

    linhas = [f"Pontos críticos (∇h = 0, Newton): {len(t.pontos)}", ""]
    for i, q in enumerate(t.pontos, 1):
        linhas.append(f"{i}. {q.nome:<14} bloco ({q.bx}, {q.by}, {q.bz})")
        linhas.append(f"   (x,z)=({q.x:.2f}; {q.z:.2f})  h={q.h:+.2f}")
        linhas.append(f"   h_xx={q.hxx:+.3f} h_zz={q.hzz:+.3f} h_xz={q.hxz:+.3f}  D={q.D:+.3f}")
    if not t.pontos:
        linhas.append("Nenhum no interior do domínio.")
    if t.preset == "Sela":
        linhas += ["", "Sela: D < 0 ⇒ não há mínimo ⇒ não forma lago."]
    txt_pontos.config(state="normal")
    txt_pontos.delete("1.0", tk.END)
    txt_pontos.insert("1.0", "\n".join(linhas))
    txt_pontos.config(state="disabled")


SIMBOLO = {"max": ("^", "red"), "min": ("v", "blue"), "sela": ("X", "lime"), "degenerado": ("o", "gray")}


def desenhar(t: C.Terreno):
    n = t.Y.shape[0]
    blocos = np.arange(n) + 0.5
    rgb = C.cores_mapa(t)

    # ---- Painel 1: relevo 3D com as cores dos blocos ----
    ax3d.clear()
    passo = 4
    XX, ZZ = np.meshgrid(blocos[::passo], blocos[::passo])
    YY = t.Y_visual[::passo, ::passo]
    ax3d.plot_surface(XX, ZZ, YY, facecolors=rgb[::passo, ::passo] / 255.0,
                      rstride=1, cstride=1, linewidth=0, antialiased=False, shade=False)
    for q in t.pontos:
        m, c = SIMBOLO[q.tipo]
        ax3d.scatter([q.bx], [q.bz], [t.Y_visual[q.bz, q.bx] + 4], marker=m, c=c, s=60,
                     edgecolors="k", depthshade=False)
    ymin, ymax = int(t.Y.min()), int(t.Y_visual.max())
    ax3d.set_box_aspect((1, 1, max(0.12, (ymax - ymin) / n)))
    ax3d.set_xlim(0, n); ax3d.set_ylim(n, 0)
    ax3d.set_title("1) Relevo 3D — como ficará no jogo", fontsize=10)
    ax3d.set_xlabel("X (leste)"); ax3d.set_ylabel("Z (sul)"); ax3d.set_zlabel("Y")

    # ---- Painel 2: curvas de nível + gradiente ----
    ax_grad.clear(); cax.clear()
    cf = ax_grad.contourf(blocos, blocos, t.grad, levels=20, cmap="YlOrRd")
    fig.colorbar(cf, cax=cax).set_label("‖∇h‖", fontsize=8)
    cs = ax_grad.contour(blocos, blocos, t.H, levels=12, colors="k", linewidths=0.6)
    ax_grad.clabel(cs, fontsize=6, fmt="%.0f")
    s = 16
    ax_grad.quiver(blocos[s // 2::s], blocos[s // 2::s], t.Hx[s // 2::s, s // 2::s],
                   t.Hz[s // 2::s, s // 2::s], angles="xy", color="navy", width=0.004)
    for q in t.pontos:
        m, c = SIMBOLO[q.tipo]
        ax_grad.scatter([q.bx], [q.bz], marker=m, c=c, s=80, edgecolors="k", zorder=5)
    ax_grad.set_xlim(0, n); ax_grad.set_ylim(n, 0); ax_grad.set_aspect("equal")
    ax_grad.set_title("2) Curvas de nível de h e vetores ∇h\n(∇h é perpendicular às curvas e aponta para a subida)",
                      fontsize=10)

    # ---- Painel 3: mapa de blocos visto de cima ----
    ax_mapa.clear()
    ax_mapa.imshow(rgb, extent=[0, n, n, 0], interpolation="nearest")
    for q in t.pontos:
        m, c = SIMBOLO[q.tipo]
        ax_mapa.scatter([q.bx], [q.bz], marker=m, c=c, s=80, edgecolors="k", zorder=5)
    presentes = set(np.unique(t.superficie).tolist())
    legenda = [Patch(color=C.CORES_SUPERFICIE[k] / 255, label=C.NOMES_SUPERFICIE[k])
               for k in C.NOMES_SUPERFICIE if k in presentes]
    if t.agua.any():
        legenda.insert(0, Patch(color=C.COR_AGUA / 255, label="Água"))
    ax_mapa.legend(handles=legenda, fontsize=7, loc="upper left", bbox_to_anchor=(1.01, 1),
                   borderaxespad=0)
    ax_mapa.set_title("3) Blocos vistos de cima\n(sombreado = N̂·L̂, luz do sol)", fontsize=10)
    ax_mapa.set_xlabel("X (leste →)"); ax_mapa.set_ylabel("Z (sul ↓)")

    canvas.draw_idle()


# ============================================================
# EXPORTAÇÃO PARA O MINECRAFT
# ============================================================
def atualizar_mundos():
    mundos = M.listar_mundos()
    combo_mundo["values"] = mundos
    if mundos and mundo_var.get() not in mundos:
        mundo_var.set(mundos[0])
    if not mundos:
        mundo_var.set("")
        status_var.set("Nenhum mundo encontrado. Crie um mundo SUPERPLANO no Minecraft, saia dele e clique ↻.")


def gerar_no_minecraft():
    if terreno_atual is None:
        return
    nome = mundo_var.get()
    if not nome:
        messagebox.showwarning("Escolha um mundo",
                               "Crie no Minecraft um mundo Superplano (Criativo, comandos ativados), "
                               "saia dele e clique em ↻ para listá-lo.")
        return
    pasta = M.pasta_minecraft() / "saves" / nome
    if not messagebox.askyesno(
            "Confirmar",
            f"Gravar o terreno '{terreno_atual.preset}' no mundo '{nome}'?\n\n"
            "A área X,Z de 0 a 255 será substituída. (Na primeira vez é feito um backup "
            "de level.dat e r.0.0.mca com o sufixo .antes_calculo2)"):
        return
    btn_gerar.config(state="disabled")
    t = terreno_atual

    def progresso(txt):
        root.after(0, status_var.set, txt)

    def tarefa():
        try:
            res = M.exportar_mundo(pasta, t, progresso)
            root.after(0, concluido, res, None)
        except Exception as e:  # noqa: BLE001
            root.after(0, concluido, None, e)

    threading.Thread(target=tarefa, daemon=True).start()


def concluido(res, erro):
    btn_gerar.config(state="normal")
    if erro:
        status_var.set(f"Erro: {erro}")
        messagebox.showerror("Erro ao gerar", str(erro))
        return
    aviso = "" if res["superplano"] else (
        "\n⚠ Este mundo não é Superplano: a borda da área ficará com o terreno normal ao redor.\n")
    status_var.set(f"Mundo '{res['mundo']}' atualizado ({res['chunks']} chunks, {res['pontos']} pontos críticos).")
    messagebox.showinfo(
        "Pronto!",
        f"Terreno gravado no mundo '{res['mundo']}' (Minecraft {res['versao']}).\n{aviso}\n"
        "Agora:\n"
        "1. Abra o Minecraft e entre nesse mundo.\n"
        "2. Digite  /function calculo2:inicio\n"
        "3. Clique nos pontos críticos listados no chat para visitar cada um.\n\n"
        "Lembre-se de SAIR do mundo antes de gerar de novo.")


# ============================================================
# WIDGETS
# ============================================================
def slider(pai, texto, var, de, ate, res=0.5, comp=120):
    ttk.Label(pai, text=texto).pack(side=tk.LEFT, padx=(10, 0))
    tk.Scale(pai, from_=de, to=ate, resolution=res, orient=tk.HORIZONTAL, variable=var,
             command=agendar, length=comp).pack(side=tk.LEFT)


# Linha 1: função e parâmetros
f1 = ttk.Frame(root, padding=(10, 6, 10, 0)); f1.pack(fill=tk.X)
ttk.Label(f1, text="Função h(x,z):", font=("Segoe UI", 10, "bold")).pack(side=tk.LEFT)
combo = ttk.Combobox(f1, textvariable=preset_var, values=list(C.PRESETS), state="readonly", width=13)
combo.pack(side=tk.LEFT, padx=5)
combo.bind("<<ComboboxSelected>>", ao_trocar_preset)
slider(f1, "Amplitude a:", amplitude, 5, 30)
slider(f1, "fx:", freq_x, 2, 15)
slider(f1, "fz:", freq_z, 2, 15)
slider(f1, "Sol azimute:", sol_az, 0, 359, 5, 110)
slider(f1, "Elevação:", sol_el, 10, 80, 5, 85)

# Linha 2: Minecraft
f2 = ttk.Frame(root, padding=(10, 4)); f2.pack(fill=tk.X)
ttk.Label(f2, text="Mundo do Minecraft:", font=("Segoe UI", 10, "bold")).pack(side=tk.LEFT)
combo_mundo = ttk.Combobox(f2, textvariable=mundo_var, state="readonly", width=26)
combo_mundo.pack(side=tk.LEFT, padx=5)
ttk.Button(f2, text="↻", width=3, command=atualizar_mundos).pack(side=tk.LEFT)
ttk.Checkbutton(f2, text="Curvas de nível no mapa", variable=curvas_var,
                command=agendar).pack(side=tk.LEFT, padx=(12, 4))
btn_gerar = ttk.Button(f2, text="🌍  Gerar no Minecraft", command=gerar_no_minecraft)
btn_gerar.pack(side=tk.LEFT, padx=10)
ttk.Label(f2, textvariable=status_var, foreground="#335").pack(side=tk.LEFT, padx=10)

# Linha 3: matemática + pontos críticos
f3 = ttk.Frame(root, padding=(10, 0)); f3.pack(fill=tk.X)
fm = ttk.LabelFrame(f3, text="Matemática do preset (o que decide cada bloco)", padding=8)
fm.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
lbl_math = ttk.Label(fm, font=("Consolas", 9), justify=tk.LEFT)
lbl_math.pack(anchor="w")
fp = ttk.LabelFrame(f3, text="Pontos críticos e teste da Hessiana", padding=8)
fp.pack(side=tk.LEFT, fill=tk.BOTH, padx=(8, 0))
txt_pontos = tk.Text(fp, font=("Consolas", 9), width=58, height=13, relief=tk.FLAT,
                     background=root.cget("background"))
txt_pontos.pack(fill=tk.BOTH)

# Gráficos
ff = ttk.Frame(root); ff.pack(fill=tk.BOTH, expand=True, padx=10, pady=(4, 8))
fig = Figure(figsize=(14, 4.6), dpi=95)
ax3d = fig.add_axes([0.0, 0.05, 0.275, 0.85], projection="3d")
ax_grad = fig.add_axes([0.34, 0.10, 0.23, 0.75])
cax = fig.add_axes([0.578, 0.10, 0.009, 0.75])
ax_mapa = fig.add_axes([0.665, 0.10, 0.22, 0.75])
canvas = FigureCanvasTkAgg(fig, master=ff)
canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)

# ============================================================
# INICIALIZAÇÃO
# ============================================================
atualizar_mundos()
recalcular()
root.mainloop()
