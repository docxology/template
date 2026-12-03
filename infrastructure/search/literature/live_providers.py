"""Keyless bounded Crossref retrieval and explicitly licensed full-text custody."""

from __future__ import annotations

import io
import re
from datetime import date
from typing import Any
from urllib.parse import quote, urlencode, urlsplit
from xml.etree.ElementTree import Element

from defusedxml import ElementTree

from infrastructure.search.connectors.impl.openalex import OpenAlexConnector
from infrastructure.search.literature.crossref_backend import crossref_item_to_paper
from infrastructure.search.literature.live_contract import (
    LiteratureBlocked,
    LiteratureFailed,
    LiveSession,
    exact_json,
    sha256,
    write_json,
)
from infrastructure.search.literature.live_transport import (
    extract_pdf_text,
    fetch_bytes,
)
from infrastructure.search.literature.models import Paper, merge_papers

CROSSREF_URL = "https://api.crossref.org/works"
OPENALEX_URL = "https://api.openalex.org/works"

#: Both providers meter anonymous callers far more aggressively than callers that
#: identify themselves. The identity is a contact address, never a credential.
_POLITE_POOL_USER_AGENT = "template-literature-acceptance/5.0 (+https://github.com/docxology/template)"


def polite_pool_identity(email: str | None) -> dict[str, str]:
    """Return the request additions that place a call in a provider polite pool.

    OpenAlex and Crossref both admit a ``mailto`` query parameter and ask that
    automated clients identify themselves; the anonymous budget is what a 429
    exhausts. An absent or obviously ineffective identity is not an error: the
    call still runs, and the provider decides. Never guess a real address.
    """
    if not isinstance(email, str) or not email.strip():
        return {"user_agent": _POLITE_POOL_USER_AGENT}
    candidate = email.strip()
    if len(candidate) > 254 or "@" not in candidate or any(c.isspace() for c in candidate):
        return {"user_agent": _POLITE_POOL_USER_AGENT}
    return {"user_agent": f"{_POLITE_POOL_USER_AGENT} mailto:{candidate}", "mailto": candidate}


EUROPEPMC_URL = "https://www.ebi.ac.uk/europepmc/webservices/rest"
PMC_ID_CONVERTER_URL = "https://pmc.ncbi.nlm.nih.gov/tools/idconv/api/v1/articles/"
PMC_OAI_URL = "https://pmc.ncbi.nlm.nih.gov/api/oai/v1/mh/"
_PMC_TOOL = "docxology-template"
_OAI = "{http://www.openarchives.org/OAI/2.0/}"
_JATS_ARCHIVING = "{https://jats.nlm.nih.gov/ns/archiving/1.4/}"
_ALI = "{http://www.niso.org/schemas/ali/1.0/}"
LICENSE_URL = "https://creativecommons.org/licenses/by/4.0/"


def retrieve_crossref(
    session: LiveSession,
    query: str,
    *,
    label: str = "retrieval",
    endpoint: str = CROSSREF_URL,
) -> list[Paper]:
    """Use the existing field mapper/deduplicator, retaining exact provider bytes.

    This bounded acceptance sample intentionally selects deposited CC-BY-4.0
    version-of-record licenses and typed VOR PDF links, then retains only records
    with mapped authors and a publication year for complete citations. It is not
    exhaustive or unbiased. Downloaded identity, active rights and text are checked.
    """
    if not isinstance(query, str) or not query.strip() or len(query) > 2000:
        raise LiteratureFailed("retrieval query must be a bounded nonempty string")
    url = (
        endpoint
        + "?"
        + urlencode(
            {
                "query": query,
                "rows": session.settings.max_results,
                "filter": (
                    f"has-license:true,has-full-text:true,license.url:{LICENSE_URL}"
                    ",license.version:vor,full-text.version:vor,full-text.type:application/pdf"
                ),
            }
        )
    )
    raw, metadata = fetch_bytes(
        session,
        url,
        label,
        max_bytes=2 * 1024 * 1024,
        allow_loopback=endpoint != CROSSREF_URL,
    )
    payload = exact_json(raw)
    try:
        items = payload["message"]["items"]
    except (KeyError, TypeError) as exc:
        raise LiteratureFailed("Crossref returned an invalid search response") from exc
    if not isinstance(items, list) or len(items) > session.settings.max_results:
        raise LiteratureFailed("Crossref items violate the requested result ceiling")
    papers: list[Paper] = []
    excluded: list[dict[str, Any]] = []
    for index, item in enumerate(items):
        if not isinstance(item, dict) or not isinstance(item.get("DOI"), str) or not item["DOI"].strip():
            raise LiteratureFailed("Crossref result lacks an actual DOI")
        titles = item.get("title")
        if not isinstance(titles, list) or not titles or not isinstance(titles[0], str) or not titles[0].strip():
            raise LiteratureFailed("Crossref result lacks an actual title")
        paper = crossref_item_to_paper(item)
        if not paper.title.strip() or paper.id != "doi:" + item["DOI"]:
            raise LiteratureFailed("Crossref field mapping lost result identity")
        reasons = []
        if not paper.authors:
            reasons.append("missing_authors")
        if paper.year is None:
            reasons.append("missing_year")
        if reasons:
            excluded.append(
                {
                    "raw_index": index,
                    "paper_id": paper.id,
                    "doi": paper.doi,
                    "reasons": reasons,
                }
            )
        else:
            papers.append(paper)
    unique = merge_papers(papers)
    report = {
        "status": "passed" if unique else "blocked",
        "provider": "crossref",
        "query": query,
        "sample_scope": (
            "citation-complete CC-BY-4.0 VOR licenses/typed VOR PDF links; "
            "bounded eligible acceptance sample, not exhaustive or unbiased"
        ),
        "execution_mode": "live-network" if endpoint == CROSSREF_URL else "controlled-http",
        "raw_count": len(items),
        "eligible_count": len(papers),
        "excluded_count": len(excluded),
        "excluded_records": excluded,
        "unique_count": len(unique),
        "http": metadata,
        "deduplicated_count": len(papers) - len(unique),
        "paper_ids": [paper.id for paper in unique],
    }
    write_json(session.directory / f"{label}_report.json", report)
    if not unique:
        if not items:
            raise LiteratureBlocked("keyless retrieval returned no records for the configured query")
        raise LiteratureBlocked("bounded retrieval returned no citation-complete eligible records")
    return unique


def retrieve_openalex_crossref(
    session: LiveSession,
    query: str,
    *,
    label: str = "retrieval",
    endpoint: str = OPENALEX_URL,
    crossref_endpoint: str = CROSSREF_URL,
    year_min: int | None = None,
    year_max: int | None = None,
    contact_email: str | None = None,
) -> list[Paper]:
    """Discover configured title/abstract matches; bind exact Crossref citation bytes."""
    if not isinstance(query, str) or not query.strip() or len(query) > 2000:
        raise LiteratureFailed("retrieval query must be a bounded nonempty string")
    filters = [
        "open_access.is_oa:true",
        "primary_location.license:cc-by",
        "primary_location.version:publishedVersion",
    ]
    for bound, name in (
        (year_min, "from_publication_date"),
        (year_max, "to_publication_date"),
    ):
        if bound is not None:
            if type(bound) is not int or not 1 <= bound <= 9999:
                raise LiteratureFailed("retrieval year bounds must be exact calendar years")
            filters.append(f"{name}:{bound:04d}-" + ("01-01" if name.startswith("from") else "12-31"))
    openalex_identity = polite_pool_identity(contact_email)
    crossref_identity = polite_pool_identity(contact_email)
    openalex_params: dict[str, Any] = {
        "search.title_and_abstract": query,
        "per_page": session.settings.max_results,
        "filter": ",".join(filters),
    }
    if "mailto" in openalex_identity:
        openalex_params["mailto"] = openalex_identity["mailto"]
    raw, metadata = fetch_bytes(
        session,
        endpoint + "?" + urlencode(openalex_params),
        label,
        max_bytes=2 * 1024 * 1024,
        allow_loopback=endpoint != OPENALEX_URL,
        user_agent=openalex_identity["user_agent"],
    )
    metadata["polite_pool"] = "identified" if "mailto" in openalex_identity else "anonymous"
    payload = exact_json(raw)
    rows = payload.get("results") if isinstance(payload, dict) else None
    if not isinstance(rows, list) or len(rows) > session.settings.max_results:
        raise LiteratureFailed("OpenAlex results violate the requested result ceiling")
    papers: list[Paper] = []
    excluded: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, row in enumerate(rows):
        if not isinstance(row, dict) or not isinstance(row.get("doi"), str):
            raise LiteratureFailed("OpenAlex result lacks an exact DOI URL")
        match = re.fullmatch(r"https://doi\.org/(10\.[0-9]{4,9}/[^\s?#]+)", row["doi"])
        if match is None:
            raise LiteratureFailed("OpenAlex result DOI URL is malformed")
        doi = match[1].lower()
        location = row.get("primary_location")
        if not isinstance(location, dict) or not (
            location.get("is_oa") is True
            and location.get("version") == "publishedVersion"
            and location.get("license") == "cc-by"
        ):
            excluded.append({"raw_index": index, "doi": doi, "reason": "not_declared_oa_cc_by_vor"})
            continue
        if doi in seen:
            excluded.append({"raw_index": index, "doi": doi, "reason": "duplicate_doi"})
            continue
        seen.add(doi)
        mapped = OpenAlexConnector._parse_work(row)
        if mapped.doi is None or mapped.doi.lower() != doi or not mapped.title.strip():
            raise LiteratureFailed("OpenAlex field mapping lost article identity")
        bound_raw, bound_http = fetch_bytes(
            session,
            crossref_endpoint.rstrip("/") + "/" + quote(doi, safe=""),
            f"{label}_doi_{index}",
            max_bytes=2 * 1024 * 1024,
            allow_loopback=crossref_endpoint != CROSSREF_URL,
            user_agent=crossref_identity["user_agent"],
        )
        bound = exact_json(bound_raw)
        item = bound.get("message") if isinstance(bound, dict) else None
        if not isinstance(item, dict) or not isinstance(item.get("DOI"), str) or item["DOI"].lower() != doi:
            raise LiteratureFailed("Crossref exact DOI lookup does not identify the discovered article")
        titles = item.get("title")
        if not isinstance(titles, list) or not titles or not isinstance(titles[0], str) or not titles[0].strip():
            raise LiteratureFailed("Crossref result lacks an actual title")
        paper = crossref_item_to_paper(item)
        if not paper.authors or paper.year is None:
            excluded.append(
                {
                    "raw_index": index,
                    "doi": doi,
                    "reason": "crossref_complete_citation_missing",
                }
            )
            continue
        if mapped.abstract:
            paper.abstract = mapped.abstract
        papers.append(paper)
        session.receipt.setdefault("crossref_doi_bindings", {})[f"{label}:{doi}"] = bound_http
    unique = merge_papers(papers)
    write_json(
        session.directory / f"{label}_report.json",
        {
            "status": "passed" if unique else "blocked",
            "provider": "openalex-crossref",
            "query": query,
            "query_field": "search.title_and_abstract",
            "raw_count": len(rows),
            "eligible_count": len(papers),
            "unique_count": len(unique),
            "excluded_records": excluded,
            "http": metadata,
            "polite_pool_identity": crossref_identity.get("mailto", "anonymous"),
            "sample_scope": (
                "configured Boolean title/abstract query and complete exact-DOI Crossref citations; "
                "full-text rights are independently checked only for actual selected downloads"
            ),
        },
    )
    if not unique:
        raise LiteratureBlocked("bounded configured OpenAlex discovery retained no citation-complete records")
    return unique


def _active_license_versions(item: dict[str, Any], today: date | None = None) -> set[str]:
    current = today or date.today()
    versions: set[str] = set()
    for row in item.get("license", []):
        if not isinstance(row, dict) or row.get("URL") not in {
            LICENSE_URL,
            LICENSE_URL.rstrip("/"),
            LICENSE_URL.replace("https:", "http:"),
            LICENSE_URL.rstrip("/").replace("https:", "http:"),
        }:
            continue
        version = row.get("content-version")
        parts = row.get("start", {}).get("date-parts", [])
        if version not in {"vor", "am", "tdm"} or not parts or not isinstance(parts[0], list):
            continue
        try:
            values = parts[0]
            if len(values) != 3 or any(type(value) is not int for value in values):
                continue
            effective = date(*values)
        except (ValueError, TypeError):
            continue
        if effective <= current:
            versions.add(version)
    return versions


def licensed_pdf_candidates(item: dict[str, Any], *, today: date | None = None) -> list[dict[str, str]]:
    """Require deposited, active CC-BY-4.0 rights for the same declared version.

    An unspecified license version cannot authorize a version-of-record download.
    Crossref's deposited license is provider evidence, not a legal certification.
    """
    versions = _active_license_versions(item, today)
    result: list[dict[str, str]] = []
    seen: set[str] = set()
    for row in item.get("link", []):
        if not isinstance(row, dict) or row.get("content-version") not in versions:
            continue
        url = row.get("URL")
        if (
            not isinstance(url, str)
            or url in seen
            or not url.startswith("https://")
            or (row.get("content-type") != "application/pdf" and not re.search(r"(?:/pdf|\.pdf)(?:\?|$)", url))
        ):
            continue
        seen.add(url)
        result.append({"url": url, "version": row["content-version"], "license_url": LICENSE_URL})
    return result[:3]


def _pdf_text(raw: bytes, doi: str) -> str:
    if not raw.lstrip().startswith(b"%PDF-"):
        raise LiteratureFailed("licensed full-text response is not a PDF")
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise LiteratureBlocked("pypdf is required for actual licensed PDF extraction") from exc
    try:
        reader = PdfReader(io.BytesIO(raw))
        if reader.is_encrypted or not 1 <= len(reader.pages) <= 200:
            raise LiteratureFailed("licensed PDF is encrypted, empty, or exceeds 200 pages")
        text = "\n".join(page.extract_text() or "" for page in reader.pages)
    except (ValueError, OSError) as exc:
        raise LiteratureFailed("licensed PDF could not be parsed") from exc
    if len(text.strip()) < 200 or doi.lower() not in re.sub(r"\s+", "", text.lower()):
        raise LiteratureFailed("licensed PDF lacks substantial text or the selected paper DOI")
    return text


def parse_licensed_jats(raw: bytes, doi: str) -> tuple[str, str]:
    """Bind full-text article identity and its embedded reusable license to exact XML bytes."""
    try:
        root = ElementTree.fromstring(raw)
    except Exception as exc:  # defusedxml rejects DTD/entity attacks as well as malformed XML
        raise LiteratureFailed("full-text XML is unsafe or malformed") from exc
    identifiers = {
        "".join(node.itertext()).strip().lower() for node in root.findall(".//article-id[@pub-id-type='doi']")
    }
    if doi.lower() not in identifiers:
        raise LiteratureFailed("full-text XML does not identify the selected DOI")
    license_nodes = root.findall(".//license")
    licenses = {value for node in license_nodes for value in node.attrib.values()}
    licenses.update(value for node in license_nodes for child in node.iter() for value in child.attrib.values())
    return _licensed_jats_body(root.find(".//body"), licenses), LICENSE_URL


def _licensed_jats_body(body: Element | None, licenses: set[str]) -> str:
    if not licenses & {LICENSE_URL, LICENSE_URL.replace("https:", "http:")}:
        raise LiteratureBlocked("full-text XML does not supply explicit CC-BY-4.0 license evidence")
    if body is None:
        raise LiteratureFailed("licensed article XML has no full-text body")
    text = " ".join(part.strip() for part in body.itertext() if part.strip())
    if len(text) < 200:
        raise LiteratureFailed("licensed article body is too short to constitute full text")
    return text


def _pmc_identifier(raw: bytes, doi: str) -> str:
    payload = exact_json(raw)
    records = payload.get("records") if isinstance(payload, dict) else None
    if not isinstance(records, list) or len(records) > 1:
        raise LiteratureFailed("PMC ID Converter did not return one exact DOI record")
    if not records:
        raise LiteratureBlocked("PMC ID Converter returned no record for the selected DOI")
    row = records[0]
    if not isinstance(row, dict):
        raise LiteratureFailed("PMC ID Converter returned a malformed DOI record")
    recorded_doi, pmcid = row.get("doi"), row.get("pmcid")
    if recorded_doi is None and pmcid is None and row.get("status") == "error" and row.get("requested-id") == doi:
        raise LiteratureBlocked("PMC ID Converter returned no record for the selected DOI")
    if not isinstance(recorded_doi, str) or recorded_doi.lower() != doi.lower():
        raise LiteratureFailed("PMC ID Converter record does not identify the selected DOI")
    if pmcid is None:
        raise LiteratureBlocked("PMC ID Converter returned no PMCID for the selected DOI")
    if not isinstance(pmcid, str) or re.fullmatch(r"PMC[0-9]+", pmcid) is None:
        raise LiteratureFailed("PMC ID Converter returned a malformed PMCID")
    return pmcid


def _ali_license_in_effect(reference: Element, today: date) -> bool:
    start = reference.get("start_date")
    if start is None:
        return True
    try:
        effective = date.fromisoformat(start)
    except ValueError:
        return False
    return effective.isoformat() == start and effective <= today


def _pmc_oai_jats(raw: bytes, doi: str, pmcid: str, identifier: str) -> str:
    try:
        root = ElementTree.fromstring(raw)
    except Exception as exc:  # defusedxml rejects DTD/entity attacks as well as malformed XML
        raise LiteratureFailed("PMC Open Archives returned unsafe or malformed XML") from exc
    if root.tag != _OAI + "OAI-PMH":
        raise LiteratureFailed("PMC Open Archives response is not OAI-PMH")
    responses = root.findall(f"{_OAI}GetRecord")
    records = root.findall(f"{_OAI}GetRecord/{_OAI}record")
    errors = root.findall(f"{_OAI}error")
    if not responses and len(errors) == 1 and errors[0].get("code") in {"idDoesNotExist", "cannotDisseminateFormat"}:
        raise LiteratureBlocked("PMC Open Archives supplied no full-text record for the selected PMCID")
    if errors or len(responses) != 1 or len(records) != 1:
        raise LiteratureFailed("PMC Open Archives did not return one record")
    headers = records[0].findall(f"{_OAI}header")
    identifiers = records[0].findall(f"{_OAI}header/{_OAI}identifier")
    if len(headers) != 1 or len(identifiers) != 1 or identifiers[0].text != identifier:
        raise LiteratureFailed("PMC Open Archives header does not identify the selected PMCID")
    if headers[0].get("status") == "deleted":
        raise LiteratureBlocked("PMC Open Archives record is deleted")
    metadata = records[0].findall(f"{_OAI}metadata")
    if len(metadata) != 1 or len(metadata[0]) != 1 or metadata[0][0].tag != _JATS_ARCHIVING + "article":
        raise LiteratureFailed("PMC Open Archives metadata does not contain one JATS article")
    article = metadata[0][0]
    article_meta = article.findall(f"{_JATS_ARCHIVING}front/{_JATS_ARCHIVING}article-meta")
    if len(article_meta) != 1:
        raise LiteratureFailed("PMC Open Archives JATS article lacks unique article metadata")
    ids = article_meta[0].findall(f"{_JATS_ARCHIVING}article-id")
    for kind, value in (("doi", doi), ("pmcid", pmcid)):
        matches = ["".join(node.itertext()).strip().lower() for node in ids if node.get("pub-id-type") == kind]
        if matches != [value.lower()]:
            raise LiteratureFailed(f"PMC Open Archives JATS article does not identify the selected {kind.upper()}")
    bodies = article.findall(f"{_JATS_ARCHIVING}body")
    if len(bodies) != 1:
        raise LiteratureFailed("PMC Open Archives JATS article lacks a unique body")
    today = date.today()
    licenses = {
        reference.text.strip()
        for reference in article_meta[0].findall(
            f"{_JATS_ARCHIVING}permissions/{_JATS_ARCHIVING}license/{_ALI}license_ref"
        )
        if reference.text and len(reference) == 0 and _ali_license_in_effect(reference, today)
    }
    return _licensed_jats_body(bodies[0], licenses)


def _ncbi_pmc_fulltext(
    session: LiveSession, doi: str, label: str, europepmc_endpoint: str, contact_email: str | None
) -> tuple[str, dict[str, Any]]:
    # The existing controlled Europe PMC override selects one loopback fixture
    # origin for all archive paths. Production calls use the two fixed NCBI URLs.
    fixture = urlsplit(europepmc_endpoint)
    controlled = (
        fixture.scheme == "http"
        and fixture.hostname in {"localhost", "127.0.0.1", "::1"}
        and fixture.username is None
        and fixture.password is None
    )
    converter = PMC_ID_CONVERTER_URL
    oai = PMC_OAI_URL
    if controlled:
        origin = f"{fixture.scheme}://{fixture.netloc}"
        converter = origin + urlsplit(converter).path
        oai = origin + urlsplit(oai).path
    params = {"ids": doi, "format": "json", "tool": _PMC_TOOL}
    email = polite_pool_identity(contact_email).get("mailto")
    if email is not None:
        params["email"] = email
    raw, lookup_metadata = fetch_bytes(
        session,
        converter + "?" + urlencode(params),
        label + "_pmc_id",
        max_bytes=1024 * 1024,
        allow_loopback=controlled,
    )
    pmcid = _pmc_identifier(raw, doi)
    identifier = "oai:pubmedcentral.nih.gov:" + pmcid.removeprefix("PMC")
    url = oai + "?" + urlencode({"verb": "GetRecord", "identifier": identifier, "metadataPrefix": "pmc"})
    body, fulltext_metadata = fetch_bytes(
        session, url, label + "_pmc_oai", max_bytes=8 * 1024 * 1024, allow_loopback=controlled
    )
    text = _pmc_oai_jats(body, doi, pmcid, identifier)
    return text, {
        "provider": "ncbi-pmc-oai",
        "url": url,
        "license_url": LICENSE_URL,
        "license_evidence": "embedded JATS license URL",
        "doi": doi,
        "pmcid": pmcid,
        "oai_identifier": identifier,
        "source_sha256": sha256(body),
        "metadata_http": lookup_metadata,
        "http": fulltext_metadata,
    }


def _europepmc_fulltext(
    session: LiveSession, paper: Paper, label: str, endpoint: str = EUROPEPMC_URL
) -> tuple[str, dict[str, Any]]:
    if not isinstance(paper.doi, str) or not paper.doi:
        raise LiteratureFailed("full-text candidate requires a real DOI")
    url = (
        endpoint
        + "/search?"
        + urlencode(
            {
                "query": f'DOI:"{paper.doi}" AND OPEN_ACCESS:Y',
                "format": "json",
                "pageSize": 2,
            }
        )
    )
    raw, metadata = fetch_bytes(
        session,
        url,
        label + "_lookup",
        max_bytes=1024 * 1024,
        allow_loopback=endpoint != EUROPEPMC_URL,
    )
    payload = exact_json(raw)
    if not isinstance(payload, dict) or not isinstance(payload.get("resultList"), dict):
        raise LiteratureFailed("Europe PMC lookup lacks the required result object")
    rows = payload.get("resultList", {}).get("result", [])
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        raise LiteratureFailed("Europe PMC lookup results must be a list of records")
    for row in rows:
        if any(key in row and not isinstance(row[key], str) for key in ("doi", "pmcid", "isOpenAccess")):
            raise LiteratureFailed("Europe PMC identifier and open-access fields must be strings")
    matches = [
        row
        for row in rows
        if isinstance(row, dict)
        and row.get("doi", "").lower() == paper.doi.lower()
        and row.get("isOpenAccess") == "Y"
        and re.fullmatch(r"PMC[0-9]+", row.get("pmcid", ""))
    ]
    if len(matches) != 1:
        raise LiteratureBlocked("selected DOI lacks a unique Europe PMC open-access full text")
    fulltext_url = endpoint + "/" + matches[0]["pmcid"] + "/fullTextXML"
    body, fulltext_metadata = fetch_bytes(
        session,
        fulltext_url,
        label + "_xml",
        max_bytes=8 * 1024 * 1024,
        allow_loopback=endpoint != EUROPEPMC_URL,
    )
    text, license_url = parse_licensed_jats(body, paper.doi)
    return text, {
        "provider": "europepmc",
        "url": fulltext_url,
        "license_url": license_url,
        "license_evidence": "embedded JATS license URL",
        "doi": paper.doi,
        "source_sha256": sha256(body),
        "metadata_http": metadata,
        "http": fulltext_metadata,
    }


def _publisher_fulltext(
    session: LiveSession,
    paper: Paper,
    doi: str,
    index: int,
    attempts: list[dict[str, Any]],
) -> tuple[str, dict[str, Any]] | None:
    for number, candidate in enumerate(licensed_pdf_candidates(paper.raw)):
        try:
            label = f"fulltext_{index}_{number}"
            raw, metadata = fetch_bytes(session, candidate["url"], label, max_bytes=16 * 1024 * 1024)
            text = extract_pdf_text(
                session,
                session.directory / label / "body.bin",
                doi,
                f"pdf_extract_{index}_{number}",
            )
            return text, {
                "provider": "crossref-deposited-publisher-link",
                "doi": doi,
                **candidate,
                "license_evidence": "active deposited license for matching content-version",
                "source_sha256": sha256(raw),
                "http": metadata,
            }
        except LiteratureBlocked as exc:
            attempts.append(
                {
                    "paper_id": paper.id,
                    "url": candidate["url"],
                    "status": "blocked",
                    "reason": str(exc),
                }
            )
    return None


def licensed_fulltext(
    session: LiveSession,
    papers: list[Paper],
    *,
    europepmc_endpoint: str = EUROPEPMC_URL,
    open_archives_first: bool = False,
    pmc_contact_email: str | None = None,
) -> tuple[Paper, str, dict[str, Any]]:
    """Select reusable text from at most three retrieved candidates.

    Publishers come first by default. The open archives option tries PMC Open
    Archives and then Europe PMC before publisher links for each candidate.
    Malformed responding producers fail acceptance immediately.
    No abstract or synthetic text can replace full text.
    """
    attempts: list[dict[str, Any]] = []
    sources = ("ncbi-pmc-oai", "europepmc", "publisher") if open_archives_first else ("publisher", "europepmc")
    for index, paper in enumerate(papers[:3]):
        if not isinstance(paper.doi, str) or not paper.doi:
            raise LiteratureFailed("full-text candidate requires a real DOI")
        for source in sources:
            if source == "publisher":
                result = _publisher_fulltext(session, paper, paper.doi, index, attempts)
            else:
                try:
                    label = f"fulltext_{index}"
                    if source == "ncbi-pmc-oai":
                        result = _ncbi_pmc_fulltext(session, paper.doi, label, europepmc_endpoint, pmc_contact_email)
                    else:
                        result = _europepmc_fulltext(session, paper, label, europepmc_endpoint)
                except LiteratureBlocked as exc:
                    attempts.append({"paper_id": paper.id, "provider": source, "status": "blocked", "reason": str(exc)})
                    continue
            if result is not None:
                text, metadata = result
                metadata["attempts"] = attempts
                return _persist_fulltext(session, paper, text, metadata)
    write_json(session.directory / "fulltext_attempts.json", attempts)
    raise LiteratureBlocked("none of the bounded retrieved candidates supplied identity-bound CC-BY-4.0 full text")


def _persist_fulltext(
    session: LiveSession, paper: Paper, text: str, metadata: dict[str, Any]
) -> tuple[Paper, str, dict[str, Any]]:
    path = session.directory / "fulltext.txt"
    path.write_text(text, encoding="utf-8")
    session.consume(path, text.encode("utf-8"))
    paper.fulltext = text
    metadata.update(
        status="passed",
        text_sha256=sha256(text.encode("utf-8")),
        text_characters=len(text),
    )
    write_json(session.directory / "fulltext_receipt.json", metadata)
    return paper, text, metadata
