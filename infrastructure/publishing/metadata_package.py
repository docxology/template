"""Backwards-compat shim: the module moved to ``infrastructure.metadata``.

Historical import paths keep resolving; new code imports
``infrastructure.metadata.metadata_package`` directly.
"""

from infrastructure.metadata.metadata_package import (
    EbookPublicationMetadata,
    ebook_metadata_from_config,
    generate_epub_opf,
    generate_metadata_json,
    generate_metadata_package,
    generate_onix_xml,
)

__all__ = [
    "EbookPublicationMetadata",
    "ebook_metadata_from_config",
    "generate_epub_opf",
    "generate_metadata_json",
    "generate_metadata_package",
    "generate_onix_xml",
]
