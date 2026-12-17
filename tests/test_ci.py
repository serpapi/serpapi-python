import os
from pathlib import Path
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = sorted(path.relative_to(ROOT).as_posix() for path in ROOT.glob("tests/example_search_*_test.py"))


def collect_tests(*args, **keys):
    env = os.environ.copy()
    env.pop("API_KEY", None)
    env.pop("SERPAPI_KEY", None)
    env.update(keys)
    return subprocess.run(
        [sys.executable, "-m", "pytest", "--collect-only", "--strict-markers", "-q", *args],
        cwd=ROOT, env=env, capture_output=True, text=True,
    )


def collected_nodes(*args, **keys):
    result = collect_tests(*args, **keys)
    assert result.returncode == 0, result.stdout + result.stderr
    return {line for line in result.stdout.splitlines() if "::" in line}


def test_offline_selection_excludes_real_requests():
    assert EXAMPLES
    offline = collected_nodes(
        "-m", "not live", "tests/test_integration.py", "tests/test_extract.py",
        "tests/test_docs_examples.py", *EXAMPLES,
    )
    assert {node.partition("[")[0] for node in offline} == {
        "tests/test_integration.py::test_basic_import",
        "tests/test_integration.py::test_entrypoints",
        "tests/test_extract.py::test_extract_forwards_params_without_mutating_input",
        "tests/test_extract.py::test_extract_separates_api_and_http_timeouts",
        "tests/test_extract.py::test_module_extract_uses_request_key",
        "tests/test_docs_examples.py::test_documentation_python_blocks_compile",
    }


def test_live_sdk_selection():
    live = collected_nodes(
        "tests", "--ignore-glob=tests/test_docs_*.py", "-m", "live",
        "--require-api-key", API_KEY="collection-only",
    )
    files = {node.split("::")[0] for node in live}
    assert {"tests/test_integration.py", "tests/test_extract.py", *EXAMPLES} <= files
    assert "tests/test_docs_examples.py" not in files


@pytest.mark.parametrize("keys", [
    {},
    {"API_KEY": ""},
    {"API_KEY": "  "},
    {"SERPAPI_KEY": "docs-only"},
])
def test_live_sdk_gate_requires_api_key(keys):
    result = collect_tests("--require-api-key", "-m", "live", "tests/test_integration.py", **keys)
    assert result.returncode == pytest.ExitCode.USAGE_ERROR
    assert "Live SDK checks require API_KEY" in result.stderr
