import pytest

from agent_core.mvp import validate_sandbox_root


def test_valid_sandbox(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()

    root = workspace / "sandbox"
    validated = validate_sandbox_root(root, workspace)

    assert validated == root.resolve()
    assert not root.exists()


def test_reject_parent_traversal(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()

    with pytest.raises(ValueError, match="escapes workspace"):
        validate_sandbox_root(workspace / ".." / "outside", workspace)

    assert not (tmp_path / "outside").exists()


def test_reject_absolute_outside_path(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()

    with pytest.raises(ValueError, match="escapes workspace"):
        validate_sandbox_root(tmp_path / "outside", workspace)


def test_reject_workspace_itself(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()

    with pytest.raises(ValueError, match="subdirectory"):
        validate_sandbox_root(workspace, workspace)


def test_reject_existing_file(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    target = workspace / "not-a-directory"
    target.write_text("data", encoding="utf-8")

    with pytest.raises(ValueError, match="must be a directory"):
        validate_sandbox_root(target, workspace)


def test_reject_symlink_root(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()

    link = workspace / "link"
    try:
        link.symlink_to(outside, target_is_directory=True)
    except OSError, NotImplementedError:
        pytest.skip("Symlinks unavailable in this environment")

    with pytest.raises(ValueError):
        validate_sandbox_root(link, workspace)


def test_reject_symlink_parent(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()

    link = workspace / "linked-parent"
    try:
        link.symlink_to(outside, target_is_directory=True)
    except OSError, NotImplementedError:
        pytest.skip("Symlinks unavailable in this environment")

    with pytest.raises(ValueError):
        validate_sandbox_root(link / "sandbox", workspace)
