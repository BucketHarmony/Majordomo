"""Tests for artifact knowledge base store and routes."""

from __future__ import annotations

import asyncio
import subprocess

import pytest
import pytest_asyncio

from majordomo_bus.store.artifact_store import ArtifactStore


# ------------------------------------------------------------------ #
# Fixtures                                                           #
# ------------------------------------------------------------------ #

@pytest.fixture
def git_repo(tmp_path):
    """Create a temporary git repo with artifact structure."""
    # Init git
    subprocess.run(["git", "init"], cwd=str(tmp_path), check=True, capture_output=True)
    subprocess.run(
        ["git", "config", "user.name", "Test"],
        cwd=str(tmp_path), check=True, capture_output=True,
    )
    subprocess.run(
        ["git", "config", "user.email", "test@test.com"],
        cwd=str(tmp_path), check=True, capture_output=True,
    )

    # Create structure
    (tmp_path / "CONVENTIONS.md").write_text("# Conventions\nRead-only file.\n")
    (tmp_path / "_templates").mkdir()
    (tmp_path / "_templates" / "goal.md").write_text("# Goal Template\n")
    (tmp_path / "_meta").mkdir()
    (tmp_path / "_meta" / "index.md").write_text("# Index\n")
    (tmp_path / "projects").mkdir()
    (tmp_path / "projects" / "testproj").mkdir()
    (tmp_path / "projects" / "testproj" / "README.md").write_text("# Test Project\n")
    for subdir in ("goals", "decisions", "open", "assets"):
        d = tmp_path / "projects" / "testproj" / subdir
        d.mkdir()
        (d / ".gitkeep").touch()

    # Commit everything
    subprocess.run(["git", "add", "-A"], cwd=str(tmp_path), check=True, capture_output=True)
    subprocess.run(
        ["git", "commit", "-m", "init"],
        cwd=str(tmp_path), check=True, capture_output=True,
    )

    return tmp_path


@pytest_asyncio.fixture
async def store(git_repo):
    """Create an ArtifactStore backed by the temp git repo."""
    return ArtifactStore(str(git_repo))


# ------------------------------------------------------------------ #
# Store availability                                                 #
# ------------------------------------------------------------------ #

class TestStoreInit:

    def test_available_with_git_repo(self, git_repo):
        s = ArtifactStore(str(git_repo))
        assert s.available is True

    def test_not_available_without_git(self, tmp_path):
        s = ArtifactStore(str(tmp_path))
        assert s.available is False

    def test_not_available_missing_dir(self, tmp_path):
        s = ArtifactStore(str(tmp_path / "nonexistent"))
        assert s.available is False


# ------------------------------------------------------------------ #
# Path validation                                                    #
# ------------------------------------------------------------------ #

class TestPathValidation:

    def test_rejects_traversal(self, store):
        with pytest.raises(ValueError, match="traversal"):
            store._validate_path("../../../etc/passwd")

    def test_rejects_dotgit(self, store):
        with pytest.raises(ValueError, match=".git"):
            store._validate_path(".git/config")

    def test_rejects_dotgit_nested(self, store):
        with pytest.raises(ValueError, match=".git"):
            store._validate_path("projects/.git/HEAD")

    def test_rejects_conventions_write(self, store):
        with pytest.raises(ValueError, match="read-only"):
            store._validate_path("CONVENTIONS.md")

    def test_allows_conventions_read(self, store):
        result = store._validate_path("CONVENTIONS.md", allow_protected=True)
        assert result.name == "CONVENTIONS.md"

    def test_rejects_templates_write(self, store):
        with pytest.raises(ValueError, match="read-only"):
            store._validate_path("_templates/goal.md")

    def test_allows_templates_read(self, store):
        result = store._validate_path("_templates/goal.md", allow_protected=True)
        assert result.name == "goal.md"

    def test_rejects_empty_path(self, store):
        with pytest.raises(ValueError, match="Empty"):
            store._validate_path("")

    def test_normalizes_backslashes(self, store):
        result = store._validate_path("projects\\testproj\\README.md", allow_protected=True)
        assert result.name == "README.md"

    def test_strips_leading_slash(self, store):
        result = store._validate_path("/projects/testproj/README.md", allow_protected=True)
        assert result.name == "README.md"


# ------------------------------------------------------------------ #
# Read                                                               #
# ------------------------------------------------------------------ #

class TestRead:

    @pytest.mark.asyncio
    async def test_read_existing(self, store):
        content = await store.read("CONVENTIONS.md")
        assert "Conventions" in content

    @pytest.mark.asyncio
    async def test_read_missing(self, store):
        with pytest.raises(FileNotFoundError):
            await store.read("nonexistent.md")

    @pytest.mark.asyncio
    async def test_read_project_readme(self, store):
        content = await store.read("projects/testproj/README.md")
        assert "Test Project" in content


# ------------------------------------------------------------------ #
# List                                                               #
# ------------------------------------------------------------------ #

class TestListDir:

    @pytest.mark.asyncio
    async def test_list_root(self, store):
        entries = await store.list_dir()
        names = [e["name"] for e in entries]
        assert "CONVENTIONS.md" in names
        assert "projects" in names
        assert "_templates" in names
        # .git should be excluded
        assert ".git" not in names

    @pytest.mark.asyncio
    async def test_list_subdirectory(self, store):
        entries = await store.list_dir("projects/testproj")
        names = [e["name"] for e in entries]
        assert "README.md" in names
        assert "goals" in names

    @pytest.mark.asyncio
    async def test_list_nonexistent(self, store):
        entries = await store.list_dir("nonexistent")
        assert entries == []


# ------------------------------------------------------------------ #
# Write                                                              #
# ------------------------------------------------------------------ #

class TestWrite:

    @pytest.mark.asyncio
    async def test_write_creates_file(self, store, git_repo):
        result = await store.write(
            "projects/testproj/goals/0001-test-goal.md",
            "# [TEST] Test Goal\n\nContent here.\n",
        )
        assert result["path"] == "projects/testproj/goals/0001-test-goal.md"
        assert result["committed"] is True
        assert result["sha"] is not None

        # Verify file exists
        f = git_repo / "projects" / "testproj" / "goals" / "0001-test-goal.md"
        assert f.is_file()
        assert "[TEST]" in f.read_text()

    @pytest.mark.asyncio
    async def test_write_updates_file(self, store, git_repo):
        await store.write("projects/testproj/goals/update-me.md", "v1\n")
        result = await store.write("projects/testproj/goals/update-me.md", "v2\n")
        assert result["committed"] is True

        f = git_repo / "projects" / "testproj" / "goals" / "update-me.md"
        assert f.read_text() == "v2\n"

    @pytest.mark.asyncio
    async def test_write_creates_parent_dirs(self, store, git_repo):
        result = await store.write(
            "projects/testproj/assets/sub/deep/file.md",
            "# [TEST] Deep file\n",
        )
        assert result["committed"] is True
        assert (git_repo / "projects" / "testproj" / "assets" / "sub" / "deep" / "file.md").is_file()

    @pytest.mark.asyncio
    async def test_write_custom_commit_message(self, store):
        result = await store.write(
            "projects/testproj/open/question.md",
            "# [TEST] Question\n",
            commit_message="Add test question",
        )
        assert result["committed"] is True

    @pytest.mark.asyncio
    async def test_write_rejects_conventions(self, store):
        with pytest.raises(ValueError, match="read-only"):
            await store.write("CONVENTIONS.md", "hacked\n")

    @pytest.mark.asyncio
    async def test_write_rejects_templates(self, store):
        with pytest.raises(ValueError, match="read-only"):
            await store.write("_templates/goal.md", "hacked\n")

    @pytest.mark.asyncio
    async def test_write_rejects_traversal(self, store):
        with pytest.raises(ValueError, match="traversal"):
            await store.write("../../../etc/passwd", "hacked\n")

    @pytest.mark.asyncio
    async def test_write_rejects_dotgit(self, store):
        with pytest.raises(ValueError, match=".git"):
            await store.write(".git/config", "hacked\n")

    @pytest.mark.asyncio
    async def test_write_rejects_oversized_content(self, store):
        big = "x" * (100 * 1024 + 1)
        with pytest.raises(ValueError, match="100KB"):
            await store.write("projects/testproj/goals/big.md", big)


# ------------------------------------------------------------------ #
# Search                                                             #
# ------------------------------------------------------------------ #

class TestSearch:

    @pytest.mark.asyncio
    async def test_search_finds_content(self, store):
        await store.write("projects/testproj/goals/searchable.md", "# [TEST] Searchable Goal\nfindme keyword\n")
        results = await store.search("findme")
        assert len(results) > 0
        paths = [r["path"] for r in results]
        assert any("searchable.md" in p for p in paths)

    @pytest.mark.asyncio
    async def test_search_empty_results(self, store):
        results = await store.search("xyznonexistent999")
        assert results == []

    @pytest.mark.asyncio
    async def test_search_with_prefix(self, store):
        await store.write("projects/testproj/goals/prefixed.md", "# [TEST] Prefixed\nscopedterm\n")
        results = await store.search("scopedterm", prefix="projects/testproj")
        assert len(results) > 0

    @pytest.mark.asyncio
    async def test_search_respects_limit(self, store):
        # Create multiple files with the same keyword
        for i in range(5):
            await store.write(
                f"projects/testproj/goals/multi-{i}.md",
                f"# [TEST] Multi {i}\nlimitkeyword appears here\n",
            )
        results = await store.search("limitkeyword", limit=2)
        assert len(results) <= 2


# ------------------------------------------------------------------ #
# Rebuild index                                                      #
# ------------------------------------------------------------------ #

class TestRebuildIndex:

    @pytest.mark.asyncio
    async def test_rebuild_index(self, store, git_repo):
        await store.write("projects/testproj/goals/0001-indexed.md", "# [TEST] Indexed Goal\n")
        content = await store.rebuild_index()
        assert "testproj" in content
        assert "0001-indexed" in content

        # Verify it was written to disk
        index = git_repo / "_meta" / "index.md"
        assert index.is_file()
        assert "testproj" in index.read_text()


# ------------------------------------------------------------------ #
# Concurrency                                                        #
# ------------------------------------------------------------------ #

class TestConcurrency:

    @pytest.mark.asyncio
    async def test_concurrent_writes(self, store, git_repo):
        """Two concurrent writes should both succeed (serialized by lock)."""
        async def write_file(name: str):
            return await store.write(
                f"projects/testproj/goals/{name}.md",
                f"# [TEST] {name}\n",
            )

        results = await asyncio.gather(
            write_file("concurrent-a"),
            write_file("concurrent-b"),
        )

        # Both should have written files
        assert (git_repo / "projects" / "testproj" / "goals" / "concurrent-a.md").is_file()
        assert (git_repo / "projects" / "testproj" / "goals" / "concurrent-b.md").is_file()

        # At least one should have committed
        committed = [r for r in results if r["committed"]]
        assert len(committed) >= 1


# ------------------------------------------------------------------ #
# Route integration (via ASGI)                                       #
# ------------------------------------------------------------------ #

class TestRoutes:

    @pytest_asyncio.fixture
    async def client(self, git_repo):
        """Create a test client with the artifact store wired in."""
        from httpx import ASGITransport, AsyncClient
        from majordomo_bus.config import Settings
        from majordomo_bus.main import create_app, lifespan

        settings = Settings(
            db_path=str(git_repo / "test.db"),
            artifacts_root=str(git_repo),
            anthropic_api_key="test-key",
        )
        app = create_app(settings)

        async with lifespan(app):
            async with AsyncClient(
                transport=ASGITransport(app=app),
                base_url="http://test",
            ) as client:
                yield client

    @pytest.mark.asyncio
    async def test_list_root(self, client):
        resp = await client.get("/tools/artifacts/list")
        assert resp.status_code == 200
        data = resp.json()
        names = [e["name"] for e in data["entries"]]
        assert "CONVENTIONS.md" in names

    @pytest.mark.asyncio
    async def test_read_file(self, client):
        resp = await client.get("/tools/artifacts/read", params={"path": "CONVENTIONS.md"})
        assert resp.status_code == 200
        assert "Conventions" in resp.json()["content"]

    @pytest.mark.asyncio
    async def test_read_not_found(self, client):
        resp = await client.get("/tools/artifacts/read", params={"path": "nonexistent.md"})
        assert resp.status_code == 404

    @pytest.mark.asyncio
    async def test_write_and_read(self, client):
        # Write
        resp = await client.post("/tools/artifacts/write", json={
            "path": "projects/testproj/open/test-q.md",
            "content": "# [TEST] Question\nWhat?\n",
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data["committed"] is True

        # Read back
        resp = await client.get("/tools/artifacts/read", params={"path": "projects/testproj/open/test-q.md"})
        assert resp.status_code == 200
        assert "[TEST]" in resp.json()["content"]

    @pytest.mark.asyncio
    async def test_write_traversal_rejected(self, client):
        resp = await client.post("/tools/artifacts/write", json={
            "path": "../../../etc/passwd",
            "content": "hacked",
        })
        assert resp.status_code == 400

    @pytest.mark.asyncio
    async def test_write_conventions_rejected(self, client):
        resp = await client.post("/tools/artifacts/write", json={
            "path": "CONVENTIONS.md",
            "content": "hacked",
        })
        assert resp.status_code == 400

    @pytest.mark.asyncio
    async def test_search(self, client):
        # Write something searchable
        await client.post("/tools/artifacts/write", json={
            "path": "projects/testproj/goals/search-test.md",
            "content": "# [TEST] Goal\nuniquekeyword42\n",
        })

        resp = await client.get("/tools/artifacts/search", params={"q": "uniquekeyword42"})
        assert resp.status_code == 200
        data = resp.json()
        assert data["count"] > 0

    @pytest.mark.asyncio
    async def test_index(self, client):
        resp = await client.get("/tools/artifacts/index")
        assert resp.status_code == 200
        assert "content" in resp.json()

    @pytest.mark.asyncio
    async def test_rebuild_index(self, client):
        resp = await client.post("/tools/artifacts/rebuild-index")
        assert resp.status_code == 200
        data = resp.json()
        assert "testproj" in data["content"]
