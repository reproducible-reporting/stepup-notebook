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

(no changes yet)

## [4.3.0][] - 2026-12-05 {: #v4.3.0 }

This is the first stable release of StepUp Notebook.
It takes over the Jupyter features of
[StepUp RepRep 4.2](https://reproducible-reporting.github.io/stepup-reprep/),
and the notes below describe the changes relative to that version.
The main changes are:

- The step that executes and converts a notebook is split in two:
  `execute_jupyter()` executes a notebook and converts the result,
  and `convert_jupyter()` only converts a notebook with the outputs stored in it.
- Notebooks can be written in the text formats of Jupytext, e.g. a `.py` or `.md` file.
- Executing the same notebook twice gives the same output files.
- [`papermill`](https://papermill.readthedocs.io) is no longer used,
  but StepUp Notebook still uses consistent cell tags to inject parameters,
  so notebooks written for `papermill` will work with StepUp Notebook and vice versa.

Several changes break plans written for StepUp RepRep 4.2,
as listed at the top of the Changed section.
This release requires StepUp Core 4.3.

### Added

- `execute_jupyter()` has the arguments `env` and `vol`, with the same meaning as in `step()`.
- Both API functions and both commands accept a notebook in a text format of Jupytext,
  i.e. a `.py` file in the percent or light format, or a `.md` file in Markdown or MyST.
  The `jupyter` extra installs Jupytext for this purpose.
  A notebook without a kernelspec in its metadata gets the kernelspec of `python3`
  in an output notebook, which is the kernel that executes notebooks.
- Both API functions have an argument `path_info`, and both commands an option `--info`,
  which write all inputs and outputs of the step to a JSON file,
  including the files amended by an executed notebook and the local modules it imports.
  Volatile files are not listed, because their contents are not reproducible.
- `STEPUP_NOTEBOOK_CELL_TIMEOUT` is registered with StepUp Core,
  so that `stepup config` lists it in a group of StepUp Notebook,
  and reports a value that is not a non-negative integer on the line of the variable.

### Changed

- **Breaking:** The API functions are imported from `stepup.notebook.api`
  instead of `stepup.reprep.api`,
  and the commands start with `sn-` instead of `srr-`.
- **Breaking:** `convert_jupyter()` and `sn-convert-jupyter` no longer execute a notebook.
  A plan that relied on the default `execute=True` of `convert_jupyter()`
  must call `execute_jupyter()` instead, which takes the same arguments without `execute`.
  `convert_jupyter()` only keeps the arguments `path_nb`, `dest`, `optional`,
  `resources` and `duration`,
  because a notebook that is not executed cannot read or write other files.
- **Breaking:** The command lines of `sn-convert-jupyter` and `sn-execute-jupyter`
  resemble the API functions, e.g. `sn-execute-jupyter notebook [dest]`,
  where the extension of the optional `dest` selects the output format.
  The options `--to` and `--execute` are removed,
  and `--timeout` and `--parameters` only exist in `sn-execute-jupyter`.
- **Breaking:** The environment variable `STEPUP_NOTEBOOK_CELL_TIMEOUT`
  replaces `REPREP_JUPYTER_TIMEOUT`, and the old name is ignored.
- **Breaking:** The Jupyter dependencies are optional and installed with the `jupyter` extra,
  e.g. `pip install 'stepup-notebook[jupyter]'`.
  Without them, the commands fail with a message naming the extra.
- **Breaking:** The local Python modules imported by an executed notebook are inputs of its step,
  so that the notebook is executed again when one of them changes.
  Such a module must now be a static file or the output of another step,
  as for a Python script in StepUp Core.
- The output format `.py` is a script in the percent format of Jupytext,
  which can be read back as an input notebook,
  instead of the script with `# In[ ]:` markers that nbconvert writes.
  `execute_jupyter()` rejects this format,
  because a script cannot store the outputs of the executed cells.
- An executed notebook no longer records the execution times of its cells in their metadata,
  so that executing the same notebook twice gives the same file.
- `execute_jupyter()` with `parameters` no longer fails
  on a notebook without a cell tagged `parameters`.
  The parameters are then inserted at the top of the notebook,
  and a warning is printed.
- The cell with the parameters inserted by `execute_jupyter()` is tagged `injected-parameters`.
  Cells with this tag are removed before the new cell is inserted,
  so that a notebook already executed with parameters can be executed again with other parameters.
- `execute_jupyter()` accepts any mapping as `parameters`, not only a `dict`.
  It rejects `parameters` whose keys are Python keywords, such as `class`,
  or whose values contain NaN or infinity, when `plan.py` is executed.
- `execute_jupyter()` also writes its output when a cell raises an exception or times out,
  with the outputs up to that cell and the error, and without the outputs of later cells.
  The step still fails, and StepUp marks the output as outdated.
- The API functions raise a `StepUpError` for invalid `parameters` or `timeout`,
  and a `PathError` for a path with an unsupported extension,
  instead of a `ValueError`.
  Both are subclasses of `ValueError`.
  The messages name the argument and are worded as in StepUp Core.
- The API functions and the commands recognize extensions in any case,
  e.g. `Demo.IPYNB` and `out.MD`.
- The commands report errors that can be fixed without changing their code
  as `<command>: error: <message>`, without a traceback,
  unless `STEPUP_DEBUG` is set.
  This covers, among others, invalid arguments, a notebook that does not exist,
  and a cell that raises an exception or exceeds its timeout.
  The message of a failing cell shows its source and its traceback in the kernel,
  and that of a timeout names the ways to change the timeout.

### Fixed

- The output format `.pdf` no longer fails after LaTeX has made the PDF.
- The output formats `.md` and `.tex` come with the figures and cell attachments
  to which the output refers,
  e.g. in `demo_md_files/` next to `demo.md`, which are declared as outputs of the step.
  Before, the output referred to figure files that were never written.
- The output formats `.pdf` and `.tex` no longer show the build date below the title,
  so that converting the same notebook twice gives the same file.
  A date in the notebook metadata is still shown.
- `execute_jupyter()` executes notebooks with the Python interpreter that runs the step,
  even when an installed Jupyter kernelspec named `python3` points to another interpreter.
- `execute_jupyter()` with `parameters` accepts the values `True`, `False` and `None`,
  also nested in lists and dictionaries.
  Before, the notebook failed with a `NameError` on `true`, `false` or `null`.
  The injected cell now assigns each parameter on its own line, e.g. `dpi = 50`.

### Removed

- `execute_papermill()` and `srr-execute-papermill` are not carried over.
  Use `execute_jupyter()` with a destination ending in `.ipynb` and the `parameters` argument.
  Unlike `execute_papermill()`, it executes a notebook in the directory of the notebook,
  as in interactive use, so relative paths in a notebook in a subdirectory may need updating.
- The output formats `rst` and `asciidoc` are no longer supported,
  i.e. destinations ending in `.rst` or `.txt`.
- The API functions have no `to` argument.
  The extension of `dest` selects the output format,
  e.g. `execute_jupyter("demo.ipynb", "demo.md")` instead of `to="markdown"`.

[Unreleased]: https://github.com/reproducible-reporting/stepup-notebook
[4.3.0]: https://github.com/reproducible-reporting/stepup-notebook/releases/tag/v4.3.0
