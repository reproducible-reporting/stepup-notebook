#!/usr/bin/env -S bash -x
source ../example.rc

# Run the example
export PYDEVD_DISABLE_FILE_VALIDATION=1
sb -w -j 1 & # > current_stdout.txt &
PID=$!

# Get the graph after completion of the pending steps.
stepup wait
stepup graph current_graph

# Reproducibility test
mv demo_out.ipynb demo_out1.ipynb
mv notes.html notes1.html
stepup wait -d demo_out.ipynb -d notes.html
stepup rebuild
stepup join
cmp demo_out.ipynb demo_out1.ipynb
cmp notes.html notes1.html

# Wait for background processes, if any.
set +e; wait $PID; RETURNCODE=$?; set -e
[[ "${RETURNCODE}" -eq 0 ]] || exit 1

# Check files that are expected to be present and/or missing.
[[ -f demo_out.ipynb ]] || exit 1
[[ -f demo_out.py ]] || exit 1
[[ -f demo_out.md ]] || exit 1
[[ -f notes.html ]] || exit 1
grep -F "total: 12.0" result.txt
grep -F "Scaled values: [2.0, 4.0, 6.0]" demo_out.ipynb
# The notebook made from the script names the kernel that executed it.
grep -F '"display_name": "Python 3 (ipykernel)"' demo_out.ipynb
# The percent script contains the injected parameters, but no outputs and no header.
grep -F '# %% tags=["parameters"]' demo_out.py
grep -F "scale = 2" demo_out.py
if grep -F "[2.0, 4.0, 6.0]" demo_out.py; then exit 1; fi
if grep -F "jupytext" demo_out.py demo_out.ipynb; then exit 1; fi
grep -F "Hello from Markdown! 2 + 3 = 5" notes.html
# The Markdown file is converted without executing the notebook again,
# so it shows the outputs stored in the executed notebook.
grep -F "Scaled values: [2.0, 4.0, 6.0]" demo_out.md
