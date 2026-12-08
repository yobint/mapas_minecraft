"""
calculo.py — Núcleo matemático do projeto (Cálculo 2 aplicado ao Minecraft).

Tudo o que decide a forma do terreno e a escolha dos blocos está aqui, e é
usado TANTO pela interface (pré-visualização) QUANTO pelo exportador do mundo.
Assim, o que aparece nos gráficos é exatamente o que vai para o Minecraft.

Conceitos usados:
  * função de duas variáveis h(x, z)              -> altura do terreno
  * derivadas parciais (analíticas) ∂h/∂x, ∂h/∂z  -> vetor gradiente ∇h
  * regra da cadeia                               -> inclinação real em blocos
  * método de Newton + matriz Hessiana            -> pontos críticos e sua classificação
  * vetor normal + produto escalar N·L            -> iluminação do sol nas encostas
  * curvas de nível h(x, z) = c                   -> linhas opcionais no mapa
"""

from __future__ import annotations

import heapq
from collections import deque
from dataclasses import dataclass, field

import numpy as np

# ============================================================
# CONSTANTES GERAIS
# ============================================================
TAMANHO = 256                   # lado da área gerada, em blocos (256 x 256)
DOMINIO = 20.0                  # domínio matemático: x, z ∈ [0, 20]
ESCALA_H = TAMANHO / DOMINIO    # 12,8 blocos por unidade de x ou z
Y_BASE = -61                    # altura da grama no mundo Superplano padrão
ALTURA_MAX = 96                 # altura máxima do relevo, em blocos

LIMIAR_ANDESITO = 0.7           # inclinação ≥ 0,7  (≈ 35°)   -> andesito
LIMIAR_PEDRA = 1.0              # inclinação ≥ 1,0  (= 45°)   -> pedra
DELTA_LUZ = 0.08                # margem de N·L em relação ao terreno plano

# Códigos dos blocos de superfície
GRAMA, AREIA, PEDRA, ANDESITO, CASCALHO, NEVE, PODZOL, MUSGO, \
    FLORES, ARVORE, CURVA, MARCA_MAX, MARCA_MIN, MARCA_SELA, BORDA = range(15)

NOMES_SUPERFICIE = {
    GRAMA: "Grama", AREIA: "Areia", PEDRA: "Pedra", ANDESITO: "Andesito",
    CASCALHO: "Cascalho", NEVE: "Neve", PODZOL: "Podzol", MUSGO: "Musgo",
    FLORES: "Flores", ARVORE: "Árvore", CURVA: "Curva de nível",
    MARCA_MAX: "Máximo (ouro)", MARCA_MIN: "Mínimo (diamante)",
    MARCA_SELA: "Sela (esmeralda)", BORDA: "Borda",
}

CORES_SUPERFICIE = np.array([
    (95, 159, 53),     # GRAMA
    (219, 207, 163),   # AREIA
    (112, 112, 112),   # PEDRA
    (160, 160, 162),   # ANDESITO
    (131, 127, 126),   # CASCALHO
    (245, 252, 252),   # NEVE
    (110, 76, 36),     # PODZOL
    (89, 109, 45),     # MUSGO
    (205, 120, 60),    # FLORES
    (30, 80, 30),      # ARVORE
    (230, 230, 235),   # CURVA
    (246, 208, 61),    # MARCA_MAX
    (98, 237, 228),    # MARCA_MIN
    (42, 203, 87),     # MARCA_SELA
    (122, 121, 122),   # BORDA
], dtype=float)
COR_AGUA = np.array((50, 95, 215), dtype=float)


# ============================================================
# PRESETS: h(x,z) e suas derivadas parciais ANALÍTICAS
# ------------------------------------------------------------
# Cada preset traz h, ∂h/∂x, ∂h/∂z e as derivadas de 2ª ordem
# (h_xx, h_zz, h_xz) que formam a matriz Hessiana.
# Os parâmetros (a, fx, fz) vêm dos sliders da interface.
# ============================================================
def _gauss(X, Z, fx, fz):
    return np.exp(-((X - 10) ** 2 / (2.5 * fx) + (Z - 10) ** 2 / (2.5 * fz)))


PRESETS = {
    "Ondas": {
        "h":   lambda X, Z, a, fx, fz: a * np.sin(X / fx) * np.cos(Z / fz),
        "hx":  lambda X, Z, a, fx, fz: (a / fx) * np.cos(X / fx) * np.cos(Z / fz),
        "hz":  lambda X, Z, a, fx, fz: -(a / fz) * np.sin(X / fx) * np.sin(Z / fz),
        "hxx": lambda X, Z, a, fx, fz: -(a / fx**2) * np.sin(X / fx) * np.cos(Z / fz),
        "hzz": lambda X, Z, a, fx, fz: -(a / fz**2) * np.sin(X / fx) * np.cos(Z / fz),
        "hxz": lambda X, Z, a, fx, fz: -(a / (fx * fz)) * np.cos(X / fx) * np.sin(Z / fz),
        "formula": "h(x,z) = a · sen(x/fx) · cos(z/fz)",
        "dhdx": "∂h/∂x = (a/fx) · cos(x/fx) · cos(z/fz)",
        "dhdz": "∂h/∂z = −(a/fz) · sen(x/fx) · sen(z/fz)",
        "conceito": "Vários máximos, mínimos (lagos) e pontos de sela no mesmo mapa.",
        "nivel_mar": None,
        "padrao": (15.0, 4.0, 4.0),
    },
    "Paraboloide": {
        "h":   lambda X, Z, a, fx, fz: 1.2 * ((X - 10) ** 2 / fx + (Z - 10) ** 2 / fz) - a,
        "hx":  lambda X, Z, a, fx, fz: 2.4 * (X - 10) / fx + 0 * Z,
        "hz":  lambda X, Z, a, fx, fz: 2.4 * (Z - 10) / fz + 0 * X,
        "hxx": lambda X, Z, a, fx, fz: 2.4 / fx + 0 * X,
        "hzz": lambda X, Z, a, fx, fz: 2.4 / fz + 0 * X,
        "hxz": lambda X, Z, a, fx, fz: 0 * X,
        "formula": "h(x,z) = 1,2 · [(x−10)²/fx + (z−10)²/fz] − a",
        "dhdx": "∂h/∂x = 2,4 · (x−10) / fx",
        "dhdz": "∂h/∂z = 2,4 · (z−10) / fz",
        "conceito": "Mínimo global único (Hessiana definida positiva). Vira um lago central.",
        "nivel_mar": None,
        "padrao": (10.0, 8.0, 8.0),
    },
    "Sela": {
        "h":   lambda X, Z, a, fx, fz: 0.16 * a * ((X - 10) ** 2 / fx - (Z - 10) ** 2 / fz),
        "hx":  lambda X, Z, a, fx, fz: 0.32 * a * (X - 10) / fx + 0 * Z,
        "hz":  lambda X, Z, a, fx, fz: -0.32 * a * (Z - 10) / fz + 0 * X,
        "hxx": lambda X, Z, a, fx, fz: 0.32 * a / fx + 0 * X,
        "hzz": lambda X, Z, a, fx, fz: -0.32 * a / fz + 0 * X,
        "hxz": lambda X, Z, a, fx, fz: 0 * X,
        "formula": "h(x,z) = 0,16 · a · [(x−10)²/fx − (z−10)²/fz]",
        "dhdx": "∂h/∂x = 0,32 · a · (x−10) / fx",
        "dhdz": "∂h/∂z = −0,32 · a · (z−10) / fz",
        "conceito": "Ponto de sela (Hessiana indefinida). Passagem entre montanhas — não forma lago.",
        "nivel_mar": None,
        "padrao": (10.0, 8.0, 8.0),
    },
    "Ilha": {
        "h":   lambda X, Z, a, fx, fz: a * _gauss(X, Z, fx, fz) - 5,
        "hx":  lambda X, Z, a, fx, fz: -2 * a * (X - 10) / (2.5 * fx) * _gauss(X, Z, fx, fz),
        "hz":  lambda X, Z, a, fx, fz: -2 * a * (Z - 10) / (2.5 * fz) * _gauss(X, Z, fx, fz),
        "hxx": lambda X, Z, a, fx, fz: a * _gauss(X, Z, fx, fz)
                                       * (4 * (X - 10) ** 2 / (2.5 * fx) ** 2 - 2 / (2.5 * fx)),
        "hzz": lambda X, Z, a, fx, fz: a * _gauss(X, Z, fx, fz)
                                       * (4 * (Z - 10) ** 2 / (2.5 * fz) ** 2 - 2 / (2.5 * fz)),
        "hxz": lambda X, Z, a, fx, fz: 4 * a * (X - 10) * (Z - 10)
                                       / (2.5 * fx * 2.5 * fz) * _gauss(X, Z, fx, fz),
        "formula": "h(x,z) = a · exp(−[(x−10)²/(2,5·fx) + (z−10)²/(2,5·fz)]) − 5",
        "dhdx": "∂h/∂x = −(2a/(2,5·fx)) · (x−10) · exp(...)",
        "dhdz": "∂h/∂z = −(2a/(2,5·fz)) · (z−10) · exp(...)",
        "conceito": "Máximo local isolado. Ilha cercada pelo mar (nível h = −4).",
        "nivel_mar": -4.0,
        "padrao": (20.0, 8.0, 8.0),
    },
}


# ============================================================
# PONTOS CRÍTICOS: ∇h = 0, refinados pelo método de Newton
# ============================================================
@dataclass
class PontoCritico:
    x: float            # coordenada matemática
    z: float
    h: float
    hxx: float
    hzz: float
    hxz: float
    tipo: str           # "max", "min", "sela" ou "degenerado"
    bx: int = 0         # coordenada em blocos no Minecraft
    bz: int = 0
    by: int = 0         # altura da superfície no bloco

    @property
    def D(self) -> float:
        """Determinante da Hessiana: D = h_xx·h_zz − (h_xz)²."""
        return self.hxx * self.hzz - self.hxz ** 2

    @property
    def nome(self) -> str:
        return {"max": "MÁXIMO local", "min": "MÍNIMO local",
                "sela": "PONTO DE SELA", "degenerado": "degenerado"}[self.tipo]


def classificar(hxx: float, hzz: float, hxz: float, escala: float = 1.0) -> str:
    """Teste da segunda derivada (critério da Hessiana)."""
    D = hxx * hzz - hxz ** 2
    if abs(D) < 1e-10 * max(escala, 1e-30) ** 2:
        return "degenerado"
    if D < 0:
        return "sela"
    return "min" if hxx > 0 else "max"


def encontrar_pontos_criticos(nome: str, a: float, fx: float, fz: float,
                              n: int = TAMANHO) -> list[PontoCritico]:
    p = PRESETS[nome]
    coord = (np.arange(n) + 0.5) * DOMINIO / n
    X, Z = np.meshgrid(coord, coord)
    G = np.hypot(p["hx"](X, Z, a, fx, fz), p["hz"](X, Z, a, fx, fz))
    escala_hess = float(np.max(np.abs(p["hxx"](X, Z, a, fx, fz))
                               + np.abs(p["hzz"](X, Z, a, fx, fz))
                               + np.abs(p["hxz"](X, Z, a, fx, fz))))
    escala_grad = float(G.max()) or 1.0

    # 1) candidatos: mínimos locais de ‖∇h‖ na grade (vizinhança 3x3, sem a borda)
    c = G[1:-1, 1:-1]
    eh_min = np.ones_like(c, dtype=bool)
    for dz in (-1, 0, 1):
        for dx in (-1, 0, 1):
            if dz or dx:
                eh_min &= c <= G[1 + dz:n - 1 + dz, 1 + dx:n - 1 + dx]
    cand = np.argwhere(eh_min) + 1
    cand = cand[np.argsort(G[cand[:, 0], cand[:, 1]])][:300]

    margem = 0.5 * DOMINIO / n
    pontos: list[PontoCritico] = []
    for iz, ix in cand:
        x, z = coord[ix], coord[iz]
        convergiu = False
        # 2) método de Newton:  (x,z) ← (x,z) − H⁻¹ · ∇h
        for _ in range(60):
            gx, gz = p["hx"](x, z, a, fx, fz), p["hz"](x, z, a, fx, fz)
            hxx, hzz, hxz = (p["hxx"](x, z, a, fx, fz), p["hzz"](x, z, a, fx, fz),
                             p["hxz"](x, z, a, fx, fz))
            det = hxx * hzz - hxz ** 2
            if abs(det) < 1e-12 * escala_hess ** 2:
                break
            dx = (hzz * gx - hxz * gz) / det
            dz = (-hxz * gx + hxx * gz) / det
            x, z = x - dx, z - dz
            if not (-DOMINIO < x < 2 * DOMINIO and -DOMINIO < z < 2 * DOMINIO):
                break
            if abs(dx) + abs(dz) < 1e-11:
                convergiu = True
                break
        if not convergiu or not (margem < x < DOMINIO - margem and margem < z < DOMINIO - margem):
            continue
        gx, gz = p["hx"](x, z, a, fx, fz), p["hz"](x, z, a, fx, fz)
        if np.hypot(gx, gz) > 1e-8 * escala_grad:
            continue
        if any(abs(q.x - x) < 1e-3 and abs(q.z - z) < 1e-3 for q in pontos):
            continue
        hxx, hzz, hxz = (float(p["hxx"](x, z, a, fx, fz)), float(p["hzz"](x, z, a, fx, fz)),
                         float(p["hxz"](x, z, a, fx, fz)))
        pontos.append(PontoCritico(
            x=float(x), z=float(z), h=float(p["h"](x, z, a, fx, fz)),
            hxx=hxx, hzz=hzz, hxz=hxz, tipo=classificar(hxx, hzz, hxz, escala_hess),
            bx=int(min(n - 1, x * n / DOMINIO)), bz=int(min(n - 1, z * n / DOMINIO)),
        ))
    pontos.sort(key=lambda q: ({"max": 0, "sela": 1, "min": 2}.get(q.tipo, 3), q.bx, q.bz))
    return pontos


# ============================================================
# LAGOS: enchimento da bacia ao redor de cada mínimo local
# ============================================================
_VIZ4 = ((1, 0), (-1, 0), (0, 1), (0, -1))


def _nivel_transbordo(Y: np.ndarray, iz: int, ix: int) -> int:
    """Altura em que a água transbordaria para fora do mapa (priority-flood)."""
    n = Y.shape[0]
    visto = np.zeros(Y.shape, dtype=bool)
    visto[iz, ix] = True
    fila = [(int(Y[iz, ix]), iz, ix)]
    while fila:
        k, z, x = heapq.heappop(fila)
        if z in (0, n - 1) or x in (0, n - 1):
            return k
        for dz, dx in _VIZ4:
            zz, xx = z + dz, x + dx
            if not visto[zz, xx]:
                visto[zz, xx] = True
                heapq.heappush(fila, (max(k, int(Y[zz, xx])), zz, xx))
    return 10 ** 6


def _componente_abaixo(Y: np.ndarray, iz: int, ix: int, nivel: int) -> np.ndarray:
    """Células conectadas à semente com altura < nível (onde a água fica)."""
    n = Y.shape[0]
    mask = np.zeros(Y.shape, dtype=bool)
    if Y[iz, ix] >= nivel:
        return mask
    mask[iz, ix] = True
    fila = deque([(iz, ix)])
    while fila:
        z, x = fila.popleft()
        for dz, dx in _VIZ4:
            zz, xx = z + dz, x + dx
            if 0 <= zz < n and 0 <= xx < n and not mask[zz, xx] and Y[zz, xx] < nivel:
                mask[zz, xx] = True
                fila.append((zz, xx))
    return mask


def _max_vizinhanca(A: np.ndarray, r: int, vazio) -> np.ndarray:
    n0, n1 = A.shape
    P = np.full((n0 + 2 * r, n1 + 2 * r), vazio, dtype=A.dtype)
    P[r:r + n0, r:r + n1] = A
    out = A.copy()
    for dz in range(-r, r + 1):
        for dx in range(-r, r + 1):
            out = np.maximum(out, P[r + dz:r + dz + n0, r + dx:r + dx + n1])
    return out


# ============================================================
# TERRENO COMPLETO
# ============================================================
@dataclass
class Terreno:
    preset: str
    a: float
    fx: float
    fz: float
    coord: np.ndarray          # coordenadas matemáticas dos centros dos blocos
    H: np.ndarray              # h(x,z)                          [z, x]
    Hx: np.ndarray             # ∂h/∂x
    Hz: np.ndarray             # ∂h/∂z
    grad: np.ndarray           # ‖∇h‖ (matemático)
    grad_jogo: np.ndarray      # inclinação real em blocos = (v/12,8)·‖∇h‖
    ilum: np.ndarray           # N̂·L̂
    ilum_plano: float          # N̂·L̂ de um terreno plano = sen(elevação)
    Y: np.ndarray              # altura da superfície em blocos (int)
    nivel_agua: np.ndarray     # topo da água (int); água onde nivel_agua > Y
    superficie: np.ndarray     # código do bloco de superfície
    arvores: list = field(default_factory=list)   # (bz, bx)
    flores: np.ndarray = None  # bool: flor/planta sobre o bloco
    pontos: list = field(default_factory=list)
    escala_v: float = 1.0      # blocos por unidade de h
    sol: tuple = (0.0, 1.0, 0.0)

    @property
    def agua(self) -> np.ndarray:
        return self.nivel_agua > self.Y

    @property
    def Y_visual(self) -> np.ndarray:
        return np.where(self.agua, self.nivel_agua, self.Y)


def vetor_sol(azimute_graus: float, elevacao_graus: float) -> np.ndarray:
    """L̂ no sistema do Minecraft: +X = leste, +Y = cima, +Z = sul."""
    az, el = np.radians(azimute_graus), np.radians(elevacao_graus)
    return np.array([np.cos(el) * np.cos(az), np.sin(el), np.cos(el) * np.sin(az)])


def calcular_terreno(nome: str, a: float, fx: float, fz: float,
                     sol_azimute: float = 45.0, sol_elevacao: float = 35.0,
                     curvas_nivel: bool = False, semente: int = 42,
                     n: int = TAMANHO) -> Terreno:
    p = PRESETS[nome]
    coord = (np.arange(n) + 0.5) * DOMINIO / n
    X, Z = np.meshgrid(coord, coord)                  # índices [z, x]
    uns = np.ones_like(X)
    H = p["h"](X, Z, a, fx, fz) * uns
    Hx = p["hx"](X, Z, a, fx, fz) * uns
    Hz = p["hz"](X, Z, a, fx, fz) * uns
    grad = np.hypot(Hx, Hz)

    # ---- escala: x,z -> blocos (12,8/unid.), h -> blocos (v/unid.) ----
    hmin, hmax = float(H.min()), float(H.max())
    faixa = max(hmax - hmin, 1e-9)
    s = n / DOMINIO
    v = min(s, ALTURA_MAX / faixa)
    Y = (Y_BASE + np.rint(v * (H - hmin))).astype(np.int32)

    # Regra da cadeia: Y = v·h, X = s·x  =>  ∂Y/∂X = (v/s)·∂h/∂x
    r = v / s
    gX, gZ = r * Hx, r * Hz
    grad_jogo = r * grad

    # ---- iluminação: N = (−∂Y/∂X, 1, −∂Y/∂Z), produto escalar com L ----
    L = vetor_sol(sol_azimute, sol_elevacao)
    ilum = (-gX * L[0] + L[1] - gZ * L[2]) / np.sqrt(1 + gX ** 2 + gZ ** 2)
    ilum_plano = float(L[1])

    # ---- pontos críticos ----
    pontos = encontrar_pontos_criticos(nome, a, fx, fz, n)
    for q in pontos:
        q.by = int(Y[q.bz, q.bx])

    # ---- água: mar (se houver) + lagos nos mínimos locais ----
    nivel_agua = np.full((n, n), -10 ** 6, dtype=np.int32)
    borda = np.zeros((n, n), dtype=bool)
    borda[0, :] = borda[-1, :] = borda[:, 0] = borda[:, -1] = True
    if p["nivel_mar"] is not None:
        ws = int(Y_BASE + round(v * (p["nivel_mar"] - hmin)))
        nivel_agua[Y < ws] = ws
    Ymin_g, Ymax_g = int(Y.min()), int(Y.max())
    profundidade = max(2, int(round(0.08 * (Ymax_g - Ymin_g))))
    for q in pontos:
        if q.tipo != "min":
            continue
        alvo = int(Y[q.bz, q.bx]) + profundidade
        nivel = min(alvo, _nivel_transbordo(Y, q.bz, q.bx))
        comp = _componente_abaixo(Y, q.bz, q.bx, nivel)
        nivel_agua[comp] = np.maximum(nivel_agua[comp], nivel)

    # Mar tocando a borda: levantamos uma mureta para a água não vazar do mapa
    vaza = borda & (nivel_agua > Y)
    Y = np.where(vaza, nivel_agua + 1, Y).astype(np.int32)
    nivel_agua[vaza] = -10 ** 6
    agua = nivel_agua > Y

    # ---- escolha do bloco de superfície ----
    rng = np.random.default_rng(semente)
    sup = np.full((n, n), GRAMA, dtype=np.int16)
    faixaY = max(Ymax_g - Ymin_g, 1)
    alto = Y >= Ymin_g + 0.75 * faixaY
    muito_alto = Y >= Ymin_g + 0.92 * faixaY
    meio = Y >= Ymin_g + 0.40 * faixaY
    sombra = ilum < ilum_plano - DELTA_LUZ
    ensolarado = ilum > ilum_plano + DELTA_LUZ

    # (a) iluminação: encostas na sombra
    sup[sombra & ~meio] = MUSGO
    sup[sombra & meio] = PODZOL
    # (b) iluminação: encostas voltadas para o sol -> flores e árvores
    sorteio = rng.random((n, n))
    sup[ensolarado & (sorteio < 0.30)] = FLORES
    cand_arv = ensolarado & (sorteio >= 0.30) & (sorteio < 0.33) & (grad_jogo < LIMIAR_ANDESITO)
    # (c) gradiente: encostas íngremes -> andesito / pedra
    sup[grad_jogo >= LIMIAR_ANDESITO] = ANDESITO
    sup[grad_jogo >= LIMIAR_PEDRA] = PEDRA
    # (d) altitude + sombra -> neve
    sup[(alto & sombra) | muito_alto] = NEVE
    # (e) praias: até 2 blocos da água, acima do nível e pouco inclinadas
    viz_agua = _max_vizinhanca(np.where(agua, nivel_agua, -10 ** 6).astype(np.int32), 2, -10 ** 6)
    praia = ~agua & (viz_agua > -10 ** 6) & (Y <= viz_agua + 2) & (grad_jogo < LIMIAR_PEDRA)
    sup[praia] = AREIA
    # (f) fundo da água
    prof = nivel_agua - Y
    sup[agua & (prof <= 2)] = AREIA
    sup[agua & (prof > 2)] = CASCALHO
    sup[vaza] = BORDA

    # (g) curvas de nível h(x,z) = c (opcional)
    if curvas_nivel:
        delta = faixa / 12
        k = np.floor((H - hmin) / delta)
        linha = np.zeros((n, n), dtype=bool)
        linha[:, :-1] |= k[:, :-1] != k[:, 1:]
        linha[:-1, :] |= k[:-1, :] != k[1:, :]
        sup[linha & ~agua & ~vaza] = CURVA

    # (h) árvores, com espaçamento mínimo
    arvores = []
    ocupado = np.zeros((n, n), dtype=bool)
    cand_arv &= ~agua & ~praia & (sup != NEVE)
    if curvas_nivel:
        cand_arv &= sup != CURVA
    idx = np.argwhere(cand_arv)
    rng.shuffle(idx)
    for z, x in idx:
        if not (3 <= z < n - 3 and 3 <= x < n - 3):
            continue
        if ocupado[z - 4:z + 5, x - 4:x + 5].any():
            continue
        ocupado[z, x] = True
        arvores.append((int(z), int(x)))
        sup[z, x] = ARVORE
    flores = sup == FLORES

    # (i) marcadores dos pontos críticos
    marca = {"max": MARCA_MAX, "min": MARCA_MIN, "sela": MARCA_SELA}
    for q in pontos:
        if q.tipo in marca:
            sup[q.bz, q.bx] = marca[q.tipo]
            flores[q.bz, q.bx] = False
            q.by = int(Y[q.bz, q.bx])

    return Terreno(
        preset=nome, a=a, fx=fx, fz=fz, coord=coord, H=H, Hx=Hx, Hz=Hz, grad=grad,
        grad_jogo=grad_jogo, ilum=ilum, ilum_plano=ilum_plano, Y=Y,
        nivel_agua=nivel_agua, superficie=sup, arvores=arvores, flores=flores,
        pontos=pontos, escala_v=v, sol=tuple(L),
    )


def cores_mapa(t: Terreno) -> np.ndarray:
    """Imagem RGB (uint8) do mapa visto de cima, sombreada pela iluminação N·L."""
    rgb = CORES_SUPERFICIE[t.superficie].copy()
    fator = np.clip(0.80 + 1.1 * (t.ilum - t.ilum_plano), 0.35, 1.25)
    rgb *= fator[..., None]
    agua = t.agua
    if agua.any():
        prof = np.clip((t.nivel_agua - t.Y) / 12.0, 0, 1)[..., None]
        cor = COR_AGUA * (1.15 - 0.45 * prof)
        rgb = np.where(agua[..., None], cor, rgb)
    return np.clip(rgb, 0, 255).astype(np.uint8)
