"""PDF metadata and XMP injection.

Populates the PDF Info dictionary and embeds XMP metadata packets with
document provenance, hash values, timestamps, and encrypted payloads.
"""

import html
import re
from collections.abc import Mapping
from pathlib import Path

from infrastructure.core.logging.utils import get_logger
from infrastructure.steganography.config import (
    DocumentMetadata,
    resolve_build_timestamp,
)

logger = get_logger(__name__)


__all__ = [
    "build_document_metadata",
    "build_xmp_packet",
    "classify_publication_metadata",
    "inject_pdf_metadata",
]

_PUBLIC_METADATA_KEYS = frozenset(
    {
        "/Author",
        "/CreationDate",
        "/Creator",
        "/DocumentID",
        "/Hash_SHA256",
        "/Hash_SHA512",
        "/Keywords",
        "/ModDate",
        "/Producer",
        "/Subject",
        "/SteganographyTimestamp",
        "/Title",
    }
)
_SECRET_VALUE = re.compile(
    r"(?i)(?:begin\s+(?:rsa|ec|openssh)?\s*private\s*key|(?:api|access|auth|bearer|secret|token|password)\s*[:=]|gh[pousr]_[A-Za-z0-9_-]{8,}|sk-[A-Za-z0-9_-]{8,})"
)
_SENSITIVE_KEY = re.compile(r"(?i)(?:key|secret|token|password|recipient|operator|credential)")


def classify_publication_metadata(metadata: Mapping[str, object]) -> dict[str, object]:
    """Classify PDF metadata without returning sensitive values."""
    issues: list[str] = []
    keys = sorted(str(key) for key in metadata)
    for key, raw_value in metadata.items():
        key_text = str(key)
        value = str(raw_value)
        if key_text not in _PUBLIC_METADATA_KEYS:
            issues.append(f"unexpected metadata key: {key_text}")
        if _SENSITIVE_KEY.search(key_text) and key_text not in _PUBLIC_METADATA_KEYS:
            issues.append(f"sensitive metadata key: {key_text}")
        if _SECRET_VALUE.search(value):
            issues.append(f"credential-like value in metadata key: {key_text}")
    return {
        "status": "fail" if issues else "pass",
        "keys": keys,
        "issues": sorted(set(issues)),
    }


def inject_pdf_metadata(
    input_pdf: Path,
    output_pdf: Path,
    metadata: dict[str, str],
    xmp_string: str | None = None,
    attachments: dict[str, bytes] | None = None,
) -> Path:
    """Inject metadata into PDF Info dictionary.

    Args:
        input_pdf: Source PDF file.
        output_pdf: Destination PDF file (may be the same as *input_pdf*).
        metadata: Key → value pairs to set.  Standard PDF keys include
                  ``/Title``, ``/Author``, ``/Subject``, ``/Keywords``,
                  ``/Creator``, ``/Producer``.  Custom keys are also
                  accepted (prefixed with ``/``).
        xmp_string: Optional XMP XML packet to embed in the PDF.
        attachments: Optional dict of ``filename`` → ``bytes`` to embed
                     as PDF file attachments (e.g. hash manifests).

    Returns:
        Path to the output PDF.
    """
    try:
        from pypdf import PdfReader, PdfWriter
    except ImportError:
        raise ImportError(
            "The 'pypdf' package is required for PDF metadata injection. Install it with: pip install pypdf"
        ) from None

    reader = PdfReader(str(input_pdf))
    writer = PdfWriter()
    writer.clone_document_from_reader(reader)

    # Keep the complete existing catalog; only nominated Info values change.
    writer.add_metadata(metadata)

    # Embed XMP metadata if provided
    if xmp_string:
        try:
            xmp_bytes = xmp_string.encode("utf-8")
            writer.xmp_metadata = xmp_bytes
            logger.debug(f"XMP metadata stream embedded ({len(xmp_bytes)} bytes)")
        except Exception as xmp_err:  # noqa: BLE001 — pypdf exceptions vary by PDF structure
            logger.warning(f"XMP embedding failed (non-fatal): {xmp_err}")

    # Embed file attachments if provided
    if attachments:
        for filename, content in attachments.items():
            try:
                # Replacing an explicitly nominated name must not leave an
                # older visible manifest ahead of the new one.
                for attachment in list(writer.attachment_list):
                    if filename in (attachment.name, attachment.alternative_name):
                        attachment.delete()
                writer.add_attachment(filename, content)
                logger.debug(f"Attachment embedded: {filename} ({len(content)} bytes)")
            except Exception as att_err:  # noqa: BLE001 — pypdf exceptions vary by PDF structure
                logger.warning(f"Attachment '{filename}' failed (non-fatal): {att_err}")

    with open(output_pdf, "wb") as fh:
        writer.write(fh)

    logger.info(
        "PDF metadata injected (%d keys) → %s",
        len(metadata),
        output_pdf.name,
    )
    return output_pdf


def build_document_metadata(doc: DocumentMetadata) -> dict[str, str]:
    """Build a metadata dictionary ready for PDF injection.

    Args:
        doc: Document identity fields.

    Returns:
        Dictionary of ``/Key`` → string value pairs.
    """
    timestamp = doc.timestamp if doc.timestamp is not None else resolve_build_timestamp()

    meta: dict[str, str] = {
        "/Creator": "Research Template Steganography Module",
        "/Producer": "infrastructure.steganography",
        "/CreationDate": timestamp,
        "/ModDate": timestamp,
    }

    if doc.title:
        meta["/Title"] = doc.title
    if doc.authors:
        meta["/Author"] = "; ".join(doc.authors)
    if doc.keywords:
        meta["/Keywords"] = "; ".join(doc.keywords)
    if doc.document_id:
        meta["/Subject"] = f"Document ID: {doc.document_id}"
        meta["/DocumentID"] = doc.document_id

    if doc.hashes:
        for algo, digest in doc.hashes.items():
            meta[f"/Hash_{algo.upper()}"] = digest

    meta["/SteganographyTimestamp"] = timestamp

    if doc.extra:
        for k, v in doc.extra.items():
            safe_key = k if k.startswith("/") else f"/{k}"
            meta[safe_key] = str(v)

    logger.debug(f"Built document metadata with {len(meta)} entries")
    return meta


def build_xmp_packet(doc: DocumentMetadata) -> str:
    """Build an XMP metadata XML packet.

    This generates a minimal Dublin Core + XMP Basic packet that can be
    embedded in the PDF.

    Args:
        doc: Document identity fields.

    Returns:
        XMP XML string.
    """
    timestamp = doc.timestamp if doc.timestamp is not None else resolve_build_timestamp()

    authors_xml = ""
    if doc.authors:
        items = "\n".join(f"            <rdf:li>{html.escape(a, quote=False)}</rdf:li>" for a in doc.authors)
        authors_xml = f"""
        <dc:creator>
          <rdf:Seq>
{items}
          </rdf:Seq>
        </dc:creator>"""

    keywords_xml = ""
    if doc.keywords:
        items = "\n".join(f"            <rdf:li>{html.escape(k, quote=False)}</rdf:li>" for k in doc.keywords)
        keywords_xml = f"""
        <dc:subject>
          <rdf:Bag>
{items}
          </rdf:Bag>
        </dc:subject>"""

    hash_xml = ""
    if doc.hashes:
        for algo, digest in doc.hashes.items():
            if not re.fullmatch(r"[A-Za-z0-9_.-]+", algo):
                raise ValueError("Invalid XMP hash algorithm name")
            hash_xml += f"\n        <steg:hash_{algo}>{html.escape(digest, quote=False)}</steg:hash_{algo}>"

    xmp = f"""<?xpacket begin="\xef\xbb\xbf" id="W5M0MpCehiHzreSzNTczkc9d"?>
<x:xmpmeta xmlns:x="adobe:ns:meta/">
  <rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">
    <rdf:Description rdf:about=""
        xmlns:dc="http://purl.org/dc/elements/1.1/"
        xmlns:xmp="http://ns.adobe.com/xap/1.0/"
        xmlns:steg="http://ns.research-template.org/steganography/1.0/">
        <dc:title>
          <rdf:Alt>
            <rdf:li xml:lang="x-default">{html.escape(doc.title, quote=False)}</rdf:li>
          </rdf:Alt>
        </dc:title>{authors_xml}{keywords_xml}
        <xmp:CreateDate>{html.escape(timestamp, quote=False)}</xmp:CreateDate>
        <xmp:ModifyDate>{html.escape(timestamp, quote=False)}</xmp:ModifyDate>
        <xmp:CreatorTool>Research Template Steganography</xmp:CreatorTool>
        <steg:document_id>{html.escape(doc.document_id, quote=False)}</steg:document_id>{hash_xml}
    </rdf:Description>
  </rdf:RDF>
</x:xmpmeta>
<?xpacket end="w"?>"""

    logger.debug(f"XMP packet built ({len(xmp)} bytes)")
    return xmp
