"""Coordinated publication of a staged Logos knowledge state."""

from __future__ import annotations

import json
import os
import shutil
import time
import uuid
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Callable, Iterator

from .build import BuildArtifacts, _SOURCE_DIRS, source_fingerprint


class PublicationBusy(RuntimeError):
    """Another process currently owns the local publication lock."""


class PublicationError(RuntimeError):
    """A staged state could not be published safely."""


class PublicationLock:
    """Cross-process exclusive lock shared by readers and the publisher."""

    def __init__(self, path: Path, *, timeout: float = 0.0, poll_interval: float = 0.05) -> None:
        self.path = path
        self.timeout = timeout
        self.poll_interval = poll_interval
        self._handle = None

    def acquire(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._handle = self.path.open("a+b")
        self._handle.seek(0)
        self._handle.write(b"0")
        self._handle.flush()
        deadline = time.monotonic() + self.timeout
        while True:
            try:
                self._try_lock()
                return
            except OSError as exc:
                if time.monotonic() >= deadline:
                    self._handle.close()
                    self._handle = None
                    raise PublicationBusy(f"Publication lock is busy: {self.path}") from exc
                time.sleep(self.poll_interval)

    def release(self) -> None:
        if self._handle is None:
            return
        try:
            self._unlock()
        finally:
            self._handle.close()
            self._handle = None

    def _try_lock(self) -> None:
        assert self._handle is not None
        self._handle.seek(0)
        if os.name == "nt":
            import msvcrt

            msvcrt.locking(self._handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(self._handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)

    def _unlock(self) -> None:
        assert self._handle is not None
        self._handle.seek(0)
        if os.name == "nt":
            import msvcrt

            msvcrt.locking(self._handle.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            fcntl.flock(self._handle.fileno(), fcntl.LOCK_UN)

    def __enter__(self) -> PublicationLock:
        self.acquire()
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        self.release()


@dataclass(frozen=True)
class PublicationResult:
    transaction_id: str
    fingerprint: str
    journal_path: Path
    backup_root: Path


@dataclass(frozen=True)
class RecoveryResult:
    action: str
    transaction_id: str | None
    pending_candidate_ids: tuple[str, ...] = ()


def _write_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    os.replace(temporary, path)


def _remove(path: Path) -> None:
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    elif path.exists():
        path.unlink()


def _digest(path: Path) -> str:
    import hashlib

    digest = hashlib.sha256()
    if path.is_file():
        digest.update(path.read_bytes())
        return digest.hexdigest()
    if path.is_dir():
        for child in sorted(path.rglob("*")):
            if child.is_file():
                digest.update(child.relative_to(path).as_posix().encode("utf-8"))
                digest.update(b"\0")
                digest.update(child.read_bytes())
                digest.update(b"\0")
    return digest.hexdigest()


def _copy_path(source: Path, destination: Path) -> None:
    if source.is_dir():
        shutil.copytree(source, destination)
    else:
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)


class Publisher:
    """Install a staged state while keeping active sources and indexes coherent."""

    def __init__(
        self,
        project_root: Path,
        *,
        lock_timeout: float = 0.0,
        phase_hook: Callable[[str], None] | None = None,
        require_lance: bool = True,
    ) -> None:
        self.project_root = project_root.resolve()
        self.build_root = self.project_root / "build"
        self.lock_path = self.build_root / ".publication.lock"
        self.journal_path = self.build_root / ".publication-journal.json"
        self.state_path = self.build_root / ".publication-state.json"
        self.lock_timeout = lock_timeout
        self.phase_hook = phase_hook
        self.require_lance = require_lance

    def publish(
        self,
        artifacts: BuildArtifacts,
        *,
        candidate_statuses: dict[str, str] | None = None,
        status_updater: Callable[[str, str], None] | None = None,
    ) -> PublicationResult:
        self._validate_artifacts(artifacts)
        candidate_statuses = dict(candidate_statuses or {})
        transaction_id = uuid.uuid4().hex
        backup_root = self.build_root / ".publication-backups" / transaction_id
        journal = {
            "transaction_id": transaction_id,
            "status": "preparing",
            "phase": "before_publish",
            "fingerprint": artifacts.fingerprint,
            "staging_root": str(artifacts.staging_root),
            "backup_root": str(backup_root),
            "started_at": datetime.now(UTC).isoformat(),
            "candidate_statuses": candidate_statuses,
            "candidate_status_updates": {},
        }

        with PublicationLock(self.lock_path, timeout=self.lock_timeout):
            self._phase("before_publish")
            self.build_root.mkdir(parents=True, exist_ok=True)
            _write_json(self.journal_path, journal)
            _write_json(
                self.state_path,
                {"status": "update_in_progress", "transaction_id": transaction_id},
            )
            backup_complete = False
            active_verified = False
            commit_written = False
            try:
                self._backup_active(backup_root, journal)
                backup_complete = True
                journal.update({"status": "installing", "phase": "backed_up"})
                _write_json(self.journal_path, journal)
                self._phase("backed_up")

                self._install_sources(artifacts.staging_root, transaction_id)
                journal["phase"] = "sources_installed"
                _write_json(self.journal_path, journal)
                self._phase("sources_installed")

                self._install_artifacts(artifacts, transaction_id)
                journal["phase"] = "artifacts_installed"
                _write_json(self.journal_path, journal)
                self._phase("artifacts_installed")

                actual_fingerprint = source_fingerprint(self.project_root)
                if actual_fingerprint != artifacts.fingerprint:
                    raise PublicationError(
                        "Published source fingerprint does not match staged fingerprint"
                    )
                journal["phase"] = "verified"
                journal["artifact_digests"] = {
                    name: _digest(self.build_root / name)
                    for name in self._artifact_names()
                }
                _write_json(self.journal_path, journal)
                self._phase("verified")
                active_verified = True
                from .runtime import invalidate_runtime_caches

                invalidate_runtime_caches()

                if candidate_statuses:
                    journal.update(
                        {"status": "committed_pending_candidate_status", "phase": "candidate_status_pending"}
                    )
                    _write_json(self.journal_path, journal)
                    _write_json(
                        self.state_path,
                        {
                            "status": "candidate_status_pending",
                            "fingerprint": artifacts.fingerprint,
                            "transaction_id": transaction_id,
                        },
                    )
                    self._apply_candidate_statuses(journal, status_updater)

                journal.update(
                    {
                        "status": "committed",
                        "phase": "committed",
                        "committed_at": datetime.now(UTC).isoformat(),
                    }
                )
                _write_json(self.journal_path, journal)
                commit_written = True
                _write_json(
                    self.state_path,
                    {
                        "status": "published",
                        "fingerprint": artifacts.fingerprint,
                        "transaction_id": transaction_id,
                    },
                )
                self._phase("after_commit")
            except Exception as exc:
                try:
                    if backup_complete and not active_verified and not commit_written:
                        self._rollback(backup_root)
                        journal.update(
                            {
                                "status": "rolled_back",
                                "phase": "rolled_back",
                                "rolled_back_at": datetime.now(UTC).isoformat(),
                            }
                        )
                        state = {"status": "published", "transaction_id": transaction_id}
                    elif active_verified and not commit_written:
                        journal.update(
                            {
                                "status": "committed_pending_candidate_status",
                                "phase": "candidate_status_pending",
                            }
                        )
                        state = {
                            "status": "candidate_status_pending",
                            "fingerprint": artifacts.fingerprint,
                            "transaction_id": transaction_id,
                        }
                    else:
                        state = {
                            "status": "published",
                            "fingerprint": artifacts.fingerprint,
                            "transaction_id": transaction_id,
                        }
                    journal["error"] = str(exc)
                    _write_json(self.journal_path, journal)
                    _write_json(self.state_path, state)
                except Exception as rollback_error:
                    raise PublicationError(
                        f"Publication failed and recovery bookkeeping failed: {rollback_error}"
                    ) from exc
                raise

        return PublicationResult(
            transaction_id=transaction_id,
            fingerprint=artifacts.fingerprint,
            journal_path=self.journal_path,
            backup_root=backup_root,
        )

    def _apply_candidate_statuses(
        self,
        journal: dict,
        status_updater: Callable[[str, str], None] | None,
    ) -> None:
        statuses: dict[str, str] = journal.get("candidate_statuses", {})
        if not statuses:
            return
        if status_updater is None:
            raise PublicationError(
                "A candidate status updater is required to finish this commit"
            )
        updates: dict[str, str] = journal.setdefault("candidate_status_updates", {})
        for candidate_id, status in sorted(statuses.items()):
            if updates.get(candidate_id) == status:
                continue
            status_updater(candidate_id, status)
            updates[candidate_id] = status
            journal["phase"] = "candidate_status_updated"
            _write_json(self.journal_path, journal)

    def _validate_artifacts(self, artifacts: BuildArtifacts) -> None:
        if not artifacts.manifest_path.is_file():
            raise PublicationError("Staged build has no manifest")
        manifest = json.loads(artifacts.manifest_path.read_text(encoding="utf-8"))
        if manifest.get("fingerprint") != artifacts.fingerprint:
            raise PublicationError("Staged manifest fingerprint does not match artifacts")
        for path in (artifacts.asp_path, artifacts.kuzu_path):
            if not path.exists():
                raise PublicationError(f"Missing staged artifact: {path}")
        if self.require_lance and (
            artifacts.lance_path is None or not artifacts.lance_path.exists()
        ):
            raise PublicationError("Missing staged LanceDB artifact")

    def _backup_active(self, backup_root: Path, journal: dict) -> None:
        sources = backup_root / "sources"
        artifacts = backup_root / "artifacts"
        sources.mkdir(parents=True, exist_ok=True)
        artifacts.mkdir(parents=True, exist_ok=True)
        backed_up_sources: list[str] = []
        for directory in _SOURCE_DIRS:
            path = self.project_root / directory
            if path.exists():
                _copy_path(path, sources / directory)
                backed_up_sources.append(directory)
        backed_up_artifacts: list[str] = []
        for name in self._artifact_names():
            path = self.build_root / name
            if path.exists():
                _copy_path(path, artifacts / name)
                backed_up_artifacts.append(name)
        journal["backed_up_sources"] = backed_up_sources
        journal["backed_up_artifacts"] = backed_up_artifacts

    def _install_sources(self, staging_root: Path, transaction_id: str) -> None:
        temporary_root = self.project_root / f".publication-staging-{transaction_id}"
        _remove(temporary_root)
        temporary_root.mkdir(parents=True, exist_ok=True)
        try:
            for directory in _SOURCE_DIRS:
                source = staging_root / directory
                destination = temporary_root / directory
                if source.exists():
                    _copy_path(source, destination)
            for directory in _SOURCE_DIRS:
                active = self.project_root / directory
                staged = temporary_root / directory
                if staged.exists():
                    _remove(active)
                    os.replace(staged, active)
                else:
                    _remove(active)
        finally:
            _remove(temporary_root)

    def _install_artifacts(self, artifacts: BuildArtifacts, transaction_id: str) -> None:
        temporary_root = self.build_root / f".publication-artifacts-{transaction_id}"
        _remove(temporary_root)
        temporary_root.mkdir(parents=True, exist_ok=True)
        try:
            artifact_paths = [
                (artifacts.asp_path, "program.lp"),
                (artifacts.kuzu_path, "kg.kuzu"),
            ]
            if artifacts.lance_path is not None:
                artifact_paths.append((artifacts.lance_path, "kg.lance"))
            for source, name in artifact_paths:
                assert source is not None
                _copy_path(source, temporary_root / name)
            for name in self._artifact_names():
                staged = temporary_root / name
                active = self.build_root / name
                _remove(active)
                os.replace(staged, active)
        finally:
            _remove(temporary_root)

    def _rollback(self, backup_root: Path) -> None:
        sources = backup_root / "sources"
        artifacts = backup_root / "artifacts"
        for directory in _SOURCE_DIRS:
            active = self.project_root / directory
            backup = sources / directory
            _remove(active)
            if backup.exists():
                _copy_path(backup, active)
        for name in self._artifact_names():
            active = self.build_root / name
            backup = artifacts / name
            _remove(active)
            if backup.exists():
                _copy_path(backup, active)

    def _artifact_names(self) -> tuple[str, ...]:
        return ("program.lp", "kg.kuzu", "kg.lance") if self.require_lance else ("program.lp", "kg.kuzu")

    def _phase(self, phase: str) -> None:
        if self.phase_hook is not None:
            self.phase_hook(phase)


def recover_publication(
    project_root: Path,
    *,
    status_updater: Callable[[str, str], None] | None = None,
    lock_timeout: float = 0.0,
) -> RecoveryResult:
    """Resume candidate status updates or roll back an interrupted install."""
    project_root = project_root.resolve()
    build_root = project_root / "build"
    journal_path = build_root / ".publication-journal.json"
    if not journal_path.exists():
        return RecoveryResult(action="nothing_to_recover", transaction_id=None)

    with PublicationLock(build_root / ".publication.lock", timeout=lock_timeout):
        journal = json.loads(journal_path.read_text(encoding="utf-8"))
        transaction_id = journal.get("transaction_id")
        status = journal.get("status")
        publisher = Publisher(project_root, lock_timeout=lock_timeout)
        if status == "committed":
            if source_fingerprint(project_root) != journal.get("fingerprint"):
                raise PublicationError(
                    "Committed journal does not match the active source fingerprint"
                )
            return RecoveryResult(action="already_committed", transaction_id=transaction_id)
        if status == "committed_pending_candidate_status":
            publisher._apply_candidate_statuses(journal, status_updater)
            journal.update(
                {
                    "status": "committed",
                    "phase": "committed",
                    "recovered_at": datetime.now(UTC).isoformat(),
                }
            )
            _write_json(journal_path, journal)
            _write_json(
                build_root / ".publication-state.json",
                {
                    "status": "published",
                    "fingerprint": journal["fingerprint"],
                    "transaction_id": transaction_id,
                },
            )
            return RecoveryResult(action="candidate_statuses_recovered", transaction_id=transaction_id)
        if status in {"preparing", "installing"}:
            backup_root = Path(journal["backup_root"])
            if not backup_root.exists():
                return RecoveryResult(action="nothing_to_recover", transaction_id=transaction_id)
            publisher._rollback(backup_root)
            journal.update(
                {
                    "status": "rolled_back",
                    "phase": "rolled_back",
                    "recovered_at": datetime.now(UTC).isoformat(),
                }
            )
            _write_json(journal_path, journal)
            _write_json(
                build_root / ".publication-state.json",
                {"status": "published", "transaction_id": transaction_id},
            )
            return RecoveryResult(action="rolled_back", transaction_id=transaction_id)
        return RecoveryResult(action="already_resolved", transaction_id=transaction_id)


@contextmanager
def coordinated_read(
    project_root: Path, *, timeout: float = 0.0
) -> Iterator[dict | None]:
    """Read the publication state while excluding an in-progress writer."""
    build_root = project_root.resolve() / "build"
    with PublicationLock(build_root / ".publication.lock", timeout=timeout):
        state_path = build_root / ".publication-state.json"
        if not state_path.exists():
            yield None
        else:
            yield json.loads(state_path.read_text(encoding="utf-8"))


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(
        description="Veröffentlichungsstatus prüfen und unterbrochene Batches wiederherstellen."
    )
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument("--recover", action="store_true", help="Journal-Recovery ausführen")
    args = parser.parse_args(argv)
    if not args.recover:
        parser.error("--recover ist erforderlich; Lesen bleibt standardmäßig mutationsfrei")
    result = recover_publication(args.project_root)
    print(json.dumps(result.__dict__, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
