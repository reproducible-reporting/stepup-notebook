# SPDX-FileCopyrightText: 2024 Toon Verstraelen <Toon.Verstraelen@UGent.be>
# SPDX-License-Identifier: LGPL-3.0-or-later
"""Application programming interface for StepUp Notebook."""

import shlex
from collections.abc import Iterable, Mapping
from typing import Any

from stepup.core.api import run, shq, subs_env_vars
from stepup.core.extapi import check_non_negative_int
from stepup.core.path import Path, StrPath, check_extension, coerce_paths
from stepup.core.stepinfo import StepInfo

from .arguments import NOTEBOOK_EXTENSIONS, dump_parameters, make_path_out_nb

__all__ = ("convert_jupyter", "execute_jupyter")


def execute_jupyter(
    path_nb: StrPath,
    dest: StrPath | None = None,
    *,
    inp: StrPath | Iterable[StrPath] = (),
    env: str | Iterable[str] = (),
    out: StrPath | Iterable[StrPath] = (),
    vol: StrPath | Iterable[StrPath] = (),
    timeout: int | None = None,
    parameters: Mapping[str, Any] | None = None,
    path_info: StrPath | None = None,
    optional: bool = False,
    resources: dict[str, int] | str | None = None,
    duration: float | None = None,
) -> StepInfo:
    """Execute a Jupyter notebook and convert the result, by default to HTML.

    The cells are executed with the directory of the notebook as the current directory.
    When a cell raises an exception or exceeds the timeout, the step fails,
    but the output is still written, with the outputs up to that cell and the error.
    Output formats that cannot embed figures, such as Markdown and LaTeX,
    get them as separate files, which are declared as outputs automatically.
    See the [usage page](usage.md) for examples and the location of these files.

    Parameters
    ----------
    path_nb
        The input notebook: a Jupyter notebook (`.ipynb`),
        or a text file (`.md` or `.py`) in a format of Jupytext.
        See [Input Formats](usage.md#input-formats) for the supported text formats.
    dest
        Output destination: `None`, a directory with a trailing slash, or a file.
        When `None`, the output is written next to `path_nb`, with the extension `.html`.
        When `dest` is a directory, the output has the name of `path_nb`,
        with the extension `.html`.
        A file must have the extension `.html`, `.ipynb`, `.md`, `.tex` or `.pdf`,
        which selects the output format.
        See [Output Formats](usage.md#output-formats) for a description of each format.
    inp
        One or more input files used by the notebook.
        Relative paths are interpreted relative to the current working directory,
        like `path_nb`, not relative to the directory of the notebook.
        The notebook can also declare inputs with `amend(inp=...)`,
        but declaring them here makes the scheduling more efficient.
        See `stepup.core.api.step()` for details.
    env
        One or more environment variables to which the notebook is sensitive.
        The notebook can also declare them with `amend(env=...)`.
        See `stepup.core.api.step()` for details.
    out
        One or more output files produced by the notebook.
        Relative paths are interpreted as for `inp`.
        The notebook can also declare outputs with `amend(out=...)`,
        but declaring them here is needed to make the step optional,
        because it then only runs when other steps use these outputs.
        See `stepup.core.api.step()` for details.
    vol
        One or more volatile files produced by the notebook.
        Relative paths are interpreted as for `inp`.
        The notebook can also declare them with `amend(vol=...)`.
        See `stepup.core.api.step()` for details.
    timeout
        The timeout in seconds for the execution of a single cell.
        `0` disables the timeout.
        When `None`, `sn-execute-jupyter` uses `${STEPUP_NOTEBOOK_CELL_TIMEOUT}`,
        or no timeout when the variable is not set.
        Changing `STEPUP_NOTEBOOK_CELL_TIMEOUT` does not make the step run again.
        Cells tagged `stepup-no-timeout` never time out.
    parameters
        Arguments to pass to the notebook as a JSON-serializable mapping,
        whose keys are valid Python identifiers and not keywords.
        NaN and infinity are not supported as values.
        The items are assigned in a new cell after the one tagged `parameters`.
        The `parameters` cell should contain the defaults,
        which may then be overridden by the values in `parameters`.
        When the notebook has no cell tagged `parameters`,
        the new cell is inserted at the top of the notebook and a warning is printed.
        The new cell is tagged `injected-parameters`,
        and replaces the cells with this tag, e.g. from an earlier execution with parameters.
    path_info
        A JSON file to which the dependencies of the step are written
        when the step succeeds, in the format of `dump_step_info()` of StepUp Core.
        It includes the dependencies amended by the notebook,
        the local modules imported by the notebook,
        and the figures written to separate files for the Markdown and LaTeX formats.
        The file is an output of the step, but it does not list itself.
        Pass it to `make_inventory()` of StepUp Data to archive these files,
        e.g. to share a notebook together with the data and modules it uses.
    optional
        When `True`, the step is only executed when needed by other steps.
    resources
        Named resources required to run this step, e.g. `{"gpu": 1}`.
        See `stepup.core.api.step()` for details.
    duration
        An initial estimate of the step's wall time in seconds.
        See `stepup.core.api.step()` for details.
        This estimate is only used for scheduling and is unrelated to `timeout`.

    Returns
    -------
    step_info
        Holds relevant information of the step, useful for defining follow-up steps.

    Raises
    ------
    PathError
        When `path_nb` does not have the extension `.ipynb`, `.md` or `.py`,
        when `dest` is a file without the extension `.html`, `.ipynb`, `.md`, `.tex` or `.pdf`,
        when the output is `path_nb` itself,
        or when `path_info` does not have the extension `.json`.
    StepUpError
        When `parameters` or `timeout` is invalid.

    Notes
    -----
    Environment variables in all path arguments are substituted immediately,
    and the variables referenced are added to the calling step's `env_deps` list with `amend()`.
    These substitutions are based on the state of `os.environ` in the calling script,
    at the time this function is called, not when the step is executed.
    """
    su_path_nb, path_out, su_path_info = _prepare_paths(path_nb, dest, path_info, execute=True)
    check_non_negative_int(timeout, "timeout")
    parts = ["sn-execute-jupyter", shq(su_path_nb), shq(path_out)]
    if timeout is not None:
        parts.append(f"--timeout={timeout}")
    if parameters is not None:
        # `shq()` is meant for paths: it would substitute variables and replace backslashes.
        parts.append(f"--parameters={shlex.quote(dump_parameters(parameters))}")
    return _run_notebook_step(
        parts,
        su_path_nb,
        path_out,
        su_path_info,
        inp=inp,
        env=env,
        out=out,
        vol=vol,
        optional=optional,
        resources=resources,
        duration=duration,
    )


def convert_jupyter(
    path_nb: StrPath,
    dest: StrPath | None = None,
    *,
    path_info: StrPath | None = None,
    optional: bool = False,
    resources: dict[str, int] | str | None = None,
    duration: float | None = None,
) -> StepInfo:
    """Convert a Jupyter notebook with its stored outputs, by default to HTML.

    The notebook is not executed, so the output shows the outputs stored in the notebook.
    A text file in a format of Jupytext stores no outputs,
    so converting it only changes the format.
    To execute the notebook first, use `execute_jupyter()`.
    Output formats that cannot embed figures, such as Markdown and LaTeX,
    get them as separate files, which are declared as outputs automatically.
    See the [usage page](usage.md) for examples and the location of these files.

    Parameters
    ----------
    path_nb
        The input notebook: a Jupyter notebook (`.ipynb`),
        or a text file (`.md` or `.py`) in a format of Jupytext.
        See [Input Formats](usage.md#input-formats) for the supported text formats.
    dest
        Output destination: `None`, a directory with a trailing slash, or a file.
        When `None`, the output is written next to `path_nb`, with the extension `.html`.
        When `dest` is a directory, the output has the name of `path_nb`,
        with the extension `.html`.
        A file must have the extension `.html`, `.ipynb`, `.py`, `.md`, `.tex` or `.pdf`,
        which selects the output format.
        See [Output Formats](usage.md#output-formats) for a description of each format.
    path_info
        A JSON file to which the dependencies of the step are written
        when the step succeeds, in the format of `dump_step_info()` of StepUp Core.
        It includes the figures written to separate files for the Markdown and LaTeX formats.
        The file is an output of the step, but it does not list itself.
    optional
        When `True`, the step is only executed when needed by other steps.
    resources
        Named resources required to run this step, e.g. `{"gpu": 1}`.
        See `stepup.core.api.step()` for details.
    duration
        An initial estimate of the step's wall time in seconds.
        See `stepup.core.api.step()` for details.

    Returns
    -------
    step_info
        Holds relevant information of the step, useful for defining follow-up steps.

    Raises
    ------
    PathError
        When `path_nb` does not have the extension `.ipynb`, `.md` or `.py`,
        when `dest` is a file without the extension
        `.html`, `.ipynb`, `.py`, `.md`, `.tex` or `.pdf`,
        when the output is `path_nb` itself,
        or when `path_info` does not have the extension `.json`.

    Notes
    -----
    Environment variables in all path arguments are substituted immediately,
    and the variables referenced are added to the calling step's `env_deps` list with `amend()`.
    These substitutions are based on the state of `os.environ` in the calling script,
    at the time this function is called, not when the step is executed.
    """
    su_path_nb, path_out, su_path_info = _prepare_paths(path_nb, dest, path_info, execute=False)
    parts = ["sn-convert-jupyter", shq(su_path_nb), shq(path_out)]
    return _run_notebook_step(
        parts,
        su_path_nb,
        path_out,
        su_path_info,
        optional=optional,
        resources=resources,
        duration=duration,
    )


def _prepare_paths(
    path_nb: StrPath, dest: StrPath | None, path_info: StrPath | None, *, execute: bool
) -> tuple[Path, Path, Path | None]:
    """Substitute environment variables in the paths, check them and derive the output file.

    Returns
    -------
    su_path_nb, path_out, su_path_info
        The notebook, the output file and the step info file (or `None`).
    """
    with subs_env_vars() as subs_env:
        su_path_nb = subs_env(path_nb)
        su_dest = subs_env(dest)
        su_path_info = subs_env(path_info)
    check_extension(su_path_nb, NOTEBOOK_EXTENSIONS, "path_nb")
    path_out = make_path_out_nb(su_path_nb, su_dest, execute=execute)
    if su_path_info is not None:
        check_extension(su_path_info, ".json", "path_info")
    return su_path_nb, path_out, su_path_info


def _run_notebook_step(
    parts: list[str],
    su_path_nb: Path,
    path_out: Path,
    su_path_info: Path | None,
    *,
    inp: StrPath | Iterable[StrPath] = (),
    out: StrPath | Iterable[StrPath] = (),
    **kwargs,
) -> StepInfo:
    """Add the option `--info` to the command and create the step.

    Parameters
    ----------
    parts
        The command, without the option `--info`, as a list of quoted words.
    su_path_nb, path_out, su_path_info
        As returned by `_prepare_paths`.
    inp, out
        The inputs and outputs of the step, besides the notebook, the output and the info file.
    kwargs
        Further arguments of `run()`.

    Returns
    -------
    step_info
        As returned by `run()`.
    """
    paths_out = [path_out, *coerce_paths(out)]
    if su_path_info is not None:
        parts = [*parts, f"--info={shq(su_path_info)}"]
        paths_out.append(su_path_info)
    return run(" ".join(parts), inp=[su_path_nb, *coerce_paths(inp)], out=paths_out, **kwargs)
