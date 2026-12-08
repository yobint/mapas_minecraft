# Roteiro de Apresentação — 15 minutos

## 1. Abertura (0:00–2:00)
- Pergunta guia: **"Como levar o Cálculo 2 para dentro do Minecraft de forma visual?"**
- Contexto: o Minecraft gera terrenos com ruído estatístico (Perlin). Vocês trocaram
  esse ruído por **funções analíticas de duas variáveis**, cujo comportamento é
  totalmente controlado pelas derivadas parciais.
- Promessa: no fim, cada montanha, lago e paredão do mundo que vocês vão abrir
  ao vivo é consequência direta de uma fórmula.

## 2. A função do terreno (2:00–5:00)
- Abrir o script, mostrar a definição de `h(x, z)` no topo do `gerador_visual.py`.
- Explicar a correspondência: no Minecraft, o eixo vertical é `y`, o plano
  horizontal é `(x, z)`.
- Mostrar o painel **"Matemática de Cálculo 2"** exibindo `h`, `∂h/∂x` e `∂h/∂z`
  do preset selecionado.
- Alternar entre "Ondas" e "Paraboloide" para mostrar que a mesma infraestrutura
  gera comportamentos completamente diferentes.

## 3. Derivadas parciais e gradiente (5:00–9:00)
- Explicar o vetor gradiente `∇h = (∂h/∂x, ∂h/∂z)` e o módulo `‖∇h‖`.
- **Painel 3 (heatmap)**: onde `‖∇h‖` é alto, o terreno é íngreme.
- **Painel 2 (biomas)**: os paredões de pedra coincidem com os picos do heatmap.
  Esta é a prova visual de que **as derivadas controlam os blocos**.
- Regras de decisão:
  - `‖∇h‖` baixo → grama / areia (planícies).
  - `‖∇h‖` alto → pedra / andesito (paredões).
  - Mínimos locais (∇h = 0, Hessiana > 0) → água (lagos).
- Mencionar a Hessiana ao alternar para o preset "Sela" — a Hessiana indefinida
  no centro cria uma passagem entre montanhas em vez de um lago.

## 4. O código em Python (9:00–11:00)
- Mostrar rapidamente a estrutura do script: `PRESETS` → `atualizar_grafico` →
  `gerar_pacote`.
- Destacar que o Python **não coloca blocos um a um**. Ele gera duas imagens
  (`heightmap.png` e `biomemap.png`) que o mod NovoAtlas interpreta.
- Demonstrar a geração do pacote: clicar em **"Gerar Pacote Completo"** e
  mostrar a caixa de diálogo com o caminho de saída.

## 5. Demonstração ao vivo no Minecraft (11:00–14:00)
- Abrir o jogo já no mundo gerado com o preset escolhido.
- **3 pontos de parada obrigatórios:**
  1. **Montanha íngreme** — "Aqui `‖∇h‖` ultrapassou 0.5, por isso o bloco é
     pedra em vez de grama."
  2. **Lago** — "Aqui `∇h = (0, 0)` e a Hessiana é positiva: mínimo local.
     Por isso a água."
  3. **Encosta com grama** — "Aqui o gradiente é baixo, o terreno é plano,
     então a superfície é grama."
- Se possível, usar shaders para realçar o relevo.

## 6. Conclusão (14:00–15:00)
- Retomar a pergunta inicial.
- Mensagem final: **"Cada bloco deste mundo é a consequência visual de uma
  derivada parcial. Não colocamos nenhuma montanha manualmente."**
- Convite: o repositório está aberto no GitHub (`mapas_minecraft`) e qualquer
  pessoa pode clonar, rodar o script e gerar seu próprio mundo a partir de
  outra função `h(x, z)`.

## Plano B
- Se o Minecraft não abrir ao vivo, mostrar os prints das três janelas do gerador
  (relevo, biomas, gradiente) e o `mundo_calculo.json` gerado.
- Se o script travar, abrir diretamente o `datapack_pronto` já commitado no
  repositório e copiar para a pasta `datapacks` do mundo de teste.