# SPDX-FileCopyrightText: 2024 Toon Verstraelen <Toon.Verstraelen@UGent.be>
# SPDX-License-Identifier: LGPL-3.0-or-later
"""Read Jupyter notebooks and write them in the output formats of `FORMATS`.

This module imports the optional Jupyter packages.
"""

import copy

import jupytext
from nbconvert import exporters
from nbformat import NotebookNode, from_dict, read

from stepup.core.api import amend
from stepup.core.path import Path, lower_extension

from .arguments import FORMATS

__all__ = ("KERNELSPEC", "read_notebook", "write_output")


KERNELSPEC = {"name": "python3", "display_name": "Python 3 (ipykernel)", "language": "python"}
"""The kernelspec of the kernel that executes notebooks, as installed by ipykernel."""


def read_notebook(path_nb: Path) -> NotebookNode:
    """Read a Jupyter notebook, or a text file in a format of Jupytext.

    A notebook read from a text file gets the cell IDs `cell-0`, `cell-1`, ...
    and no Jupytext metadata, so that converting it twice gives the same output.
    A notebook without a kernelspec in its metadata gets `KERNELSPEC`,
    so that Jupyter opens the output with the kernel that executes it.

    Parameters
    ----------
    path_nb
        The notebook, whose extension is one of `NOTEBOOK_EXTENSIONS`.

    Returns
    -------
    notebook
        The notebook in version 4 of the notebook format.
    """
    if lower_extension(path_nb) == ".ipynb":
        notebook = read(path_nb, as_version=4)
    else:
        notebook = jupytext.read(path_nb, as_version=4)
        # The Jupytext metadata describes the text file, not the notebook in the output.
        notebook.metadata.pop("jupytext", None)
        # Jupytext gives the cells random IDs (as of Jupytext 1.19),
        # which would differ in every output.
        for index, cell in enumerate(notebook.cells):
            cell.id = f"cell-{index}"
    if "kernelspec" not in notebook.metadata:
        notebook.metadata.kernelspec = from_dict(KERNELSPEC)
    return notebook


def write_output(notebook: NotebookNode, path_nb: Path, path_out: Path):
    """Convert a notebook and write the result to a file.

    Formats that refer to figures instead of embedding them, such as Markdown and LaTeX,
    get the figures and attachments as separate files in a directory next to the output,
    e.g. `demo_md_files/` for `demo.md`.
    These files are declared as outputs of the step with `amend()`.

    Parameters
    ----------
    notebook
        The notebook to convert.
    path_nb
        The notebook file, which sets the document title
        and the directory against which relative paths of images are resolved.
    path_out
        The output file, whose extension is a key of `FORMATS`.
        Its parent directory is created if needed.
    """
    to = FORMATS[lower_extension(path_out)]
    if ":" in to:
        # Without notebook metadata, Jupytext writes no header,
        # which would contain the kernel and the version of Jupytext.
        notebook = copy.deepcopy(notebook)
        notebook.metadata.jupytext = {"notebook_metadata_filter": "-all"}
        body = jupytext.writes(notebook, fmt=to)
        resources = {}
    else:
        exporter = exporters.get_exporter(to)()
        # The modification date of the notebook, which `from_filename` also sets, is left out,
        # because it would make the output depend on the file system.
        # The format is part of the directory name, so that converting one notebook
        # to several formats in the same directory gives no conflicting outputs.
        resources = {
            "metadata": {"name": path_nb.stem, "path": path_nb.parent.normpath()},
            "output_files_dir": path_out.name.replace(".", "_") + "_files",
        }
        # The LaTeX template prints the build date below the title,
        # unless the notebook metadata sets a date, which may be empty.
        if isinstance(exporter, exporters.LatexExporter) and "date" not in notebook.metadata:
            notebook = copy.deepcopy(notebook)
            notebook.metadata.date = ""
        body, resources = exporter.from_notebook_node(notebook, resources=resources)
    dir_out = path_out.parent.normpath()
    dir_out.makedirs_p()
    # Exporters of binary formats, such as PDF, return bytes instead of a string.
    if isinstance(body, bytes):
        with open(path_out, "wb") as f:
            f.write(body)
    else:
        with open(path_out, "w", encoding="utf-8", newline="\n") as f:
            f.write(body)
    # The keys are paths relative to the output directory, which the body refers to.
    paths_extracted = []
    for name, data in sorted(resources.get("outputs", {}).items()):
        path_extracted = dir_out / name
        path_extracted.parent.makedirs_p()
        path_extracted.write_bytes(data)
        paths_extracted.append(path_extracted)
    if len(paths_extracted) > 0:
        amend(out=paths_extracted)
