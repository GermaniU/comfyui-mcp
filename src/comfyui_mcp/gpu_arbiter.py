"""GPU arbiter: asegura que ComfyUI esté corriendo antes de generar."""

import asyncio
import subprocess
import time

from . import comfy_client
from .config import _WAKE_POLL_S, _WAKE_TIMEOUT_S, COMFYUI_SERVICE


def _start() -> subprocess.CompletedProcess[str]:
    # Esperar el resultado de ExecCondition evita confundirlo con el de un
    # arranque previo. Esta llamada corre en un thread para no bloquear asyncio.
    return subprocess.run(["systemctl", "start", COMFYUI_SERVICE],
                          capture_output=True, text=True, check=False)


def _start_failure() -> str | None:
    result = subprocess.run(
        ["systemctl", "show", COMFYUI_SERVICE, "-p", "ActiveState", "-p", "ExecCondition"],
        capture_output=True, text=True, check=False,
    )
    if result.returncode or "ActiveState=active" in result.stdout:
        return None
    if "status=75" in result.stdout and "ActiveState=inactive" in result.stdout:
        return "GPU ocupada: el GPU Broker rechazó el arranque de ComfyUI. Reintentar cuando se libere."
    if "ActiveState=failed" in result.stdout:
        return f"{COMFYUI_SERVICE} falló al arrancar. Revisar el estado de systemd."
    return None


async def ensure_comfyui_running() -> str | None:
    """Si ComfyUI no responde, arranca comfyui.service. El GPU Broker
    (configurado en ExecCondition del systemd service) arbitra la GPU.
    Devuelve None si OK, o error."""
    if await comfy_client.reachable():
        return None
    start = await asyncio.to_thread(_start)
    failure = await asyncio.to_thread(_start_failure)
    if failure:
        return failure
    if start.returncode:
        return f"No se pudo solicitar el arranque de {COMFYUI_SERVICE}: {start.stderr.strip()}"
    deadline = time.monotonic() + _WAKE_TIMEOUT_S
    while time.monotonic() < deadline:
        if await comfy_client.reachable():
            return None
        failure = await asyncio.to_thread(_start_failure)
        if failure:
            return failure
        await asyncio.sleep(_WAKE_POLL_S)
    return (
        f"{COMFYUI_SERVICE} no respondió tras {_WAKE_TIMEOUT_S}s de arrancarlo. "
        "Causa típica: el GPU Broker no consiguió la VRAM que pide (otro "
        "servicio la está usando). Reintentar cuando se libere."
    )
