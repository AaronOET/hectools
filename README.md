# hectools

Tools for HEC-RAS projects. Needs Python 3.8+ and no other packages.

```text
pip install -e .
```

`hectools -v` prints the version; `hectools -h` (or plain `hectools`) lists the tools.
Each tool runs as its own command or through `hectools`: `clrras -h` and
`hectools clrras -h` are the same.

## clrras

Removes the computed outputs of a HEC-RAS project (plan HDF results, output and
log files, geometry preprocessor files, RAS Mapper results) and keeps its inputs.
It only previews unless given `--delete`.

```text
clrras                                  preview, project found under the current folder
clrras path\to\Model.prj                preview a given project
clrras Model.prj --delete               delete, after a confirmation
clrras Model.prj --plans p01 p05 --delete
```

Also runs as `python -m hectools.clrras`. `clrras --help` lists what is removed and kept.

From Python:

```python
from hectools import clrras

prj = clrras.find_project("path/to/Model.prj")
cleanup = clrras.collect(prj, plans=["p01"])
print(cleanup.files, cleanup.kept)
failed = clrras.delete(cleanup)
```

## Tests

```text
pip install -e .[test]
pytest
```
