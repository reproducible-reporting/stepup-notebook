# SPDX-FileCopyrightText: 2024 Toon Verstraelen <Toon.Verstraelen@UGent.be>
# SPDX-License-Identifier: LGPL-3.0-or-later
"""Unit tests for stepup.notebook.api."""

import pathlib

import pytest

from stepup.core.exceptions import PathError, StepUpError
from stepup.core.pytest import RunCall, record_run
from stepup.notebook.api import convert_jupyter


@pytest.fixture
def run_calls(monkeypatch) -> list[RunCall]:
    return record_run(monkeypatch, "stepup.notebook.api")


def test_convert_jupyter_default(run_calls: list[RunCall]):
    convert_jupyter("demo.ipynb")
    assert [call.command for call in run_calls] == ["sn-convert-jupyter demo.ipynb demo.html"]


def test_convert_jupyter_execute(run_calls: list[RunCall]):
    convert_jupyter("demo.ipynb", execute=True)
    assert [call.command for call in run_calls] == [
        "sn-convert-jupyter demo.ipynb demo.html --execute"
    ]


def test_convert_jupyter_timeout(run_calls: list[RunCall]):
    convert_jupyter("demo.ipynb", execute=True, timeout=1200)
    assert [call.command for call in run_calls] == [
        "sn-convert-jupyter demo.ipynb demo.html --execute --timeout=1200"
    ]


def test_convert_jupyter_timeout_zero(run_calls: list[RunCall]):
    convert_jupyter("demo.ipynb", execute=True, timeout=0)
    assert [call.command for call in run_calls] == [
        "sn-convert-jupyter demo.ipynb demo.html --execute --timeout=0"
    ]


def test_convert_jupyter_timeout_no_execute(run_calls: list[RunCall]):
    with pytest.raises(StepUpError, match="timeout can only be given when execute is True"):
        convert_jupyter("demo.ipynb", timeout=1200)
    assert run_calls == []


@pytest.mark.parametrize("timeout", [-1, 1.5, "60", True])
def test_convert_jupyter_timeout_invalid(run_calls: list[RunCall], timeout):
    with pytest.raises(StepUpError, match="timeout must be a non-negative integer"):
        convert_jupyter("demo.ipynb", execute=True, timeout=timeout)
    assert run_calls == []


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
def test_convert_jupyter_formats(run_calls: list[RunCall], dest: str | None, path_out: str):
    convert_jupyter("demo.ipynb", dest)
    assert [call.command for call in run_calls] == [f"sn-convert-jupyter demo.ipynb {path_out}"]


@pytest.mark.parametrize("dest", ["demo.rst", "demo.txt", "demo.ipynb"])
def test_convert_jupyter_unsupported_dest(run_calls: list[RunCall], dest: str):
    with pytest.raises(PathError):
        convert_jupyter("demo.ipynb", dest)
    assert run_calls == []


def test_convert_jupyter_wrong_notebook_extension(run_calls: list[RunCall]):
    with pytest.raises(PathError, match=r"\.ipynb, got demo\.py"):
        convert_jupyter("demo.py")
    assert run_calls == []


def test_convert_jupyter_parameters(run_calls: list[RunCall]):
    convert_jupyter("demo.ipynb", execute=True, parameters={"dpi": 50, "path": "${HOME}\\x"})
    assert [call.command for call in run_calls] == [
        "sn-convert-jupyter demo.ipynb demo.html --execute "
        """--parameters='{"dpi": 50, "path": "${HOME}\\\\x"}'"""
    ]


def test_convert_jupyter_parameters_no_execute(run_calls: list[RunCall]):
    with pytest.raises(StepUpError, match="parameters can only be given when execute is True"):
        convert_jupyter("demo.ipynb", parameters={"dpi": 50})
    assert run_calls == []


@pytest.mark.parametrize("key", ["not valid", 1, "class"])
def test_convert_jupyter_parameters_invalid_key(run_calls: list[RunCall], key):
    with pytest.raises(StepUpError, match="Python identifiers and not keywords"):
        convert_jupyter("demo.ipynb", execute=True, parameters={key: 1})
    assert run_calls == []


@pytest.mark.parametrize("value", [float("nan"), float("inf"), [float("-inf")], object()])
def test_convert_jupyter_parameters_invalid_value(run_calls: list[RunCall], value):
    with pytest.raises(StepUpError, match="JSON-serializable, without NaN or infinity"):
        convert_jupyter("demo.ipynb", execute=True, parameters={"x": value})
    assert run_calls == []


def test_convert_jupyter_parameters_not_mapping(run_calls: list[RunCall]):
    with pytest.raises(StepUpError, match="must be a mapping, got list"):
        convert_jupyter("demo.ipynb", execute=True, parameters=[("dpi", 50)])
    assert run_calls == []


def test_convert_jupyter_pathlib_inp_out(run_calls: list[RunCall]):
    convert_jupyter("demo.ipynb", inp=pathlib.Path("data.csv"), out=pathlib.Path("plot.png"))
    (call,) = run_calls
    assert call.kwargs["inp"] == ["demo.ipynb", "data.csv"]
    assert call.kwargs["out"] == ["demo.html", "plot.png"]


def test_convert_jupyter_env_vol(run_calls: list[RunCall]):
    convert_jupyter("demo.ipynb", env=["FOO", "BAR"], vol="cache.dat", execute=True)
    (call,) = run_calls
    assert call.command == "sn-convert-jupyter demo.ipynb demo.html --execute"
    assert call.kwargs["env"] == ["FOO", "BAR"]
    assert call.kwargs["vol"] == "cache.dat"


def test_convert_jupyter_step_info(run_calls: list[RunCall]):
    convert_jupyter("demo.ipynb", out="plot.png", path_step_info="info dir/demo.json", execute=True)
    (call,) = run_calls
    assert call.command == (
        "sn-convert-jupyter demo.ipynb demo.html --execute --step-info='info dir/demo.json'"
    )
    assert call.kwargs["out"] == ["demo.html", "plot.png", "info dir/demo.json"]
