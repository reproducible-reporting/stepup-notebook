# %% [markdown]
# # Percent Script
#
# This notebook is a Python script in the percent format of Jupytext.

# %%
from stepup.core.api import amend

# %% tags=["parameters"]
scale = 1

# %%
amend(inp="data.txt", out="result.txt")
with open("data.txt", encoding="utf-8") as fh:
    values = [scale * float(line) for line in fh]
with open("result.txt", "w", encoding="utf-8", newline="\n") as fh:
    fh.write(f"total: {sum(values)}\n")
print(f"Scaled values: {values}")
