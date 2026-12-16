"""El arbiter hace un solo intento y reporta el rechazo del broker."""

import asyncio
import subprocess

from comfyui_mcp import gpu_arbiter


def test_arranque_exitoso_sin_reintentos(monkeypatch):
    starts = []

    def fake_start():
        starts.append(1)
        return type("Result", (), {"returncode": 0})()

    responses = iter([False, True])

    async def reachable():
        return next(responses)

    monkeypatch.setattr(gpu_arbiter, "_start", fake_start)
    monkeypatch.setattr(gpu_arbiter, "_start_failure", lambda: None)
    monkeypatch.setattr(gpu_arbiter.comfy_client, "reachable", reachable)

    assert asyncio.run(gpu_arbiter.ensure_comfyui_running()) is None
    assert len(starts) == 1


def test_rechazo_de_gpu_no_reintenta(monkeypatch):
    starts = []

    def fake_start():
        starts.append(1)
        return type("Result", (), {"returncode": 0})()

    async def unreachable():
        return False

    monkeypatch.setattr(gpu_arbiter, "_start", fake_start)
    monkeypatch.setattr(gpu_arbiter, "_start_failure", lambda: "GPU ocupada")
    monkeypatch.setattr(gpu_arbiter.comfy_client, "reachable", unreachable)

    error = asyncio.run(gpu_arbiter.ensure_comfyui_running())
    assert "GPU ocupada" in error
    assert len(starts) == 1


def test_detecta_exec_condition_75(monkeypatch):
    def fake_run(cmd, **kwargs):
        return subprocess.CompletedProcess(
            cmd, 0, "ActiveState=inactive\nExecCondition={ code=exited ; status=75 }", ""
        )

    monkeypatch.setattr(gpu_arbiter.subprocess, "run", fake_run)
    assert "GPU ocupada" in gpu_arbiter._start_failure()
