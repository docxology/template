# 📋 Copypasta — Architecture Diagrams & Comparisons

> **Ready-to-use diagrams and tables** for presentations and documentation

**See also:** [Copypasta — Descriptions & Code](copypasta.md) | [Copypasta — Outreach](copypasta-outreach.md)

---

## 🗺️ System Architecture Diagrams

### 🏗️ System Overview

```mermaid
flowchart TB
    subgraph L1["Layer 1 · shared infrastructure"]
        CLI["run.sh → infrastructure.orchestration"]
        DAG["PipelineExecutor · selected stages from pipeline.yaml"]
        STAGES["scripts/pipeline/ · stage entry points"]
        CLI --> DAG --> STAGES
    end

    subgraph L2["Layer 2 · selected project"]
        SRC["src/ · research code"]
        TESTS["tests/ · project tests"]
        SCRIPTS["scripts/ · analysis entry points"]
        MANUSCRIPT["manuscript/ · source and format configuration"]
        WORKING["output/ · working artifacts"]
        TESTS -->|"exercise"| SRC
        SCRIPTS -->|"import"| SRC
        SCRIPTS -->|"produce analysis artifacts"| WORKING
    end

    STAGES -->|"test"| TESTS
    STAGES -->|"run"| SCRIPTS
    STAGES -->|"render"| MANUSCRIPT
    MANUSCRIPT -->|"rendered files"| WORKING
    WORKING -->|"validate and copy"| DELIVERY["output/&lt;qualified-name&gt;/ · deliverables"]

    classDef shared fill:#e1f5fe,stroke:#01579b,stroke-width:2px
    classDef project fill:#f3e5f5,stroke:#4a148c,stroke-width:2px
    classDef output fill:#fff3e0,stroke:#e65100,stroke-width:2px
    class CLI,DAG,STAGES shared
    class SRC,TESTS,SCRIPTS,MANUSCRIPT project
    class WORKING,DELIVERY output
```

### ⚡ Development Workflow

```mermaid
flowchart TD
    START(["Start Development"]) --> TESTS["Write Tests First"]
    TESTS --> IMPLEMENT["Implement Functionality"]
    IMPLEMENT --> VALIDATE["Run Tests and Check Coverage"]
    VALIDATE -->|Coverage below requirements| ADD_TESTS["Add Missing Tests"]
    ADD_TESTS --> VALIDATE
    VALIDATE -->|Coverage requirements met| INTEGRATION["Test Script Integration"]
    INTEGRATION --> DOCS["Update Documentation"]
    DOCS --> PIPELINE["Run Pipeline"]
    PIPELINE --> SUCCESS["Development complete"]

    classDef process fill:#e3f2fd,stroke:#1565c0,stroke-width:2px
    classDef decision fill:#fff3e0,stroke:#e65100,stroke-width:2px
    classDef success fill:#e8f5e8,stroke:#2e7d32,stroke-width:2px

    class TESTS,IMPLEMENT,VALIDATE,ADD_TESTS,INTEGRATION,DOCS,PIPELINE process
    class START,SUCCESS success
```

### 📊 Output Generation Flow

```mermaid
flowchart LR
    SRC["Tested project code"] --> ANALYSIS["Run project analysis"]
    ANALYSIS --> ARTIFACTS["Figures, data, manuscript variables"]
    MANUSCRIPT["Manuscript sources and configuration"] --> RENDER["Render configured formats"]
    ARTIFACTS --> RENDER
    RENDER --> VALIDATE["Validate working outputs"]
    VALIDATE --> COPY["Copy deliverables to root output"]

    classDef input fill:#e8f5e8,stroke:#2e7d32,stroke-width:2px
    classDef process fill:#e3f2fd,stroke:#1565c0,stroke-width:2px
    classDef output fill:#fff3e0,stroke:#e65100,stroke-width:2px
    class SRC,MANUSCRIPT input
    class ANALYSIS,RENDER,VALIDATE process
    class ARTIFACTS,COPY output
```

---

## 📊 Template Features

| Feature | What the template provides |
| --- | --- |
| Project structure | Shared infrastructure and independent project code, tests, and manuscripts |
| Testing | Separate infrastructure and project coverage checks |
| Pipeline | Declared stages for analysis, configured renders, validation, and copying |
| Figures and cross-references | Figure registries and manuscript labels linked during rendering |
| Documentation | Generated API, roster, and pipeline tables with drift checks |

---

## 🔗 Quick Links Section

### 🌐 Essential URLs

🔗 **[GitHub Template](https://github.com/docxology/template)** — Click "Use this template"
📚 **[Documentation](https://github.com/docxology/template#readme)** — Project overview
🐛 **[Issues](https://github.com/docxology/template/issues)** — Report bugs & request features
💬 **[Discussions](https://github.com/docxology/template/discussions)** — Join the community

### 🚀 Key Features to Highlight

✅ **Test-driven development** with coverage
✅ **Automated PDF generation** from markdown
✅ **Professional LaTeX output** with cross-referencing
✅ **Automated figure generation** from Python scripts
✅ **Cross-referencing system** for equations & figures
✅ **Standardized project structure** for consistency
✅ **Thin orchestrator pattern** for maintainability
✅ **Configured document outputs** for review and publication workflows

### 📖 Documentation Navigation

🚀 **[How To Use Guide](../core/how-to-use.md)** — Usage guide from basic to advanced
🏗️ **[Architecture Guide](../core/architecture.md)** — System design overview
⚡ **[Workflow Guide](../core/workflow.md)** — Development process
📝 **[Manuscript Semantics](../guides/manuscript-semantics.md)** — Writing and formatting
🎯 **[Public Exemplar Roster](../_generated/active_projects.md)** — Tracked public examples
🔧 **[Thin Orchestrator Summary](../architecture/thin-orchestrator-summary.md)** — Pattern implementation
🗺️ **[Development Roadmap](../development/roadmap.md)** — Future plans
🤝 **[Contributing Guide](../development/contributing.md)** — How to contribute
❓ **[FAQ](../reference/faq.md)** — Common questions

---

**Related:** [Copypasta — Descriptions & Code](copypasta.md) | [Copypasta — Outreach](copypasta-outreach.md)
