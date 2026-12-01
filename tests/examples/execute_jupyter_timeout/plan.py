#!/usr/bin/env python3
from stepup.core.api import static
from stepup.notebook.api import execute_jupyter

static("slow.ipynb")
execute_jupyter("slow.ipynb", out="result.txt", timeout=1)
