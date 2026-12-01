# SPDX-FileCopyrightText: 2024 Toon Verstraelen <Toon.Verstraelen@UGent.be>
# SPDX-License-Identifier: LGPL-3.0-or-later
"""Run examples."""

import shutil

import pytest

from stepup.core.path import Path
from stepup.core.pytest import EXAMPLE_TIMEOUT_MARK, run_example

pytestmark = EXAMPLE_TIMEOUT_MARK


@pytest.mark.skipif(not shutil.which("jupyter"), reason="No Jupyter")
@pytest.mark.parametrize(
    "name",
    [
        "convert_jupyter",
        "convert_jupyter_parameters",
        "convert_jupyter_subdir",
        "convert_jupyter_figures",
        "convert_jupyter_step_info",
        "convert_jupyter_error",
        "convert_jupyter_timeout",
        "convert_jupyter_text",
        pytest.param("convert_jupyter_concurrency", marks=pytest.mark.heavy),
    ],
)
@pytest.mark.asyncio
async def test_jupyter_example(path_tmp: Path, name: str):
    await run_example(Path("tests/examples") / name, path_tmp)


@pytest.mark.skipif(not shutil.which("jupyter"), reason="No Jupyter")
@pytest.mark.skipif(not shutil.which("xelatex"), reason="No XeLaTeX")
@pytest.mark.asyncio
async def test_jupyter_pdf_example(path_tmp: Path):
    await run_example(Path("tests/examples/convert_jupyter_pdf"), path_tmp)
