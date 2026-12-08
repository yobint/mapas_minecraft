"""
gerar_mundo.py — Gera o terreno direto no Minecraft pela linha de comando
(sem abrir a interface). Útil para testar rápido ou repetir na apresentação.

Exemplos:
    python gerar_mundo.py --listar
    python gerar_mundo.py --mundo Calculo2 --preset Ondas
    python gerar_mundo.py --mundo Calculo2 --preset Ilha --a 25 --fx 6 --fz 10 --curvas
    python gerar_mundo.py --mundo Calculo2 --preset Paraboloide --sol-az 200 --sol-el 25
"""

import argparse
import sys

import calculo as C
import minecraft_export as M


def main() -> int:
    ap = argparse.ArgumentParser(description="Cálculo 2 no Minecraft — gerador de terreno")
    ap.add_argument("--listar", action="store_true", help="lista os mundos encontrados e sai")
    ap.add_argument("--mundo", help="nome da pasta do mundo em .minecraft/saves")
    ap.add_argument("--preset", choices=list(C.PRESETS), default="Ondas")
    ap.add_argument("--a", type=float, help="amplitude")
    ap.add_argument("--fx", type=float)
    ap.add_argument("--fz", type=float)
    ap.add_argument("--sol-az", type=float, default=45.0, help="azimute do sol (0=leste, 90=sul)")
    ap.add_argument("--sol-el", type=float, default=35.0, help="elevação do sol em graus")
    ap.add_argument("--curvas", action="store_true", help="desenha curvas de nível no terreno")
    args = ap.parse_args()

    if args.listar or not args.mundo:
        mundos = M.listar_mundos()
        print("Mundos em", M.pasta_minecraft() / "saves")
        for m in mundos:
            print("  -", m)
        if not mundos:
            print("  (nenhum) — crie um mundo Superplano no jogo primeiro.")
        return 0

    a0, fx0, fz0 = C.PRESETS[args.preset]["padrao"]
    t = C.calcular_terreno(
        args.preset,
        a0 if args.a is None else args.a,
        fx0 if args.fx is None else args.fx,
        fz0 if args.fz is None else args.fz,
        sol_azimute=args.sol_az, sol_elevacao=args.sol_el,
        curvas_nivel=args.curvas)
    print(f"Preset {t.preset}: a={t.a} fx={t.fx} fz={t.fz} | escala vertical {t.escala_v:.2f}")
    for i, q in enumerate(t.pontos, 1):
        print(f"  {i}. {q.nome:<14} bloco ({q.bx}, {q.by}, {q.bz})  D={q.D:+.3f}  h_xx={q.hxx:+.3f}")
    res = M.exportar_mundo(M.pasta_minecraft() / "saves" / args.mundo, t, print)
    print(f"OK — mundo '{res['mundo']}' ({res['versao']}). No jogo: /function calculo2:inicio")
    return 0


if __name__ == "__main__":
    sys.exit(main())
