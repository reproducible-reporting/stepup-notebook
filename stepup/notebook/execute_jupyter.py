# SPDX-FileCopyrightText: 2024 Toon Verstraelen <Toon.Verstraelen@UGent.be>
# SPDX-License-Identifier: LGPL-3.0-or-later
"""Execute a Jupyter notebook and convert the result, by default to HTML."""

import argparse
import asyncio
import sys
from collections.abc import Sequence

# StepUp is imported before the optional Jupyter packages,
# so that StepUp's short traceback is in place when one of them is missing.
from stepup.core.cattrs import json_converter
from stepup.core.exceptions import (
    InputNotFoundError,
    ReportedError,
    StepUpError,
    UsageError,
)
from stepup.core.extapi import (
    check_in_step,
    check_input_file,
    check_non_negative_int,
    child_env,
    console_script,
    convert_env_var,
    write_step_info,
)
from stepup.core.path import Path
from stepup.core.stepinfo import StepInfo

from .arguments import check_notebook_args, load_parameters, make_notebook_parser
from .env_vars import parse_timeout

try:
    from nbclient import NotebookClient
    from nbclient.exceptions import CellExecutionError, CellTimeoutError
    from nbformat import NotebookNode, v4

    from .jupyter_io import KERNELSPEC, read_notebook, write_output
    from .jupyter_kernel import kernel_config
except ModuleNotFoundError as exc:
    raise UsageError(
        f"sn-execute-jupyter cannot import {exc.name}. "
        "Install the Jupyter dependencies of StepUp Notebook, "
        "e.g. with: pip install 'stepup-notebook[jupyter]'"
    ) from None

__all__ = ("main",)

NO_TIMEOUT_TAG = "stepup-no-timeout"

INJECTED_PARAMETERS_TAG = "injected-parameters"
"""The tag of the cell that assigns the parameters."""

KERNEL_QUERY_CODE = "from stepup.notebook.kernel_hook import finish as _stepup_finish"
"""The code of the request that `query_kernel` sends after the last cell."""

KERNEL_QUERY_EXPRESSION = "_stepup_finish()"
"""The user expression that the kernel evaluates after `KERNEL_QUERY_CODE`."""


@console_script("sn-execute-jupyter")
def main(argv: Sequence[str] | None = None) -> None:
    """Run the `sn-execute-jupyter` console script."""
    args = parse_args(argv)
    check_input_file(args.notebook, "notebook")
    if args.info is not None:
        check_in_step("--info")

    notebook = read_notebook(args.notebook)
    if args.parameters is not None:
        inject_parameters(notebook, args.parameters)

    timeout = resolve_timeout(args.timeout)
    # A failed notebook is still written up to the failing cell,
    # so that the error can be inspected in the context of the preceding results.
    try:
        kernel_info = execute_notebook(notebook, args.notebook.parent.normpath(), timeout)
    except CellExecutionError as exc:
        write_output(notebook, args.notebook, args.path_out)
        # The message of nbclient shows the source of the cell and its traceback in the kernel.
        raise ReportedError(
            f"A cell in {args.notebook} raised an exception. "
            f"The outputs up to that cell are written to {args.path_out}.\n{exc}"
        ) from exc
    except CellTimeoutError as exc:
        write_output(notebook, args.notebook, args.path_out)
        raise ReportedError(
            f"A cell in {args.notebook} exceeded the timeout of {timeout} s. "
            f"Tag the cell with '{NO_TIMEOUT_TAG}' to disable its timeout, "
            "or change the timeout with the `timeout` argument of execute_jupyter(), "
            "the --timeout option or the STEPUP_NOTEBOOK_CELL_TIMEOUT environment variable."
        ) from exc
    write_output(notebook, args.notebook, args.path_out)
    if args.info is not None:
        # The kernel reports the dependencies amended by the notebook itself.
        write_step_info(args.info, kernel_info)


def execute_notebook(notebook: NotebookNode, dir_nb: Path, timeout: int | None) -> StepInfo:
    """Execute the code cells of a notebook in a new kernel, up to the first error.

    The outputs stored in the notebook are removed first,
    so that the cells after a failing cell have no outputs.
    After the last cell, the kernel amends the local modules imported by the notebook,
    and reports the dependencies amended in the kernel, see `query_kernel`.

    Parameters
    ----------
    notebook
        The notebook, which is modified in place.
    dir_nb
        The directory in which the cells are executed.
    timeout
        The timeout in seconds for the execution of a single cell, or `None` for no timeout.
        Cells tagged `stepup-no-timeout` never time out.

    Returns
    -------
    kernel_info
        The dependencies amended in the kernel, as returned by `query_kernel`.

    Raises
    ------
    CellExecutionError
        When a cell not tagged `raises-exception` raises an exception.
        The outputs of that cell include the traceback.
    CellTimeoutError
        When a cell exceeds the timeout.
        An error output is added to that cell.
    InputNotFoundError, ReportedError, RuntimeError
        When the kernel cannot report its dependencies, see `parse_kernel_reply`.
    """
    clear_outputs(notebook)
    running_index = None

    def track_cell(cell: NotebookNode, cell_index: int):
        nonlocal running_index
        running_index = cell_index

    with kernel_config() as config:
        client = NotebookClient(
            notebook,
            config=config,
            timeout=timeout,
            timeout_func=lambda cell: get_cell_timeout(cell, timeout),
            kernel_name=KERNELSPEC["name"],
            extra_arguments=["--IPKernelApp.log_level=40"],
            # Timestamps in the cell metadata would make every executed notebook differ.
            record_timing=False,
            on_cell_execute=track_cell,
        )
        # pyzmq needs the `add_reader` methods of a selector event loop.
        # The default event loop on Windows lacks them,
        # and pyzmq then warns on standard error (as of pyzmq 27.3).
        try:
            with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as runner:
                return runner.run(run_kernel(client, dir_nb))
        except CellTimeoutError:
            # The cell may already end with a `KeyboardInterrupt` traceback,
            # showing where it got stuck, because the kernel is interrupted before it shuts down
            # (observed with jupyter_client 8.10 and nbclient 0.11).
            if running_index is not None:
                evalue = f"The cell exceeded the timeout of {timeout} s."
                notebook.cells[running_index].outputs.append(
                    v4.new_output(
                        "error",
                        ename="CellTimeoutError",
                        evalue=evalue,
                        traceback=[f"CellTimeoutError: {evalue}"],
                    )
                )
            raise


async def run_kernel(client: NotebookClient, dir_nb: Path) -> StepInfo:
    """Execute the cells of a notebook and query the kernel before it shuts down.

    Parameters
    ----------
    client
        The client of the notebook, which has not started a kernel yet.
    dir_nb
        The directory in which the kernel runs.

    Returns
    -------
    kernel_info
        The dependencies amended in the kernel, as returned by `query_kernel`.
    """
    # This block starts the kernel and shuts it down.
    # The block inside `async_execute()` finds the running kernel and leaves it alive.
    # When it exits, it also removes the `atexit` and signal handlers of this block
    # (observed with nbclient 0.11), which only leaves the short query without them.
    async with client.async_setup_kernel(cwd=str(dir_nb), env=child_env(dir_nb)):
        await client.async_execute(cleanup_kc=False)
        return await query_kernel(client)


async def query_kernel(client: NotebookClient) -> StepInfo:
    """Make the kernel amend the local modules imported by the notebook and report its amends.

    The request is silent, so it changes neither the execution count nor the history of the kernel,
    and the notebook gets no output from it.

    Parameters
    ----------
    client
        The client of the notebook, whose kernel has executed all cells.

    Returns
    -------
    kernel_info
        The dependencies amended in the kernel, see `parse_kernel_reply`.
    """
    # The request is not a cell, so the cell timeout does not apply.
    # Without a cell, nbclient 0.11 cannot report a timeout and fails on an assertion instead.
    client.timeout = None
    msg_id = client.kc.execute(
        KERNEL_QUERY_CODE,
        silent=True,
        store_history=False,
        user_expressions={"info": KERNEL_QUERY_EXPRESSION},
    )
    reply = await client.async_wait_for_reply(msg_id)
    return parse_kernel_reply(reply["content"])


def parse_kernel_reply(content: dict) -> StepInfo:
    """Extract the dependencies amended in the kernel from the reply to `query_kernel`.

    Parameters
    ----------
    content
        The content of the `execute_reply` message.

    Returns
    -------
    kernel_info
        The dependencies amended in the kernel, without a command.
        Relative paths are relative to its `workdir`, which is the directory of the notebook.

    Raises
    ------
    InputNotFoundError
        When a local module imported by the notebook is not available yet as an input.
    ReportedError
        When the IPython configuration of the kernel disables the formatter of JSON results.
    RuntimeError
        When the kernel could not import `stepup.notebook.kernel_hook` or run its `finish()`.
    """
    if content["status"] != "ok":
        raise RuntimeError(
            "The Jupyter kernel failed to import stepup.notebook.kernel_hook: "
            + describe_kernel_error(content)
        )
    result = content["user_expressions"]["info"]
    if result["status"] != "ok":
        if result.get("ename") == "InputNotFoundError":
            raise InputNotFoundError(result.get("evalue"))
        raise RuntimeError(
            "The Jupyter kernel failed to report its amended dependencies: "
            + describe_kernel_error(result)
        )
    data = result["data"].get("application/json")
    if data is None:
        raise ReportedError(
            "The Jupyter kernel did not report its amended dependencies as JSON. "
            "Check that the IPython configuration does not disable the formatter "
            "of application/json."
        )
    return json_converter.structure(data, StepInfo)


def describe_kernel_error(content: dict) -> str:
    """Describe the error in the content of a reply from a Jupyter kernel."""
    return f"{content.get('ename', content['status'])}: {content.get('evalue', '')}"


def clear_outputs(notebook: NotebookNode):
    """Remove the outputs and execution counts of all code cells, in place."""
    for cell in notebook.cells:
        if cell.cell_type == "code":
            cell.outputs = []
            cell.execution_count = None


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parse and check the command-line arguments of `sn-execute-jupyter`.

    Returns
    -------
    args
        The arguments, with the output file derived from `dest` in `path_out`
        and the dictionary loaded from the JSON object of `--parameters` in `parameters`.
    """
    parser = make_notebook_parser(
        "sn-execute-jupyter",
        "Execute a Jupyter notebook and convert the result, by default to HTML.",
        execute=True,
    )
    parser.add_argument(
        "--timeout",
        type=int,
        help="The timeout in seconds for executing a single cell. "
        "0 disables the timeout. "
        "The default is ${STEPUP_NOTEBOOK_CELL_TIMEOUT}, "
        "or no timeout when the variable is not set. "
        f"Cells tagged {NO_TIMEOUT_TAG} never time out.",
    )
    parser.add_argument(
        "--parameters",
        help="Arguments to pass to the notebook as a JSON object, "
        "whose keys are Python identifiers and not keywords. "
        "NaN and infinity are not supported as values.",
    )
    args = parser.parse_args(argv)
    check_notebook_args(parser, args, execute=True)
    try:
        check_non_negative_int(args.timeout, "--timeout")
        if args.parameters is not None:
            args.parameters = load_parameters(args.parameters, "--parameters")
    except StepUpError as exc:
        parser.error(str(exc))
    return args


def inject_parameters(notebook: NotebookNode, parameters: dict):
    """Insert a code cell that assigns the parameters.

    The new cell is tagged `injected-parameters`,
    and is inserted after the first cell tagged `parameters`.
    When no cell has this tag, the new cell is inserted at the top of the notebook
    and a warning is printed on standard error.
    Cells tagged `injected-parameters` are removed first,
    because they would assign their parameters after the new cell.

    Parameters
    ----------
    notebook
        The notebook, which is modified in place.
    parameters
        The parameters to assign, as returned by `load_parameters`.
    """
    param_lines = [
        "# This cell is automatically generated by sn-execute-jupyter to inject parameters."
    ]
    for name, value in parameters.items():
        # The repr of a value loaded from JSON is a Python literal with the same value.
        param_lines.append(f"{name} = {value!r}")
    param_cell = v4.new_code_cell(
        "\n".join(param_lines),
        id="sn-execute-jupyter-inject-parameters",
        metadata={"tags": [INJECTED_PARAMETERS_TAG]},
    )
    notebook.cells = [
        cell for cell in notebook.cells if INJECTED_PARAMETERS_TAG not in get_cell_tags(cell)
    ]
    for i, cell in enumerate(notebook.cells):
        if "parameters" in get_cell_tags(cell):
            notebook.cells.insert(i + 1, param_cell)
            return
    print(
        "WARNING: The notebook has no cell tagged 'parameters'. "
        "The parameters are inserted at the top of the notebook.",
        file=sys.stderr,
    )
    notebook.cells.insert(0, param_cell)


def resolve_timeout(timeout: int | None) -> int | None:
    """Combine the `--timeout` option with the `STEPUP_NOTEBOOK_CELL_TIMEOUT` environment variable.

    Parameters
    ----------
    timeout
        The non-negative value of the `--timeout` option, or `None` if it was not given.

    Returns
    -------
    timeout
        The timeout in seconds, or `None` when no timeout applies.

    Raises
    ------
    ConfigError
        When the option is not given and the environment variable is invalid.
    """
    if timeout is None:
        # Not a step dependency, because a timeout never changes the result of a successful run,
        # so changing it should not cause notebooks to be executed again.
        return convert_env_var("STEPUP_NOTEBOOK_CELL_TIMEOUT", "", parse_timeout, do_amend=False)
    return None if timeout == 0 else timeout


def get_cell_timeout(cell: NotebookNode, default_timeout: int | None) -> int | None:
    """Return the timeout of a cell, which is `None` for cells tagged `stepup-no-timeout`."""
    if NO_TIMEOUT_TAG in get_cell_tags(cell):
        return None
    return default_timeout


def get_cell_tags(cell: NotebookNode) -> list[str]:
    """Return the tags in the metadata of a cell, which may have no tags or no metadata."""
    return cell.get("metadata", {}).get("tags", [])


if __name__ == "__main__":
    sys.exit(main())
