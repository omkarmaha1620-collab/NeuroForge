import json
from types import SimpleNamespace

import httpx
import pytest

from app import db as m
from app.agents import provider
from app.config import settings
from app.services import files, runner
from app.workflows.engine import Cancelled, Workflow, queue


@pytest.fixture
def workflow(client, monkeypatch):
    monkeypatch.setattr(settings, "syntax_repairs", 2)
    with m.Session() as db:
        user = m.User(email="repair@example.test", guest=False)
        db.add(user)
        db.flush()
        project = m.Project(
            owner=user.id,
            name="Even odd",
            kind="script",
            description="Return whether a number is even.",
        )
        db.add(project)
        db.flush()
        run = queue(db, project, "generate", project.description, "model")
        db.expire_all()
        yield Workflow(db, run)


@pytest.mark.parametrize(
    "source",
    [
        "def is_even(n):\nreturn n % 2 == 0\n",
        "def is_even(n):\n    return 'unfinished\n",
        "def is_even(n):\n    pass\n",
        "",
    ],
)
def test_invalid_candidates_are_repaired_before_save(workflow, monkeypatch, source):
    calls = []

    def model(role, schema, **context):
        calls.append(context)
        return provider.SourceFile(source="def is_even(n):\n    return n % 2 == 0\n")

    monkeypatch.setattr(workflow, "model", model)
    result = workflow.apply_with_syntax_repair(
        {}, provider.Patch(explanation="Initial candidate", files={"main.py": source}), "code"
    )
    assert "return n % 2" in result["main.py"]
    assert calls[0]["invalid_source"] == source
    assert files.sources(workflow.db, workflow.project.id) == {}
    assert workflow.run.attempts == 0
    history = workflow.db.query(m.DebuggingHistory).one()
    assert history.outcome == "validated"


def test_exhausted_syntax_budget(workflow, monkeypatch):
    calls = []

    def model(*args, **kwargs):
        calls.append(kwargs)
        if args[1] is provider.LineRepair:
            return provider.LineRepair(replacement="def broken(:")
        return provider.SourceFile(source="def broken(:")

    monkeypatch.setattr(workflow, "model", model)
    with pytest.raises(ValueError, match="Syntax repair limit"):
        workflow.apply_with_syntax_repair(
            {}, provider.Patch(explanation="Candidate", files={"main.py": "def broken(:"}), "code"
        )
    assert len(calls) == 2
    assert not files.sources(workflow.db, workflow.project.id)


def test_invalid_new_tests_and_existing_test_protection(workflow, monkeypatch):
    original = {"main.py": "def is_even(n):\n    return n % 2 == 0\n"}
    monkeypatch.setattr(
        workflow,
        "model",
        lambda *a, **k: provider.SourceFile(
            source="from main import is_even\ndef test_even():\n    assert is_even(4)\n"
        ),
    )
    tree = workflow.apply_with_syntax_repair(
        original,
        provider.Patch(
            explanation="New test", files={"tests/test_even.py": "def test_even():\nassert True"}
        ),
        "tests",
    )
    with pytest.raises(ValueError, match="acceptance tests"):
        workflow.apply_with_syntax_repair(
            tree,
            provider.Patch(
                explanation="Attempt change", files={"tests/test_even.py": "assert True"}
            ),
            "repair",
        )


def test_cancellation_before_model_repair(workflow, monkeypatch):
    monkeypatch.setattr(workflow, "cancelled", lambda: True)
    with pytest.raises(Cancelled):
        workflow.apply_with_syntax_repair(
            {}, provider.Patch(explanation="Candidate", files={"main.py": "def bad(:"}), "code"
        )


@pytest.mark.parametrize(
    "mode,expected",
    [
        ("malformed", "invalid JSON"),
        ("truncated", "truncated"),
        ("timeout", "timed out"),
    ],
)
def test_provider_failure_classification(monkeypatch, mode, expected):
    monkeypatch.setattr(settings, "allow_local_model", True)
    monkeypatch.setattr(settings, "model_retries", 0)

    def post(url, **kwargs):
        if mode == "timeout":
            raise httpx.ReadTimeout("timeout")
        body = {
            "choices": [
                {
                    "finish_reason": "length" if mode == "truncated" else "stop",
                    "message": {"content": "not json"},
                }
            ],
            "usage": {"total_tokens": 10},
        }
        return httpx.Response(200, request=httpx.Request("POST", url), json=body)

    monkeypatch.setattr(httpx, "post", post)
    with pytest.raises(ValueError, match=expected):
        provider.complete(
            provider.SourceFile,
            "coding",
            {},
            SimpleNamespace(tokens=0),
            SimpleNamespace(commit=lambda: None),
        )


def test_newline_and_indentation_roundtrip(monkeypatch):
    source = 'def text():\n    return """first\nsecond"""\n'
    monkeypatch.setattr(settings, "allow_local_model", True)

    def post(url, **kwargs):
        return httpx.Response(
            200,
            request=httpx.Request("POST", url),
            json={
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {"content": json.dumps({"source": source})},
                    }
                ],
                "usage": {"total_tokens": 20},
            },
        )

    monkeypatch.setattr(httpx, "post", post)
    value = provider.complete(
        provider.SourceFile,
        "coding",
        {},
        SimpleNamespace(tokens=0),
        SimpleNamespace(commit=lambda: None),
    )
    assert value.source == source


def test_runtime_failure_does_not_mark_passing_tests_failed(workflow, monkeypatch):
    outputs = iter(
        [
            {"output": "IndexError: list index out of range", "exit_code": 1, "elapsed_ms": 1},
            {"output": "5 passed in 0.01s", "exit_code": 0, "elapsed_ms": 1},
        ]
    )
    monkeypatch.setattr(runner, "execute", lambda *a, **k: next(outputs))
    monkeypatch.setattr(
        runner,
        "parse_tests",
        lambda text: {"passed": 5, "failed": 0, "coverage": None, "cases": []},
    )
    workflow.step("Execution")
    workflow.step("Testing")
    tasks = {task.role: task.status for task in workflow.db.query(m.AgentTask).all()}
    assert tasks["Execution"] == "failed"
    assert tasks["Testing"] == "completed"
    assert workflow.failed


def test_runtime_repair_preserves_acceptance_tests(workflow, monkeypatch):
    original = {
        "main.py": "def add(a, b):\n    return a - b\n",
        "tests/test_add.py": "from main import add\ndef test_add():\n    assert add(2, 3) == 5\n",
    }
    workflow.persist(original, "Seed failing implementation")
    workflow.trace = "AssertionError: -1 != 5"
    workflow.failed = True
    monkeypatch.setattr(
        workflow,
        "model",
        lambda *a, **k: provider.Patch(
            explanation="Correct addition", files={"main.py": "def add(a, b):\n    return a + b\n"}
        ),
    )
    workflow.debug()
    assert workflow.tree["tests/test_add.py"] == original["tests/test_add.py"]
    assert workflow.run.attempts == 1
    assert not workflow.failed


def test_transient_provider_retry_is_bounded(monkeypatch):
    monkeypatch.setattr(settings, "allow_local_model", True)
    monkeypatch.setattr(settings, "model_retries", 1)
    monkeypatch.setattr(provider.time, "sleep", lambda _: None)
    calls = []

    def post(url, **kwargs):
        calls.append(url)
        return httpx.Response(503, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", post)
    with pytest.raises(ValueError, match="HTTP 503"):
        provider.complete(
            provider.SourceFile,
            "coding",
            {},
            SimpleNamespace(tokens=0),
            SimpleNamespace(commit=lambda: None),
        )
    assert len(calls) == 2


def test_full_generation_with_mocked_model_and_real_sandbox(workflow, monkeypatch):
    import os

    if os.getenv("NF_REAL_RUNNER") != "1":
        pytest.skip("Set NF_REAL_RUNNER=1 with the trusted Docker image.")
    monkeypatch.setattr(settings, "runner_enabled", True)
    monkeypatch.setattr(settings, "run_timeout", 45)
    implementation = "def is_even(n):\n    return n % 2 == 0\n\nif __name__ == '__main__':\n    print(is_even(4), is_even(7))\n"
    tests = "from main import is_even\ndef test_even():\n    assert is_even(4) is True\ndef test_odd():\n    assert is_even(7) is False\ndef test_zero_negative():\n    assert is_even(0) and is_even(-2) and not is_even(-3)\n"

    def model(role, schema, **context):
        if schema is provider.Design:
            return provider.Design(
                requirements=["Check even numbers"],
                constraints=[],
                missing=[],
                acceptance=["4 true", "7 false"],
                tasks=["Implement", "Test"],
                architecture="Python function",
            )
        if schema is provider.FilePlan:
            return provider.FilePlan(
                files=[
                    provider.PlannedFile(path="tests/test_even.py", purpose="Acceptance tests"),
                    provider.PlannedFile(path="main.py", purpose="Even check"),
                ]
            )
        if context["filename"].startswith("tests/"):
            assert schema is provider.TestModule
            assert context["implemented"]["main.py"] == implementation
        return provider.SourceFile(
            source="main.py\n\n"
            + (tests if context["filename"].startswith("tests/") else implementation)
        )

    monkeypatch.setattr(workflow, "model", model)
    status, _ = workflow.orchestrate()
    assert status == "completed"
    assert "README.md" in workflow.tree
    logs = workflow.db.query(m.ExecutionLog).all()
    assert any("True False" in log.output and log.exit_code == 0 for log in logs)
    result = workflow.db.query(m.TestResult).one()
    assert result.passed == 3 and result.failed == 0
    assert files.unpack(files.archive(workflow.tree))[0] == workflow.tree


def test_empty_dependency_file_is_allowed_but_empty_python_is_rejected():
    source = provider.SourceFile(source="")
    patch = provider.Patch(
        explanation="No dependencies required", files={"requirements.txt": source.source}
    )
    assert provider.apply({}, patch, "code") == {"requirements.txt": ""}
    with pytest.raises(provider.SourceValidationError, match="Empty Python"):
        provider.apply(
            {},
            provider.Patch(explanation="Invalid empty code", files={"main.py": source.source}),
            "code",
        )


@pytest.mark.parametrize(
    "wrapper",
    [
        "main.py\n\n{code}",
        "tests/test_main.py\n{code}",
        "File: main.py\n```python\n{code}```\n",
        "```python\nmain.py\n{code}```\n",
    ],
)
def test_generated_filename_headers_are_removed_before_acceptance(wrapper):
    code = "from main import is_even\ndef test_even():\n    assert is_even(4)\n"
    result = provider.apply(
        {},
        provider.Patch(
            explanation="Generated tests", files={"tests/test_main.py": wrapper.format(code=code)}
        ),
        "tests",
    )
    assert result["tests/test_main.py"] == code


def test_source_unwrapping_preserves_real_source_and_protected_tests():
    source = '"""main.py\n```python\n"""\nmain = object()\nmain.py\n'
    assert provider.unwrap_python_source(source) == source
    assert provider.unwrap_python_source("import main\nmain.py\n") == "import main\nmain.py\n"
    original = {"tests/test_main.py": "main.py\nassert True\n"}
    with pytest.raises(ValueError, match="acceptance tests"):
        provider.apply(
            original,
            provider.Patch(
                explanation="Remove a label", files={"tests/test_main.py": "assert True\n"}
            ),
            "repair",
        )


def test_wrapped_unchanged_repair_is_not_a_new_revision():
    with pytest.raises(ValueError, match="No validated changes"):
        provider.apply(
            {"main.py": "print(1)\n"},
            provider.Patch(explanation="Repeated source", files={"main.py": "main.py\nprint(1)\n"}),
            "repair",
        )


@pytest.mark.parametrize(
    "source",
    ['import uvicorn\nuvicorn.run("main:app")\n', "from fastapi import FastAPI\napp = FastAPI()\n"],
)
def test_script_rejects_web_framework_before_saving(source):
    with pytest.raises(provider.SourceValidationError, match="ordinary functions"):
        provider.apply(
            {},
            provider.Patch(explanation="Wrong framework", files={"main.py": source}),
            "code",
            kind="script",
        )


@pytest.mark.parametrize(
    "source",
    [
        "def check_even():\n    assert True\n",
        'if __name__ == "__main__":\n    def test_even():\n        assert True\n',
    ],
)
def test_new_tests_require_discoverable_functions(source):
    with pytest.raises(provider.SourceValidationError, match="No discoverable tests"):
        provider.apply(
            {},
            provider.Patch(explanation="Uncollectable tests", files={"tests/test_main.py": source}),
            "tests",
        )


def test_prime_assertion_recovery(workflow, monkeypatch):
    code = "def is_prime(n):\n    return n > 1 and all(n % i for i in range(2, n))\n"

    def model(role, schema, **context):
        assert schema is provider.FunctionChecks
        return schema(assertions=["assert is_prime(7)", "not is_prime(10)", "is_prime(1) == False"])

    monkeypatch.setattr(workflow, "model", model)
    tree = workflow.apply_with_syntax_repair(
        {"main.py": code},
        provider.Patch(
            explanation="Generated tests",
            files={"tests/test_is_prime.py": "from main import is_prime\nprint(is_prime(7))"},
        ),
        "tests",
    )
    assert tree["tests/test_is_prime.py"].count("def test_case_") == 3
    import os

    if os.getenv("NF_REAL_RUNNER") == "1":
        monkeypatch.setattr(settings, "runner_enabled", True)
        monkeypatch.setattr(settings, "run_timeout", 45)
        for implementation, expected in [(code, 0), ("def is_prime(n):\n    return True\n", 1)]:
            result = runner.execute(tree | {"main.py": implementation}, "test")
            assert result["exit_code"] == expected, result


@pytest.mark.parametrize("line", ["True", "assert unrelated(4)", "assert f(4)\nprint(5)"])
def test_bad_assertions_rejected(line):
    with pytest.raises(ValueError):
        provider.FunctionChecks(assertions=[line]).module("def f(n): return n")


def test_compact_repair_preserves_failure_and_source(monkeypatch):
    monkeypatch.setattr(settings, "allow_local_model", True)
    monkeypatch.setattr(settings, "model_context_tokens", 4096)
    monkeypatch.setattr(settings, "token_limit", 40000)

    def post(url, **kwargs):
        request = kwargs["json"]
        contents = request["messages"][1]["content"]
        assert contents.count("def is_prime") == 1
        assert "launch failure" in contents and "assertion failed" in contents
        assert request["max_tokens"] >= 256
        return httpx.Response(
            200,
            request=httpx.Request("POST", url),
            json={"choices": [{"message": {"content": '{"source":"ok"}'}}]},
        )

    monkeypatch.setattr(httpx, "post", post)
    main = "def is_prime(n): return True"
    context = {
        "source": {"main.py": main, "README.md": "x" * 2400},
        "entrypoint": main,
        "traceback": "launch failure" + "x" * 2900 + "assertion failed",
    }
    provider.complete(
        provider.SourceFile,
        "repair",
        context,
        SimpleNamespace(tokens=5000),
        SimpleNamespace(commit=lambda: None),
    )
    assert len(context["source"]) == 2
    with pytest.raises(ValueError, match="TOKEN_LIMIT"):
        provider.complete(
            provider.SourceFile, "repair", context, SimpleNamespace(tokens=39999), None
        )
    with pytest.raises(ValueError, match="MODEL_CONTEXT_TOKENS"):
        provider.complete(
            provider.SourceFile,
            "repair",
            {"entrypoint": "x" * 5000},
            SimpleNamespace(tokens=0),
            None,
        )


def test_incomplete_conditional_repaired_in_place(workflow, monkeypatch):
    source = "\n" * 27 + "def label(n):\n    return 'yes' if n\n\nprint(label(1))\n"

    def model(role, schema, **context):
        assert schema is provider.LineRepair
        assert context["failing_statement"].strip() == "return 'yes' if n"
        return schema(replacement="if n:\n    return 'yes'\nreturn 'no'")

    monkeypatch.setattr(workflow, "model", model)
    tree = workflow.apply_with_syntax_repair(
        {}, provider.Patch(explanation="Generate label", files={"main.py": source}), "code"
    )
    assert tree["main.py"] == source.replace(
        "return 'yes' if n", "if n:\n        return 'yes'\n    return 'no'"
    )


def test_exception_contract_and_wrong_implementations(monkeypatch):
    import os

    code = "def divide(a,b):\n    if b == 0: raise ValueError('Cannot divide by zero')\n    return a/b\n"
    checks = provider.FunctionChecks(
        assertions=["divide(8,2) == 4", "divide(3,0) == None", "divide(4,0)"],
        raises=[{"call": "divide(2, 0)", "exception": "ValueError"}],
    )
    source = checks.module(code, "Division by zero must raise ValueError.").source
    assert source.count("with pytest.raises(ValueError)") == 3
    assert "assert divide(3, 0) == None" in checks.module(code).source
    if os.getenv("NF_REAL_RUNNER") == "1":
        monkeypatch.setattr(settings, "runner_enabled", True)
        monkeypatch.setattr(settings, "run_timeout", 45)
        for replacement, expected in [
            ("raise ValueError()", 0),
            ("return None", 1),
            ("raise ZeroDivisionError()", 1),
        ]:
            result = runner.execute(
                {
                    "main.py": code.replace(
                        "raise ValueError('Cannot divide by zero')", replacement
                    ),
                    "tests/test_math.py": source,
                },
                "test",
            )
            assert result["exit_code"] == expected, result
            assert runner.parse_tests(result["output"])["passed"] == (4 if expected == 0 else 1)


def test_bad_assertions_switch_to_literal_examples(workflow, monkeypatch):
    import os

    def model(role, schema, **context):
        if schema is provider.FunctionChecks:
            return schema(assertions=["assert main.divide(8,2) == 4"])
        assert schema is provider.ArithmeticCases
        return schema(
            cases=[
                {"function": "divide", "arguments": [8, 2], "expected": 4},
                {"function": "divide", "arguments": ["1", "0"], "expected": "ValueError"},
            ]
        )

    monkeypatch.setattr(workflow, "model", model)
    tree = workflow.apply_with_syntax_repair(
        {"main.py": "def divide(a,b):\n    if b == 0: raise ValueError()\n    return a/b\n"},
        provider.Patch(
            explanation="New tests", files={"tests/test_main.py": "print('missing tests')"}
        ),
        "tests",
    )
    assert "pytest.raises(ValueError)" in tree["tests/test_main.py"]
    if os.getenv("NF_REAL_RUNNER") == "1":
        monkeypatch.setattr(settings, "runner_enabled", True)
        monkeypatch.setattr(settings, "run_timeout", 60)
        result = runner.execute(tree, "test")
        assert result["exit_code"] == 0 and runner.parse_tests(result["output"])["passed"] == 2


def test_native_example_values():
    source = provider.ExampleCases(
        cases=[
            {"function": "echo", "arguments": ["word"], "expected": "word"},
            {"function": "echo", "arguments": [False], "expected": False},
        ]
    ).module("def echo(x): return x", "")
    assert "echo('word') == 'word'" in source.source
    assert "echo(False) == False" in source.source


def test_arithmetic_examples():
    case = dict(function="divide", arguments=[-5, 2], expected=-2.5)
    source = provider.ArithmeticCases(cases=[case]).module("def divide(a,b): return a/b", "")
    assert "divide(-5, 2) == -2.5" in source.source
    for bad in ("a/b", "1+2", "NaN"):
        with pytest.raises(ValueError):
            provider.ArithmeticCases(cases=[dict(case, expected=bad)])
