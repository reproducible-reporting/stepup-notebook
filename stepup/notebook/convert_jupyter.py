# SPDX-FileCopyrightText: 2024 Toon Verstraelen <Toon.Verstraelen@UGent.be>
# SPDX-License-Identifier: LGPL-3.0-or-later
"""Convert a Jupyter notebook with its stored outputs, by default to HTML."""

import argparse
import sys
from collections.abc import Sequence

# StepUp is imported before the optional Jupyter packages,
# so that StepUp's short traceback is in place when one of them is missing.
from stepup.core.exceptions import UsageError
from stepup.core.extapi import check_in_step, check_input_file, console_script, write_step_info

from .arguments import check_notebook_args, make_notebook_parser

try:
    from .jupyter_io import read_notebook, write_output
except ModuleNotFoundError as exc:
    raise UsageError(
        f"sn-convert-jupyter cannot import {exc.name}. "
        "Install the Jupyter dependencies of StepUp Notebook, "
        "e.g. with: pip install 'stepup-notebook[jupyter]'"
    ) from None

__all__ = ("main",)


@console_script("sn-convert-jupyter")
def main(argv: Sequence[str] | None = None) -> None:
    """Run the `sn-convert-jupyter` console script."""
    args = parse_args(argv)
    check_input_file(args.notebook, "notebook")
    if args.info is not None:
        check_in_step("--info")
    write_output(read_notebook(args.notebook), args.notebook, args.path_out)
    if args.info is not None:
        write_step_info(args.info)


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parse and check the command-line arguments of `sn-convert-jupyter`.

    Returns
    -------
    args
        The arguments, with the output file derived from `dest` in `path_out`.
    """
    parser = make_notebook_parser(
        "sn-convert-jupyter",
        "Convert a Jupyter notebook with its stored outputs, by default to HTML.",
        execute=False,
    )
    args = parser.parse_args(argv)
    check_notebook_args(parser, args, execute=False)
    return args


if __name__ == "__main__":
    sys.exit(main())
