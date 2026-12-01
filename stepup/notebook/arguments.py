# SPDX-FileCopyrightText: 2026 Toon Verstraelen <Toon.Verstraelen@UGent.be>
# SPDX-License-Identifier: LGPL-3.0-or-later
"""Checks and encodings of arguments, shared by the API function and the console script.

This module does not import the optional Jupyter packages,
so that the checks also run when a plan is executed without them.
"""

import json
import keyword
from collections.abc import Collection, Mapping
from typing import Any

from stepup.core.exceptions import StepUpError
from stepup.core.path import Path, StrPath, make_path_out

__all__ = (
    "FORMATS",
    "NOTEBOOK_EXTENSIONS",
    "dump_parameters",
    "load_parameters",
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


def make_path_out_nb(
    path_nb: StrPath, dest: StrPath | None, *, reject_existing_dir: bool = False
) -> Path:
    """Derive the output file of a notebook conversion from its destination.

    Parameters
    ----------
    path_nb
        The input notebook, whose extension is one of `NOTEBOOK_EXTENSIONS`.
    dest
        Output destination: `None`, a directory with a trailing slash, or a file.
        The output is an HTML file, unless `dest` is a file with an extension in `FORMATS`.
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
    return make_path_out(path_nb, dest, ".html", FORMATS, reject_existing_dir=reject_existing_dir)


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
