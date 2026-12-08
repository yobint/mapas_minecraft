# mapas_minecraft

**Projeto de Cálculo 2** — Geração de terrenos paramétricos no Minecraft Java Edition
usando funções de duas variáveis, derivadas parciais e gradiente.

## O que o projeto faz

Um script Python com interface gráfica permite escolher uma função `h(x, z)` entre
quatro presets clássicos de Cálculo 2 (ondas, paraboloide, sela, ilha), ajustar
parâmetros com sliders e visualizar:

1. **Relevo 3D** — a superfície `h(x, z)` renderizada em tempo real.
2. **Mapa de biomas 2D** — os blocos de superfície (grama, pedra, água, areia).
3. **Heatmap do gradiente** — `‖∇h‖` em cada ponto, provando que as derivadas
   parciais controlam a escolha dos blocos.

Um botão gera o **datapack completo** pronto para ser copiado para o Minecraft,
com `heightmap.png`, `biomemap.png` e `map_info.json` produzidos automaticamente.

## Como usar

```bash
git clone https://github.com/SEU_USUARIO/mapas_minecraft.git
cd mapas_minecraft
pip install -r requirements.txt
python gerador_visual.py
```

1. Escolha o preset no dropdown.
2. Ajuste os sliders de amplitude e frequência.
3. Clique em **"Gerar Pacote Completo"**.
4. Copie a pasta `datapack_pronto` para `saves/SEU_MUNDO/datapacks/`.
5. Entre no jogo e execute `/reload`.

Para teleportar até a dimensão gerada:

```mcfunction
/execute in calculo2:mundo_calculo run tp @s 0 80 0
```

## Conceitos de Cálculo 2 demonstrados

| Preset | Função `h(x,z)` | Conceito |
|---|---|---|
| Ondas | `a·sin(x/fx)·cos(z/fz)` | Múltiplos máximos e mínimos locais |
| Paraboloide | `a − 0.15·[(x−10)² + (z−10)²]` | Mínimo global (Hessiana definida positiva) → lago central |
| Sela | `a·[(x−10)² − (z−10)²]/50` | Ponto de sela (Hessiana indefinida) → passagem entre montanhas |
| Ilha | `a·exp(−[(x−10)² + (z−10)²]/20) − 5` | Máximo local isolado → ilha cercada de água |

## Como adicionar um novo preset

Edite o dicionário `PRESETS` no topo de `gerador_visual.py`. Cada entrada tem
cinco campos:

```python
"MeuPreset": {
    "func":     lambda X, Z, a, fx, fz: ... ,   # expressão NumPy
    "formula":  "h(x,z) = ...",                  # exibido no painel
    "dhdx":     "∂h/∂x = ...",                   # derivada parcial em x
    "dhdz":     "∂h/∂z = ...",                   # derivada parcial em z
    "conceito": "descrição curta do comportamento",
},
```

Regras: a função **precisa** usar funções NumPy (`np.sin`, `np.cos`, `np.exp`, etc.),
nunca a biblioteca `math`. O retorno precisa ser uma matriz com o mesmo formato
de `X` e `Z`.

## Estrutura do datapack

- `pack.mcmeta` — metadados do datapack.
- `data/calculo2/dimension/mundo_calculo.json` — define a dimensão gerada.
- `data/calculo2/novoatlas/heightmap.png` — relevo (8-bit grayscale).
- `data/calculo2/novoatlas/biomemap.png` — biomas (8-bit RGBA, 1/4 do tamanho).
- `data/calculo2/novoatlas/mundo_calculo.json` — configuração do mapa
  (gerada automaticamente pelo script).

Requer o mod **NovoAtlas** instalado no perfil do Minecraft.