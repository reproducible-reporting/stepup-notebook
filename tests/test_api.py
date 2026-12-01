# SPDX-FileCopyrightText: 2024 Toon Verstraelen <Toon.Verstraelen@UGent.be>
# SPDX-License-Identifier: LGPL-3.0-or-later
"""Unit tests for stepup.notebook.api."""

import inspect
import pathlib

import pytest

from stepup.core.exceptions import PathError, StepUpError
from stepup.notebook import api
from stepup.notebook.api import convert_jupyter


@pytest.fixture
def run_commands(monkeypatch) -> list[str]:
    """Replace `run()` in the API module by a function that records the commands."""
    commands = []

    def fake_run(command, **kwargs):
        commands.append(command)

    monkeypatch.setattr("stepup.notebook.api.run", fake_run)
    return commands


@pytest.mark.parametrize("name", api.__all__)
def test_signature_conventions(name: str):
    """Only the input paths and `dest` are positional, all other arguments are keyword-only."""
    signature = inspect.signature(getattr(api, name))
    positional = [
        parameter.name
        for parameter in signature.parameters.values()
        if parameter.kind != inspect.Parameter.KEYWORD_ONLY
    ]
    assert all(arg.startswith("path") or arg == "dest" for arg in positional)
    for option in "optional", "resources", "duration", "path_step_info":
        parameter = signature.parameters.get(option)
        if parameter is not None:
            assert parameter.kind == inspect.Parameter.KEYWORD_ONLY


def test_convert_jupyter_default(run_commands: list[str]):
    convert_jupyter("demo.ipynb")
    assert run_commands == ["sn-convert-jupyter demo.ipynb demo.html"]


def test_convert_jupyter_execute(run_commands: list[str]):
    convert_jupyter("demo.ipynb", execute=True)
    assert run_commands == ["sn-convert-jupyter demo.ipynb demo.html --execute"]


def test_convert_jupyter_timeout(run_commands: list[str]):
    convert_jupyter("demo.ipynb", execute=True, timeout=1200)
    assert run_commands == ["sn-convert-jupyter demo.ipynb demo.html --execute --timeout=1200"]


def test_convert_jupyter_timeout_zero(run_commands: list[str]):
    convert_jupyter("demo.ipynb", execute=True, timeout=0)
    assert run_commands == ["sn-convert-jupyter demo.ipynb demo.html --execute --timeout=0"]


def test_convert_jupyter_timeout_no_execute(run_commands: list[str]):
    with pytest.raises(StepUpError, match="timeout can only be given when execute is True"):
        convert_jupyter("demo.ipynb", timeout=1200)
    assert run_commands == []


@pytest.mark.parametrize("timeout", [-1, 1.5, "60", True])
def test_convert_jupyter_timeout_invalid(run_commands: list[str], timeout):
    with pytest.raises(StepUpError, match="timeout must be a non-negative integer"):
        convert_jupyter("demo.ipynb", execute=True, timeout=timeout)
    assert run_commands == []


@pytest.mark.parametrize(
    ("dest", "path_out"),
    [
        (None, "demo.html"),
        ("out/", "out/demo.html"),
        ("demo.md", "demo.md"),
        ("out/demo.tex", "out/demo.tex"),
        ("demo.py", "demo.py"),
        ("demo.pdf", "demo.pdf"),
        ("demo_out.ipynb", "demo_out.ipynb"),
    ],
)
def test_convert_jupyter_formats(run_commands: list[str], dest: str | None, path_out: str):
    convert_jupyter("demo.ipynb", dest)
    assert run_commands == [f"sn-convert-jupyter demo.ipynb {path_out}"]


@pytest.mark.parametrize("dest", ["demo.rst", "demo.txt", "demo.ipynb"])
def test_convert_jupyter_unsupported_dest(run_commands: list[str], dest: str):
    with pytest.raises(PathError):
        convert_jupyter("demo.ipynb", dest)
    assert run_commands == []


def test_convert_jupyter_wrong_notebook_extension(run_commands: list[str]):
    with pytest.raises(PathError, match=r"\.ipynb, got demo\.py"):
        convert_jupyter("demo.py")
    assert run_commands == []


def test_convert_jupyter_parameters(run_commands: list[str]):
    convert_jupyter("demo.ipynb", execute=True, parameters={"dpi": 50, "path": "${HOME}\\x"})
    assert run_commands == [
        "sn-convert-jupyter demo.ipynb demo.html --execute "
        """--parameters='{"dpi": 50, "path": "${HOME}\\\\x"}'"""
    ]


def test_convert_jupyter_parameters_no_execute(run_commands: list[str]):
    with pytest.raises(StepUpError, match="parameters can only be given when execute is True"):
        convert_jupyter("demo.ipynb", parameters={"dpi": 50})
    assert run_commands == []


@pytest.mark.parametrize("key", ["not valid", 1, "class"])
def test_convert_jupyter_parameters_invalid_key(run_commands: list[str], key):
    with pytest.raises(StepUpError, match="Python identifiers and not keywords"):
        convert_jupyter("demo.ipynb", execute=True, parameters={key: 1})
    assert run_commands == []


@pytest.mark.parametrize("value", [float("nan"), float("inf"), [float("-inf")], object()])
def test_convert_jupyter_parameters_invalid_value(run_commands: list[str], value):
    with pytest.raises(StepUpError, match="JSON-serializable, without NaN or infinity"):
        convert_jupyter("demo.ipynb", execute=True, parameters={"x": value})
    assert run_commands == []


def test_convert_jupyter_parameters_not_mapping(run_commands: list[str]):
    with pytest.raises(StepUpError, match="must be a mapping, got list"):
        convert_jupyter("demo.ipynb", execute=True, parameters=[("dpi", 50)])
    assert run_commands == []


def test_convert_jupyter_pathlib_inp_out(monkeypatch):
    calls = []
    monkeypatch.setattr(
        "stepup.notebook.api.run", lambda command, **kwargs: calls.append((command, kwargs))
    )
    convert_jupyter("demo.ipynb", inp=pathlib.Path("data.csv"), out=pathlib.Path("plot.png"))
    ((_, kwargs),) = calls
    assert kwargs["inp"] == ["demo.ipynb", "data.csv"]
    assert kwargs["out"] == ["demo.html", "plot.png"]


def test_convert_jupyter_step_info(monkeypatch):
    calls = []
    monkeypatch.setattr(
        "stepup.notebook.api.run", lambda command, **kwargs: calls.append((command, kwargs))
    )
    convert_jupyter("demo.ipynb", out="plot.png", path_step_info="info dir/demo.json", execute=True)
    ((command, kwargs),) = calls
    assert command == (
        "sn-convert-jupyter demo.ipynb demo.html --execute --step-info='info dir/demo.json'"
    )
    assert kwargs["out"] == ["demo.html", "plot.png", "info dir/demo.json"]
