# setup-acceptance-documents

Prepares Source-pinned document prerequisites on an isolated GitHub-hosted runner.
Call after checkout and the caller's locked Python dependency sync. The `mode`
input accepts exactly `native` (the default) or `converter`, validated before
cache restoration or setup. Both modes prepare Pandoc 3.11 and crossref v0.3.25a
with their unchanged JSON API. Native mode additionally prepares TeX, native
readers and JuliaMono. Routine infrastructure smoke selects converter and
prepares its declared readers and TeX separately; ordinary project tests request
native for EDA and converter for the other capability-matrix cells.

[`infrastructure/config/native-document-providers.json`](../../../infrastructure/config/native-document-providers.json)
is the single pin source. macOS retains the exact official release archives,
lengths, SHA-256 digests and selected executable members. Linux x86_64 builds
the [Root-owned recipe](../../../infrastructure/config/native-document-build.nix)
against the [immutable reviewed upstream commit](https://github.com/lierdakil/pandoc-crossref/tree/e6c2ae3418dcf63f974802f8b7c105ebc299706c).
Its upstream haskell.nix/Hackage lock remains pinned. The adjacent complete Root
Cabal freeze selects GHC 9.12.2's actual boot packages while preserving every
nonboot version pin; `-fobject-determinism` applies to every compiled project
package/component, not only executable `Main`. GHC 9.8.4's upstream declaration
and original freeze remain separately authenticated: that compiler does not
provide deterministic object generation and cannot supply stable whole-body pins.
No unpinned host GHC or latest package set is admitted. Source builds use two
concurrent jobs and two cores; a derivation/store path never replaces the complete
executable's Source-owned hash and length.

The tracked [ordering source patch](../../../infrastructure/config/native-document-ghc-pkg-cache-order.patch)
sorts installed unit IDs at the actual `ghc-pkg` serialization producer and
preload units inside the compiler. Object determinism alone did not prevent
different archive link orders. The standard GHC 9.12.2 constructor compiles both
corrections while retaining its dependency metadata and `ghc.package` binding.
The second [provider-way patch](../../../infrastructure/config/native-document-ghc-provider-ways.patch)
omits only unused profiling library/RTS ways and generated compiler documentation;
normal/shared libraries, debug RTS, optimization and standard build phases stay.
Both executable `keepConfigFiles` settings retain the actual consumed caches.
No linker-flag sorting, binary-cache rewriting or fake command supplies determinism.

The strict shared parser rejects unsupported hosts and malformed fields in any
manifest branch; there is no official-static-Linux or version fallback.

Linux first uses the caller's prepared Python to validate the signed Ubuntu
mirror source and prefer its reviewed official HTTPS archive. Only recognized
mirror-list priorities change; URLs, fallback mirrors, package trust and bounded
APT attempts remain unchanged. If Nix is absent, the action installs Ubuntu
Noble's signed `nix-bin` and `nix-setup-systemd` packages, not a remote shell
installer. Noninteractive sudo uses an initialized local store and isolated build
users on this disposable runner; no systemd daemon/socket startup is required.
Only the reviewed signed NixOS, IOG and crossref Cachix caches are selected;
flake-supplied configuration and the optional undo.it cache are not accepted.

The closed v4 Source preparation CLI holds and hashes the Root recipe, freeze
and exact ordered pair of compiler patches before acquisition, then evaluates
private copies of all four inputs. It checks the
actual upstream revision and complete NAR, original lock/freeze and compiler
declaration, evaluated compiler/plan/provider derivations and outputs, recursive
dependency derivations, resolved freeze, completed build and verified runtime
closure. Each actual executable must match its Source-declared whole-body
SHA-256 and length and have a real installed glibc ELF `PT_INTERP`; no binary
instrumentation or wrapper is substituted. Canonical single-member `tar.xz`
archives retain those unchanged binaries. Compression bytes and build JSON are
transport/provenance, not authenticity: the pinned executable body is authoritative.
Linux uses fast XZ transport encoding with unchanged canonical member headers.
The 64 MiB compressed and 512 MiB executable ceilings, complete archive decoding
and exact whole-executable pins still apply. Compression is preparation work,
not a reason to increase the test clock or add another preparation allocation.
The Nix output GC root remains in its separate private runtime directory, outside
the public tool assets handed to the isolated CI user. The full store closure
stays installed; the execution profile still refuses escaping asset symlinks.
Preparation failures block observation and never certify an acceptance gate.

APT update and install commands use 20-second HTTP/HTTPS connection and
data-idle bounds with one additional acquisition attempt. A stalled mirror
returns control to APT without changing the reviewed fallback URLs, signature
checks, package selections or overall job budgets. This is not a total
installation deadline or an acceptance result.

In native mode, the action prepares pinned Pandoc and crossref before the shared system-dependency
audit, then installs one frozen Linux TeX tree and its selected native readers;
macOS prepares BasicTeX and native readers. Jobs that use Chrome on macOS
select the [installed application](../check-browser/README.md) after the
documentation linter. Keeping browser selection in those jobs allows the Linux
document store to reuse its unchanged build inputs. Both platforms probe the selected
Pandoc/crossref, XeLaTeX, BibTeX, `pdftoppm`, and `pdffonts` executables. Linux
selects the upstream plain-generic collection, which supplies `soul.sty` for the
selected Pandoc highlighting preamble. Both platforms resolve `soul.sty` with
`kpsewhich`, require its actual file, and record its provider path and SHA-256
before document tests. Call it
once per job before document tests; native mode runs the unchanged LaTeX
package validator with `python-executable` (default `.venv/bin/python`). The
common acceptance job selects `output/runtime-envs/3.14/bin/python`. Every Linux
caller and every native caller must provide this already locked executable.
Only converter-only macOS may use its already installed stdlib `python3` when
that executable is absent. No route bootstraps, syncs or reconciles Python.
A missing required interpreter or validator failure stops setup.

The archive cache contains only the official macOS document, JuliaMono and
frozen TeX archives, plus the complete Source-built Linux document archives.
Its key binds OS, architecture, validated mode, manifest and preparation sources.
Every reuse checks complete bounded physical archive bytes and its selected
member: official archives retain their exact compressed SHA-256/length; Linux
members must equal the exact Source binary pins. Corruption blocks preparation.

Linux store-producer callers opt into `nix-store-cache: "true"`, which restores
the pinned `/nix/store` and its complete `/nix/var/nix/db` registrations from the
Actions cache after the package install and before the genuine preparation. The
key binds runner OS, architecture, mode, provider manifest, recipes, patches,
and preparation code. Replay capture and restoration use their own exact
run-and-attempt checks. Edits to the replay serializer leave the provider
cache key valid.

The [migration record](cache-key-migration.json) matches this exact Linux
converter recipe to two compatible stores. The preparation steps differ
only in cache selection, the location of a macOS browser check and
native-only font preparation after the cache save. A miss
on the primary key permits one exact seed lookup. Preparation verifies the
source pins, derivations and executable bodies before saving the primary
key. A different recipe, provider manifest, platform or mode keeps its own
key. External provider roots do not use this migration. The TeX entry
separately preserves the unchanged frozen installation recipe. The disposable store is
root-owned, so the action lends it to the unprivileged cache transport and
returns it to `root:nixbld` custody before preparation and snapshot capture.
Extracted tools, TeX trees, fonts, environments, build receipts and test
outcomes are not cached as acceptance results; the store cache is preparation
DATA, never an acceptance result.

The Root policy census transports the complete same-run store. CI and required
acceptance transport the verified replay closure. That closure includes the pinned
provider outputs, every declared output of their derivations (preparation
resolves and reads the plan's freeze output, which has no Refs edge), the
registered Hadrian plan derivation and its realized outputs, and the producer's
fetched sources. Reusing the Hadrian plan during compiler evaluation avoids
building it again from the Hackage index on each replay consumer. It still
carries the complete producer registration
database, so every excluded build-only path stays attested by its genuine
registered NAR hash. Restore recomputes `closure(roots)` from that complete
database and fails closed unless the transported NARs and their registrations
match exactly.

`native_document_preparation` retains command stdout/signed exits, frozen
inputs, recursive derivations, runtime closure and actual selected/prepared
paths in the fresh preparation directory. Its
`document-provider-provenance.json` is explicitly preparation-only with
`runtime_acceptance: false`; native TeX provenance includes that record.
Neither provenance nor a cache hit replaces the genuine Original/Current
process, archive/body, loader, map, memory, lifecycle and readback admissions.
When a Linux provider command fails, the action retains its original captured Nix
stdout and command/exit JSON for thirty days as a uniquely named
`document-provider-preparation-…` artifact. Stderr remains in the original job
log. Only those bounded command files are uploaded, never a recursive Source
tree, compiler store or runtime. The original failure remains a failure; this
diagnostic supplies neither a retry nor acceptance evidence.

Converter preparation supports the ordinary tests that require Pandoc and
crossref; it cannot provide evidence for native-format acceptance. No test,
coverage threshold or required acceptance gate is removed. The effect on runtime
and hosted cost must be measured after genuine execution.

See [AGENTS.md](AGENTS.md) for ownership and cleanup requirements.

## External converter callers

Pin both the action and the `docxology/template` checkout to full commit SHAs.
Check out Template into a separate directory with credentials persistence
disabled, then run `uv sync --locked --project .ci-template-sdk` with the
selected Python. Set `mode: converter`, `source-root: .ci-template-sdk`,
`source-sha` to the exact checkout SHA, and `python-executable` to
`${{ github.workspace }}/.ci-template-sdk/.venv/bin/python`. The pinned checkout
must contain the provider entrypoint and manifest.

The action verifies Template's checkout root, origin, HEAD and lock inputs.
It loads provider code and pins from a private export of that commit and keys
the external archive cache on the same commit. The caller's locked Python
environment runs the provider checks on Linux and macOS. Call this action
before making any local changes to Template's lock or project metadata.

## Frozen Linux TeX and tagged-PDF capability

Native Linux preparation installs one upstream TeX Live 2025 final tree from
the [official historical repository](https://www.tug.org/texlive/acquire.html#past).
The installer dated 2026-03-01 and repository database retain exact Source-pinned
lengths and SHA-256 digests. The installer verifies its package downloads from
that frozen repository; a closing database hash check rejects repository drift.
The selected basic, LaTeX, LuaTeX, XeTeX, scientific, bibliography, recommended
font and plain-generic collections replace the former Debian TeX package union.
Documentation and package sources are excluded, and installation has a 2,400-second
bound with 30 seconds for termination. All TeX executables select that same tree
on PATH. Converter mode and the prepared Python environment remain unchanged.

The pristine installed tree (`/usr/local/share/template-texlive-2025-final`) is
cached with key `texlive-<runner.os>-<action recipe SHA-256>`; the recipe hash
binds the frozen repository, installer/database digests, complete profile and
this wiring, so a changed distribution cannot reuse an older tree. Restore runs
before installation. A hit proves the selected `tlmgr` and `kpsewhich`, the
`TEXMFLOCAL`/`TEXMFSYSVAR` inside the tree and a resolvable `latex.ltx`, then
skips the 2,400-second install and registers `bin/x86_64-linux` on PATH. A miss
removes the empty runner-owned staging directory and runs the genuine bounded
install; the tree is saved only after that install succeeds and before JuliaMono
registers its faces, so run-specific font additions are never baked into the
cached recipe. The cache transport is unprivileged: only the disposable staging
TEXDIR is handed to it, and the restored copy returns to `root:root` custody.
The installation's durable writes stay inside TEXDIR (`TEXMFLOCAL`,
`TEXMFSYSCONFIG` and `TEXMFSYSVAR` live inside it, and path adjustment is
disabled); per-user `~/.texlive2025` trees are recreated on demand, and the
separately verified JuliaMono archive plus system font registration are rebuilt
per run, so neither belongs in the TeX cache. A restore hit is preparation DATA
only and never establishes native capability.

The independent equation reader isolates `TEXMFLOCAL` as well as the user
trees. After the pristine cache save, Linux installs the four pinned
JuliaMono faces in the disposable `texmf-dist` and rebuilds its file index.
Preparation checks that ordinary and isolated Kpathsea lookups resolve
the same verified files with `TTFONTS` removed. The reader retains its
original distribution allowlist and records the actual dependencies.

This coherent snapshot includes the LaTeX tagging interface documented by the
[LaTeX project](https://www.latex-project.org/publications/2025-UFi-FMi-TUB-tb143fischer-tagging25.pdf).
Do not transplant current packages into the older Debian engine or substitute
a mutable current CTAN repository. A selected version, successful installer,
package inventory or cache never establishes native capability: the real tagged
PDF test must execute and pass without skips on the exact candidate Source.

Native preparation records actual executable versions, resolved paths, hashes,
and resolved LaTeX/tagpdf/metadata provider hashes in
`$RUNNER_TEMP/template-acceptance-document-provenance.json`. The focused probe
retains that record with its original wrapper streams. Genuine setup failures,
test skips and failed original exits remain failures.
