"""
gerador_visual.py — Projeto de Cálculo 2 aplicado ao Minecraft.
Interface gráfica que permite escolher uma função h(x, z), visualizar
o relevo, os biomas e o gradiente em tempo real, e gerar o datapack
completo pronto para o mod NovoAtlas.
"""

import tkinter as tk
from tkinter import ttk, messagebox
import numpy as np
import matplotlib
matplotlib.use('TkAgg')
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from pathlib import Path
import json
from PIL import Image

# ============================================================
# CAMINHOS PORTÁTEIS
# ============================================================
BASE_DIR = Path(__file__).resolve().parent
PASTA_SAIDA = BASE_DIR / "datapack_pronto" / "data" / "calculo2" / "novoatlas"
PASTA_SAIDA.mkdir(parents=True, exist_ok=True)

# ============================================================
# JANELA PRINCIPAL (precisa existir ANTES de qualquer variável Tk)
# ============================================================
root = tk.Tk()
root.title("Gerador de Terreno — Cálculo 2 no Minecraft")
root.geometry("1300x780")

# ============================================================
# PARÂMETROS E PRESETS
# ============================================================
amplitude = tk.DoubleVar(master=root, value=15.0)
freq_x = tk.DoubleVar(master=root, value=8.0)
freq_z = tk.DoubleVar(master=root, value=8.0)
preset_var = tk.StringVar(master=root, value="Ondas")

PRESETS = {
    "Ondas": {
        "func": lambda X, Z, a, fx, fz: a * np.sin(X / fx) * np.cos(Z / fz),
        "formula": "h(x,z) = a · sen(x/fx) · cos(z/fz)",
        "dhdx": "∂h/∂x = (a/fx) · cos(x/fx) · cos(z/fz)",
        "dhdz": "∂h/∂z = −(a/fz) · sen(x/fx) · sen(z/fz)",
        "conceito": "Múltiplos máximos e mínimos locais distribuídos no plano.",
    },
    "Paraboloide": {
        "func": lambda X, Z, a, fx, fz: a - 0.15 * ((X - 10)**2 + (Z - 10)**2),
        "formula": "h(x,z) = a − 0.15 · [(x−10)² + (z−10)²]",
        "dhdx": "∂h/∂x = −0.30 · (x−10)",
        "dhdz": "∂h/∂z = −0.30 · (z−10)",
        "conceito": "Mínimo global único (Hessiana definida positiva). Vira um lago central.",
    },
    "Sela": {
        "func": lambda X, Z, a, fx, fz: a * ((X - 10)**2 - (Z - 10)**2) / 50.0,
        "formula": "h(x,z) = a · [(x−10)² − (z−10)²] / 50",
        "dhdx": "∂h/∂x = (a/25) · (x−10)",
        "dhdz": "∂h/∂z = −(a/25) · (z−10)",
        "conceito": "Ponto de sela (Hessiana indefinida). Vira uma passagem entre montanhas.",
    },
    "Ilha": {
        "func": lambda X, Z, a, fx, fz: a * np.exp(-((X - 10)**2 + (Z - 10)**2) / 20.0) - 5,
        "formula": "h(x,z) = a · exp(−[(x−10)² + (z−10)²] / 20) − 5",
        "dhdx": "∂h/∂x = −(a/10) · (x−10) · exp(−[(x−10)² + (z−10)²]/20)",
        "dhdz": "∂h/∂z = −(a/10) · (z−10) · exp(−[(x−10)² + (z−10)²]/20)",
        "conceito": "Máximo local isolado. Vira uma ilha com praias e encostas íngremes.",
    },
}


# ============================================================
# ATUALIZAÇÃO DA INTERFACE
# ============================================================
def atualizar_math_panel(*args):
    p = PRESETS[preset_var.get()]
    texto = (
        f"{p['formula']}\n"
        f"{p['dhdx']}\n"
        f"{p['dhdz']}\n\n"
        f"‖∇h‖ alto  →  pedra / andesito (paredões)\n"
        f"‖∇h‖ baixo →  grama / areia (planícies)\n"
        f"mínimos locais de h → água (lagos)\n\n"
        f"Comportamento: {p['conceito']}"
    )
    lbl_math.config(text=texto)


def atualizar_grafico(*args):
    preset = PRESETS[preset_var.get()]
    a, fx, fz = amplitude.get(), freq_x.get(), freq_z.get()

    x = np.linspace(0, 20, 100)
    z = np.linspace(0, 20, 100)
    X, Z = np.meshgrid(x, z)
    H = preset["func"](X, Z, a, fx, fz)

    dHdx = np.gradient(H, axis=1)
    dHdz = np.gradient(H, axis=0)
    grad_mag = np.sqrt(dHdx**2 + dHdz**2)

    # --- Painel 3D: relevo ---
    ax3d.clear()
    ax3d.plot_surface(X, Z, H, cmap='terrain', linewidth=0, antialiased=True)
    ax3d.set_title("h(x, z) — Relevo")
    ax3d.set_xlabel("x")
    ax3d.set_ylabel("z")
    ax3d.set_zlabel("y")

    # --- Painel 2D: biomas ---
    ax2d_bio.clear()
    bioma = np.zeros((*H.shape, 3), dtype=np.uint8)
    bioma[:, :] = [100, 180, 80]
    bioma[grad_mag > 0.5] = [130, 130, 130]
    bioma[H < -5] = [50, 100, 220]
    mask_areia = (H >= -5) & (H < 0) & (grad_mag <= 0.5)
    bioma[mask_areia] = [220, 200, 120]
    ax2d_bio.imshow(bioma, origin='lower', extent=[0, 20, 0, 20])
    ax2d_bio.set_title("Blocos de superfície")

    # --- Painel 2D: gradiente ---
    ax2d_grad.clear()
    ax2d_grad.imshow(grad_mag, cmap='hot', origin='lower',
                     extent=[0, 20, 0, 20], vmin=0)
    ax2d_grad.set_title(f"‖∇h‖ — inclinação (máx={grad_mag.max():.2f})")

    canvas.draw()


def gerar_pacote():
    try:
        preset = PRESETS[preset_var.get()]
        a, fx, fz = amplitude.get(), freq_x.get(), freq_z.get()

        # --- Heightmap (512x512) ---
        res_h = 512
        xh = np.linspace(0, 20, res_h)
        zh = np.linspace(0, 20, res_h)
        Xh, Zh = np.meshgrid(xh, zh)
        H = preset["func"](Xh, Zh, a, fx, fz)

        H_min, H_max = float(H.min()), float(H.max())
        if H_max - H_min < 1e-6:
            H_norm = np.zeros_like(H)
        else:
            H_norm = (H - H_min) / (H_max - H_min)
        height_img = (H_norm * 255).astype(np.uint8)
        Image.fromarray(height_img, mode='L').save(PASTA_SAIDA / "heightmap.png")

        # --- Biomemap (1/4 do tamanho, RGBA) ---
        res_b = res_h // 4
        xb = np.linspace(0, 20, res_b)
        zb = np.linspace(0, 20, res_b)
        Xb, Zb = np.meshgrid(xb, zb)
        Hb = preset["func"](Xb, Zb, a, fx, fz)

        dHdx_b = np.gradient(Hb, axis=1)
        dHdz_b = np.gradient(Hb, axis=0)
        grad_b = np.sqrt(dHdx_b**2 + dHdz_b**2)

        bioma = np.zeros((res_b, res_b, 4), dtype=np.uint8)
        bioma[:, :, 3] = 255
        bioma[:, :, 0:3] = [100, 180, 80]
        bioma[grad_b > 0.5, 0:3] = [130, 130, 130]
        bioma[Hb < -5, 0:3] = [50, 100, 220]
        mask_areia = (Hb >= -5) & (Hb < 0) & (grad_b <= 0.5)
        bioma[mask_areia, 0:3] = [220, 200, 120]
        Image.fromarray(bioma, mode='RGBA').save(PASTA_SAIDA / "biomemap.png")

        # --- mundo_calculo.json (map_info) ---
        map_info = {
            "starting_y": 0,
            "vertical_scale": 0.15,
            "height_map": "calculo2:heightmap",
            "scaling": {
                "vertical_scale": 0.15,
                "horizontal_scale": {
                    "value": 1.0,
                    "interpolation": "bilinear",
                },
            },
            "surface_biomes": {
                "map": "calculo2:biomemap",
                "biomes": [
                    {"biome": "minecraft:plains", "color": "#64B450"},
                    {"biome": "minecraft:stone_shore", "color": "#828282"},
                    {"biome": "minecraft:river", "color": "#3264DC"},
                    {"biome": "minecraft:beach", "color": "#DCC878"},
                ],
            },
        }
        with open(PASTA_SAIDA / "mundo_calculo.json", "w", encoding="utf-8") as f:
            json.dump(map_info, f, indent=2, ensure_ascii=False)

        messagebox.showinfo(
            "Pacote gerado",
            f"Preset: {preset_var.get()}\n"
            f"Amplitude: {a:.1f} | Freq. X: {fx:.1f} | Freq. Z: {fz:.1f}\n\n"
            f"Arquivos em:\n{PASTA_SAIDA}\n\n"
            "Próximos passos:\n"
            "1. Copie 'datapack_pronto' para saves/SEU_MUNDO/datapacks/\n"
            "2. Execute /reload no jogo\n"
            "3. Vá para a dimensão calculo2:mundo_calculo",
        )
    except Exception as e:
        messagebox.showerror("Erro", f"Falha ao gerar pacote: {e}")


# ============================================================
# WIDGETS DA INTERFACE
# ============================================================
# -------- Barra superior: preset + sliders + botão --------
frame_top = ttk.Frame(root, padding=10)
frame_top.pack(fill=tk.X)

ttk.Label(frame_top, text="Função h(x,z):",
          font=("Segoe UI", 10, "bold")).pack(side=tk.LEFT)

combo = ttk.Combobox(
    frame_top,
    textvariable=preset_var,
    values=list(PRESETS.keys()),
    state="readonly",
    width=14,
)
combo.pack(side=tk.LEFT, padx=(5, 15))
combo.bind("<<ComboboxSelected>>",
           lambda e: [atualizar_math_panel(), atualizar_grafico()])

ttk.Label(frame_top, text="Amplitude:").pack(side=tk.LEFT)
tk.Scale(frame_top, from_=5, to=30, orient=tk.HORIZONTAL, variable=amplitude,
         command=atualizar_grafico, length=130).pack(side=tk.LEFT, padx=5)

ttk.Label(frame_top, text="Freq. X:").pack(side=tk.LEFT, padx=(10, 0))
tk.Scale(frame_top, from_=2, to=15, orient=tk.HORIZONTAL, variable=freq_x,
         command=atualizar_grafico, length=100).pack(side=tk.LEFT)

ttk.Label(frame_top, text="Freq. Z:").pack(side=tk.LEFT, padx=(10, 0))
tk.Scale(frame_top, from_=2, to=15, orient=tk.HORIZONTAL, variable=freq_z,
         command=atualizar_grafico, length=100).pack(side=tk.LEFT)

ttk.Button(frame_top, text="▶ Gerar Pacote Completo",
           command=gerar_pacote).pack(side=tk.RIGHT, padx=(10, 0))

# -------- Painel de fórmulas --------
frame_math = ttk.LabelFrame(root,
                            text="Matemática de Cálculo 2 (preset selecionado)",
                            padding=10)
frame_math.pack(fill=tk.X, padx=10, pady=(0, 8))

lbl_math = ttk.Label(frame_math, font=("Consolas", 10), justify=tk.LEFT)
lbl_math.pack(anchor="w")

# -------- Área dos três gráficos --------
frame_fig = ttk.Frame(root)
frame_fig.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 10))

fig = Figure(figsize=(13, 4.2), dpi=95)
ax3d = fig.add_subplot(131, projection="3d")
ax2d_bio = fig.add_subplot(132)
ax2d_grad = fig.add_subplot(133)
fig.tight_layout()

canvas = FigureCanvasTkAgg(fig, master=frame_fig)
canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)

# ============================================================
# INICIALIZAÇÃO
# ============================================================
atualizar_math_panel()
atualizar_grafico()

root.mainloop()