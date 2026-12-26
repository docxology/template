"""Machine-checkable conformance audits for standalone docxology repositories.

Public entry points:

- :func:`audit_repo` audits one repository against the default public/private
  profile, an optional ``compliance_profile.yaml``, and declared exemptions.
- :func:`audit_fleet` audits every standalone repository directly under a base
  directory and emits one machine-readable aggregate.
- :func:`write_stubs` writes non-destructive stubs for missing documentation
  files without overwriting existing content.
- :func:`load_profile` and :func:`default_profile` expose the profile contract.
"""

from infrastructure.project.standalone_conformance.checks import (
    audit_fleet,
    audit_repo,
    parse_as_of,
)
from infrastructure.project.standalone_conformance.formatting import (
    format_fleet_report,
    format_report,
    format_stub_result,
    json_dump,
)
from infrastructure.project.standalone_conformance.models import (
    FLEET_SCHEMA,
    SCHEMA,
    STANDARD_NAME,
    STANDARD_VERSION,
    Check,
    ExemptionRecord,
)
from infrastructure.project.standalone_conformance.profile import (
    DEFAULT_PROFILE,
    PRIVATE_REQUIRED_FILES,
    PUBLIC_REQUIRED_FILES,
    default_profile,
    load_profile,
)
from infrastructure.project.standalone_conformance.stubs import write_stubs

__all__ = [
    "DEFAULT_PROFILE",
    "FLEET_SCHEMA",
    "PRIVATE_REQUIRED_FILES",
    "PUBLIC_REQUIRED_FILES",
    "SCHEMA",
    "STANDARD_NAME",
    "STANDARD_VERSION",
    "Check",
    "ExemptionRecord",
    "audit_fleet",
    "audit_repo",
    "default_profile",
    "format_fleet_report",
    "format_report",
    "format_stub_result",
    "json_dump",
    "load_profile",
    "parse_as_of",
    "write_stubs",
]
