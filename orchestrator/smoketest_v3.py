"""Offline smoke test: the legacy crawler stages no unverified knowledge."""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

from m3.bootstrapper import OntologyBootstrapper
from orchestrator.crawler import ScholarCrawler


def main() -> int:
    names = ("SERPER_API_KEY", "OPENAI_API_KEY")
    old_values = {name: os.environ.pop(name, None) for name in names}
    try:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            crawler = ScholarCrawler(project_root=root)
            bootstrapper = OntologyBootstrapper(project_root=root)
            crawl_result = crawler.crawl_and_bootstrap("rattlesnake infrared sensing")
            extraction_result = bootstrapper.bootstrap_from_text(
                "Rattlesnakes detect infrared radiation."
            )
            assert crawl_result is False
            assert extraction_result == {}
            assert not (root / "facts").exists()
            assert not (root / "ontology").exists()
            assert not (root / "rules").exists()
            candidate_dir = root / "candidates"
            assert not candidate_dir.exists() or not list(candidate_dir.rglob("*.yaml"))
        print("Passed; no credentials or text-pattern mocks can write facts or sources.")
        return 0
    except Exception as exc:
        print(f"Failed: {type(exc).__name__}: {exc}")
        return 1
    finally:
        for name, value in old_values.items():
            if value is not None:
                os.environ[name] = value


if __name__ == "__main__":
    sys.exit(main())
