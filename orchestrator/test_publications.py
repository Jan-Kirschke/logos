from __future__ import annotations

import json
from pathlib import Path

import pytest

from orchestrator import publications
from orchestrator.knowledge_growth import (
    CandidateRepository,
    Evidence,
    GrowthConfig,
    GrowthService,
    GrowthTopic,
    KnowledgeCandidate,
    KnowledgeClaim,
    KnowledgeGraph,
    OpenAIClaimExtractor,
    PromotionPolicy,
    ScholarPaper,
)
from orchestrator.publications import (
    PublicationFetchConfig,
    build_kg_context,
    extract_pmc_id,
    fetch_pmc_document,
    fetch_publication,
    isolated_support_check,
    load_fixture_documents,
    load_pilot_decisions,
    prioritize_open_access_papers,
    validate_passage,
)

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "benchmarks" / "publications" / "biology"


def test_pilot_decisions_validate_document_passages_and_invalid_controls():
    decisions = load_pilot_decisions(FIXTURES)

    assert len(decisions) == 4
    assert sum(not decision.valid for decision in decisions) == 2
    assert all(decision.independence_group for decision in decisions)


def test_bounded_kg_context_contains_only_accepted_matching_nodes():
    context = build_kg_context(ROOT, ["honeybee"], max_nodes=10)

    assert context.nodes
    assert context.nodes[0]["accepted"] is True
    assert any(node["id"] == "honeybee" for node in context.nodes)
    assert all("candidate" not in node for node in context.nodes)


def test_publication_fixtures_keep_work_identity_and_hash():
    documents = load_fixture_documents(FIXTURES)

    assert [document.canonical_work_id for document in documents] == [
        "doi:10.0000/emu-pilot",
        "doi:10.0000/honeybee-pilot",
    ]
    assert all(document.document_id.startswith("document_") for document in documents)
    assert all(document.content_sha256 for document in documents)


class _Response:
    def __init__(self, body: bytes, *, status_code: int = 200, headers=None):
        self.status_code = status_code
        self.headers = headers or {"Content-Length": str(len(body))}
        self._body = body

    def iter_content(self, chunk_size=0):
        yield self._body


class _Session:
    def __init__(self, response):
        self.response = response
        self.urls = []

    def get(self, url, **kwargs):
        self.urls.append((url, kwargs))
        return self.response


class _SequenceSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = 0

    def get(self, url, **kwargs):
        self.calls += 1
        return self.responses.pop(0)


def test_exact_passage_and_isolated_support_check_never_use_other_context():
    document = load_fixture_documents(FIXTURES)[1]
    excerpt = "Apis mellifera workers use powered flight"
    assert validate_passage(document, excerpt).start >= 0

    class Completions:
        def create(self, **kwargs):
            assert "graph" not in json.dumps(kwargs, default=str).lower()
            return type(
                "Response",
                (),
                {
                    "choices": [
                        type(
                            "Choice",
                            (),
                            {
                                "message": type(
                                    "Message",
                                    (),
                                    {"content": '{"classification":"supports","rationale":"The passage states powered flight."}'},
                                )()
                            },
                        )()
                    ]
                },
            )()

    client = type("Client", (), {"chat": type("Chat", (), {"completions": Completions()})()})()
    result = isolated_support_check(
        client,
        assertion={"subject": "honeybee", "predicate": "flight_ability", "value": True},
        document=document,
        excerpt=excerpt,
    )
    assert result.classification == "supports"
    with pytest.raises(ValueError, match="not present"):
        validate_passage(document, "not in the document")
    with pytest.raises(ValueError, match="not present"):
        validate_passage(load_fixture_documents(FIXTURES)[0], excerpt)


def test_springer_is_an_explicitly_supported_publication_host():
    assert "link.springer.com" in PublicationFetchConfig().allowed_hosts


def test_runtime_allowlist_extension_accepts_only_explicit_public_host(monkeypatch):
    monkeypatch.setattr(publications, "_host_is_public", lambda host: True)
    result = fetch_publication(
        "https://extra.example.org/article",
        canonical_work_id="extra:article",
        config=PublicationFetchConfig(allowed_hosts={"extra.example.org"}),
        session=_Session(_Response(b"plain text")),
    )
    assert result.document is not None


def test_search_errors_become_report_errors_instead_of_tracebacks(tmp_path):
    class Search:
        def search(self, query, limit):
            raise RuntimeError("HTTP 400 from search provider")

    class Extractor:
        def extract(self, *args, **kwargs):
            raise AssertionError("failed search must not reach extraction")

    service = GrowthService(
        search=Search(),
        extractor=Extractor(),
        repository=CandidateRepository(tmp_path / "candidates"),
        promoter=object(),
        policy=PromotionPolicy(),
        active_knowledge=lambda: KnowledgeGraph(),
    )
    report = service.run(
        [GrowthTopic(query="invalid provider query", domain="biology")],
        GrowthConfig(mode="bounded", allowed_domains={"biology"}),
    )

    assert report.search_errors == 1
    assert report.papers == 0
    assert "search failed" in report.errors[0]


def test_document_fetch_errors_become_report_errors_instead_of_tracebacks(tmp_path):
    class Search:
        def search(self, query, limit):
            return [
                ScholarPaper(
                    work_id="springer:pilot",
                    title="Pilot",
                    url="https://link.springer.com/article/1",
                    snippet="snippet",
                )
            ]

    class Extractor:
        def extract(self, *args, **kwargs):
            raise AssertionError("failed document must not fall back to extraction")

    service = GrowthService(
        search=Search(),
        extractor=Extractor(),
        repository=CandidateRepository(tmp_path / "candidates"),
        promoter=object(),
        policy=PromotionPolicy(),
        active_knowledge=lambda: KnowledgeGraph(),
        document_loader=lambda paper: (_ for _ in ()).throw(
            ValueError("publication host is not allowlisted: link.springer.com")
        ),
    )

    report = service.run(
        [GrowthTopic(query="honey bee powered flight", domain="biology")],
        GrowthConfig(mode="bounded", allowed_domains={"biology"}),
    )

    assert report.errors == [
        "honey bee powered flight: document fetch failed for springer:pilot: "
        "publication host is not allowlisted: link.springer.com"
    ]
    assert report.found_papers == 1
    assert report.papers == 0
    assert report.skipped_documents == 1
    assert report.fetch_errors == 1
    assert report.extraction_errors == 0
    assert report.candidates == 0


def test_growth_dry_run_maps_exact_document_evidence_without_promotion(tmp_path):
    document = load_fixture_documents(FIXTURES)[1]
    candidate = KnowledgeCandidate(
        claim=KnowledgeClaim(
            subject="honeybee",
            predicate="flight_ability",
            value=True,
            domain="biology",
        ),
        evidence=[
            Evidence(
                work_id="doi:10.0000/honeybee-pilot",
                title="Honeybee pilot",
                url=document.source_url,
                excerpt="Apis mellifera workers use powered flight",
                document_id=document.document_id,
                passage_start=document.text.find("Apis mellifera workers use powered flight"),
                passage_end=document.text.find("Apis mellifera workers use powered flight") + len("Apis mellifera workers use powered flight"),
            )
        ],
    )

    class Search:
        def search(self, query, limit):
            return [ScholarPaper(work_id="doi:10.0000/honeybee-pilot", title="Honeybee", url=document.source_url, snippet="snippet")]

    class Extractor:
        def extract(self, topic, papers, *, kg_context=None):
            return [candidate]

    class Repository:
        def merge(self, item):
            return item

        def related_candidates(self, item):
            return []

        def save(self, item):
            raise AssertionError("dry-run must not persist candidates")

    report = GrowthService(
        search=Search(),
        extractor=Extractor(),
        repository=Repository(),
        promoter=object(),
        policy=PromotionPolicy(),
        active_knowledge=lambda: KnowledgeGraph(),
        document_loader=lambda paper: document,
        context_provider=lambda topic: [{"id": "honeybee", "accepted": True}],
    ).run(
        [GrowthTopic(query="honey bee powered flight", domain="biology")],
        GrowthConfig(mode="bounded", allowed_domains={"biology"}, dry_run=True),
    )

    assert report.documents == 1
    assert report.context_nodes == 1
    assert report.candidates == 1
    assert report.promotions == 0
    assert report.planned_promotions == 0
    assert report.source_events[0]["access_mode"] == "open_access"
    assert report.evidence_mappings[0]["document_id"] == document.document_id
    assert report.evidence_mappings[0]["content_sha256"] == document.content_sha256
    assert report.evidence_mappings[0]["stance"] == "support"


def test_extraction_errors_become_report_errors_instead_of_tracebacks(tmp_path):
    class Search:
        def search(self, query, limit):
            return [
                ScholarPaper(
                    work_id="live:pilot",
                    title="Pilot",
                    url="https://link.springer.com/article/1",
                    snippet="snippet",
                )
            ]

    class Extractor:
        def extract(self, *args, **kwargs):
            raise RuntimeError("model_not_found")

    service = GrowthService(
        search=Search(),
        extractor=Extractor(),
        repository=CandidateRepository(tmp_path / "candidates"),
        promoter=object(),
        policy=PromotionPolicy(),
        active_knowledge=lambda: KnowledgeGraph(),
    )
    report = service.run(
        [GrowthTopic(query="honey bee powered flight", domain="biology")],
        GrowthConfig(mode="bounded", allowed_domains={"biology"}),
    )

    assert report.candidates == 0
    assert report.found_papers == 1
    assert report.extraction_errors == 1
    assert report.fetch_errors == 0
    assert "extraction failed" in report.errors[0]


def test_open_access_papers_are_stably_prioritized():
    papers = [
        ScholarPaper(work_id="publisher", title="Publisher", url="https://link.springer.com/a", snippet=""),
        ScholarPaper(work_id="pmc", title="PMC", url="https://pmc.ncbi.nlm.nih.gov/articles/1", snippet=""),
        ScholarPaper(work_id="europe", title="Europe PMC", url="https://europepmc.org/article/1", snippet=""),
    ]

    assert [paper.work_id for paper in prioritize_open_access_papers(papers)] == [
        "pmc", "europe", "publisher"
    ]


def test_pmc_provider_uses_full_text_xml_and_rejects_challenge_pages():
    document = fetch_pmc_document(
        "PMC123",
        session=_Session(
            _Response(
                b"<article><abstract>Open access flight text</abstract></article>",
                headers={"Content-Type": "application/xml"},
            )
        ),
    )
    assert document.provider == "www.ebi.ac.uk"
    assert document.access_mode == "open_access"
    assert "Open access flight text" in document.text
    with pytest.raises(ValueError, match="access-challenge"):
        fetch_pmc_document(
            "PMC123",
            session=_Session(
                _Response(
                    b"<html><title>Checking your browser</title></html>",
                    headers={"Content-Type": "text/html"},
                )
            ),
        )


def test_extract_pmc_id_matches_pmc_and_europe_pmc_urls():
    assert extract_pmc_id("https://pmc.ncbi.nlm.nih.gov/articles/PMC5666277/") == "PMC5666277"
    assert extract_pmc_id("https://www.ncbi.nlm.nih.gov/pmc/articles/pmc12345/") == "PMC12345"
    assert extract_pmc_id("https://europepmc.org/article/PMC/PMC999/") == "PMC999"
    assert extract_pmc_id("https://www.mdpi.com/1424-2818/14/4/298") is None


def test_publication_fetch_normalizes_html_and_rejects_unsupported_encoding(monkeypatch):
    monkeypatch.setattr(publications, "_host_is_public", lambda host: True)
    html = _Session(
        _Response(
            b"<html><script>ignore()</script><body>  visible\n text </body></html>",
            headers={"Content-Type": "text/html; charset=utf-8"},
        )
    )
    result = fetch_publication(
        "https://link.springer.com/article/1",
        canonical_work_id="springer:1",
        session=html,
    )
    assert result.document is not None
    assert result.document.text == "visible text"
    assert result.document.content_sha256

    xml = fetch_publication(
        "https://link.springer.com/article/1",
        canonical_work_id="springer:1",
        session=_Session(
            _Response(b"<article><p>xml visible</p></article>", headers={"Content-Type": "application/xml"})
        ),
    )
    assert xml.document is not None
    assert xml.document.text == "xml visible"

    binary = _Session(
        _Response(b"\xff\xfe", headers={"Content-Type": "text/html"})
    )
    unsupported = fetch_publication(
        "https://link.springer.com/article/1",
        canonical_work_id="springer:1",
        session=binary,
    )
    assert unsupported.document is None
    assert "UTF-8" in (unsupported.reason or "")


def test_publication_fetch_retries_transient_status_but_not_access_denials(monkeypatch):
    monkeypatch.setattr(publications, "_host_is_public", lambda host: True)
    retried = _SequenceSession(
        [
            _Response(b"temporary", status_code=503),
            _Response(b"available"),
        ]
    )
    result = fetch_publication(
        "https://pmc.ncbi.nlm.nih.gov/articles/PMC1.xml",
        canonical_work_id="pmc:PMC1",
        config=PublicationFetchConfig(max_retries=1),
        session=retried,
    )
    assert result.document is not None
    assert retried.calls == 2

    denied = _SequenceSession([_Response(b"denied", status_code=403), _Response(b"unused")])
    result = fetch_publication(
        "https://pmc.ncbi.nlm.nih.gov/articles/PMC1.xml",
        canonical_work_id="pmc:PMC1",
        config=PublicationFetchConfig(max_retries=1),
        session=denied,
    )
    assert result.document is None
    assert denied.calls == 1


def test_publication_fetch_is_allowlisted_and_size_bounded(monkeypatch):
    monkeypatch.setattr(publications, "_host_is_public", lambda host: True)
    session = _Session(_Response(b"<abstract>supported text</abstract>"))

    result = fetch_publication(
        "https://pmc.ncbi.nlm.nih.gov/articles/PMC1.xml",
        canonical_work_id="pmc:PMC1",
        config=PublicationFetchConfig(max_bytes=100),
        session=session,
    )

    assert result.document is not None
    assert result.document.canonical_work_id == "pmc:PMC1"
    assert session.urls[0][1]["allow_redirects"] is False

    too_large = fetch_publication(
        "https://pmc.ncbi.nlm.nih.gov/articles/PMC1.xml",
        canonical_work_id="pmc:PMC1",
        config=PublicationFetchConfig(max_bytes=3),
        session=session,
    )
    assert too_large.document is None
    assert "size" in (too_large.reason or "")

    denied = fetch_publication(
        "https://pmc.ncbi.nlm.nih.gov/articles/PMC1.xml",
        canonical_work_id="pmc:PMC1",
        session=_Session(_Response(b"denied", status_code=403)),
    )
    assert denied.document is None
    assert "HTTP 403" in (denied.reason or "")


def test_gpt5_extraction_uses_compatible_structured_request_form():
    captured = {}

    class Completions:
        def create(self, **kwargs):
            captured.update(kwargs)
            return type(
                "Response",
                (),
                {
                    "choices": [
                        type(
                            "Choice",
                            (),
                            {"message": type("Message", (), {"content": '{"claims": []}'})()},
                        )()
                    ]
                },
            )()

    client = type(
        "Client", (), {"chat": type("Chat", (), {"completions": Completions()})()}
    )()
    OpenAIClaimExtractor(client=client, model="gpt-5.6-luna").extract(
        GrowthTopic(query="bee", domain="biology"),
        [ScholarPaper(work_id="work", title="Work", url="https://example.org", snippet="text")],
    )

    assert captured["max_completion_tokens"] == 2000
    assert "max_tokens" not in captured
    assert "temperature" not in captured
    assert captured["response_format"]["type"] == "json_schema"


def test_extractor_derives_exact_source_passage_from_valid_offsets():
    document = load_fixture_documents(FIXTURES)[1]
    start = document.text.find("Apis mellifera workers use powered flight")
    end = start + len("Apis mellifera workers use powered flight")

    class Completions:
        def create(self, **kwargs):
            return type(
                "Response",
                (),
                {
                    "choices": [
                        type(
                            "Choice",
                            (),
                            {
                                "message": type(
                                    "Message",
                                    (),
                                    {
                                        "content": json.dumps(
                                            {
                                                "claims": [
                                                    {
                                                        "subject": "honeybee",
                                                        "predicate": "flight_ability",
                                                        "value": True,
                                                        "kind": "fact",
                                                        "evidence": [
                                                            {
                                                                "paper_index": 0,
                                                                "excerpt": "A paraphrase that is not exact",
                                                                "passage_start": start,
                                                                "passage_end": end,
                                                                "stance": "support",
                                                            }
                                                        ],
                                                    }
                                                ]
                                            }
                                        )
                                    },
                                )()
                            },
                        )()
                    ]
                },
            )()

    client = type("Client", (), {"chat": type("Chat", (), {"completions": Completions()})()})()
    candidates = OpenAIClaimExtractor(client=client).extract(
        GrowthTopic(query="honey bee", domain="biology"),
        [
            ScholarPaper(
                work_id="doi:10.0000/honeybee-pilot",
                title="Honeybee",
                url=document.source_url,
                snippet="snippet",
                document=document,
            )
        ],
    )

    evidence = candidates[0].evidence[0]
    assert evidence.excerpt == document.text[start:end]
    assert evidence.passage_start == start
    assert evidence.passage_end == end
    assert evidence.document_id == document.document_id


def test_extractor_rejects_string_booleans_and_invalid_document_indexes():
    class Completions:
        def __init__(self, content):
            self.content = content

        def create(self, **kwargs):
            return type(
                "Response",
                (),
                {
                    "choices": [
                        type(
                            "Choice",
                            (),
                            {"message": type("Message", (), {"content": self.content})()},
                        )()
                    ]
                },
            )()

    def client(content):
        return type(
            "Client",
            (),
            {"chat": type("Chat", (), {"completions": Completions(content)})()},
        )()

    paper = ScholarPaper(work_id="work", title="Work", url="https://example.org/work", snippet="text")
    with pytest.raises(ValueError, match="invalid"):
        OpenAIClaimExtractor(
            client=client('{"claims":[{"subject":"bee","predicate":"flies","value":"false"}]}')
        ).extract(GrowthTopic(query="bee", domain="biology"), [paper])
    with pytest.raises(ValueError, match="invalid paper index"):
        OpenAIClaimExtractor(
            client=client(
                '{"claims":[{"subject":"bee","predicate":"flies","value":true,'
                '"evidence":[{"paper_index":3,"excerpt":"text"}]}]}'
            )
        ).extract(GrowthTopic(query="bee", domain="biology"), [paper])


def test_publication_fetch_rejects_credentials_and_private_redirects(monkeypatch):
    monkeypatch.setattr(publications, "_host_is_public", lambda host: True)
    with pytest.raises(ValueError, match="credentials"):
        fetch_publication(
            "https://user:pass@pmc.ncbi.nlm.nih.gov/article",
            canonical_work_id="pmc:PMC1",
            session=_Session(_Response(b"text")),
        )

    class RedirectSession:
        def get(self, url, **kwargs):
            return _Response(b"", status_code=302, headers={"Location": "http://127.0.0.1/private"})

    with pytest.raises(ValueError, match="HTTPS"):
        fetch_publication(
            "https://pmc.ncbi.nlm.nih.gov/article",
            canonical_work_id="pmc:PMC1",
            session=RedirectSession(),
        )
