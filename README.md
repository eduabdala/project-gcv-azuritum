# gestos

Controle do mouse por gestos de mão usando visão computacional. Captura a webcam,
detecta os 21 landmarks da mão com o MediaPipe Hand Landmarker, classifica o gesto
e injeta eventos de input no sistema.

Alvo principal: Linux (Arch e Ubuntu), em X11 e Wayland. Também roda no Windows.

## Como funciona

O pipeline tem cinco etapas, uma por módulo:

```
camera.py  ->  tracker.py  ->  gestures.py  ->  actions.py  ->  backends/
 webcam       21 landmarks     qual gesto      gesto -> ação    injeta no SO
```

Duas decisões de projeto que explicam o comportamento:

**O ponteiro é relativo, não absoluto.** O cursor não é mapeado do frame para a
tela; o que conta é o quanto a ponta do índice se deslocou entre frames,
multiplicado por `gain` e somado à posição atual. Funciona como um touchpad: você
pode mover, recolher a mão, reposicionar o braço e continuar de onde parou. Com
mapeamento absoluto, uma área de poucos centímetros teria que cobrir a tela
inteira, amplificando cada tremor da mão.

**As distâncias são normalizadas pelo tamanho da mão.** Todo limiar de gesto usa
`distância / Hand.scale`, então o reconhecimento não muda quando você se aproxima
ou se afasta da câmera.

O sinal do cursor passa por um One Euro Filter, que suaviza forte quando a mão
está quase parada e pouco quando o movimento é rápido — corta o tremor sem
introduzir lag perceptível.

## Gestos

| Gesto | Como fazer | Ação |
|---|---|---|
| `point` | só o índice esticado | move o cursor |
| `fist` | mão fechada | clique esquerdo |
| `pinch_index` | polegar encosta no índice | segura o botão esquerdo (arrasta) |
| `pinch_middle` | polegar encosta no médio | clique direito |
| `two_fingers` | índice + médio esticados | scroll vertical |
| `open_palm` | mão toda aberta | repouso, nada acontece |

Enquanto um clique ou arrasto está se formando, o cursor congela. Sem isso, o
deslocamento dos dedos ao fechar a pinça arrastaria o cursor para fora do alvo,
já que a ponta do índice é a âncora da posição.

## Requisitos

- Python 3.11 ou superior, **64-bit** (o MediaPipe não publica wheel 32-bit)
- Webcam
- No Linux: acesso a `/dev/uinput` (ver instruções abaixo)

## Instalação no Linux

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[linux]"
gestos fetch-model
```

A injeção de input usa `/dev/uinput`, e não `xdotool` ou `pyautogui`, porque o
Wayland bloqueia injeção via protocolo de cliente. O uinput é o único caminho que
funciona igual em X11 e Wayland. Para usar sem root:

```bash
sudo cp scripts/60-gestos-uinput.rules /etc/udev/rules.d/
sudo usermod -aG input "$USER"
sudo modprobe uinput
echo uinput | sudo tee /etc/modules-load.d/uinput.conf
sudo udevadm control --reload-rules && sudo udevadm trigger
```

Faça logout e login para o grupo `input` valer. Rodar como root funcionaria, mas
não é recomendado para um processo que fica sempre ativo com acesso à câmera.

Em Wayland, para a detecção de resolução funcionar, instale `wlr-randr`
(compositores wlroots) ou deixe o `xrandr` disponível em X11. Sem nenhum dos
dois, o programa assume 1920x1080.

## Instalação no Windows

Use um Python 64-bit. Se `python` no PATH for 32-bit, chame o launcher `py`:

```powershell
py -m venv .venv
.venv\Scripts\python.exe -m pip install -e .
.venv\Scripts\python.exe -m gestos fetch-model
```

Não precisa do extra `[linux]` nem de permissão especial: o backend usa
`SendInput` da `user32` via `ctypes`, que já vem com o Windows.

## Uso

Comece em modo seco, que mostra os gestos sem mexer no cursor:

```bash
gestos run --preview --dry-run
```

Quando o reconhecimento estiver bom, tire o `--dry-run`:

```bash
gestos run --preview
```

No Windows, troque `gestos` por `.venv\Scripts\python.exe -m gestos`.

Para sair: `q` ou `Esc` na janela do preview, ou `Ctrl+C` no terminal.

### Opções

| Comando | Efeito |
|---|---|
| `gestos run` | inicia o controle, sem janela |
| `gestos run --preview` | mostra a câmera com landmarks e o gesto atual |
| `gestos run --dry-run` | registra as ações no log, sem injetar input |
| `gestos run --preview-scale 0.25` | janela menor (0.1 a 1.0, padrão 0.5) |
| `gestos fetch-model` | baixa o modelo `hand_landmarker.task` |
| `gestos -v ...` | log detalhado |
| `gestos -c outro.toml ...` | usa outro arquivo de configuração |

O `--preview-scale` afeta só o tamanho da janela exibida. A detecção continua na
resolução cheia da câmera, então reduzir a janela não piora o reconhecimento.

## Configuração

Tudo fica em `config/default.toml`.

### Se o cursor está rápido ou lento demais

Ajuste `gain` em `[pointer]`. É quantos pixels o cursor anda por unidade
normalizada de deslocamento da mão. Escale junto com a largura do desktop:
cerca de 1800 para 1920px, 3000 para 3840px.

### Se o cursor treme

Baixe `freq_min`, que suaviza mais em troca de um leve atraso. `deadzone` descarta
micro-movimentos e é a defesa contra vibração com a mão parada.

### Se a pinça dispara sozinha ou custa a pegar

Os limiares `pinch_on` e `pinch_off` em `[gestures]` são a distância normalizada
polegar-dedo. Abaixo de `pinch_on` a pinça ativa; ela só solta acima de
`pinch_off`. Essa folga entre os dois é histerese, e existe para o gesto não
oscilar quando você para exatamente no limiar.

**Estes valores dependem da sua mão e da sua câmera.** Os padrões (0.18 e 0.30)
foram medidos numa webcam específica, onde a mão relaxada fica entre 0.5 e 1.0 e a
pinça real cai abaixo de 0.2. Se a pinça ativar sem você querer, baixe `pinch_on`;
se custar a pegar, suba.

Para medir na sua câmera, rode com `-v` e observe os gestos reconhecidos, ou
compare a distância polegar-índice dividida por `Hand.scale` nas duas poses.

### Se `fist` e `pinch_index` se confundem

São geometricamente próximos, os dois têm dedos recolhidos. A diferença é o
polegar: na pinça ele encosta no índice, no punho fica afastado. Baixar `pinch_on`
exige o polegar mais junto para contar como pinça, deixando mais espaço para o
punho.

### Se o cursor reage sem sua mão no quadro

Suba `min_detection_confidence` em `[tracker]` de 0.5 para 0.7. Isso corta falsos
positivos do detector com fundos movimentados.

### Trocar o mapeamento dos gestos

Em `[bindings]`, cada gesto aponta para uma ação. As ações disponíveis são
`move`, `left_click`, `right_click`, `middle_click`, `left_drag`, `scroll` e
`idle`. Por exemplo, para fazer a pinça do médio clicar no meio:

```toml
pinch_middle = "middle_click"
```

### Backend de input

`[backend] kind` aceita:

- `auto` (padrão) — escolhe pela plataforma
- `uinput` — Linux
- `windows` — SendInput
- `noop` — não injeta nada, só registra

## Build e empacotamento

O projeto usa CMake como orquestrador de tarefas. Não há código nativo hoje; a
escolha é para que a migração futura do pipeline de visão para C++ não exija
trocar o sistema de build.

```bash
cmake -S . -B build      # configura
cmake --build build --target deps      # cria o venv e instala
cmake --build build --target model     # baixa o modelo
cmake --build build --target check     # sintaxe e imports
cmake --build build --target bundle    # executável standalone
```

| Target | O que faz |
|---|---|
| `venv` | cria `.venv` |
| `deps` | instala o pacote em modo editável, com o extra da plataforma |
| `model` | baixa o `hand_landmarker.task` |
| `check` | valida sintaxe e imports |
| `wheel` | gera wheel e sdist em `dist/` |
| `bundle` | gera o executável standalone em `dist/` |
| `clean-all` | remove artefatos de build |

Testes:

```bash
ctest --test-dir build -C Release
```

O alvo é `deps` e não `install` porque `install` é um nome reservado pelo CMake.

### Executável standalone

O `bundle` usa PyInstaller com o spec em `packaging/gestos.spec` e produz um
arquivo único, sem exigir Python na máquina do usuário. Pesa cerca de 105 MB,
quase tudo MediaPipe e OpenCV.

O modelo (~7,5 MB) **não** vai embutido. É baixado no primeiro uso para o
diretório de dados do usuário:

- Linux: `~/.local/share/gestos/`
- Windows: `%LOCALAPPDATA%\gestos\`

Isso mantém o binário menor e permite atualizar o modelo sem gerar novo release.
O usuário final roda uma vez:

```bash
./gestos fetch-model
./gestos run --preview
```

Dois detalhes do empacotamento que valem saber se você mexer no spec. O entry
point é `packaging/entry.py`, não `src/gestos/__main__.py` — executado como
script solto, o `__main__.py` não tem pacote pai e os imports relativos falham.
E `matplotlib` não pode entrar em `excludes`: o MediaPipe 1.x o importa em
`tasks/python/vision/drawing_utils.py`, e sem ele o executável quebra no import.

## Integração contínua

O workflow em `.github/workflows/build.yml` tem quatro jobs:

| Job | Quando | O que faz |
|---|---|---|
| `check` | todo push e PR | sintaxe, imports, CLI e os testes de gestos |
| `bundle` | após `check` | executável para Linux e Windows |
| `wheel` | após `check` | wheel e sdist |
| `release` | só em tags `v*` | publica tudo num GitHub Release |

Os binários ficam disponíveis como artifacts em qualquer execução, e viram
release ao empurrar uma tag:

```bash
git tag v0.1.0
git push origin v0.1.0
```

O build Linux roda em `ubuntu-22.04`, não na `latest`. Binário gerado com glibc
mais nova não roda em distros antigas, e o contrário funciona — então compilar no
mais velho amplia a compatibilidade.

Uma limitação honesta: **o CI não valida o reconhecimento de gestos de ponta a
ponta**, porque os runners não têm webcam. O que é coberto é build, imports, CLI,
a lógica de gestos com landmarks sintéticos e a execução do binário fora do
diretório do projeto. Testar com a câmera real continua sendo manual.

## Estrutura

```
src/gestos/
  camera.py      captura em thread separada, sempre o frame mais recente
  tracker.py     MediaPipe Hand Landmarker, 21 landmarks por mão
  gestures.py    classificação dos gestos, histerese e debounce
  filters.py     One Euro Filter
  actions.py     traduz gesto em ação, controla o ponteiro
  engine.py      loop principal e configuração
  paths.py       resolve config e modelo (repositório ou executável congelado)
  cli.py         interface de linha de comando
  backends/
    base.py            interface de 5 métodos que um backend deve cumprir
    uinput_backend.py  Linux, via /dev/uinput
    windows_backend.py Windows, via SendInput
    noop.py            dry-run
packaging/
  gestos.spec    configuração do PyInstaller
  entry.py       entry point do executável
tests/
  test_gestures.py  gestos e ações com landmarks sintéticos
```

Adicionar suporte a outra plataforma é implementar os cinco métodos de
`backends/base.py` e registrar em `backends/__init__.py`.

## Limitações conhecidas

- Uma mão só (`max_hands = 1` na config)
- Só mouse: mover, três botões e scroll. Não há teclado.
- O cursor salta para o centro da tela no primeiro gesto reconhecido, porque o
  controlador não lê a posição atual do ponteiro
- Os limiares de pinça precisam de calibração por usuário e câmera
- No Linux, exige a regra udev ou root
