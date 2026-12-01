#!/usr/bin/env python3
from stepup.core.api import static
from stepup.notebook.api import execute_jupyter

static("sub/demo.ipynb", "sub/data.json")
execute_jupyter("sub/demo.ipynb")
