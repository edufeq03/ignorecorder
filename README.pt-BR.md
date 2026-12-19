<p align="center">
  <img src="src/ignorecorder/assets/icon.png" alt="Ícone do IgnoRecorder" width="120" />
</p>

# IgnoRecorder

> **Idioma:** [English](README.md) | Português (Brasil)

O **IgnoRecorder** é uma aplicação Linux leve e de código aberto desenvolvida no **Ignotec Lab** para capturar o áudio interno reproduzido pelo computador (loopback/monitor) e salvá-lo diretamente em MP3, com interface gráfica nativa em GTK 3 e modo linha de comando (CLI).

---

## Problema que Resolve

Capturar o som interno do computador no Linux frequentemente exige configurar ferramentas complexas de edição de áudio ou memorizar comandos extensos do `pactl` e do `ffmpeg`. O IgnoRecorder resolve esse problema detectando automaticamente o dispositivo `.monitor` da saída padrão do sistema e oferecendo uma interface direta e de baixo consumo de recursos para gerar arquivos MP3 válidos — sem pacotes Python de terceiros, sem serviços em segundo plano e sem tráfego de rede.

---

## Funcionalidades

- **Detecção automática do áudio do sistema:** Localiza automaticamente a fonte `.monitor` ativa do PulseAudio ou PipeWire-Pulse.
- **Interface gráfica nativa (GTK 3):**
  - Cronômetro em tempo real (`HH:MM:SS`) e indicador visual de gravação ativa.
  - Campos separados para **Pasta destino** e **Nome do arquivo**, com seletor de pasta e gerador automático de timestamp.
  - Seleção de bitrate MP3 (`128k`, `192k`, `256k`, `320k`).
  - Prevenção de gravações simultâneas acidentais e confirmação antes de sobrescrever arquivos com nome personalizado.
  - Confirmação de conclusão com tamanho do arquivo gerado e botão **Open Folder**.
  - Salva automaticamente a última pasta e qualidade escolhidas em `~/.config/ignorecorder/config.json`.
- **Modo linha de comando (CLI):** Permite gravar até pressionar `Ctrl+C` ou por duração fixa (`-d`).
- **Encerramento seguro do MP3:** Envia o comando de finalização limpa ao FFmpeg, garantindo o fechamento do arquivo e validando a integridade do stream MP3.
- **100% local e offline:** Nenhuma telemetria ou conexão de rede.

---

## Capturas de Tela

> *Adicione uma captura de tela da janela principal em `docs/screenshots/main-window.png` antes da publicação.*

<!--
![Janela principal do IgnoRecorder](docs/screenshots/main-window.png)
-->

---

## Requisitos

### Plataforma Suportada
- **Sistema Operacional:** Linux desktop com **PulseAudio** ou **PipeWire** (`pipewire-pulse`).
- **Ambiente Testado:** Ubuntu 24.04 LTS (Python 3.12, GTK 3.24, FFmpeg 6.1, `pactl` 16.1).
- *Windows e macOS não são suportados atualmente.*

### Dependências Externas do Sistema
- Python `>= 3.10`
- `ffmpeg` compilado com suporte a entrada `pulse` e encoder `libmp3lame`
- `pactl` (`pulseaudio-utils`)
- Para a interface gráfica: `python3-gi` e `gir1.2-gtk-3.0`
- Opcional: `xdg-utils` (`xdg-open`) para o botão de abrir a pasta

#### Instalação das dependências (Debian / Ubuntu)
```bash
sudo apt update
sudo apt install -y ffmpeg pulseaudio-utils python3-gi gir1.2-gtk-3.0 python3-venv xdg-utils
```

#### Instalação das dependências (Fedora)
```bash
sudo dnf install -y ffmpeg pulseaudio-utils python3-gobject gtk3 xdg-utils
```

#### Instalação das dependências (Arch Linux)
```bash
sudo pacman -S --needed ffmpeg libpulse python-gobject gtk3 xdg-utils
```

---

## Instalação

Como a interface gráfica utiliza o `PyGObject` (`gi`) e o GTK 3 fornecidos pelo sistema, crie o ambiente virtual com `--system-site-packages`:

```bash
git clone https://github.com/edufeq03/ignorecorder.git
cd ignorecorder

python3 -m venv --system-site-packages .venv
source .venv/bin/activate
pip install .
```

### Opcional: Criar Atalho no Menu de Aplicativos e Área de Trabalho
Após instalar o pacote, execute o instalador portável do atalho `.desktop`:

```bash
./scripts/install-desktop.sh
```

Se você instalou em um ambiente virtual e deseja que o atalho abra o programa sem precisar ativar o `venv` manualmente:

```bash
./scripts/install-desktop.sh "$(pwd)/.venv/bin/ignorecorder"
```

### Observação sobre Executáveis com PyInstaller
Executáveis standalone gerados com PyInstaller não são distribuídos por padrão. O GTK 3 e o GObject Introspection (`PyGObject`) dependem de bibliotecas C compartilhadas, typelibs e temas específicos de cada distribuição Linux, o que torna binários PyInstaller frágeis entre distros. Além disso, embutir binários do FFmpeg traria exigências próprias de redistribuição GPL/LGPL. A instalação via `pyproject.toml` utilizando os pacotes do sistema é mais simples, leve e estável.

---

## Como Utilizar

### Interface Gráfica (Padrão)
```bash
ignorecorder
```
Ou executando o módulo Python diretamente:
```bash
python3 -m ignorecorder
```

### Linha de Comando (CLI)
Listar dispositivos de áudio disponíveis:
```bash
ignorecorder --list-devices
```

Gravar áudio do sistema pelo terminal até apertar `Ctrl+C`:
```bash
ignorecorder --cli
```

Gravar por 30 segundos em um arquivo específico com qualidade de 320 kbps:
```bash
ignorecorder -d 30 -b 320k -o ~/Music/trecho.mp3
```

Gravar de uma fonte específica do PulseAudio/PipeWire:
```bash
ignorecorder --cli --device alsa_output.pci-0000_00_1b.0.analog-stereo.monitor
```

Ver todas as opções:
```bash
ignorecorder --help
```

---

## Limitações Conhecidas

- **Exclusivo para Linux:** Depende de `pactl`, do demuxer `pulse` do FFmpeg e do GTK 3. Não foi testado em Windows ou macOS.
- **Sem troca automática de saída durante a gravação:** Se a saída de áudio mudar (ex.: alto-falantes para fone Bluetooth) no meio da gravação, o FFmpeg continua gravando o `.monitor` selecionado inicialmente.
- **Uma fonte por gravação:** Captura uma única fonte por sessão (não faz mixagem simultânea de áudio do sistema + microfone).
- **Exige `libmp3lame` no FFmpeg:** Compilações mínimas do FFmpeg sem `libmp3lame` não conseguem codificar MP3.

---

## Tecnologias Utilizadas

- **Python 3.10+** (apenas biblioteca padrão no núcleo e na CLI)
- **PyGObject / GTK 3** para a interface gráfica nativa
- **PulseAudio / PipeWire (`pactl`)** para descoberta de fontes de áudio
- **FFmpeg (`pulse` + `libmp3lame`)** para captura em tempo real e codificação MP3

---

## Executando os Testes

Os testes automatizados não exigem hardware de áudio físico e utilizam o módulo `unittest` da biblioteca padrão:

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

Consulte [CONTRIBUTING.md](CONTRIBUTING.md) para o checklist de testes manuais em dispositivos de áudio reais.

---

## Como Contribuir

Contribuições, relatos de bugs e melhorias na documentação são bem-vindos. Leia o arquivo [CONTRIBUTING.md](CONTRIBUTING.md) antes de abrir um pull request.

---

## Segurança

Para relatar vulnerabilidades de segurança, consulte [SECURITY.md](SECURITY.md).

---

## Licença

Este projeto é distribuído sob a **Licença MIT** — veja o arquivo [LICENSE](LICENSE) para mais detalhes.

---

*Desenvolvido como parte do **Ignotec Lab** — engenharia prática de software em código aberto.*
