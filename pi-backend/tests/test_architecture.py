"""The hexagonal rule as a test: every import arrow points inward.

The core (`stations`, `state`, `ports`, `dispatch`) may import only the core and
the standard library: no adapter module, no FastAPI, no evdev, no subprocess.
Parses each module's imports with `ast`, so nothing is executed.
"""

import ast
import sys
from pathlib import Path

import pytest

PACKAGE = Path(__file__).parent.parent / "sunflower_radio"
CORE = {"stations", "state", "ports", "dispatch"}
# Standard-library modules that reach the outside world.
IO_MODULES = {"subprocess", "socket", "os", "shutil", "json"}


def _imports(module: str) -> set[str]:
    """The top-level names (or `sunflower_radio.<module>`) a module imports."""
    tree = ast.parse((PACKAGE / f"{module}.py").read_text())
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            names.add(node.module)
    return names


@pytest.mark.parametrize("module", sorted(CORE))
def test_core_imports_only_core_and_stdlib(module: str) -> None:
    for name in _imports(module):
        top, _, rest = name.partition(".")
        if top == "sunflower_radio":
            assert rest in CORE, f"{module} imports adapter {name}"
        else:
            assert top in sys.stdlib_module_names, f"{module} imports third-party {name}"
            assert top not in IO_MODULES, f"{module} does I/O via {name}"


def test_every_module_is_classified() -> None:
    # A new module must be placed on purpose: in the core, or as an adapter here.
    adapters = {"__init__", "__main__", "api", "broadcaster", "events", "radio_cli", "settings"}
    assert {p.stem for p in PACKAGE.glob("*.py")} == CORE | adapters
