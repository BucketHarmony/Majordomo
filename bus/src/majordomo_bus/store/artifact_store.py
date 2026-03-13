"""Git-backed artifact knowledge base store."""

from __future__ import annotations

import asyncio
import logging
import os
from pathlib import Path, PurePosixPath

log = logging.getLogger(__name__)

# Paths that are read-only via the API
_PROTECTED_PREFIXES = ("_templates/",)
_PROTECTED_FILES = ("CONVENTIONS.md",)


class ArtifactStore:
    """Read/write/search a git-managed artifact tree.

    All writes auto-commit. Reads are lock-free.
    File I/O uses asyncio.to_thread() so we never block the event loop.
    """

    def __init__(self, root: str) -> None:
        self.root = Path(root).resolve()
        self.available = self.root.is_dir() and (self.root / ".git").is_dir()
        self._write_lock = asyncio.Lock()

        if self.available:
            log.info("ArtifactStore ready at %s", self.root)
        else:
            log.warning("ArtifactStore not available — %s missing or not a git repo", self.root)

    # ------------------------------------------------------------------ #
    # Path validation — the security gate                                #
    # ------------------------------------------------------------------ #

    def _validate_path(self, path: str, *, allow_protected: bool = False) -> Path:
        """Normalize and validate a relative path.

        Raises ValueError for any path that escapes the root, touches
        .git/, or writes to protected files/directories.
        """
        # Normalize separators and strip leading slash
        normalized = path.replace("\\", "/").lstrip("/")

        if not normalized:
            raise ValueError("Empty path")

        # Reject obvious traversal
        if ".." in normalized.split("/"):
            raise ValueError("Path traversal not allowed")

        # Reject .git access
        parts = PurePosixPath(normalized).parts
        if any(p == ".git" for p in parts):
            raise ValueError(".git access not allowed")

        resolved = (self.root / normalized).resolve()

        # Must stay inside root
        try:
            resolved.relative_to(self.root)
        except ValueError:
            raise ValueError("Path escapes artifact root")

        # Protected file check (writes only)
        if not allow_protected:
            if normalized in _PROTECTED_FILES:
                raise ValueError(f"'{normalized}' is read-only")
            for prefix in _PROTECTED_PREFIXES:
                if normalized.startswith(prefix):
                    raise ValueError(f"'{prefix}' is read-only")

        return resolved

    # ------------------------------------------------------------------ #
    # Git helpers                                                        #
    # ------------------------------------------------------------------ #

    async def _run_git(self, *args: str) -> tuple[int, str, str]:
        """Run a git command in the artifact root. Returns (returncode, stdout, stderr)."""
        proc = await asyncio.create_subprocess_exec(
            "git", *args,
            cwd=str(self.root),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await proc.communicate()
        return proc.returncode, stdout.decode(errors="replace"), stderr.decode(errors="replace")

    async def _git_commit(self, rel_path: str, message: str) -> str | None:
        """Stage a file and commit. Returns the commit SHA or None on failure."""
        rc, _, err = await self._run_git("add", rel_path)
        if rc != 0:
            log.error("git add failed for %s: %s", rel_path, err)
            return None

        # Build project-prefixed commit message
        parts = PurePosixPath(rel_path).parts
        prefix = parts[1] if len(parts) > 1 and parts[0] == "projects" else "system"
        full_message = f"[{prefix}] {message}"

        rc, _, err = await self._run_git("commit", "-m", full_message)
        if rc != 0:
            # "nothing to commit" is not an error
            if "nothing to commit" in err or "nothing added to commit" in err:
                return None
            log.error("git commit failed: %s", err)
            return None

        rc, stdout, _ = await self._run_git("rev-parse", "HEAD")
        return stdout.strip() if rc == 0 else None

    # ------------------------------------------------------------------ #
    # Public API                                                         #
    # ------------------------------------------------------------------ #

    async def read(self, path: str) -> str:
        """Read a file. Raises FileNotFoundError if missing."""
        resolved = self._validate_path(path, allow_protected=True)

        def _read() -> str:
            if not resolved.is_file():
                raise FileNotFoundError(f"Not found: {path}")
            return resolved.read_text(encoding="utf-8")

        return await asyncio.to_thread(_read)

    async def list_dir(self, prefix: str = "") -> list[dict]:
        """List directory contents. Returns [{name, type, path}, ...]."""
        if prefix:
            resolved = self._validate_path(prefix, allow_protected=True)
        else:
            resolved = self.root

        def _list() -> list[dict]:
            if not resolved.is_dir():
                return []
            entries = []
            for item in sorted(resolved.iterdir()):
                name = item.name
                if name.startswith("."):
                    continue  # skip .git, .gitkeep
                rel = item.relative_to(self.root).as_posix()
                entries.append({
                    "name": name,
                    "type": "directory" if item.is_dir() else "file",
                    "path": rel,
                })
            return entries

        return await asyncio.to_thread(_list)

    async def write(self, path: str, content: str, commit_message: str | None = None) -> dict:
        """Write a file and auto-commit. Returns {path, committed, sha}."""
        resolved = self._validate_path(path)

        # Content size limit: 100KB
        if len(content.encode("utf-8")) > 100 * 1024:
            raise ValueError("Content exceeds 100KB limit")

        rel_path = resolved.relative_to(self.root).as_posix()
        msg = commit_message or f"Update {rel_path}"

        async with self._write_lock:
            def _write() -> None:
                resolved.parent.mkdir(parents=True, exist_ok=True)
                resolved.write_text(content, encoding="utf-8")

            await asyncio.to_thread(_write)
            sha = await self._git_commit(rel_path, msg)

        return {
            "path": rel_path,
            "committed": sha is not None,
            "sha": sha,
        }

    async def search(self, query: str, prefix: str = "", limit: int = 50) -> list[dict]:
        """Search file contents using git grep. Returns [{path, line, match_line}, ...]."""
        args = ["grep", "-n", "-i", "--max-count", "5", query]
        if prefix:
            # Validate prefix to prevent injection
            self._validate_path(prefix, allow_protected=True)
            args.append("--")
            args.append(prefix)

        rc, stdout, _ = await self._run_git(*args)
        if rc != 0:
            return []  # rc=1 means no matches

        results = []
        for line in stdout.strip().splitlines():
            if not line:
                continue
            # Format: path:line_number:matched_text
            parts = line.split(":", 2)
            if len(parts) < 3:
                continue
            results.append({
                "path": parts[0],
                "line": int(parts[1]),
                "match_line": parts[2],
            })
            if len(results) >= limit:
                break

        return results

    async def rebuild_index(self) -> str:
        """Walk the tree, parse frontmatter, regenerate _meta/index.md."""
        def _build() -> str:
            lines = [
                "# Artifact Index\n",
                "_Auto-generated. Do not edit manually. Use `POST /tools/artifacts/rebuild-index` to regenerate._\n",
            ]

            projects_dir = self.root / "projects"
            if not projects_dir.is_dir():
                return "\n".join(lines)

            for project in sorted(projects_dir.iterdir()):
                if not project.is_dir() or project.name.startswith("."):
                    continue

                lines.append(f"\n## {project.name}\n")

                readme = project / "README.md"
                if readme.is_file():
                    lines.append(f"- [README](projects/{project.name}/README.md)")

                # Scan subdirectories for artifacts
                for subdir in ("goals", "decisions", "open", "assets"):
                    sub_path = project / subdir
                    if not sub_path.is_dir():
                        continue
                    files = sorted(
                        f for f in sub_path.iterdir()
                        if f.is_file() and f.suffix == ".md" and f.name != ".gitkeep"
                    )
                    if files:
                        lines.append(f"\n### {subdir.title()}\n")
                        for f in files:
                            rel = f.relative_to(self.root).as_posix()
                            lines.append(f"- [{f.stem}]({rel})")

            return "\n".join(lines) + "\n"

        content = await asyncio.to_thread(_build)

        # Write the index file (bypasses protected check since this is internal)
        index_path = self.root / "_meta" / "index.md"

        async with self._write_lock:
            def _write_index() -> None:
                index_path.parent.mkdir(parents=True, exist_ok=True)
                index_path.write_text(content, encoding="utf-8")

            await asyncio.to_thread(_write_index)
            sha = await self._git_commit("_meta/index.md", "Rebuild artifact index")

        return content
