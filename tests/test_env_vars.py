# SPDX-FileCopyrightText: 2026 Toon Verstraelen <Toon.Verstraelen@UGent.be>
# SPDX-License-Identifier: LGPL-3.0-or-later
"""Tests for stepup.notebook.env_vars."""

import re

import pytest

from stepup.core.exceptions import StepUpError
from stepup.core.path import Path
from stepup.core.pytest import EnvVarTests, run_stepup_config
from stepup.notebook.env_vars import parse_timeout


class TestEnvVars(EnvVarTests):
    package = "stepup.notebook"
    title = "StepUp Notebook"


@pytest.mark.parametrize(
    ("value", "expected"),
    [("", None), ("  ", None), ("0", None), ("300", 300), (" 60\n", 60)],
)
def test_parse_timeout(value: str, expected: int | None):
    assert parse_timeout(value) == expected


@pytest.mark.parametrize(
    ("value", "message"),
    [
        ("abc", "must be an integer, got 'abc'"),
        (" -5\n", "must not be negative, got '-5'"),
        ("1.5", "must be an integer, got '1.5'"),
    ],
)
def test_parse_timeout_invalid(value: str, message: str):
    with pytest.raises(StepUpError, match=re.escape(message)):
        parse_timeout(value)


def test_stepup_config(path_tmp: Path):
    cp = run_stepup_config(path_tmp, {"STEPUP_NOTEBOOK_CELL_TIMEOUT": "600"})
    assert cp.returncode == 0, cp.stdout + cp.stderr
    assert (
        '# StepUp Notebook environment variables:\n#   STEPUP_NOTEBOOK_CELL_TIMEOUT = "600"\n'
    ) in cp.stdout
    assert "ERROR" not in cp.stdout


def test_stepup_config_invalid(path_tmp: Path):
    cp = run_stepup_config(path_tmp, {"STEPUP_NOTEBOOK_CELL_TIMEOUT": "-5"})
    assert cp.returncode != 0
    assert (
        "#   STEPUP_NOTEBOOK_CELL_TIMEOUT = \"-5\"  <-- ERROR: must not be negative, got '-5'\n"
    ) in cp.stdout
