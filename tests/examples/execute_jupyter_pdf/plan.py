#!/usr/bin/env python3
from stepup.core.api import static
from stepup.notebook.api import execute_jupyter

static("demo.ipynb")
execute_jupyter("demo.ipynb", "demo.pdf")
