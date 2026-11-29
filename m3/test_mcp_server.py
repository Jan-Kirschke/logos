from m3 import mcp_server
from orchestrator.context_workspace import ContextWorkspace, WorkspaceStore


def test_mcp_context_report_returns_a_stored_snapshot(tmp_path, monkeypatch):
    workspace = ContextWorkspace(id="mcp_context", question="Question", kg_version="kg_v1")
    saved = WorkspaceStore(tmp_path).save(workspace)
    monkeypatch.setattr(
        "orchestrator.context_workspace.default_workspace_dir", lambda: tmp_path
    )

    result = mcp_server.context_workspace_report(workspace.id, saved.fingerprint)

    assert result["context_id"] == workspace.id
    assert result["fingerprint"] == saved.fingerprint
