# mapas_minecraft

**Projeto de Cálculo 2**: geração de terreno no **Minecraft: Java Edition** a partir de
funções de duas variáveis, derivadas parciais, gradiente, Hessiana e vetor normal.
**Não precisa de mods**: o script grava os blocos direto nos arquivos do mundo (`.mca`).

## O que o projeto faz

1. Você escolhe uma função `h(x, z)` (Ondas, Paraboloide, Sela, Ilha) e ajusta os parâmetros.
2. O programa calcula, para cada um dos 256 × 256 blocos:
   * a altura `y = h(x, z)`;
   * o gradiente `∇h = (∂h/∂x, ∂h/∂z)` (derivadas **analíticas**) → tipo de rocha/grama;
   * os pontos críticos (`∇h = 0`, achados com o **método de Newton**) e a classificação
     pelo **teste da Hessiana** → lagos nos mínimos, marcadores em máximos e selas;
   * o produto escalar `N̂·L̂` entre o vetor normal e o sol → flores, árvores, musgo e neve.
3. A pré-visualização mostra exatamente o que vai para o jogo.
4. Um botão grava o terreno num mundo seu e instala um datapack com um **tour guiado**
   pelos pontos críticos.

## Instalação

```bash
git clone git@github.com:yobint/mapas_minecraft.git
cd mapas_minecraft
pip install -r requirements.txt
```

## Passo a passo no Minecraft

1. No Minecraft Java, crie um **mundo novo**: modo **Criativo**, **Permitir comandos: Sim**,
   tipo de mundo **Superplano** (Superflat). Dê um nome, por exemplo `Calculo2`.
2. Entre no mundo uma vez e **saia** dele (pode deixar o jogo aberto no menu).
3. Rode a interface:
   ```bash
   python gerador_visual.py
   ```
   Escolha o mundo na caixa *Mundo do Minecraft* (clique ↻ se não aparecer), ajuste a função e
   clique em **🌍 Gerar no Minecraft**.
4. Entre no mundo e digite:
   ```
   /function calculo2:inicio
   ```
   O chat mostra a função e a lista de pontos críticos; clique em cada um para ser
   teletransportado (ou use `/function calculo2:ponto_1`, `ponto_2`, …).

> Para gerar outro terreno, **saia do mundo**, gere de novo e entre outra vez.
> Na primeira geração é feito um backup de `level.dat` e `region/r.0.0.mca`
> (sufixo `.antes_calculo2`).

Também dá para usar sem interface:

```bash
python gerar_mundo.py --listar
python gerar_mundo.py --mundo Calculo2 --preset Ilha --a 25 --fx 6 --fz 10 --curvas
```

## Regras matemáticas usadas para escolher os blocos

Mapeamento de escala: `X = 12,8·x` (blocos) e `Y = −61 + v·(h − h_min)`, com `v` escolhido para o
relevo caber em até 96 blocos de altura. Pela **regra da cadeia**,
`∂Y/∂X = (v / 12,8) · ∂h/∂x`, então a inclinação real no jogo é `(v/12,8)·‖∇h‖`.

| Condição | Bloco |
|---|---|
| inclinação ≥ 1,0 (45°) | Pedra |
| 0,7 ≤ inclinação < 1,0 (35°–45°) | Andesito |
| mínimo local (`D > 0`, `h_xx > 0`) → bacia enchida até transbordar ou ~8% da altura | Água (fundo de areia/cascalho) |
| até 2 blocos acima da água, pouco inclinado | Areia (praia) |
| `N̂·L̂ > sen(elev) + 0,08` (encosta virada para o sol) | Grama com flores e árvores |
| `N̂·L̂ < sen(elev) − 0,08` (encosta na sombra) | Musgo (baixo), Podzol (meio), Neve (alto) |
| topo (92% da altura) | Neve |
| máximo / mínimo / sela | Bloco de ouro / diamante / esmeralda |
| opcional: `h(x,z) = c` | Concreto branco (curvas de nível) |

`N = (−∂Y/∂X, 1, −∂Y/∂Z)` e `L̂ = (cos e·cos a, sen e, cos e·sen a)` (a = azimute, e = elevação;
no Minecraft +X é leste e +Z é sul).

## Presets

| Preset | Função `h(x,z)` | Conceito |
|---|---|---|
| Ondas | `a·sen(x/fx)·cos(z/fz)` | Máximos, mínimos e selas no mesmo mapa |
| Paraboloide | `1,2·[(x−10)²/fx + (z−10)²/fz] − a` | Mínimo global (Hessiana definida positiva) → lago central |
| Sela | `0,16·a·[(x−10)²/fx − (z−10)²/fz]` | Ponto de sela (Hessiana indefinida) → não forma lago |
| Ilha | `a·exp(−[(x−10)²/(2,5fx) + (z−10)²/(2,5fz)]) − 5` | Máximo isolado cercado pelo mar (h = −4) |

## Estrutura do código

| Arquivo | Papel |
|---|---|
| `calculo.py` | Presets, derivadas, Newton/Hessiana, lagos, iluminação e escolha dos blocos |
| `minecraft_export.py` | Escrita NBT/Anvil (`.mca`), backup, posição do jogador e datapack do tour |
| `gerador_visual.py` | Interface (Tkinter + Matplotlib) |
| `gerar_mundo.py` | Mesma geração pela linha de comando |

### Como adicionar um preset

Adicione uma entrada ao dicionário `PRESETS` em `calculo.py` com `h`, `hx`, `hz`, `hxx`, `hzz`,
`hxz` (funções NumPy de `X, Z, a, fx, fz`), os textos `formula`, `dhdx`, `dhdz`, `conceito`,
`nivel_mar` (ou `None`) e `padrao = (a, fx, fz)`.

### Detalhes técnicos

O exportador detecta automaticamente o layout do mundo:
* **Minecraft 26.x** (testado na 26.4): grava nativamente em `dimensions/minecraft/overworld/region/r.0.0.mca` usando o `DataVersion`, a paleta de blocos e os `Heightmaps` da versão instalada, lendo `world_gen_settings.dat` e posicionando o jogador em `players/data/`.
* **Minecraft 1.18–1.21**: grava em `region/r.0.0.mca` no formato Anvil 1.21 (`DataVersion 3953`).

Em ambos os casos, a iluminação é recalculada pelo jogo ao carregar os chunks e o formato do datapack é lido diretamente do `.jar` da versão instalada.
