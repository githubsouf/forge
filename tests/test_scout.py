from forge.agents.scout import Scout


def kinds(findings):
    return {f.kind for f in findings}


def test_scout_flags_missing_hygiene_and_todos(git_repo):
    findings = Scout().scan("demo", git_repo)
    assert {"missing-readme", "missing-license", "missing-ci", "missing-tests", "todo"} <= kinds(findings)
    todo = next(f for f in findings if f.kind == "todo")
    assert todo.files == ["calc.py"]
    assert "calc.py:2" in todo.title


def test_todo_in_strings_is_ignored(tmp_path):
    # Regression: dogfooding FORGE on itself flagged TODOs inside string literals and regexes.
    (tmp_path / "a.py").write_text('PATTERN = r"\\b(TODO|FIXME)"\nDOC = "a TODO in a string"\nx = 1  # TODO: real one\n')
    (tmp_path / "b.js").write_text('const s = "TODO not me";\n// FIXME: me\n')
    todos = [f for f in Scout().scan("r", tmp_path) if f.kind == "todo"]
    assert sorted(f.title for f in todos) == ["Resolve FIXME in b.js:2", "Resolve TODO in a.py:3"]


def test_scout_is_quiet_on_a_healthy_repo(tmp_path):
    (tmp_path / "README.md").write_text("# x")
    (tmp_path / "LICENSE").write_text("MIT")
    (tmp_path / ".github/workflows").mkdir(parents=True)
    (tmp_path / ".github/workflows/ci.yml").write_text("on: push")
    (tmp_path / "app.py").write_text("x = 1\n")
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests/test_app.py").write_text("def test(): pass\n")
    assert Scout().scan("ok", tmp_path) == []


def test_scout_flags_long_functions_and_skips_vendor_dirs(tmp_path):
    body = "\n".join(f"    x{i} = {i}" for i in range(90))
    (tmp_path / "big.py").write_text(f"def huge():\n{body}\n")
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules/lib.js").write_text("// TODO ignored\n")
    findings = Scout().scan("r", tmp_path)
    assert any(f.kind == "long-function" and "huge" in f.title for f in findings)
    assert not any("node_modules" in f.title for f in findings)
