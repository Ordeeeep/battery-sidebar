# 🔋 Battery Sidebar — Monitor de Bateria de Periféricos para Windows 11

Um aplicativo leve e nativo em Python + PySide6 que exibe o nível de bateria de todos os seus periféricos sem fio diretamente na **bandeja do sistema (System Tray)** do Windows 11, com um painel flutuante (flyout) moderno em modo escuro.

---

## ✨ Recursos

- **Painel flutuante estilo Windows 11:** abre próximo ao relógio ao clicar no ícone da bandeja, com cantos arredondados, barras de progresso coloridas por nível de carga e ícones vetoriais por categoria (fone, mouse, teclado, controle, caixa de som).
- **Ícone dinâmico na bandeja:** exibe visualmente o menor nível de bateria entre os dispositivos conectados e um tooltip com o resumo rápido.
- **Alertas de bateria baixa:** notificação nativa do Windows quando algum periférico atinge **15% ou menos** (sem repetir até que seja recarregado).
- **Atualização em segundo plano:** coleta os dados automaticamente a cada 30 segundos em thread separada, sem travar a interface.
- **Iniciar com o Windows:** ativação com 1 clique pelo botão `★` no painel ou pelo menu de contexto do ícone.
- **Instância única:** abrir o aplicativo novamente apenas exibe o painel já em execução, sem duplicar ícones na bandeja.

---

## 🎧 Dispositivos e Protocolos Suportados

| Provedor | Como funciona | Exemplos compatíveis |
| :--- | :--- | :--- |
| **Windows PnP (`setupapi.dll`)** | Lê `DEVPKEY_Device_BatteryLevel` diretamente da API nativa do Windows, sem subprocessos PowerShell | Fones Bluetooth/BLE (Galaxy Buds, AirPods, etc.), caixas de som, teclados/mouses BLE, Xbox via Bluetooth |
| **Logitech HID++ 2.0 (`hidapi`)** | Consulta os recursos `0x1004` (Unified Battery) e `0x1000` (Battery Status) nos receptores USB | Mouses e teclados Logitech via Lightspeed, Unifying e Logi Bolt (ex.: G304, G Pro, MX Master) |
| **Sony HID (`hidapi`)** | Lê relatórios HID de bateria e carregamento | PlayStation DualSense, DualSense Edge e DualShock 4 (USB e Bluetooth) |
| **XInput (`xinput1_4.dll`)** | Consulta `XInputGetBatteryInformation` | Controles Xbox conectados via adaptador Xbox Wireless ou cabo |

---

## 🚀 Instalação e Uso

### Pré-requisitos
- **Windows 11** (ou Windows 10)
- **Python 3.11+**

### Passo a passo

```powershell
# 1. Clone o repositório
git clone https://github.com/Ordeeeep/battery-sidebar.git
cd battery-sidebar

# 2. Crie e ative o ambiente virtual
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 3. Instale as dependências
pip install -r requirements.txt

# 4. Execute o aplicativo
python main.py
```

### Executar sem janela de terminal
Você pode iniciar diretamente usando o script VBScript incluso ([start_tray.vbs](start_tray.vbs)) ou com `pythonw.exe`:

```powershell
.\.venv\Scripts\pythonw.exe main.py
```

---

## 🗂️ Estrutura do Projeto

```text
battery-sidebar/
├── main.py                      # Ponto de entrada e trava de instância única
├── start_tray.vbs               # Atalho silencioso (sem console) para Windows
├── requirements.txt             # Dependências (PySide6, hidapi)
└── src/
    ├── models.py                # Modelo PeripheralBattery e inferência de categoria
    ├── startup.py               # Integração com Registro do Windows (autostart)
    ├── providers/
    │   ├── base.py              # Interface BatteryProvider e agregador/deduplicador
    │   ├── windows_pnp.py       # Leitor nativo SetupAPI (DEVPKEY_Device_BatteryLevel)
    │   ├── hid_devices.py       # Leitor HID++ 2.0 (Logitech) e Sony DualSense/DS4
    │   └── xinput.py            # Leitor XInput (controles Xbox)
    └── ui/
        ├── icons.py             # Ícones vetoriais desenhados via QPainter
        ├── flyout.py            # Painel flutuante estilo Windows 11
        └── tray.py              # Controlador do System Tray, polling e notificações
```

---

## 🧩 Adicionando novos fabricantes

Para adicionar suporte a outro fabricante (ex.: Razer, Corsair, HyperX):

1. Crie uma classe herdando de `BatteryProvider` em `src/providers/`.
2. Implemente `get_devices(self) -> list[PeripheralBattery]`.
3. Registre o novo provedor na lista de `BatteryAggregator` em `src/ui/tray.py`.

---

## 📄 Licença

Distribuído sob a licença MIT. Veja [LICENSE](LICENSE) para mais detalhes.
