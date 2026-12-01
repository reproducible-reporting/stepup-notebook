#!/usr/bin/env python3
from stepup.core.api import static
from stepup.notebook.api import convert_jupyter

static("slow.ipynb")
convert_jupyter("slow.ipynb", out="result.txt", timeout=1, execute=True)
