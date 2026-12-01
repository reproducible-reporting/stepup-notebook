# SPDX-FileCopyrightText: 2024 Toon Verstraelen <Toon.Verstraelen@UGent.be>
# SPDX-License-Identifier: LGPL-3.0-or-later
"""Unit tests for stepup.notebook.api."""

import pathlib
from typing import Any

import pytest

from stepup.core.exceptions import PathError, StepUpError
from stepup.core.pytest import RunCall, parse_command, record_run
from stepup.notebook.api import convert_jupyter, execute_jupyter


@pytest.fixture
def run_calls(monkeypatch) -> list[RunCall]:
    return record_run(monkeypatch, "stepup.notebook.api")


@pytest.fixture
def amend_calls(monkeypatch) -> list[dict[str, Any]]:
    """Record the calls of `amend()`, through which `subs_env_vars()` declares variables."""
    calls = []
    monkeypatch.setattr("stepup.core.api.amend", lambda **kwargs: calls.append(kwargs))
    return calls


def test_execute_jupyter_default(run_calls: list[RunCall]):
    execute_jupyter("demo.ipynb")
    assert [call.command for call in run_calls] == ["sn-execute-jupyter demo.ipynb demo.html"]
    args = parse_command(run_calls[0])
    assert args.notebook == "demo.ipynb"
    assert args.path_out == "demo.html"
    assert args.timeout is None
    assert args.parameters is None
    assert args.info is None


def test_convert_jupyter_default(run_calls: list[RunCall]):
    convert_jupyter("demo.ipynb")
    assert [call.command for call in run_calls] == ["sn-convert-jupyter demo.ipynb demo.html"]
    args = parse_command(run_calls[0])
    assert args.notebook == "demo.ipynb"
    assert args.path_out == "demo.html"
    assert args.info is None
    assert run_calls[0].kwargs["inp"] == ["demo.ipynb"]
    assert run_calls[0].kwargs["out"] == ["demo.html"]


@pytest.mark.parametrize("timeout", [1200, 0])
def test_execute_jupyter_timeout(run_calls: list[RunCall], timeout: int):
    execute_jupyter("demo.ipynb", timeout=timeout)
    assert [call.command for call in run_calls] == [
        f"sn-execute-jupyter demo.ipynb demo.html --timeout={timeout}"
    ]
    assert parse_command(run_calls[0]).timeout == timeout


@pytest.mark.parametrize("timeout", [-1, 1.5, "60", True])
def test_execute_jupyter_timeout_invalid(run_calls: list[RunCall], timeout):
    with pytest.raises(StepUpError, match="`timeout` must be a non-negative integer"):
        execute_jupyter("demo.ipynb", timeout=timeout)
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
    assert parse_command(run_calls[0]).path_out == run_calls[0].kwargs["out"][0] == path_out


@pytest.mark.parametrize(
    ("dest", "path_out"),
    [
        (None, "demo.html"),
        ("out/", "out/demo.html"),
        ("demo.md", "demo.md"),
        ("out/demo.tex", "out/demo.tex"),
        ("demo.pdf", "demo.pdf"),
        ("demo_out.ipynb", "demo_out.ipynb"),
    ],
)
def test_execute_jupyter_formats(run_calls: list[RunCall], dest: str | None, path_out: str):
    execute_jupyter("demo.ipynb", dest)
    assert [call.command for call in run_calls] == [f"sn-execute-jupyter demo.ipynb {path_out}"]
    assert parse_command(run_calls[0]).path_out == run_calls[0].kwargs["out"][0] == path_out


@pytest.mark.parametrize("func", [convert_jupyter, execute_jupyter])
@pytest.mark.parametrize("dest", ["demo.rst", "demo.txt", "demo.ipynb"])
def test_unsupported_dest(run_calls: list[RunCall], func, dest: str):
    with pytest.raises(PathError):
        func("demo.ipynb", dest)
    assert run_calls == []


@pytest.mark.parametrize("dest", ["demo.py", "out/demo.PY"])
def test_execute_jupyter_script_dest(run_calls: list[RunCall], dest: str):
    with pytest.raises(
        PathError,
        match=r"`dest` must have the extension `\.html`, `\.ipynb`, `\.md`, `\.tex` or `\.pdf` "
        "when the notebook is executed",
    ):
        execute_jupyter("demo.ipynb", dest)
    assert run_calls == []


@pytest.mark.parametrize(
    ("path_nb", "dest", "path_out"),
    [
        ("demo.py", None, "demo.html"),
        ("demo.md", None, "demo.html"),
        ("demo.py", "demo.ipynb", "demo.ipynb"),
        ("demo.md", "demo_out.md", "demo_out.md"),
        ("Demo.PY", "out/", "out/Demo.html"),
    ],
)
def test_execute_jupyter_text_notebook(
    run_calls: list[RunCall], path_nb: str, dest: str | None, path_out: str
):
    execute_jupyter(path_nb, dest)
    assert [call.command for call in run_calls] == [f"sn-execute-jupyter {path_nb} {path_out}"]
    assert run_calls[0].kwargs["inp"] == [path_nb]


@pytest.mark.parametrize("func", [convert_jupyter, execute_jupyter])
@pytest.mark.parametrize(("path_nb", "dest"), [("demo.py", "demo.py"), ("demo.md", "demo.MD")])
def test_text_notebook_overwrite(run_calls: list[RunCall], func, path_nb: str, dest: str):
    with pytest.raises(PathError, match="other than the input path"):
        func(path_nb, dest)
    assert run_calls == []


@pytest.mark.parametrize("func", [convert_jupyter, execute_jupyter])
def test_wrong_notebook_extension(run_calls: list[RunCall], func):
    with pytest.raises(
        PathError,
        match=r"`path_nb` must have the extension `\.ipynb`, `\.md` or `\.py`, got demo\.txt",
    ):
        func("demo.txt")
    assert run_calls == []


@pytest.mark.parametrize("func", [convert_jupyter, execute_jupyter])
def test_wrong_info_extension(run_calls: list[RunCall], func):
    with pytest.raises(
        PathError, match=r"`path_info` must have the extension `\.json`, got demo\.txt"
    ):
        func("demo.ipynb", path_info="demo.txt")
    assert run_calls == []


def test_execute_jupyter_parameters(run_calls: list[RunCall]):
    parameters = {"dpi": 50, "path": "${HOME}\\x"}
    execute_jupyter("demo.ipynb", parameters=parameters)
    assert [call.command for call in run_calls] == [
        "sn-execute-jupyter demo.ipynb demo.html "
        """--parameters='{"dpi": 50, "path": "${HOME}\\\\x"}'"""
    ]
    assert parse_command(run_calls[0]).parameters == parameters


def test_execute_jupyter_parameters_quotes(run_calls: list[RunCall]):
    parameters = {"title": "Spam & 'eggs'", "items": ["a b", '"c"']}
    execute_jupyter("demo.ipynb", parameters=parameters)
    assert parse_command(run_calls[0]).parameters == parameters


@pytest.mark.parametrize("key", ["not valid", 1, "class"])
def test_execute_jupyter_parameters_invalid_key(run_calls: list[RunCall], key):
    with pytest.raises(StepUpError, match="Python identifiers and not keywords"):
        execute_jupyter("demo.ipynb", parameters={key: 1})
    assert run_calls == []


@pytest.mark.parametrize("value", [float("nan"), float("inf"), [float("-inf")], object()])
def test_execute_jupyter_parameters_invalid_value(run_calls: list[RunCall], value):
    with pytest.raises(StepUpError, match="JSON-serializable, without NaN or infinity"):
        execute_jupyter("demo.ipynb", parameters={"x": value})
    assert run_calls == []


def test_execute_jupyter_parameters_not_mapping(run_calls: list[RunCall]):
    with pytest.raises(StepUpError, match="`parameters` must be a mapping, got list"):
        execute_jupyter("demo.ipynb", parameters=[("dpi", 50)])
    assert run_calls == []


def test_execute_jupyter_pathlib_inp_out(run_calls: list[RunCall]):
    execute_jupyter("demo.ipynb", inp=pathlib.Path("data.csv"), out=pathlib.Path("plot.png"))
    (call,) = run_calls
    assert call.kwargs["inp"] == ["demo.ipynb", "data.csv"]
    assert call.kwargs["out"] == ["demo.html", "plot.png"]


def test_execute_jupyter_env_vol(run_calls: list[RunCall]):
    execute_jupyter("demo.ipynb", env=["FOO", "BAR"], vol="cache.dat")
    (call,) = run_calls
    assert call.command == "sn-execute-jupyter demo.ipynb demo.html"
    assert call.kwargs["env"] == ["FOO", "BAR"]
    assert call.kwargs["vol"] == "cache.dat"


def test_execute_jupyter_step_info(run_calls: list[RunCall]):
    execute_jupyter("demo.ipynb", out="plot.png", path_info="info dir/demo.json", timeout=5)
    (call,) = run_calls
    assert call.command == (
        "sn-execute-jupyter demo.ipynb demo.html --timeout=5 --info='info dir/demo.json'"
    )
    args = parse_command(call)
    assert args.info == "info dir/demo.json"
    assert args.timeout == 5
    assert call.kwargs["out"] == ["demo.html", "plot.png", "info dir/demo.json"]


def test_convert_jupyter_step_info(run_calls: list[RunCall]):
    convert_jupyter("demo.ipynb", "demo.md", path_info="info dir/demo.json", optional=True)
    (call,) = run_calls
    assert call.command == "sn-convert-jupyter demo.ipynb demo.md --info='info dir/demo.json'"
    assert parse_command(call).info == "info dir/demo.json"
    assert call.kwargs["out"] == ["demo.md", "info dir/demo.json"]
    assert call.kwargs["optional"]


@pytest.mark.parametrize(
    ("func", "command"),
    [(convert_jupyter, "sn-convert-jupyter"), (execute_jupyter, "sn-execute-jupyter")],
)
@pytest.mark.parametrize(
    ("path_nb", "dest", "path_info", "path_out", "env"),
    [
        ("${NB}", None, None, "nb/demo.html", {"NB"}),
        ("nb/demo.ipynb", "${OUT}", None, "dist/demo.html", {"OUT"}),
        ("nb/demo.ipynb", "${MD}", None, "dist/demo.md", {"MD"}),
        ("nb/demo.ipynb", None, "${INFO}", "nb/demo.html", {"INFO"}),
        ("${NB}", "${OUT}", "${INFO}", "dist/demo.html", {"NB", "OUT", "INFO"}),
    ],
)
def test_env_vars(
    run_calls: list[RunCall],
    amend_calls,
    monkeypatch,
    func,
    command: str,
    path_nb: str,
    dest: str | None,
    path_info: str | None,
    path_out: str,
    env: set[str],
):
    """The variables are substituted before the extensions are checked and the output is derived."""
    monkeypatch.setenv("NB", "nb/demo.ipynb")
    monkeypatch.setenv("OUT", "dist/")
    monkeypatch.setenv("MD", "dist/demo.md")
    monkeypatch.setenv("INFO", "info/demo.json")
    func(path_nb, dest, path_info=path_info)
    (call,) = run_calls
    command = f"{command} nb/demo.ipynb {path_out}"
    paths_out = [path_out]
    if path_info is not None:
        command += " --info=info/demo.json"
        paths_out.append("info/demo.json")
    assert call.command == command
    assert call.kwargs["inp"] == ["nb/demo.ipynb"]
    assert call.kwargs["out"] == paths_out
    assert amend_calls == [{"env": env}]
    args = parse_command(call)
    assert args.notebook == "nb/demo.ipynb"
    assert args.path_out == path_out
    assert args.info == (None if path_info is None else "info/demo.json")
