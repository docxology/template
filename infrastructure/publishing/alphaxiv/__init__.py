"""alphaXiv (AI Track) publishing adapter."""

from .adapter import AlphaXivAdapter, validate_ai_disclosure
from .client import AlphaXivClient, AlphaXivError, parse_upload_instructions
from .models import (
    ALPHAXIV_DEFAULT_ENDPOINT,
    ALPHAXIV_MAX_PDF_BYTES,
    ALPHAXIV_MCP_PROTOCOL_VERSION,
    AlphaXivConfig,
    AlphaXivResult,
    AlphaXivUploadInstructions,
)

__all__ = [
    "ALPHAXIV_DEFAULT_ENDPOINT",
    "ALPHAXIV_MAX_PDF_BYTES",
    "ALPHAXIV_MCP_PROTOCOL_VERSION",
    "AlphaXivAdapter",
    "AlphaXivClient",
    "AlphaXivConfig",
    "AlphaXivError",
    "AlphaXivResult",
    "AlphaXivUploadInstructions",
    "parse_upload_instructions",
    "validate_ai_disclosure",
]
