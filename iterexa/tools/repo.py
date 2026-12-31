import hashlib
import re
from pathlib import Path


class RepositoryTools:
    def __init__(self, root: str):
        self.root = Path(root).resolve()

    def resolve(self, relative_path: str) -> Path:
        path = (self.root / relative_path).resolve()
        if self.root not in path.parents and path != self.root:
            raise ValueError("repository path escape")
        return path

    def read(self, relative_path: str, start_line: int = 1, line_count: int = 200) -> dict:
        path = self.resolve(relative_path)
        if not path.is_file():
            return {"status": "error", "message": "file not found"}
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        start = max(start_line - 1, 0)
        selected = lines[start:start + max(line_count, 0)]
        return {"status": "ok", "path": relative_path, "lines": selected}

    def list_tree(self, depth: int = 4, max_results: int = 500) -> dict:
        results: list[str] = []
        for path in sorted(self.root.rglob("*")):
            relative = path.relative_to(self.root).as_posix()
            if not relative:
                continue
            if relative.count("/") >= max(depth, 0):
                continue
            if path.is_dir():
                results.append(f"{relative}/")
            else:
                results.append(relative)
            if len(results) >= max_results:
                break
        return {"status": "ok", "paths": results}

    def search(self, query: str, is_regexp: bool = False, max_results: int = 100) -> dict:
        matches: list[dict] = []
        pattern = re.compile(query) if is_regexp else None

        for path in sorted(self.root.rglob("*")):
            if not path.is_file():
                continue
            relative = path.relative_to(self.root).as_posix()
            try:
                lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
            except OSError:
                continue

            for index, line in enumerate(lines, start=1):
                found = bool(pattern.search(line)) if pattern else query.lower() in line.lower()
                if not found:
                    continue
                matches.append({"path": relative, "line": index, "text": line})
                if len(matches) >= max_results:
                    return {"status": "ok", "matches": matches}

        return {"status": "ok", "matches": matches}

    def apply_patch(
        self,
        relative_path: str,
        old_text: str,
        new_text: str,
        expected_sha256: str | None = None,
    ) -> dict:
        path = self.resolve(relative_path)
        if not path.is_file():
            return {"status": "error", "message": "file not found"}

        content = path.read_text(encoding="utf-8", errors="replace")
        current_sha = hashlib.sha256(content.encode("utf-8")).hexdigest()
        if expected_sha256 and current_sha != expected_sha256:
            return {
                "status": "error",
                "message": "file hash precondition failed",
                "current_sha256": current_sha,
            }

        occurrences = content.count(old_text)
        if occurrences != 1:
            return {"status": "error", "message": "old_text must appear exactly once"}

        updated = content.replace(old_text, new_text, 1)
        path.write_text(updated, encoding="utf-8")
        updated_sha = hashlib.sha256(updated.encode("utf-8")).hexdigest()
        return {"status": "ok", "path": relative_path, "previous_sha256": current_sha, "updated_sha256": updated_sha}

    def diff(self) -> dict:
        import subprocess

        try:
            completed = subprocess.run(
                ["git", "diff", "--binary", "HEAD", "--", ":/"],
                cwd=self.root,
                check=False,
                capture_output=True,
                text=True,
            )
            if completed.returncode != 0:
                return {"status": "error", "diff": "", "exit_code": completed.returncode, "untracked_status": "error"}

            # Inspect the entire worktree, including when root is a subdirectory.
            untracked = subprocess.run(
                ["git", "ls-files", "--others", "--exclude-standard", "-z", "--", ":/"],
                cwd=self.root,
                check=False,
                capture_output=True,
            )
            if (untracked.returncode != 0 or not isinstance(untracked.stdout, bytes)
                    or (untracked.stdout and not untracked.stdout.endswith(b"\0"))):
                return {"status": "error", "diff": "", "exit_code": untracked.returncode, "untracked_status": "error"}
        except (OSError, subprocess.SubprocessError, UnicodeError):
            return {"status": "error", "diff": "", "exit_code": None, "untracked_status": "error"}

        return {
            "status": "ok",
            "diff": completed.stdout,
            "exit_code": completed.returncode,
            "untracked_status": "untracked" if untracked.stdout else "clean",
        }
