# SPDX-FileCopyrightText: 2024 Toon Verstraelen <Toon.Verstraelen@UGent.be>
# SPDX-License-Identifier: LGPL-3.0-or-later
"""Unit tests for stepup.notebook.convert_jupyter."""

import base64
import importlib
import json
import re
import subprocess
import sys

import nbformat
import pytest
from conftest import needs_jupyter
from nbformat import v4

from stepup.core.exceptions import (
    ConfigError,
    InputNotFoundError,
    ReportedError,
    StepUpError,
    UsageError,
)
from stepup.core.path import Path
from stepup.core.stepinfo import StepInfo
from stepup.notebook.arguments import load_parameters
from stepup.notebook.convert_jupyter import (
    KERNELSPEC,
    NO_TIMEOUT_TAG,
    clear_outputs,
    execute_notebook,
    get_cell_timeout,
    inject_parameters,
    main,
    parse_args,
    parse_kernel_reply,
    read_notebook,
    resolve_timeout,
)


def test_resolve_timeout_unset(monkeypatch):
    monkeypatch.delenv("STEPUP_NOTEBOOK_CELL_TIMEOUT", raising=False)
    assert resolve_timeout(None) is None


def test_resolve_timeout_empty_variable(monkeypatch):
    monkeypatch.setenv("STEPUP_NOTEBOOK_CELL_TIMEOUT", "")
    assert resolve_timeout(None) is None


def test_resolve_timeout_variable(monkeypatch):
    monkeypatch.setenv("STEPUP_NOTEBOOK_CELL_TIMEOUT", "300")
    assert resolve_timeout(None) == 300


def test_resolve_timeout_variable_zero(monkeypatch):
    monkeypatch.setenv("STEPUP_NOTEBOOK_CELL_TIMEOUT", "0")
    assert resolve_timeout(None) is None


def test_resolve_timeout_argument(monkeypatch):
    monkeypatch.delenv("STEPUP_NOTEBOOK_CELL_TIMEOUT", raising=False)
    assert resolve_timeout(120) == 120


def test_resolve_timeout_argument_overrides_variable(monkeypatch):
    monkeypatch.setenv("STEPUP_NOTEBOOK_CELL_TIMEOUT", "300")
    assert resolve_timeout(120) == 120
    assert resolve_timeout(0) is None


@pytest.mark.parametrize("value", ["abc", "-5", "1.5"])
def test_resolve_timeout_invalid_variable(monkeypatch, value: str):
    monkeypatch.setenv("STEPUP_NOTEBOOK_CELL_TIMEOUT", value)
    with pytest.raises(ConfigError, match="STEPUP_NOTEBOOK_CELL_TIMEOUT"):
        resolve_timeout(None)


def test_get_cell_timeout_untagged():
    cell = v4.new_code_cell("pass")
    assert get_cell_timeout(cell, 60) == 60


def test_get_cell_timeout_tagged():
    cell = v4.new_code_cell("pass", metadata={"tags": [NO_TIMEOUT_TAG]})
    assert get_cell_timeout(cell, 60) is None


def test_get_cell_timeout_other_tags():
    cell = v4.new_code_cell("pass", metadata={"tags": ["parameters"]})
    assert get_cell_timeout(cell, 60) == 60


def test_inject_parameters_after_tagged_cell(capsys):
    notebook = v4.new_notebook(
        cells=[
            v4.new_markdown_cell("# Title"),
            v4.new_code_cell("dpi = 100", metadata={"tags": ["parameters"]}),
            v4.new_code_cell("print(dpi)"),
        ]
    )
    inject_parameters(notebook, {"dpi": 50})
    sources = [cell.source for cell in notebook.cells]
    assert sources[:2] == ["# Title", "dpi = 100"]
    assert sources[2].splitlines()[1:] == ["dpi = 50"]
    assert sources[3] == "print(dpi)"
    assert capsys.readouterr().err == ""


def test_inject_parameters_without_tagged_cell(capsys):
    notebook = v4.new_notebook(
        cells=[v4.new_markdown_cell("# Title"), v4.new_code_cell("print(dpi)")]
    )
    inject_parameters(notebook, {"dpi": 50})
    sources = [cell.source for cell in notebook.cells]
    assert sources[0].splitlines()[1:] == ["dpi = 50"]
    assert sources[1:] == ["# Title", "print(dpi)"]
    assert "no cell tagged 'parameters'" in capsys.readouterr().err


def test_inject_parameters_json_values():
    parameters = {
        "flag": True,
        "off": False,
        "missing": None,
        "x": 1.5,
        "name": 'Zoë\'s "data"\n',
        "nested": {"a": [1, None, True], "b": {}},
    }
    notebook = v4.new_notebook(cells=[v4.new_code_cell("", metadata={"tags": ["parameters"]})])
    inject_parameters(notebook, load_parameters(json.dumps(parameters), "parameters"))
    namespace = {}
    exec(notebook.cells[1].source, namespace)
    del namespace["__builtins__"]
    assert namespace == parameters


@pytest.mark.parametrize("name", ["class", "not valid", "1x"])
def test_load_parameters_invalid_name(name: str):
    with pytest.raises(StepUpError, match="Python identifiers and not keywords"):
        load_parameters(json.dumps({name: 1}), "parameters")


@pytest.mark.parametrize("value", ["NaN", "Infinity", "-Infinity"])
def test_load_parameters_non_finite(value: str):
    with pytest.raises(StepUpError, match=f"cannot be {value}"):
        load_parameters(f'{{"x": {value}}}', "parameters")


def test_load_parameters_not_object():
    with pytest.raises(StepUpError, match="`parameters` must be a JSON object"):
        load_parameters("[1, 2]", "parameters")


def test_load_parameters_invalid_json():
    with pytest.raises(StepUpError, match="`--parameters` is not valid JSON"):
        load_parameters("{dpi: 50}", "--parameters")


@pytest.mark.parametrize(
    ("argv", "path_out"),
    [
        (["demo.ipynb"], "demo.html"),
        (["sub/demo.ipynb"], "sub/demo.html"),
        (["demo.ipynb", "out/"], "out/demo.html"),
        (["demo.ipynb", "demo.md"], "demo.md"),
        (["demo.ipynb", "out/demo_out.ipynb"], "out/demo_out.ipynb"),
        (["Demo.IPYNB"], "Demo.html"),
        (["demo.ipynb", "demo.MD"], "demo.MD"),
    ],
)
def test_parse_args_dest(argv: list[str], path_out: str):
    assert parse_args(argv).path_out == path_out


def test_parse_args_dest_existing_dir(path_tmp: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.chdir(path_tmp)
    Path("outdir").mkdir()
    assert parse_args(["demo.ipynb", "outdir/"]).path_out == "outdir/demo.html"


def test_parse_args_dest_existing_dir_without_slash(
    path_tmp: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
):
    monkeypatch.chdir(path_tmp)
    Path("outdir").mkdir()
    with pytest.raises(SystemExit) as excinfo:
        parse_args(["demo.ipynb", "outdir"])
    assert excinfo.value.code == 2
    message = (
        "`dest` must end with / for a directory, got outdir. Use outdir/ to write outdir/demo.html."
    )
    assert message in capsys.readouterr().err


def test_parse_args_defaults():
    args = parse_args(["demo.ipynb"])
    assert not args.execute
    assert args.parameters is None
    assert args.timeout is None
    assert args.info is None


def test_parse_args_timeout():
    assert parse_args(["demo.ipynb", "--execute", "--timeout=30"]).timeout == 30


def test_parse_args_timeout_no_execute():
    assert parse_args(["demo.ipynb", "--timeout=30"]).timeout == 30


def test_parse_args_parameters():
    args = parse_args(["demo.ipynb", "--execute", '--parameters={"dpi": 50}'])
    assert args.parameters == {"dpi": 50}


def test_parse_args_step_info():
    args = parse_args(["demo.ipynb", "demo.html", "--info", "info.json"])
    assert args.info == "info.json"


@pytest.mark.parametrize(
    ("argv", "message"),
    [
        (["demo.ipynb", "--timeout=-1"], "`--timeout` must be a non-negative integer, got -1"),
        (["demo.ipynb", '--parameters={"dpi": 50}'], "`--parameters` requires `--execute`"),
        (
            ["demo.ipynb", "--execute", "--timeout=-1"],
            "`--timeout` must be a non-negative integer, got -1",
        ),
        (["demo.ipynb", "--execute", "--timeout=1.5"], "argument --timeout: invalid int value"),
        (["demo.ipynb", "--execute", "--parameters=[1]"], "`--parameters` must be a JSON object"),
        (["demo.ipynb", "--execute", "--parameters={"], "`--parameters` is not valid JSON"),
        (
            ["demo.ipynb", "--execute", '--parameters={"class": 1}'],
            "The names in `--parameters` must be Python identifiers and not keywords",
        ),
        (
            ["demo.txt"],
            r"`notebook` must have the extension `\.ipynb`, `\.md` or `\.py`, got demo\.txt",
        ),
        (["demo.py", "demo.py"], "other than the input path"),
        (["demo.ipynb", "demo.rst"], "demo.rst"),
        (["demo.ipynb", "demo.ipynb"], "demo.ipynb"),
        (["demo.ipynb", "--info=i.txt"], r"`--info` must have the extension `\.json`, got i\.txt"),
    ],
)
def test_parse_args_invalid(capsys, argv: list[str], message: str):
    with pytest.raises(SystemExit) as excinfo:
        parse_args(argv)
    assert excinfo.value.code == 2
    assert re.search(message, capsys.readouterr().err)


def make_kernel_reply(result: dict) -> dict:
    """Return the content of a successful reply to the kernel query with the given result."""
    return {"status": "ok", "user_expressions": {"info": result}}


def test_parse_kernel_reply(path_tmp: Path):
    data = {
        "inp": ["helper.py"],
        "env": [],
        "out": ["result.txt"],
        "vol": [],
        "abs_workdir": str(path_tmp / "sub"),
        "is_abs": False,
    }
    content = make_kernel_reply({"status": "ok", "data": {"application/json": data}})
    assert parse_kernel_reply(content) == StepInfo(
        None, inp=["helper.py"], out=["result.txt"], abs_workdir=path_tmp / "sub"
    )


def test_parse_kernel_reply_import_error():
    content = {"status": "error", "ename": "ModuleNotFoundError", "evalue": "No module named 'x'"}
    with pytest.raises(RuntimeError, match="ModuleNotFoundError: No module named 'x'"):
        parse_kernel_reply(content)


def test_parse_kernel_reply_input_not_found():
    content = make_kernel_reply(
        {"status": "error", "ename": "InputNotFoundError", "evalue": "Not available yet."}
    )
    with pytest.raises(InputNotFoundError, match="Not available yet"):
        parse_kernel_reply(content)


def test_parse_kernel_reply_expression_error():
    content = make_kernel_reply({"status": "error", "ename": "OSError", "evalue": "Broken"})
    with pytest.raises(RuntimeError, match="OSError: Broken"):
        parse_kernel_reply(content)


def test_parse_kernel_reply_no_json():
    content = make_kernel_reply({"status": "ok", "data": {"text/plain": "<JSON object>"}})
    with pytest.raises(ReportedError, match="application/json"):
        parse_kernel_reply(content)


@needs_jupyter
def test_execute_notebook_kernel_info(path_tmp: Path, monkeypatch):
    monkeypatch.setenv("STEPUP_ROOT", str(path_tmp))
    # Outside a step, `amend()` would print its calls in the outputs of the cells.
    monkeypatch.delenv("STEPUP_DEBUG", raising=False)
    monkeypatch.chdir(path_tmp)
    dir_nb = path_tmp / "sub"
    dir_nb.makedirs_p()
    (dir_nb / "helper.py").write_text("VALUE = 42\n", encoding="utf-8")
    (dir_nb / "data.txt").write_text("1\n", encoding="utf-8")
    notebook = v4.new_notebook(
        cells=[
            v4.new_code_cell("import helper\n\nfrom stepup.core.api import amend"),
            v4.new_code_cell('amend(inp="data.txt", out="result.txt")\nhelper.VALUE'),
        ]
    )
    kernel_info = execute_notebook(notebook, Path("sub"), None)
    assert kernel_info == StepInfo(
        inp=["data.txt", "helper.py"],
        env=["STEPUP_PATH_FILTER"],
        out=["result.txt"],
        abs_workdir=path_tmp / "sub",
    )
    # The query of the kernel after the last cell leaves no trace in the notebook.
    assert [cell.execution_count for cell in notebook.cells] == [1, 2]
    assert notebook.cells[0].outputs == []
    assert len(notebook.cells[1].outputs) == 1
    assert notebook.cells[1].outputs[0].data == {"text/plain": "42"}


class FakeBinaryExporter:
    """An exporter that returns bytes, like the PDF exporter of nbconvert."""

    def from_notebook_node(self, notebook, resources=None):
        return b"%PDF-fake\r\n\x00\xff", {}


def test_main_binary_output(path_tmp: Path, monkeypatch):
    path_nb = path_tmp / "demo.ipynb"
    nbformat.write(v4.new_notebook(cells=[v4.new_code_cell("pass")]), path_nb)
    monkeypatch.setattr("nbconvert.exporters.get_exporter", lambda to: FakeBinaryExporter)
    main([path_nb, path_tmp / "demo.pdf"])
    assert (path_tmp / "demo.pdf").read_bytes() == b"%PDF-fake\r\n\x00\xff"


def test_main_html_title(path_tmp: Path):
    path_nb = path_tmp / "demo.ipynb"
    nbformat.write(v4.new_notebook(cells=[v4.new_markdown_cell("# Hello")]), path_nb)
    main([path_nb, path_tmp / "out" / "demo.html"])
    assert "<title>demo</title>" in (path_tmp / "out" / "demo.html").read_text()


def test_main_without_dest(path_tmp: Path):
    path_nb = path_tmp / "demo.ipynb"
    nbformat.write(v4.new_notebook(cells=[v4.new_markdown_cell("# Hello")]), path_nb)
    main([path_nb])
    assert "<title>demo</title>" in (path_tmp / "demo.html").read_text()


def test_main_suffix_any_case(path_tmp: Path):
    """The extensions of the notebook and of the output are recognized in any case."""
    path_nb = path_tmp / "Demo.IPYNB"
    nbformat.write(v4.new_notebook(cells=[v4.new_markdown_cell("# Hello")]), path_nb)
    main([path_nb, path_tmp / "out.MD"])
    assert (path_tmp / "out.MD").read_text(encoding="utf-8").strip() == "# Hello"


def test_main_step_info_outside_stepup(path_tmp: Path, monkeypatch, capsys):
    monkeypatch.delenv("STEPUP_JOB_I", raising=False)
    monkeypatch.delenv("STEPUP_DIRECTOR_SOCKET", raising=False)
    path_nb = path_tmp / "demo.ipynb"
    nbformat.write(v4.new_notebook(cells=[v4.new_code_cell("pass")]), path_nb)
    with pytest.raises(SystemExit) as excinfo:
        main([path_nb, "--info", path_tmp / "info.json"])
    assert excinfo.value.code == 1
    assert capsys.readouterr().err == (
        "sn-convert-jupyter: error: `--info` can only be used in a step of StepUp.\n"
    )
    assert not (path_tmp / "demo.html").exists()


def test_main_missing_notebook(path_tmp: Path, capsys):
    path_nb = path_tmp / "demo.ipynb"
    with pytest.raises(SystemExit) as excinfo:
        main([path_nb])
    assert excinfo.value.code == 1
    assert capsys.readouterr().err == (
        f"sn-convert-jupyter: error: `notebook` must be an existing file, got {path_nb}.\n"
    )
    assert not (path_tmp / "demo.html").exists()


def test_main_latex_no_date(path_tmp: Path):
    path_nb = path_tmp / "demo.ipynb"
    nbformat.write(v4.new_notebook(cells=[v4.new_markdown_cell("# Hello")]), path_nb)
    main([path_nb, path_tmp / "demo.tex"])
    assert "\\date{}" in (path_tmp / "demo.tex").read_text()


def test_main_latex_date_from_metadata(path_tmp: Path):
    path_nb = path_tmp / "demo.ipynb"
    notebook = v4.new_notebook(cells=[v4.new_markdown_cell("# Hello")])
    notebook.metadata.date = "1 April 2024"
    nbformat.write(notebook, path_nb)
    main([path_nb, path_tmp / "demo.tex"])
    assert "\\date{1 April 2024}" in (path_tmp / "demo.tex").read_text()


PNG_DATA = b"\x89PNG\r\n\x1a\nfake"


def make_notebook_with_figure(path_nb: Path):
    """Write a notebook with a figure in a cell output and an image attached to a Markdown cell."""
    png_b64 = base64.b64encode(PNG_DATA).decode("ascii")
    markdown_cell = v4.new_markdown_cell("![logo](attachment:logo.png)")
    markdown_cell.attachments = {"logo.png": {"image/png": png_b64}}
    code_cell = v4.new_code_cell(
        "plot()",
        outputs=[v4.new_output("display_data", data={"image/png": png_b64})],
    )
    nbformat.write(v4.new_notebook(cells=[markdown_cell, code_cell]), path_nb)


@pytest.mark.parametrize(
    ("ext", "reference"),
    [
        ("md", "![png](demo_md_files/output_1_0.png)"),
        ("tex", "{demo_tex_files/output_1_0.png}"),
    ],
)
def test_main_extracted_figures(path_tmp: Path, monkeypatch, ext: str, reference: str):
    path_nb = path_tmp / "demo.ipynb"
    make_notebook_with_figure(path_nb)
    amended = []
    monkeypatch.setattr(
        "stepup.notebook.convert_jupyter.amend", lambda out: amended.extend(map(str, out))
    )
    main([path_nb, path_tmp / "out" / f"demo.{ext}"])
    assert reference in (path_tmp / "out" / f"demo.{ext}").read_text()
    path_figure = path_tmp / "out" / f"demo_{ext}_files" / "output_1_0.png"
    assert path_figure.read_bytes() == PNG_DATA
    assert str(path_figure) in amended


def test_main_extracted_attachment(path_tmp: Path, monkeypatch):
    path_nb = path_tmp / "demo.ipynb"
    make_notebook_with_figure(path_nb)
    monkeypatch.setattr("stepup.notebook.convert_jupyter.amend", lambda out: None)
    main([path_nb, path_tmp / "demo.md"])
    assert "![logo](demo_md_files/logo.png)" in (path_tmp / "demo.md").read_text()
    assert (path_tmp / "demo_md_files" / "logo.png").read_bytes() == PNG_DATA


def test_main_embedded_figures(path_tmp: Path, monkeypatch):
    path_nb = path_tmp / "demo.ipynb"
    make_notebook_with_figure(path_nb)
    amended = []
    monkeypatch.setattr("stepup.notebook.convert_jupyter.amend", amended.append)
    main([path_nb, path_tmp / "demo.html"])
    assert not (path_tmp / "demo_html_files").exists()
    assert amended == []


def test_clear_outputs():
    notebook = v4.new_notebook(
        cells=[
            v4.new_markdown_cell("# Title"),
            v4.new_code_cell(
                "print('hello')",
                execution_count=1,
                outputs=[v4.new_output("stream", name="stdout", text="hello\n")],
            ),
        ]
    )
    clear_outputs(notebook)
    assert notebook.cells[0].source == "# Title"
    assert notebook.cells[1].outputs == []
    assert notebook.cells[1].execution_count is None


def run_failing_tool(*args: str) -> str:
    """Run `sn-convert-jupyter` in a subprocess that must fail, and return its standard error."""
    cp = subprocess.run(
        ["sn-convert-jupyter", *args],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        check=False,
    )
    assert cp.returncode == 1
    return cp.stderr


def write_failing_notebook(path_nb: Path, source: str):
    """Write a notebook whose second code cell runs `source`.

    The last cell has outputs that must be removed when the notebook is executed.
    """
    notebook = v4.new_notebook(
        cells=[
            v4.new_code_cell("print('first', 'result')"),
            v4.new_code_cell(source),
            v4.new_code_cell(
                "print('last result')",
                execution_count=3,
                outputs=[v4.new_output("stream", name="stdout", text="stale output\n")],
            ),
        ]
    )
    with open(path_nb, "w", encoding="utf-8", newline="\n") as fh:
        nbformat.write(notebook, fh)


@needs_jupyter
def test_main_cell_error(path_tmp: Path):
    path_nb = path_tmp / "fail.ipynb"
    write_failing_notebook(path_nb, "1 / 0")
    path_out = path_tmp / "out" / "fail.ipynb"
    stderr = run_failing_tool(path_nb, path_out, "--execute")
    assert stderr.startswith(f"sn-convert-jupyter: error: A cell in {path_nb} raised an exception.")
    assert "ZeroDivisionError" in stderr
    assert "convert_jupyter.py" not in stderr
    cells = nbformat.read(path_out, as_version=4).cells
    assert cells[0].outputs[0].text == "first result\n"
    assert cells[1].outputs[-1].output_type == "error"
    assert cells[1].outputs[-1].ename == "ZeroDivisionError"
    assert cells[2].outputs == []
    assert cells[2].execution_count is None


@needs_jupyter
def test_main_cell_timeout(path_tmp: Path):
    path_nb = path_tmp / "slow.ipynb"
    write_failing_notebook(path_nb, "import time\n\ntime.sleep(10)")
    path_out = path_tmp / "slow.html"
    stderr = run_failing_tool(path_nb, path_out, "--execute", "--timeout=1")
    # The interrupted kernel may print a traceback of its own before the message.
    prefix = f"sn-convert-jupyter: error: A cell in {path_nb} exceeded the timeout of 1 s."
    assert any(line.startswith(prefix) for line in stderr.splitlines())
    assert "convert_jupyter.py" not in stderr
    html = path_out.read_text(encoding="utf-8")
    assert "first result" in html
    assert "The cell exceeded the timeout of 1 s." in html
    assert "stale output" not in html


def test_import_without_jupyter(monkeypatch):
    monkeypatch.setitem(sys.modules, "nbclient", None)
    monkeypatch.delitem(sys.modules, "stepup.notebook.convert_jupyter")
    with pytest.raises(UsageError, match=r"stepup-notebook\[jupyter\]"):
        importlib.import_module("stepup.notebook.convert_jupyter")


@pytest.mark.parametrize(
    ("argv", "path_out"),
    [
        (["demo.py"], "demo.html"),
        (["demo.md"], "demo.html"),
        (["demo.py", "demo.ipynb"], "demo.ipynb"),
        (["demo.md", "out/demo.md"], "out/demo.md"),
    ],
)
def test_parse_args_text_notebook(argv: list[str], path_out: str):
    assert parse_args(argv).path_out == path_out


TEXT_NOTEBOOKS = {
    "percent.py": """\
# %% [markdown]
# # Title

# %% tags=["parameters"]
x = 1

y = 2

# %%
n = 3
""",
    "light.py": """\
# # Title

# + tags=["parameters"]
x = 1

y = 2
# -

n = 3
""",
    "nbconvert.py": """\
#!/usr/bin/env python
# coding: utf-8

# In[1]:


x = 1

y = 2


# In[2]:


n = 3
""",
    "markdown.md": """\
# Title

```python tags=["parameters"]
x = 1

y = 2
```

```python
n = 3
```
""",
    "myst.md": """\
# Title

```{code-cell} ipython3
:tags: [parameters]
x = 1

y = 2
```

```{code-cell} ipython3
n = 3
```
""",
}


@pytest.mark.parametrize("name", TEXT_NOTEBOOKS)
def test_read_notebook_text(path_tmp: Path, name: str):
    path_nb = path_tmp / name
    path_nb.write_text(TEXT_NOTEBOOKS[name], encoding="utf-8")
    notebook = read_notebook(path_nb)
    assert notebook.metadata == {"kernelspec": KERNELSPEC}
    assert [cell.id for cell in notebook.cells] == [
        f"cell-{index}" for index in range(len(notebook.cells))
    ]
    nbformat.validate(notebook)
    code = [cell.source.strip() for cell in notebook.cells if cell.cell_type == "code"]
    # The markdown of a script exported by nbconvert cannot be told apart from comments.
    assert code[-2:] == ["x = 1\n\ny = 2", "n = 3"]


@pytest.mark.parametrize("name", ["percent.py", "light.py", "markdown.md", "myst.md"])
def test_read_notebook_text_cells(path_tmp: Path, name: str):
    path_nb = path_tmp / name
    path_nb.write_text(TEXT_NOTEBOOKS[name], encoding="utf-8")
    cells = read_notebook(path_nb).cells
    assert [cell.cell_type for cell in cells] == ["markdown", "code", "code"]
    assert cells[0].source == "# Title"
    assert cells[1].metadata.tags == ["parameters"]


def test_read_notebook_ipynb(path_tmp: Path):
    path_nb = path_tmp / "demo.ipynb"
    notebook = v4.new_notebook(cells=[v4.new_code_cell("x = 1", id="my-cell")])
    notebook.metadata.jupytext = {"formats": "ipynb,py:percent"}
    notebook.metadata.kernelspec = {"name": "python3", "display_name": "venv"}
    nbformat.write(notebook, path_nb)
    notebook = read_notebook(path_nb)
    assert [cell.id for cell in notebook.cells] == ["my-cell"]
    assert notebook.metadata == {
        "jupytext": {"formats": "ipynb,py:percent"},
        "kernelspec": {"name": "python3", "display_name": "venv"},
    }


def test_read_notebook_ipynb_without_kernelspec(path_tmp: Path):
    path_nb = path_tmp / "demo.ipynb"
    nbformat.write(v4.new_notebook(cells=[v4.new_code_cell("x = 1")]), path_nb)
    notebook = read_notebook(path_nb)
    assert notebook.metadata.kernelspec.name == "python3"
    assert notebook.metadata.kernelspec == KERNELSPEC


def test_main_text_notebook_reproducible(path_tmp: Path):
    path_nb = path_tmp / "percent.py"
    path_nb.write_text(TEXT_NOTEBOOKS["percent.py"], encoding="utf-8")
    main([path_nb, path_tmp / "first.ipynb"])
    main([path_nb, path_tmp / "second.ipynb"])
    first = (path_tmp / "first.ipynb").read_bytes()
    assert first == (path_tmp / "second.ipynb").read_bytes()
    assert b"jupytext" not in first


def test_main_percent_output(path_tmp: Path):
    path_nb = path_tmp / "demo.ipynb"
    notebook = v4.new_notebook(
        cells=[
            v4.new_markdown_cell("# Title"),
            v4.new_code_cell(
                "x = 1",
                metadata={"tags": ["parameters"]},
                execution_count=1,
                outputs=[v4.new_output("stream", name="stdout", text="stored output\n")],
            ),
        ]
    )
    notebook.metadata.kernelspec = {"name": "python3", "display_name": "Python 3"}
    nbformat.write(notebook, path_nb)
    main([path_nb, path_tmp / "demo.py"])
    assert (path_tmp / "demo.py").read_text(encoding="utf-8") == (
        '# %% [markdown]\n# # Title\n\n# %% tags=["parameters"]\nx = 1\n'
    )
    # The percent script is a valid input notebook.
    cells = read_notebook(path_tmp / "demo.py").cells
    assert [(cell.cell_type, cell.source) for cell in cells] == [
        ("markdown", "# Title"),
        ("code", "x = 1"),
    ]
