#!/usr/bin/env python3
from stepup.core.api import static
from stepup.notebook.api import convert_jupyter

static("demo.py", "notes.md", "data.txt")
convert_jupyter("demo.py", "demo_out.ipynb", parameters={"scale": 2}, execute=True)
convert_jupyter("demo_out.ipynb", "demo_out.py")
convert_jupyter("notes.md", execute=True)
