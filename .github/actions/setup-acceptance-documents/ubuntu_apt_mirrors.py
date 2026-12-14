"""Finite Ubuntu mirror priority policy for the prepared GitHub Actions runner.

The host policy follows Canonical cloud-init's ec2_region namespace and the
34 standard commercial AWS regions reviewed on 2026-10-30. It does not claim
that an unobserved hosted mirror file has any particular byte hash.

Sources:
https://github.com/canonical/cloud-init/blob/90f8d467c851c559a84a42f2e37c71f9cc4ba377/config/cloud.cfg.tmpl
https://github.com/canonical/cloud-init/blob/90f8d467c851c559a84a42f2e37c71f9cc4ba377/templates/sources.list.ubuntu.deb822.tmpl
https://docs.aws.amazon.com/global-infrastructure/latest/regions/aws-regions.html
https://github.com/actions/runner-images/blob/c74a28e5f8943ae6a39cac7c3701dd6bd0a2ea51/images/ubuntu/scripts/build/configure-apt-sources.sh
"""

# Admit reviewed regions explicitly; an unknown future region fails closed.
_EC2_REGIONS = (
    "af-south-1",
    "ap-east-1",
    "ap-east-2",
    "ap-northeast-1",
    "ap-northeast-2",
    "ap-northeast-3",
    "ap-south-1",
    "ap-south-2",
    "ap-southeast-1",
    "ap-southeast-2",
    "ap-southeast-3",
    "ap-southeast-4",
    "ap-southeast-5",
    "ap-southeast-6",
    "ap-southeast-7",
    "ca-central-1",
    "ca-west-1",
    "eu-central-1",
    "eu-central-2",
    "eu-north-1",
    "eu-south-1",
    "eu-south-2",
    "eu-west-1",
    "eu-west-2",
    "eu-west-3",
    "il-central-1",
    "me-central-1",
    "me-south-1",
    "mx-central-1",
    "sa-east-1",
    "us-east-1",
    "us-east-2",
    "us-west-1",
    "us-west-2",
)
_PRIMARY_HOSTS = ("azure.archive.ubuntu.com", *(f"{region}.ec2.archive.ubuntu.com" for region in _EC2_REGIONS))
_FALLBACKS = tuple(
    (f"{region}.ec2.archive.ubuntu.com", priority)
    for region, priority in zip(("us-east-1", "us-west-2", "eu-west-1"), (4, 5, 6))
)


def _rows(host: str, primary_priority: int, archive_priority: int) -> bytes:
    return (
        f"http://{host}/ubuntu/\tpriority:{primary_priority}\n"
        f"https://archive.ubuntu.com/ubuntu/\tpriority:{archive_priority}\n"
        "https://security.ubuntu.com/ubuntu/\tpriority:3\n"
    ).encode("ascii")


def _fallback_rows(host: str) -> bytes:
    return b"".join(
        f"http://{fallback}/ubuntu/\tpriority:{priority}\n".encode("ascii")
        for fallback, priority in _FALLBACKS
        if fallback != host
    )


# Exact serialization gives the three reviewed rows, fixed paths/protocols and
# only the two reviewed priority permutations. Outputs append the three reviewed
# regional fallbacks, omitting a fallback that duplicates the current primary.
# Already-extended outputs are also exact accepted inputs, making this idempotent.
# No URL or whitespace normalization occurs.
_PREFERRED_BY_INPUT = {
    _rows(host, primary, archive): _rows(host, 2, 1) + _fallback_rows(host)
    for host in _PRIMARY_HOSTS
    for primary, archive in ((1, 2), (2, 1))
}
_PREFERRED_BY_INPUT.update({output: output for output in _PREFERRED_BY_INPUT.values()})

# The rolled ubuntu-24.04 image renders cloud-init's DEB822 template with the
# Azure primary, then applies configure-apt-sources.sh's reviewed sed rewrite of
# the primary/security hosts to the priority mirror list. This is the exact
# post-rewrite content; its SHA-256 was observed as the action's
# ubuntu_sources_sha256 on the ubuntu24/20261129.29 image. Exact bytes only:
# comment or stanza drift fails closed until reviewed.
_DEB822_PREFERRED = b"""\
## Note, this file is written by cloud-init on first boot of an instance
## modifications made here will not survive a re-bundle.
##
## If you wish to make changes you can:
## a.) add 'apt_preserve_sources_list: true' to /etc/cloud/cloud.cfg
##     or do the same in user-data
## b.) add supplemental sources in /etc/apt/sources.list.d
## c.) make changes to template file
##      /etc/cloud/templates/sources.list.ubuntu.deb822.tmpl
##

# See http://help.ubuntu.com/community/UpgradeNotes for how to upgrade to
# newer versions of the distribution.

## Ubuntu distribution repository
##
## The following settings can be adjusted to configure which packages to use from Ubuntu.
## Mirror your choices (except for URIs and Suites) in the security section below to
## ensure timely security updates.
##
## Types: Append deb-src to enable the fetching of source package.
## URIs: A URL to the repository (you may add multiple URLs)
## Suites: The following additional suites can be configured
##   <name>-updates   - Major bug fix updates produced after the final release of the
##                      distribution.
##   <name>-backports - software from this repository may not have been tested as
##                      extensively as that contained in the main release, although it includes
##                      newer versions of some applications which may provide useful features.
##                      Also, please note that software in backports WILL NOT receive any review
##                      or updates from the Ubuntu security team.
## Components: Aside from main, the following components can be added to the list
##   restricted  - Software that may not be under a free license, or protected by patents.
##   universe    - Community maintained packages. Software in this repository receives maintenance
##                 from volunteers in the Ubuntu community, or a 10 year security maintenance
##                 commitment from Canonical when an Ubuntu Pro subscription is attached.
##   multiverse  - Community maintained of restricted. Software from this repository is
##                 ENTIRELY UNSUPPORTED by the Ubuntu team, and may not be under a free
##                 licence. Please satisfy yourself as to your rights to use the software.
##                 Also, please note that software in multiverse WILL NOT receive any
##                 review or updates from the Ubuntu security team.
##
## See the sources.list(5) manual page for further settings.
Types: deb
URIs: mirror+file:/etc/apt/apt-mirrors.txt
Suites: noble noble-updates noble-backports
Components: main universe restricted multiverse
Signed-By: /usr/share/keyrings/ubuntu-archive-keyring.gpg

## Ubuntu security updates. Aside from URIs and Suites,
## this should mirror your choices in the previous section.
Types: deb
URIs: mirror+file:/etc/apt/apt-mirrors.txt
Suites: noble-security
Components: main universe restricted multiverse
Signed-By: /usr/share/keyrings/ubuntu-archive-keyring.gpg
"""
_DEB822_MIRROR_LINE = b"URIs: mirror+file:/etc/apt/apt-mirrors.txt"
_DEB822_SECURITY_URI = b"http://security.ubuntu.com/ubuntu/"
_DEB822_PRIMARY_URIS = (
    b"http://azure.archive.ubuntu.com/ubuntu/",
    b"http://archive.ubuntu.com/ubuntu/",
    b"http://us-east-2.ec2.archive.ubuntu.com/ubuntu/",
)


def _deb822_reviewed_input(primary: bytes) -> bytes:
    """Rebuild the reviewed pre-rewrite rendering for one reviewed primary host."""
    direct_primary = _DEB822_PREFERRED.replace(_DEB822_MIRROR_LINE, b"URIs: " + primary, 1)
    return direct_primary.replace(_DEB822_MIRROR_LINE, b"URIs: " + _DEB822_SECURITY_URI, 1)


# The reviewed direct hosts rewrite to the same mirror-list delegation the image
# script applies; the rewritten file is an exact accepted input (idempotent).
_PREFERRED_BY_INPUT.update({_deb822_reviewed_input(primary): _DEB822_PREFERRED for primary in _DEB822_PRIMARY_URIS})
_PREFERRED_BY_INPUT[_DEB822_PREFERRED] = _DEB822_PREFERRED
MAX_MIRROR_BYTES = max(map(len, _PREFERRED_BY_INPUT))


def prefer_primary_archive(data: bytes) -> bytes:
    """Return the approved priority swap and regional fallbacks, preserving row order."""
    if type(data) is not bytes:
        raise ValueError("Ubuntu mirror input must be bytes")
    try:
        return _PREFERRED_BY_INPUT[data]
    except KeyError:
        raise ValueError("Refusing an unknown Ubuntu APT mirror list") from None
