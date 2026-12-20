"""Controle reversível de dispositivos Xbox Bluetooth via PnP do Windows.

Nunca remove o pareamento, desinstala drivers ou altera o adaptador Bluetooth.
A situação PnP não é uma medição do estado físico da conexão Bluetooth.
"""
from __future__ import annotations

import base64
import ctypes
from dataclasses import dataclass
import json
from pathlib import Path
import re
import subprocess
import sys
import time


# Apenas nós raiz de periféricos Bluetooth com endereço individual. Nunca
# aceitar adaptadores, receptores USB, dispositivos HID filhos ou curingas.
_ROOT_ID = re.compile(
    r"(?:BTHLE|BTHENUM)\\DEV_[0-9A-F]{12}\\[A-Z0-9_&.{}-]+", re.IGNORECASE
)
_XBOX_NAME = re.compile(
    r"(?:Xbox (?:Elite )?(?:Wireless |Adaptive )?Controller(?: Series 2)?"
    r"|Controle(?: sem fio)? (?:adaptável |adaptativo |Elite )?(?:do )?Xbox(?: Elite Series 2)?)"
    r"(?: LE| \(Bluetooth\))?",
    re.IGNORECASE,
)
DISABLED = 22  # CM_PROB_DISABLED


class XboxConnectionError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class XboxDevice:
    instance_id: str
    name: str
    problem_code: int | None

    @property
    def can_disable(self) -> bool:
        return self.problem_code == 0

    @property
    def can_enable(self) -> bool:
        return self.problem_code == DISABLED

    @property
    def status(self) -> str:
        if self.can_enable:
            return "Desabilitado no Windows"
        if self.can_disable:
            return "Habilitado no Windows"
        if self.problem_code is None:
            return "Estado não verificado"
        return f"Indisponível (código {self.problem_code})"

    @property
    def label(self) -> str:
        # Diferencia controles com o mesmo nome e nós Classic/LE.
        transport, addr, suffix = self.instance_id.split("\\")
        return f"{self.name} · {transport} · {addr[4:]} · {suffix[-8:]}"


def is_supported(instance_id: str, name: str) -> bool:
    return bool(_ROOT_ID.fullmatch(instance_id) and _XBOX_NAME.fullmatch(name.strip()))


def parse_devices(output: str) -> list[XboxDevice]:
    """Parsear o JSON de inventário, validando o alvo antes de exibi-lo."""
    if not output.strip():
        raise XboxConnectionError("O Windows não retornou o inventário de dispositivos.")
    try:
        rows = json.loads(output)
    except (TypeError, ValueError) as exc:
        raise XboxConnectionError("Não foi possível interpretar o inventário do Windows.") from exc
    if not isinstance(rows, list):
        raise XboxConnectionError("Formato inesperado do inventário do Windows.")
    devices = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        instance_id, name = row.get("InstanceId"), row.get("FriendlyName")
        if not isinstance(instance_id, str) or not isinstance(name, str):
            continue
        if not is_supported(instance_id, name):
            continue
        code = row.get("ProblemCode")
        if type(code) is not int:
            code = None
        devices[instance_id.casefold()] = XboxDevice(instance_id, name.strip(), code)
    return sorted(devices.values(), key=lambda item: (item.name.casefold(), item.instance_id))


def _system_directory() -> Path:
    if sys.platform != "win32":
        raise XboxConnectionError("O gerenciamento de controles Xbox requer Windows.")
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    from ctypes import wintypes
    kernel.GetSystemDirectoryW.argtypes = [wintypes.LPWSTR, wintypes.UINT]
    kernel.GetSystemDirectoryW.restype = wintypes.UINT
    buf = ctypes.create_unicode_buffer(32768)
    size = kernel.GetSystemDirectoryW(buf, len(buf))
    if not size or size >= len(buf):
        raise XboxConnectionError("Não foi possível localizar os utilitários do Windows.")
    return Path(buf.value)


def _run_powershell(script: str, timeout: float | None = 30) -> str:
    powershell = _system_directory() / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    # EncodedCommand evita problemas com aspas e metacaracteres do PowerShell.
    prefix = "$ErrorActionPreference = 'Stop'; [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false); "
    encoded = base64.b64encode((prefix + script).encode("utf-16-le")).decode("ascii")
    try:
        result = subprocess.run(
            [str(powershell), "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            creationflags=subprocess.CREATE_NO_WINDOW, timeout=timeout, check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise XboxConnectionError("O inventário do Windows demorou demais. Tente atualizar novamente.") from exc
    except OSError as exc:
        raise XboxConnectionError(f"Não foi possível executar o utilitário do Windows: {exc}") from exc
    if result.returncode:
        raise XboxConnectionError(
            "O Windows não concluiu a operação. Verifique os dispositivos e, se solicitado, "
            "autorize o controle de conta de usuário (UAC)."
        )
    return result.stdout.strip()


_INVENTORY = r"""
$rows = @(
    Get-PnpDevice | Where-Object {
        $_.InstanceId -match '^(BTHLE|BTHENUM)\\DEV_[0-9A-F]{12}\\[A-Z0-9_&.{}-]+$' -and
        $_.FriendlyName -match 'Xbox'
    } | ForEach-Object {
        $device = $_
        $problem = Get-PnpDeviceProperty -InstanceId $device.InstanceId `
            -KeyName 'DEVPKEY_Device_ProblemCode' -ErrorAction SilentlyContinue
        $code = $null
        if ($null -ne $problem -and $null -ne $problem.Data) {
            $code = [int]$problem.Data
        }
        [pscustomobject]@{
            InstanceId = [string]$device.InstanceId
            FriendlyName = [string]$device.FriendlyName
            ProblemCode = $code
        }
    }
)
ConvertTo-Json -InputObject $rows -Compress
"""


def list_xbox_devices() -> list[XboxDevice]:
    # Não usar -PresentOnly: entradas desabilitadas precisam continuar acessíveis.
    return parse_devices(_run_powershell(_INVENTORY))


def _pnp_action(instance_id: str, enable: bool) -> int:
    if not _ROOT_ID.fullmatch(instance_id):
        raise XboxConnectionError("Identificador de dispositivo inválido.")
    verb = "enable" if enable else "disable"
    # O ID passa por uma lista estrita de caracteres antes de ser incorporado.
    # Apenas o PnPUtil recebe elevação. Não usar /force, /remove-device ou /reboot.
    script = f"""
$id = '{instance_id}'
$tool = Join-Path ([Environment]::SystemDirectory) 'pnputil.exe'
$arguments = '/{verb}-device "' + $id + '"'
$process = Start-Process -FilePath $tool -ArgumentList $arguments -Verb RunAs -WindowStyle Hidden -Wait -PassThru
[Console]::WriteLine($process.ExitCode)
"""
    output = _run_powershell(script, timeout=None)
    try:
        return int(output)
    except ValueError as exc:
        raise XboxConnectionError("Não foi possível confirmar o resultado do PnPUtil.") from exc


def change_device_state(instance_id: str, enable: bool) -> str:
    """Revalida o alvo e confirma o estado após a operação administrativa."""
    current = next(
        (item for item in list_xbox_devices() if item.instance_id.casefold() == instance_id.casefold()),
        None,
    )
    if current is None or not is_supported(current.instance_id, current.name):
        raise XboxConnectionError("Controle Xbox Bluetooth não encontrado. Atualize a lista.")
    if enable and not current.can_enable:
        raise XboxConnectionError("O controle não está desabilitado. Atualize a lista.")
    if not enable and not current.can_disable:
        raise XboxConnectionError("O controle não está habilitado. Atualize a lista.")

    exit_code = _pnp_action(current.instance_id, enable)
    if exit_code == 3010:
        raise XboxConnectionError("O Windows informou que uma reinicialização é necessária. Nenhuma reinicialização automática foi feita.")
    if exit_code != 0:
        raise XboxConnectionError(f"O Windows recusou a alteração (código {exit_code}). Nada foi desemparelhado.")

    # O PnP pode demorar alguns instantes para refletir a alteração.
    for attempt in range(3):
        if attempt:
            time.sleep(1)
        updated = next(
            (item for item in list_xbox_devices() if item.instance_id.casefold() == current.instance_id.casefold()),
            None,
        )
        if updated is not None and (updated.can_disable if enable else updated.can_enable):
            if enable:
                return "Controle reabilitado. Ligue-o ou pressione o botão Xbox se ele não reconectar automaticamente."
            return "Controle desabilitado no Windows. O pareamento não foi removido. Reabilite para voltar a usá-lo."
    raise XboxConnectionError(
        "O comando foi executado, mas o novo estado não pôde ser confirmado. "
        "Atualize a lista ou verifique o Gerenciador de Dispositivos."
    )
