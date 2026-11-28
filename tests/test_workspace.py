import pytest

from forge.workspace import WorkspaceError, safe_path


@pytest.mark.parametrize("bad", [
    "../escape.py", "/etc/passwd", ".git/config", ".github/workflows/ci.yml", "sub/.env", "..\\win.py", "",
])
def test_safe_path_refuses(tmp_path, bad):
    with pytest.raises(WorkspaceError):
        safe_path(tmp_path, bad)


def test_safe_path_allows_normal_files(tmp_path):
    assert safe_path(tmp_path, "src/pkg/mod.py") == (tmp_path / "src/pkg/mod.py").resolve()
