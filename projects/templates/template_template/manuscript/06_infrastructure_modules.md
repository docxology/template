# Infrastructure Module Reference {#sec:packages}

The inventory counts ${total_infra_python_files} Python files under ${module_count} immediate subdirectories of `infrastructure/`. Discovery skips names starting with a dot or underscore. The ${importable_package_count} directories with an `__init__.py` file form the package list below. Each count includes Python files in nested directories. The count measures the size of the source tree in files and gives no estimate of execution time.

## Planning and running a study

### `infrastructure.project` (${module_project_python_file_count} files)

Discovers project workspaces and checks their layout.

### `infrastructure.research` (${module_research_python_file_count} files)

Defines research stages and their expected outputs.

### `infrastructure.methods` (${module_methods_python_file_count} files)

Connects the manuscript's methods to an ordered plan of executable stages.

### `infrastructure.core` (${module_core_python_file_count} files)

Reads pipeline settings, logs events and records checkpoints.

### `infrastructure.orchestration` (${module_orchestration_python_file_count} files)

Connects the interactive menus to the commands that run each stage.

### `infrastructure.doctor` (${module_doctor_python_file_count} files)

Diagnoses checkout problems and supports reversible repairs.

## Sources and analysis

### `infrastructure.fonds` (${module_fonds_python_file_count} files)

Manages curated collections of datasets, references and evidence.

### `infrastructure.search` (${module_search_python_file_count} files)

Queries literature indexes, local collections and scientific databases.

### `infrastructure.reference` (${module_reference_python_file_count} files)

Parses citations and converts bibliographic records.

### `infrastructure.scientific` (${module_scientific_python_file_count} files)

Checks numerical stability and measures function performance.

### `infrastructure.autoresearch` (${module_autoresearch_python_file_count} files)

Checks whether a project is ready for automated research runs.

### `infrastructure.sia` (${module_sia_python_file_count} files)

Validates task layouts and records metrics across iterative experiments.

## Writing and review

### `infrastructure.documentation` (${module_documentation_python_file_count} files)

Maintains figure registries, glossaries and API indexes.

### `infrastructure.prose` (${module_prose_python_file_count} files)

Analyzes readability and processes Markdown.

### `infrastructure.llm` (${module_llm_python_file_count} files)

Prepares prompts and runs optional review and translation tasks.

### `infrastructure.skills` (${module_skills_python_file_count} files)

Reads `SKILL.md` descriptors and builds a registry of available skills.

### `infrastructure.tools` (${module_tools_python_file_count} files)

Registers tools that projects can invoke.

## Checking the evidence

### `infrastructure.formal_contracts` (${module_formal_contracts_python_file_count} files)

Checks manuscript blocks against declared evidence requirements.

### `infrastructure.rules` (${module_rules_python_file_count} files)

Checks project transitions and the rules for running pipeline stages.

### `infrastructure.benchmark` (${module_benchmark_python_file_count} files)

Scores benchmark runs and compares results against acceptance criteria.

### `infrastructure.provenance` (${module_provenance_python_file_count} files)

Records which sources and runs produced an artifact and which claims it supports.

### `infrastructure.validation` (${module_validation_python_file_count} files)

Checks Markdown, rendered documents and artifact integrity.

### `infrastructure.reporting` (${module_reporting_python_file_count} files)

Reads test and coverage results and checks publication evidence.

## Rendering and distribution

### `infrastructure.metadata` (${module_metadata_python_file_count} files)

Normalizes repository addresses and prepares publication metadata.

### `infrastructure.rendering` (${module_rendering_python_file_count} files)

Converts manuscript sources into documents, web pages and slides.

### `infrastructure.steganography` (${module_steganography_python_file_count} files)

Produces optional watermarks and file digests.

### `infrastructure.transmission` (${module_transmission_python_file_count} files)

Creates and checks the pages that identify a rendered release.

### `infrastructure.publishing` (${module_publishing_python_file_count} files)

Formats citations, prepares release bundles and connects to archives.

## Supporting directories

The inventory also includes `infrastructure/config` for shared settings, `infrastructure/docker` for container builds and `infrastructure/logrotate.d` for log rotation. These directories account for the difference between the two counts in the abstract.
