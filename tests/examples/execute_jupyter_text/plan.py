#!/usr/bin/env python3
from stepup.core.api import static
from stepup.notebook.api import convert_jupyter, execute_jupyter

static("demo.py", "notes.md", "data.txt")
execute_jupyter("demo.py", "demo_out.ipynb", parameters={"scale": 2})
convert_jupyter("demo_out.ipynb", "demo_out.py")
convert_jupyter("demo_out.ipynb", "demo_out.md")
execute_jupyter("notes.md")
