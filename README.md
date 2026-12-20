# 🔋 Battery Sidebar — Monitor de Bateria de Periféricos para Windows 11

Um aplicativo leve e nativo em Python + PySide6 que exibe o nível de bateria de todos os seus periféricos sem fio diretamente na **bandeja do sistema (System Tray)** do Windows 11, com um painel flutuante (flyout) moderno em modo escuro.

---

## ✨ Recursos

- **Painel flutuante estilo Windows 11:** abre próximo ao relógio ao clicar no ícone da bandeja, com cantos arredondados, barras de progresso coloridas por nível de carga e ícones vetoriais por categoria (fone, mouse, teclado, controle, caixa de som).
- **Ícone dinâmico na bandeja:** exibe visualmente o menor nível de bateria entre os dispositivos conectados e um tooltip com o resumo rápido.
- **Alertas de bateria baixa:** notificação nativa do Windows quando algum periférico atinge **15% ou menos** (sem repetir até que seja recarregado).
- **Atualização em segundo plano:** coleta os dados automaticamente a cada 30 segundos em thread separada, sem travar a interface.
- **Iniciar com o Windows:** ativação com 1 clique pelo botão `★` no painel ou pelo menu de contexto do ícone.
- **Gerenciamento de controles Xbox Bluetooth:** desabilite e reabilite um controle específico sem remover seu pareamento, diretamente pelo painel ou menu da bandeja (requer autorização do Windows).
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

## 🎮 Gerenciar conexão do controle Xbox (experimental)

1. Clique em **Xbox** no painel de bateria ou em **Gerenciar controles Xbox** no menu de contexto da bandeja.
2. Atualize o inventário e selecione o controle pelo nome, transporte e endereço.
3. Escolha **Desconectar (desativar)** e confirme a autorização do Windows (UAC).
4. Para voltar a jogar, abra o mesmo painel, selecione o dispositivo desabilitado e clique em **Reconectar (reativar)**. Se necessário, ligue o controle novamente.

O aplicativo usa os recursos nativos do Windows para desabilitar e reabilitar **somente o nó PnP raiz de um controle Xbox Bluetooth identificado individualmente**, via PnPUtil. Não desativa o adaptador Bluetooth, não remove o dispositivo, não desinstala drivers e não reinicia o Windows. O inventário inclui dispositivos desabilitados, mesmo quando não há bateria disponível para leitura.

**Limitações:** esta é uma alternativa reversível ao desemparelhamento, não um comando de desligamento do controle nem uma garantia de desconexão física do rádio Bluetooth. O estado exibido indica se o dispositivo está habilitado/desabilitado no Windows, não se o enlace Bluetooth está ativo. A compatibilidade depende do driver/firmware e de o Windows disponibilizar um nó raiz Bluetooth identificado como controle Xbox. O recurso não atua em USB ou no adaptador Xbox Wireless. Se o Windows recusar a operação, nenhum pareamento é removido.

Se a reativação no painel não funcionar, abra o **Gerenciador de Dispositivos** do Windows, localize o controle Xbox na categoria Bluetooth (exiba dispositivos ocultos se necessário), confira o identificador da instância e escolha **Habilitar dispositivo**. Não é necessário escolher Remover dispositivo.

Referência: [sintaxe dos comandos PnPUtil da Microsoft](https://learn.microsoft.com/windows-hardware/drivers/devtest/pnputil-command-syntax).

### Testes automatizados

```powershell
python -m unittest discover -s tests -v
```

Os testes usam inventários simulados e não alteram dispositivos reais. O fluxo completo de desconexão/reativação precisa ser validado com um Xbox Bluetooth físico no Windows.

---

## 🗂️ Estrutura do Projeto

```text
battery-sidebar/
├── main.py                      # Ponto de entrada e trava de instância única
├── start_tray.vbs               # Atalho silencioso (sem console) para Windows
├── requirements.txt             # Dependências (PySide6, hidapi)
└── src/
    ├── models.py                # Modelo PeripheralBattery e inferência de categoria
    ├── xbox_connection.py       # Inventário e controle reversível de Xbox Bluetooth
    ├── startup.py               # Integração com Registro do Windows (autostart)
    ├── providers/
    │   ├── base.py              # Interface BatteryProvider e agregador/deduplicador
    │   ├── windows_pnp.py       # Leitor nativo SetupAPI (DEVPKEY_Device_BatteryLevel)
    │   ├── hid_devices.py       # Leitor HID++ 2.0 (Logitech) e Sony DualSense/DS4
    │   └── xinput.py            # Leitor XInput (controles Xbox)
    └── ui/
        ├── icons.py             # Ícones vetoriais desenhados via QPainter
        ├── flyout.py            # Painel flutuante estilo Windows 11
        ├── xbox_dialog.py       # Painel de gerenciamento de controles Xbox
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
