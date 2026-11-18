"""The hexagonal rule as a test: every import arrow points inward.

The folder is the layer: `domain/` may import only `domain`, `application/`
only `domain` + `application`, both only the non-I/O standard library (no
FastAPI, no evdev, no subprocess). `infrastructure/inbound/` (driving) may
import the core; `infrastructure/outbound/` (driven) only implements ports, so
it never imports `Dispatcher`. No adapter imports another adapter: they meet
only through ports, wired in `__main__`. Parses each module's imports with
`ast`, so nothing is executed.
"""

import ast
import sys
from pathlib import Path

import pytest

PACKAGE = Path(__file__).parent.parent / "sunflower_radio"
# Each inner layer and the package layers it may import.
ALLOWED = {
    "domain": {"domain"},
    "application": {"domain", "application"},
}
# Standard-library modules that reach the outside world.
IO_MODULES = {"subprocess", "socket", "os", "shutil", "json"}


def _imports(path: Path) -> set[str]:
    """The dotted names a module imports."""
    tree = ast.parse(path.read_text())
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            names.add(node.module)
    return names


INNER_MODULES = sorted(
    (layer, path) for layer in ALLOWED for path in (PACKAGE / layer).glob("*.py")
)


@pytest.mark.parametrize(
    ("layer", "path"), INNER_MODULES, ids=[f"{lay}/{p.stem}" for lay, p in INNER_MODULES]
)
def test_inner_layers_import_only_inward_and_stdlib(layer: str, path: Path) -> None:
    for name in _imports(path):
        top, _, rest = name.partition(".")
        if top == "sunflower_radio":
            target = rest.partition(".")[0]
            assert target in ALLOWED[layer], f"{layer}/{path.stem} imports {name}"
        else:
            assert top in sys.stdlib_module_names, f"{layer}/{path.stem} imports third-party {name}"
            assert top not in IO_MODULES, f"{layer}/{path.stem} does I/O via {name}"


def test_package_root_holds_only_the_layers_and_the_composition_root() -> None:
    # A new module must live in a layer folder, which is its classification.
    assert {p.stem for p in PACKAGE.glob("*.py")} == {"__init__", "__main__"}
    layers = {p.name for p in PACKAGE.iterdir() if p.is_dir() and p.name != "__pycache__"}
    assert layers == {"domain", "application", "infrastructure"}


INFRA = PACKAGE / "infrastructure"
ADAPTERS = sorted(INFRA.glob("*/*.py"))


@pytest.mark.parametrize("path", ADAPTERS, ids=lambda p: f"{p.parent.name}/{p.stem}")
def test_adapters_never_import_each_other(path: Path) -> None:
    # Adapters meet only through ports; `__main__` plugs one into the other.
    for name in _imports(path):
        assert not name.startswith("sunflower_radio.infrastructure"), f"{path.stem} imports {name}"


@pytest.mark.parametrize("path", sorted((INFRA / "outbound").glob("*.py")), ids=lambda p: p.stem)
def test_outbound_adapters_never_call_back_into_the_core(path: Path) -> None:
    # The core calls outbound adapters; an arrow back would make a cycle.
    for name in _imports(path):
        assert name != "sunflower_radio.application.dispatch", f"{path.stem} imports {name}"


def test_infrastructure_splits_into_inbound_and_outbound() -> None:
    assert {p.stem for p in INFRA.glob("*.py")} == {"__init__"}
    dirs = {p.name for p in INFRA.iterdir() if p.is_dir() and p.name != "__pycache__"}
    assert dirs == {"inbound", "outbound"}
