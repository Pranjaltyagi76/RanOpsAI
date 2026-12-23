"""Enforces the "allowed imports" table of context/architecture.md §3."""

import ast
from pathlib import Path

import pytest

APP = Path(__file__).resolve().parents[2] / "app"

FAULTS = "app.services.faults"
EVALUATION = "app.services.evaluation"
WRITER = "app.services.evaluation.writer"
HIDDEN_MODELS = "app.models.evaluation"
BENCHMARKS = "app.services.benchmarks"
OBSERVERS = tuple(
    f"app.services.{name}" for name in ("detection", "incidents", "investigation", "runbooks")
)
NO_TRUTH = (FAULTS, EVALUATION, HIDDEN_MODELS, BENCHMARKS)
SIMULATION = "app.services.simulation"
# Observers may read telemetry and make fault-free data to learn from, but not see how a run began.
OBSERVABLE = (f"{SIMULATION}.telemetry", f"{SIMULATION}.generator")

# Importing package: (what it must not import, exceptions).
RULES: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "app.services.simulation": ((EVALUATION, HIDDEN_MODELS, BENCHMARKS, *OBSERVERS), (WRITER,)),
    "app.services.faults": ((EVALUATION, HIDDEN_MODELS, BENCHMARKS, *OBSERVERS), ()),
    "app.services.evaluation": ((BENCHMARKS,), ()),
    "app.services.benchmarks": ((HIDDEN_MODELS,), ()),
    "app.services.topology": (NO_TRUTH, ()),
    "app.services.jobs": (NO_TRUTH, ()),
    "app.services.dashboard": (NO_TRUTH, ()),
    # Shows the truth only once `evaluation.service` gives it out, which is after the evaluation.
    "app.services.reports": (
        NO_TRUTH,
        (f"{EVALUATION}.service", f"{BENCHMARKS}.service", f"{BENCHMARKS}.comparison"),
    ),
    **{observer: ((*NO_TRUTH, SIMULATION), OBSERVABLE) for observer in OBSERVERS},
    "app.api": (NO_TRUTH, ()),
    # The only router that may show evaluation results, through the service's public functions.
    "app.api.v1.evaluation": (NO_TRUTH, (f"{EVALUATION}.service",)),
    # Benchmark cases are fixed and public, so there is nothing to hide about them.
    "app.api.v1.benchmarks": (NO_TRUTH, (f"{BENCHMARKS}.service",)),
    "app.schemas": (NO_TRUTH, ()),
    "app.models.public": (NO_TRUTH, ()),
    "app.core": (NO_TRUTH, ()),
    "app.db": (NO_TRUTH, ()),
    "app.main": (NO_TRUTH, ()),
}


def _within(module: str, package: str) -> bool:
    return module == package or module.startswith(f"{package}.")


def _module_name(path: Path) -> str:
    parts = path.relative_to(APP.parent).with_suffix("").parts
    return ".".join(parts[:-1] if parts[-1] == "__init__" else parts)


def _imports(tree: ast.AST) -> set[str]:
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0, "use absolute imports, so that this test can check them"
            # `from app.services import faults` imports app.services.faults.
            found.update(f"{node.module}.{alias.name}" for alias in node.names)
    return found


def _violations(module: str, imports: set[str]) -> list[str]:
    rules = [package for package in RULES if _within(module, package)]
    if not rules:
        return []
    forbidden, exceptions = RULES[max(rules, key=len)]
    return [
        f"{module} imports {name}"
        for name in sorted(imports)
        if any(_within(name, package) for package in forbidden)
        and not any(_within(name, package) for package in exceptions)
    ]


def test_no_module_crosses_the_boundary() -> None:
    violations = []
    for path in APP.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        violations += _violations(_module_name(path), _imports(tree))

    assert violations == []


def test_every_service_has_a_rule() -> None:
    services = {
        _module_name(path / "__init__.py") for path in (APP / "services").iterdir() if path.is_dir()
    }

    assert {name for name in services if not name.endswith("__pycache__")} <= set(RULES)


@pytest.mark.parametrize(
    ("module", "code"),
    [
        ("app.api.v1.simulations", "from app.services.faults.scenarios import SCENARIOS"),
        ("app.api.v1.simulations", "from app.services import evaluation"),
        ("app.services.detection.stat", "import app.models.evaluation"),
        ("app.services.detection.service", "from app.services.simulation import runs"),
        ("app.services.simulation.runs", "from app.services.evaluation import repository"),
        ("app.services.faults.injector", "from app.services.evaluation import writer"),
        ("app.services.investigation.service", "from app.services.evaluation import service"),
        ("app.services.benchmarks.service", "from app.models import evaluation"),
        ("app.api.v1.evaluation", "from app.services.evaluation import repository"),
        ("app.services.reports.service", "from app.services.evaluation import repository"),
        ("app.services.dashboard.service", "from app.services.evaluation import service"),
        ("app.api.v1.benchmarks", "from app.services.benchmarks import orchestrator"),
    ],
)
def test_the_checker_catches_forbidden_imports(module: str, code: str) -> None:
    assert _violations(module, _imports(ast.parse(code)))


def test_only_the_repository_reads_the_hidden_tables() -> None:
    readers = set()
    for path in APP.rglob("*.py"):
        imports = _imports(ast.parse(path.read_text(encoding="utf-8")))
        if any(_within(name, HIDDEN_MODELS) for name in imports):
            readers.add(_module_name(path))

    assert readers == {WRITER, f"{EVALUATION}.repository"}


def test_the_writer_only_writes() -> None:
    path = APP / "services" / "evaluation" / "writer.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))

    functions = [node for node in tree.body if isinstance(node, ast.FunctionDef)]
    assert functions
    for function in functions:
        assert function.name.startswith("record_")
        assert isinstance(function.returns, ast.Constant), function.name
        assert function.returns.value is None, function.name
    assert "sqlalchemy.select" not in _imports(tree)
