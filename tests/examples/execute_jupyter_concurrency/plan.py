#!/usr/bin/env python3
from stepup.core.api import static
from stepup.notebook.api import execute_jupyter

static("demo.ipynb")
for i in range(8):
    execute_jupyter("demo.ipynb", f"out_{i}.html")
