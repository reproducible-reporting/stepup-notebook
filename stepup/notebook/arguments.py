# SPDX-FileCopyrightText: 2026 Toon Verstraelen <Toon.Verstraelen@UGent.be>
# SPDX-License-Identifier: LGPL-3.0-or-later
"""Checks and encodings of arguments, shared by the API functions and the console scripts.

This module does not import the optional Jupyter packages,
so that the checks also run when a plan is executed without them.
"""

import argparse
import json
import keyword
from collections.abc import Collection, Mapping, Sequence
from typing import Any

from stepup.core.exceptions import PathError, StepUpError
from stepup.core.path import (
    Path,
    StrPath,
    check_extension,
    lower_extension,
    make_path_out,
    to_slash,
)

__all__ = (
    "EXECUTE_EXTENSIONS",
    "FORMATS",
    "NOTEBOOK_EXTENSIONS",
    "check_notebook_args",
    "dump_parameters",
    "load_parameters",
    "make_notebook_parser",
    "make_path_out_nb",
)


NOTEBOOK_EXTENSIONS = (".ipynb", ".md", ".py")
"""The extensions of an input notebook.

A Jupyter notebook has the extension `.ipynb`.
The other extensions are text files in a format of Jupytext, which is detected automatically.
"""


FORMATS = {
    ".html": "html",
    ".ipynb": "notebook",
    ".py": "py:percent",
    ".md": "markdown",
    ".tex": "latex",
    ".pdf": "pdf",
}
"""The output format for each extension of the output file.

A format with a colon, e.g. `py:percent`, is a format of Jupytext.
The other formats are names of nbconvert exporters.
"""


EXECUTE_EXTENSIONS = (".html", ".ipynb", ".md", ".tex", ".pdf")
"""The extensions of the output formats that store the outputs of the cells.

Only these formats are allowed for an executed notebook,
because the other formats would discard the results of the execution.
"""


def _format_extensions(extensions: Sequence[str], quote: str = "") -> str:
    """Join extensions as in `.a, .b or .c`, each surrounded by `quote`."""
    items = [f"{quote}{extension}{quote}" for extension in extensions]
    return f"{', '.join(items[:-1])} or {items[-1]}"


def make_path_out_nb(
    path_nb: StrPath, dest: StrPath | None, *, execute: bool, reject_existing_dir: bool = False
) -> Path:
    """Derive the output file of a notebook from its destination.

    Parameters
    ----------
    path_nb
        The input notebook, whose extension is one of `NOTEBOOK_EXTENSIONS`.
    dest
        Output destination: `None`, a directory with a trailing slash, or a file.
        The output is an HTML file, unless `dest` is a file with an extension in `FORMATS`.
    execute
        When `True`, the notebook is executed,
        so the extension of the output must be one of `EXECUTE_EXTENSIONS`.
    reject_existing_dir
        When `True`, reject a `dest` without a trailing slash that is an existing directory,
        see [`make_path_out()`][stepup.core.path.make_path_out].

    Returns
    -------
    path_out
        The output file, whose extension is a key of `FORMATS`.

    Raises
    ------
    PathError
        When `dest` is a file with an unsupported extension or the notebook itself,
        or when `reject_existing_dir` is `True` and `dest` is an existing directory
        without a trailing slash.
    """
    path_out = make_path_out(
        path_nb, dest, ".html", FORMATS, reject_existing_dir=reject_existing_dir
    )
    if execute and lower_extension(path_out) not in EXECUTE_EXTENSIONS:
        raise PathError(
            f"`dest` must have the extension {_format_extensions(EXECUTE_EXTENSIONS, '`')} "
            f"when the notebook is executed, got {path_out}, "
            "because other formats cannot store the outputs of the cells. "
            "Convert the notebook without executing it to get this format."
        )
    return path_out


def make_notebook_parser(prog: str, description: str, *, execute: bool) -> argparse.ArgumentParser:
    """Create a parser with the arguments `notebook`, `dest` and `--info`.

    Parameters
    ----------
    prog
        The name of the console script.
    description
        The description shown by `--help`.
    execute
        When `True`, the console script executes the notebook,
        so `dest` is restricted to `EXECUTE_EXTENSIONS`.

    Returns
    -------
    parser
        The parser, to which the console script may add its own options.
        Check the parsed arguments with `check_notebook_args`.
    """
    extensions = EXECUTE_EXTENSIONS if execute else tuple(FORMATS)
    parser = argparse.ArgumentParser(prog=prog, description=description)
    parser.add_argument(
        "notebook",
        type=Path,
        help="The input notebook: a Jupyter notebook (.ipynb), "
        "or a text file (.md or .py) in a format of Jupytext, which is detected automatically.",
    )
    parser.add_argument(
        "dest",
        nargs="?",
        default=None,
        type=to_slash,
        help="Output destination: omitted, a directory with a trailing slash, or a file. "
        "When omitted, the output is written next to the notebook, with the extension .html. "
        "When it is a directory, the output has the name of the notebook, "
        "with the extension .html. "
        f"A file must have the extension {_format_extensions(extensions)}, "
        "which selects the output format.",
    )
    parser.add_argument(
        "--info",
        metavar="PATH",
        type=Path,
        help="Write a step info file with the dependencies of the step, useful for archiving. "
        "Only possible in a step of StepUp.",
    )
    return parser


def check_notebook_args(
    parser: argparse.ArgumentParser, args: argparse.Namespace, *, execute: bool
):
    """Check the arguments added by `make_notebook_parser` and derive the output file.

    Parameters
    ----------
    parser
        The parser, through which an invalid argument is reported as a usage error.
    args
        The parsed arguments, to which the output file is added as `path_out`.
    execute
        The same value as given to `make_notebook_parser`.
    """
    try:
        check_extension(args.notebook, NOTEBOOK_EXTENSIONS, "notebook")
        args.path_out = make_path_out_nb(
            args.notebook, args.dest, execute=execute, reject_existing_dir=True
        )
        if args.info is not None:
            check_extension(args.info, ".json", "--info")
    except StepUpError as exc:
        parser.error(str(exc))


def _check_parameter_names(names: Collection[Any], name: str):
    """Check that all names of parameters are Python identifiers and not keywords.

    The argument `name` is the name of the argument or the option that holds the parameters,
    used in the error message.
    """
    invalid = [
        name
        for name in names
        if not (isinstance(name, str) and name.isidentifier()) or keyword.iskeyword(name)
    ]
    if len(invalid) > 0:
        raise StepUpError(
            f"The names in `{name}` must be Python identifiers and not keywords, got {invalid!r}."
        )


def dump_parameters(parameters: Mapping[str, Any]) -> str:
    """Check the parameters of a notebook and convert them to a JSON object.

    Parameters
    ----------
    parameters
        The parameters, whose keys are Python identifiers and not keywords,
        and whose values can be serialized to JSON, without NaN or infinity.

    Returns
    -------
    parameters_str
        The parameters as a JSON object, which `load_parameters` accepts.

    Raises
    ------
    StepUpError
        When the parameters are not a mapping, when a key is not a valid name,
        or when a value cannot be serialized to JSON.
    """
    if not isinstance(parameters, Mapping):
        raise StepUpError(f"`parameters` must be a mapping, got {type(parameters).__name__}.")
    _check_parameter_names(parameters, "parameters")
    try:
        return json.dumps(dict(parameters), allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise StepUpError(
            f"The values in `parameters` must be JSON-serializable, without NaN or infinity: {exc}"
        ) from exc


def load_parameters(parameters_str: str, name: str) -> dict[str, Any]:
    """Load and check the parameters of a notebook from a JSON object.

    Parameters
    ----------
    parameters_str
        A JSON object whose keys are the names of the parameters.
    name
        The name of the argument or the option, used in the error messages.

    Returns
    -------
    parameters
        The parameters, whose keys are Python identifiers and not keywords,
        and whose values are JSON values without NaN or infinity.

    Raises
    ------
    StepUpError
        When the string is not a JSON object, when it contains NaN or infinity,
        which have no Python literal, or when a key is not a valid name.
    """

    def reject_constant(constant: str):
        raise StepUpError(f"The values in `{name}` cannot be {constant}.")

    try:
        parameters = json.loads(parameters_str, parse_constant=reject_constant)
    except json.JSONDecodeError as exc:
        raise StepUpError(f"`{name}` is not valid JSON: {exc}") from exc
    if not isinstance(parameters, dict):
        raise StepUpError(f"`{name}` must be a JSON object, got {parameters_str!r}.")
    _check_parameter_names(parameters, name)
    return parameters
