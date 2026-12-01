#!/usr/bin/env python3
from stepup.core.api import static
from stepup.notebook.api import execute_jupyter

static("demo.ipynb", "count.txt")
execute_jupyter("demo.ipynb", "demo.md", inp="count.txt")
execute_jupyter("demo.ipynb", "demo.tex", inp="count.txt")
