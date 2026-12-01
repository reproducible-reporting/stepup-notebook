# SPDX-FileCopyrightText: 2026 Toon Verstraelen <Toon.Verstraelen@UGent.be>
# SPDX-License-Identifier: LGPL-3.0-or-later
"""Macros for the documentation, loaded by the macros plugin of Zensical."""

import os
import shutil
import subprocess
import sysconfig


def define_env(env):
    """Register the macros with the environment of the macros plugin."""
    env.macro(help_output)


def help_output(command: str) -> str:
    """Run a console script with `--help` and return what it prints.

    The output is plain text, wrapped at 80 columns,
    so it does not depend on the terminal in which the documentation is built.

    Parameters
    ----------
    command
        The name of a console script installed in the Python environment of the build.

    Returns
    -------
    output
        The help text, without trailing whitespace.
    """
    # A script found elsewhere on the PATH could belong to another version of the package.
    path = shutil.which(command, path=sysconfig.get_path("scripts"))
    if path is None:
        raise RuntimeError(f"Console script not installed in this environment: {command}")
    result = subprocess.run(
        [path, "--help"],
        capture_output=True,
        check=True,
        encoding="utf-8",
        env=os.environ | {"COLUMNS": "80", "NO_COLOR": "1", "PYTHON_COLORS": "0"},
    )
    return result.stdout.rstrip()
