# Infrastructure Module Reference {#sec:packages}

The inventory counts 1403 Python files under 31 immediate subdirectories of `infrastructure/`. Discovery skips names starting with a dot or underscore. The 28 directories with an `__init__.py` file form the package list below. Each count includes Python files in nested directories. The count measures the size of the source tree in files and gives no estimate of execution time.

## Planning and running a study

### `infrastructure.project` (127 files)

Discovers project workspaces and checks their layout.

### `infrastructure.research` (3 files)

Defines research stages and their expected outputs.

### `infrastructure.methods` (10 files)

Connects the manuscript's methods to an ordered plan of executable stages.

### `infrastructure.core` (206 files)

Reads pipeline settings, logs events and records checkpoints.

### `infrastructure.orchestration` (14 files)

Connects the interactive menus to the commands that run each stage.

### `infrastructure.doctor` (14 files)

Diagnoses checkout problems and supports reversible repairs.

## Sources and analysis

### `infrastructure.fonds` (6 files)

Manages curated collections of datasets, references and evidence.

### `infrastructure.search` (77 files)

Queries literature indexes, local collections and scientific databases.

### `infrastructure.reference` (16 files)

Parses citations and converts bibliographic records.

### `infrastructure.scientific` (4 files)

Checks numerical stability and measures function performance.

### `infrastructure.autoresearch` (11 files)

Checks whether a project is ready for automated research runs.

### `infrastructure.sia` (10 files)

Validates task layouts and records metrics across iterative experiments.

## Writing and review

### `infrastructure.documentation` (23 files)

Maintains figure registries, glossaries and API indexes.

### `infrastructure.prose` (9 files)

Analyzes readability and processes Markdown.

### `infrastructure.llm` (57 files)

Prepares prompts and runs optional review and translation tasks.

### `infrastructure.skills` (8 files)

Reads `SKILL.md` descriptors and builds a registry of available skills.

### `infrastructure.tools` (6 files)

Registers tools that projects can invoke.

## Checking the evidence

### `infrastructure.formal_contracts` (5 files)

Checks manuscript blocks against declared evidence requirements.

### `infrastructure.rules` (6 files)

Checks project transitions and the rules for running pipeline stages.

### `infrastructure.benchmark` (4 files)

Scores benchmark runs and compares results against acceptance criteria.

### `infrastructure.provenance` (9 files)

Records which sources and runs produced an artifact and which claims it supports.

### `infrastructure.validation` (91 files)

Checks Markdown, rendered documents and artifact integrity.

### `infrastructure.reporting` (437 files)

Reads test and coverage results and checks publication evidence.

## Rendering and distribution

### `infrastructure.metadata` (3 files)

Normalizes repository addresses and prepares publication metadata.

### `infrastructure.rendering` (135 files)

Converts manuscript sources into documents, web pages and slides.

### `infrastructure.steganography` (15 files)

Produces optional watermarks and file digests.

### `infrastructure.transmission` (6 files)

Creates and checks the pages that identify a rendered release.

### `infrastructure.publishing` (91 files)

Formats citations, prepares release bundles and connects to archives.

## Supporting directories

The inventory also includes `infrastructure/config` for shared settings, `infrastructure/docker` for container builds and `infrastructure/logrotate.d` for log rotation. These directories account for the difference between the two counts in the abstract.
