"""Tests for finding a Python that can create the virtual environment."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from qgis_terminal import deps_manager

pytestmark = pytest.mark.skipif(
    sys.platform == "win32", reason="uses shell scripts as fake interpreters"
)


def _script(path, body):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
    path.chmod(0o755)
    return path


@pytest.fixture
def osgeo4w(tmp_path, monkeypatch):
    """An OSGeo4W tree whose bin/python3.exe needs PYTHONHOME to start."""
    launcher = _script(
        tmp_path / "bin" / "python3.exe",
        f'[ -n "$PYTHONHOME" ] || exit 1\nexec "{sys.executable}" "$@"',
    )
    monkeypatch.setenv("PYTHONHOME", str(tmp_path / "apps" / "Python312"))
    monkeypatch.setattr(deps_manager.platform, "system", lambda: "Windows")
    monkeypatch.setattr(deps_manager, "_get_subprocess_kwargs", dict)
    monkeypatch.setattr(deps_manager.shutil, "which", lambda name: None)
    monkeypatch.setattr(sys, "executable", str(launcher))
    return tmp_path


def test_osgeo4w_launcher_is_skipped(osgeo4w):
    real = _script(
        osgeo4w / "apps" / "Python312" / "python.exe",
        f'exec "{os.path.realpath(sys._base_executable)}" "$@"',
    )

    assert deps_manager._find_python_executable() == str(real)


def test_older_python_is_tried_when_the_newest_does_not_start(osgeo4w):
    _script(osgeo4w / "apps" / "Python313" / "python.exe", "exit 1")
    real = _script(
        osgeo4w / "apps" / "Python312" / "python.exe",
        f'exec "{os.path.realpath(sys._base_executable)}" "$@"',
    )

    assert deps_manager._find_python_executable() == str(real)


def test_python_of_another_version_is_skipped(monkeypatch):
    assert deps_manager._python_can_start(sys.executable)

    monkeypatch.setattr(deps_manager, "PYTHON_VERSION", "py2.7")
    assert not deps_manager._python_can_start(sys.executable)


def test_uv_python_is_used_when_no_python_starts(osgeo4w, monkeypatch):
    from qgis_terminal import uv_manager

    commands = []
    venv_dir = str(osgeo4w / "venv")
    venv_python = Path(deps_manager.get_venv_python_path(venv_dir))
    real_run = subprocess.run

    def run(cmd, **kwargs):
        if cmd[0] != "uv":
            return real_run(cmd, **kwargs)
        commands.append(cmd)
        _script(venv_python, "exit 0")
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(deps_manager.subprocess, "run", run)
    monkeypatch.setattr(uv_manager, "uv_exists", lambda: True)
    monkeypatch.setattr(uv_manager, "get_uv_path", lambda: "uv")

    deps_manager.create_venv(venv_dir)

    assert "--managed-python" in commands[0]
