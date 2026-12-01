# SPDX-FileCopyrightText: 2024 Toon Verstraelen <Toon.Verstraelen@UGent.be>
# SPDX-License-Identifier: LGPL-3.0-or-later
"""Unit tests for stepup.notebook.convert_jupyter and stepup.notebook.jupyter_io."""

import base64
import importlib
import re
import sys

import nbformat
import pytest
from nbformat import v4

from stepup.core.exceptions import UsageError
from stepup.core.path import Path
from stepup.notebook.convert_jupyter import main, parse_args
from stepup.notebook.jupyter_io import KERNELSPEC, read_notebook


@pytest.mark.parametrize(
    ("argv", "path_out"),
    [
        (["demo.ipynb"], "demo.html"),
        (["sub/demo.ipynb"], "sub/demo.html"),
        (["demo.ipynb", "out/"], "out/demo.html"),
        (["demo.ipynb", "demo.md"], "demo.md"),
        (["demo.ipynb", "demo.py"], "demo.py"),
        (["demo.ipynb", "out/demo_out.ipynb"], "out/demo_out.ipynb"),
        (["Demo.IPYNB"], "Demo.html"),
        (["demo.ipynb", "demo.MD"], "demo.MD"),
        (["demo.py"], "demo.html"),
        (["demo.md"], "demo.html"),
        (["demo.py", "demo.ipynb"], "demo.ipynb"),
        (["demo.md", "out/demo.md"], "out/demo.md"),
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
    assert parse_args(["demo.ipynb"]).info is None


def test_parse_args_step_info():
    args = parse_args(["demo.ipynb", "demo.html", "--info", "info.json"])
    assert args.info == "info.json"


@pytest.mark.parametrize(
    ("argv", "message"),
    [
        (
            ["demo.txt"],
            r"`notebook` must have the extension `\.ipynb`, `\.md` or `\.py`, got demo\.txt",
        ),
        (["demo.py", "demo.py"], "other than the input path"),
        (["demo.ipynb", "demo.rst"], "demo.rst"),
        (["demo.ipynb", "demo.ipynb"], "demo.ipynb"),
        (["demo.ipynb", "--info=i.txt"], r"`--info` must have the extension `\.json`, got i\.txt"),
        (["demo.ipynb", "--execute"], "unrecognized arguments: --execute"),
        (["demo.ipynb", "--timeout=30"], "unrecognized arguments: --timeout=30"),
    ],
)
def test_parse_args_invalid(capsys, argv: list[str], message: str):
    with pytest.raises(SystemExit) as excinfo:
        parse_args(argv)
    assert excinfo.value.code == 2
    assert re.search(message, capsys.readouterr().err)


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
        "stepup.notebook.jupyter_io.amend", lambda out: amended.extend(map(str, out))
    )
    main([path_nb, path_tmp / "out" / f"demo.{ext}"])
    assert reference in (path_tmp / "out" / f"demo.{ext}").read_text()
    path_figure = path_tmp / "out" / f"demo_{ext}_files" / "output_1_0.png"
    assert path_figure.read_bytes() == PNG_DATA
    assert str(path_figure) in amended


def test_main_extracted_attachment(path_tmp: Path, monkeypatch):
    path_nb = path_tmp / "demo.ipynb"
    make_notebook_with_figure(path_nb)
    monkeypatch.setattr("stepup.notebook.jupyter_io.amend", lambda out: None)
    main([path_nb, path_tmp / "demo.md"])
    assert "![logo](demo_md_files/logo.png)" in (path_tmp / "demo.md").read_text()
    assert (path_tmp / "demo_md_files" / "logo.png").read_bytes() == PNG_DATA


def test_main_embedded_figures(path_tmp: Path, monkeypatch):
    path_nb = path_tmp / "demo.ipynb"
    make_notebook_with_figure(path_nb)
    amended = []
    monkeypatch.setattr("stepup.notebook.jupyter_io.amend", amended.append)
    main([path_nb, path_tmp / "demo.html"])
    assert not (path_tmp / "demo_html_files").exists()
    assert amended == []


def test_import_without_jupyter(monkeypatch):
    monkeypatch.setitem(sys.modules, "nbconvert", None)
    monkeypatch.delitem(sys.modules, "stepup.notebook.convert_jupyter")
    monkeypatch.delitem(sys.modules, "stepup.notebook.jupyter_io")
    with pytest.raises(UsageError, match=r"sn-convert-jupyter cannot import nbconvert"):
        importlib.import_module("stepup.notebook.convert_jupyter")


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
