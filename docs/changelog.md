---
description: >-
  Release notes for every version of StepUp Notebook,
  following Keep a Changelog and effort-based versioning.
---

<!--
SPDX-FileCopyrightText: 2024 Toon Verstraelen <Toon.Verstraelen@UGent.be>
SPDX-License-Identifier: CC-BY-SA-4.0
-->

# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Effort-based Versioning](https://jacobtomlinson.dev/effver/).
(Changes to features documented as "experimental" will not increment macro and meso version numbers.)

## [Unreleased][]

### Added

- `execute_jupyter()` in `stepup.notebook.api` and the command `sn-execute-jupyter`
  execute a notebook and convert the result, by default to HTML.
  They take over the execution from `convert_jupyter()` and `sn-convert-jupyter`,
  see the breaking change below.
- `execute_jupyter()` has the arguments `env` and `vol`, with the same meaning as in `step()`,
  for the environment variables and volatile files of a notebook.
- `execute_jupyter()`, `convert_jupyter()` and their commands
  accept a notebook in a text format of Jupytext,
  i.e. a `.py` file in the percent or light format, or a `.md` file in Markdown or MyST.
  The `jupyter` extra installs Jupytext for this purpose.
- A notebook without a kernelspec in its metadata gets the kernelspec of `python3`
  in an output notebook, the kernel with which `execute_jupyter()` executes notebooks.

### Changed

- **Breaking:** `convert_jupyter()` and `sn-convert-jupyter` no longer execute a notebook.
  They convert it with the outputs stored in it.
  A plan that relied on the default `execute=True` of `convert_jupyter()`
  must call `execute_jupyter()` instead, which takes the same arguments without `execute`.
  `convert_jupyter()` only keeps the arguments `path_nb`, `dest`, `path_info`, `optional`,
  `resources` and `duration`,
  because a notebook that is not executed cannot read or write other files.
  The option `--execute` of `sn-convert-jupyter` is replaced by the command `sn-execute-jupyter`,
  which has the options `--timeout` and `--parameters`.
- `execute_jupyter()` and `sn-execute-jupyter` reject an output file with the extension `.py`,
  because a script cannot store the outputs of the executed cells.
- The `step_info` argument of `convert_jupyter()` is renamed to `path_info`,
  and the option `--step-info` of `sn-convert-jupyter` to `--info`,
  with the same names in `execute_jupyter()` and `sn-execute-jupyter`.
- `execute_jupyter()` raises a `StepUpError` for invalid `parameters` or `timeout`,
  and a `PathError` for a notebook with an unsupported extension,
  instead of a `ValueError` or `TypeError`.
  Both are subclasses of `ValueError`.
- `execute_jupyter()` accepts any mapping as `parameters`, not only a `dict`.
- The output format `.py` is a script in the percent format of Jupytext,
  which can again be used as an input notebook,
  instead of the script with `# In[ ]:` markers that nbconvert writes.
- The command lines of `sn-convert-jupyter` and `sn-execute-jupyter`
  resemble the arguments of `convert_jupyter()` and `execute_jupyter()`.
  They have the form `sn-convert-jupyter notebook [dest]`,
  where the optional `dest` has the same meaning as in the API functions,
  so that the extension of the output file selects the format.
  The option `--to` is removed.
- `sn-convert-jupyter` and `sn-execute-jupyter` report invalid arguments as a usage error,
  without a traceback.
  The message names the option, e.g. ``sn-execute-jupyter: error: `--timeout` must be ...``,
  instead of the argument of `execute_jupyter()`.
  This includes a destination without a trailing slash that is an existing directory,
  for which the error suggests the destination with the slash,
  instead of reporting a wrong extension.
- `sn-execute-jupyter --info` fails before executing the notebook
  when it does not run in a step of StepUp.
- `sn-convert-jupyter` and `sn-execute-jupyter` report a notebook that does not exist
  as ``sn-convert-jupyter: error: `notebook` must be an existing file, got demo.ipynb.``,
  instead of a `FileNotFoundError` with a traceback.
  The check is done by `check_input_file()` of StepUp Core.
- `sn-convert-jupyter` and `sn-execute-jupyter` report an error
  that can be fixed without changing their code
  as `sn-execute-jupyter: error: <message>` with exit status `1`, without a traceback,
  both in a step and when it is run by hand.
  This covers a cell that raises an exception or exceeds its timeout,
  an invalid `STEPUP_NOTEBOOK_CELL_TIMEOUT`, `--info` outside a step,
  and a kernel that does not report its dependencies as JSON.
  The message of a failing cell shows its source and its traceback in the kernel.
  The message of a cell that exceeds its timeout names the ways to change the timeout:
  the `timeout` argument, the `--timeout` option and `STEPUP_NOTEBOOK_CELL_TIMEOUT`.
  With `STEPUP_DEBUG` set, the traceback of the command is shown instead.
- An invalid `STEPUP_NOTEBOOK_CELL_TIMEOUT` raises a `ConfigError` instead of a `StepUpError`.
- The API functions and the commands recognize the extensions of the notebook
  and of the output file in any case, e.g. `Demo.IPYNB` and `out.MD`.
- The error message for a notebook without the extension `.ipynb`
  names the argument of the API function or the command,
  and is worded as in StepUp Core.
- The step info file of `path_info` no longer lists volatile files,
  as in StepUp Report, because their contents are not reproducible.
  It is written by `write_step_info()` of StepUp Core.
- **Breaking:** The API functions and the commands reject a step info file
  in `path_info` (`--info`) without the extension `.json`.

## [4.3.0a0][] - 2026-11-25 {: #v4.3.0a0 }

This is the first release of StepUp Notebook.
It contains the Jupyter features of StepUp RepRep 4.2, under new names.
StepUp RepRep 4.2 remains the version for production use until StepUp Notebook 4.3 is released.

### Added

- `convert_jupyter()` in `stepup.notebook.api`,
  which was `convert_jupyter()` in `stepup.reprep.api`.
- The command `sn-convert-jupyter`, which was `srr-convert-jupyter`.
- The environment variable `STEPUP_NOTEBOOK_CELL_TIMEOUT`, which was `REPREP_JUPYTER_TIMEOUT`.
  StepUp Notebook ignores the old name.
- `STEPUP_NOTEBOOK_CELL_TIMEOUT` is registered with StepUp Core,
  so that `stepup config` lists it in a group of StepUp Notebook,
  instead of as an unrecognized variable without effect,
  and reports a value that is not a non-negative integer on the line of the variable.
  This requires StepUp Core 4.3.
- `convert_jupyter()` has a `step_info` argument,
  which writes all inputs and outputs of the step to a JSON file,
  including those amended by the notebook and the local modules it imports.

### Changed

- The Jupyter dependencies are optional and installed with the `jupyter` extra,
  e.g. `pip install 'stepup-notebook[jupyter]'`.
  Without them, `sn-convert-jupyter` fails with a message naming the extra.
- An executed notebook saved by `convert_jupyter()` no longer records
  the execution times of its cells in their metadata,
  so that executing the same notebook twice gives the same file.
- `convert_jupyter()` with `parameters` no longer fails
  on a notebook without a cell tagged `parameters`.
  The parameters are then inserted at the top of the notebook,
  and a warning is printed.
- `convert_jupyter()` rejects `parameters` whose keys are Python keywords, such as `class`,
  or whose values contain NaN or infinity, when `plan.py` is executed.
- `convert_jupyter()` also writes its output when a cell raises an exception or times out,
  with the outputs up to that cell and the error, and without the outputs of later cells.
  The step still fails, and StepUp marks the output as outdated.
- The local Python modules imported by an executed notebook are inputs of its step,
  so that the notebook is executed again when one of them changes.
  Such a module must now be a static file or the output of another step,
  as for a Python script in StepUp Core.

### Fixed

- `convert_jupyter()` with output format `pdf` no longer fails
  after LaTeX has made the PDF.
- `convert_jupyter()` with output format `markdown` or `latex`
  writes the figures and cell attachments to which the output refers,
  e.g. to `demo_md_files/` next to `demo.md`, and declares them as outputs of the step.
  Before, the output referred to figure files that were never written.
- `convert_jupyter()` executes notebooks with the Python interpreter that runs the step,
  even when an installed Jupyter kernelspec named `python3` points to another interpreter.
- `convert_jupyter()` with `parameters` accepts the values `True`, `False` and `None`,
  also nested in lists and dictionaries.
  Before, the notebook failed with a `NameError` on `true`, `false` or `null`.
  The injected cell now assigns each parameter on its own line, e.g. `dpi = 50`.
- `convert_jupyter()` with output format `pdf` or `latex` no longer prints the build date
  below the title, so that converting the same notebook twice gives the same file.
  A date in the notebook metadata is still shown.

### Removed

- `execute_papermill()` and `srr-execute-papermill` of StepUp RepRep are not carried over.
  Use `convert_jupyter()` with a destination ending in `.ipynb` and the `parameters` argument.
  Unlike `execute_papermill()`, it executes a notebook in the directory of the notebook,
  as in interactive use, so relative paths in a notebook in a subdirectory may need updating.
  StepUp Notebook no longer depends on papermill.
- `convert_jupyter()` no longer supports the output formats `rst` and `asciidoc`,
  i.e. destinations ending in `.rst` or `.txt`.
- `convert_jupyter()` has no `to` argument.
  The extension of `dest` selects the output format,
  e.g. `convert_jupyter("demo.ipynb", "demo.md")` instead of `to="markdown"`.

[Unreleased]: https://github.com/reproducible-reporting/stepup-notebook
[4.3.0a0]: https://github.com/reproducible-reporting/stepup-notebook/releases/tag/v4.3.0a0
