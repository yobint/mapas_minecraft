# Roteiro de Apresentação — 15 minutos

## 1. Contextualização (0:00–2:30)
- Pergunta guia: **"Como transformar conceitos de Cálculo Diferencial de Várias Variáveis em um mundo explorável dentro do Minecraft?"**
- Contexto: jogos como o Minecraft geram relevo com ruído procedural (Perlin/Simplex), uma caixa-preta estatística. Aqui substituímos esse ruído por **funções analíticas suaves** `h(x, z)`, onde cada detalhe da paisagem — altura, rocha, água, vegetação e neve — é consequência direta das derivadas.
- Relevância na computação: geração procedural de terrenos, computação gráfica (vetores normais e iluminação difusa de Lambert) e otimização numérica (método de Newton).

## 2. Modelagem Matemática na Interface (2:30–8:30)
Abrir o `gerador_visual.py` e mostrar a correspondência entre os **três painéis** e a teoria de Cálculo II:

1. **Função de duas variáveis e curvas de nível (`h(x, z)`):**
   - No Minecraft, o plano horizontal é `(X, Z)` e a altitude é `Y`.
   - Mostrar o **Painel 1 (Relevo 3D)** e alternar entre os 4 presets (*Ondas*, *Paraboloide*, *Sela*, *Ilha*), ativando a opção **"Curvas de nível no mapa"**.
2. **Derivadas parciais, regra da cadeia e vetor gradiente (`∇h`):**
   - Mostrar o painel de fórmulas analíticas (`∂h/∂x`, `∂h/∂z`) e a **regra da cadeia** usada na conversão de escala: `∂Y/∂X = (v / 12,8) · ∂h/∂x`.
   - No **Painel 2 (Curvas de nível + vetores `∇h`)**: mostrar que as setas de `∇h` são sempre perpendiculares às curvas de nível e apontam na direção de maior subida.
   - Regra dos blocos pela norma do gradiente:
     - inclinação `≥ 1,0` (45°) → **pedra**;
     - inclinação `≥ 0,7` (35°) → **andesito**;
     - inclinação baixa → **grama / areia**.
3. **Pontos críticos e Matriz Hessiana (`∇h = 0`):**
   - O programa encontra `∇h = (0, 0)` numericamente pelo **método de Newton** em 2D e classifica cada ponto por `D = h_xx·h_zz − (h_xz)²`:
     - **Mínimo local** (`D > 0`, `h_xx > 0`) → preenche a bacia com **água** (lago) + bloco de **diamante** no fundo (*Paraboloide* e *Ondas*).
     - **Máximo local** (`D > 0`, `h_xx < 0`) → pico marcado com bloco de **ouro** (*Ilha* e *Ondas*).
     - **Ponto de sela** (`D < 0`) → passagem entre montanhas marcada com **esmeralda** — **não forma lago** (*Sela* e *Ondas*).
4. **Plano tangente, vetor normal e produto escalar (`N̂ · L̂`):**
   - A partir das derivadas parciais construímos o vetor normal `N = (−∂Y/∂X, 1, −∂Y/∂Z)` e fazemos o produto escalar com o vetor do sol `L̂`.
   - Mover o slider **"Sol azimute"** ao vivo e mostrar no **Painel 3** o lado ensolarado (flores e árvores) e o lado sombreado (musgo, podzol e neve) girarem em tempo real.

## 3. Arquitetura do Código (8:30–10:30)
- Mostrar brevemente a separação limpa em módulos:
  - `calculo.py`: fórmulas analíticas, gradiente, Newton/Hessiana, enchimento de bacias e iluminação — usado igualmente pela pré-visualização e pelo jogo.
  - `minecraft_export.py`: grava os `256 × 256` blocos (256 chunks) diretamente no formato binário **NBT/Anvil** (`region/r.0.0.mca`) do Minecraft Java Vanilla — **sem nenhum mod** — e gera o datapack de tour.
  - `gerador_visual.py` e `gerar_mundo.py`: interface gráfica e linha de comando.

## 4. Demonstração Prática ao Vivo no Minecraft (10:30–14:00)
- Abrir o mundo Superplano já gerado (ex.: preset **Ondas**, que reúne máximos, mínimos e selas no mesmo mapa).
- Executar no chat:
  ```
  /function calculo2:inicio
  ```
- O chat exibe a fórmula e links clicáveis para cada ponto crítico. Fazer o tour pelos pontos:
  1. **Mínimo local (diamante / lago)** — mostrar no chat `D > 0` e `h_xx > 0`, explicando por que a bacia acumulou água.
  2. **Ponto de sela (esmeralda)** — mostrar `D < 0` (sobe em uma direção, desce na perpendicular) e observar que não há lago.
  3. **Máximo local (ouro / pico)** — mostrar `D > 0` e `h_xx < 0`, neve no topo, paredões de andesito/pedra onde `‖∇h‖` é alto, e o contraste entre a encosta voltada ao sol (flores/árvores) e a encosta na sombra (podzol/musgo).

## 5. Conclusão e Desdobramentos (14:00–15:00)
- Retomar a conexão teoria ↔ código: *"Nenhum bloco foi colocado à mão — cada lago, encosta rochosa, flor ou mancha de neve saiu diretamente de uma derivada."*
- **Limitações atuais:** discretização em grade inteira de blocos (efeito escada em rampas muito suaves), área fixa de `256 × 256` (uma região `.mca`) e funções predefinidas em `calculo.py`.
- **Possíveis expansões:** simular rios seguindo curvas integrais de `−∇h` (descida mais íngreme), permitir digitar qualquer função `h(x, z)` com derivação simbólica (`SymPy`) e aplicar multiplicadores de Lagrange para posicionar construções sob restrições de altitude/inclinação.

## Plano B
- Se o Minecraft não abrir na máquina da apresentação, a própria interface `gerador_visual.py` já exibe os 3 painéis com as cores exatas dos blocos, a tabela da Hessiana e o movimento do sol ao vivo.
- Também é útil gravar previamente um vídeo curto (1 min) voando pelo mundo no Minecraft como backup.
