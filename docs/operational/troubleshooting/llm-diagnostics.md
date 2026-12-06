# LLM Diagnostics & Configuration Reference

> **Environment variables, diagnostic commands, and performance tuning** for LLM review features

**Quick Reference:** [LLM Troubleshooting](llm-review.md) | [LLM Integration](../../../infrastructure/llm/AGENTS.md) | [Configuration](../config/configuration.md)

For common issues and solutions, see [llm-review.md](llm-review.md). This document covers environment variables, diagnostic commands, and performance optimization.

Default pytest runs for `tests/infra_tests/llm/` use HTTP stubs, not your daemon; see the “Deterministic tests” section in [llm-review.md](llm-review.md).

Prepare the root environment and render the selected project's PDF before
running review. The pipeline selects these stages with `--mode live`. Review
the current stage result and policy-bound receipt before interpreting an exit
`2` as a skip. [Headless deployment](../../CLOUD_DEPLOY.md)

---

## Environment Variables

### LLM Configuration

| Variable | Default | Description |
|----------|---------|-------------|
| `OLLAMA_HOST` | `http://localhost:11434` | Ollama server URL |
| `OLLAMA_MODEL` | `gemma3:4b` | Default model used by the review workflow |
| `OLLAMA_AUTO_START` | `true` | Allow the review workflow to start Ollama automatically |
| `LLM_MAX_INPUT_LENGTH` | `500000` | Max characters to send to LLM (0 = unlimited) |
| `LLM_REVIEW_TIMEOUT` | `300` | Timeout per review in seconds |
| `LLM_LONG_MAX_TOKENS` | `16384` | Maximum tokens per review response |
| `LLM_CONTEXT_WINDOW` | `131072` | Context window size (128K default; raise for larger-context models) |
| `LOG_LEVEL` | `1` | Logging verbosity (0=DEBUG, 1=INFO, 2=WARN, 3=ERROR) |

### Usage Examples

```bash
# Enable debug logging
export LOG_LEVEL=0

# Increase timeout for slow models
export LLM_REVIEW_TIMEOUT=600

# Limit input for smaller models
export LLM_MAX_INPUT_LENGTH=100000

# Run with custom settings
uv run --no-sync python scripts/pipeline/stage_06_llm_review.py --project templates/template_code_project --reviews-only
```

---

## Diagnostic Commands

### Check Ollama Status

```bash
# Basic status check
curl --fail --max-time 5 "${OLLAMA_HOST:-http://localhost:11434}/api/tags"

# List available models
ollama list

# Check loaded models
ollama ps

# Test model directly
ollama run gemma3:4b "Test query"
```

### Check LLM Review System

```bash
# Check script imports
uv run python -c "from infrastructure.llm.core.client import LLMClient; print('OK')"

# Check Ollama utilities
uv run python -c "from infrastructure.llm.utils.ollama import is_ollama_running; print(is_ollama_running())"

# Test LLM client
uv run python -c "
from infrastructure.llm.core.client import LLMClient
client = LLMClient()
print('Available:', client.check_connection())
"
```

### Run Tests

```bash
# Fake Ollama HTTP coverage
uv run pytest tests/infra_tests/llm/ -m "not requires_ollama" -v

# Real-daemon smoke coverage
uv run pytest tests/infra_tests/llm/ -m requires_ollama -v
```

### Check PDF and Text Extraction

```bash
# Inspect text extraction on the same combined PDF that review reads
pdf=projects/templates/template_code_project/output/pdf/template_code_project_combined.pdf
uv run --no-sync python - "$pdf" <<'PY'
import sys
from pypdf import PdfReader

reader = PdfReader(sys.argv[1])
print(f"Pages: {len(reader.pages)}")
print(reader.pages[0].extract_text()[:200])
PY
```

### Review Generated Files

```bash
# List the files produced for the exemplar's configured reviews
review_dir=projects/templates/template_code_project/output/llm
ls -la "$review_dir"
cat "$review_dir/review_metadata.json"
```

### Check Logs

```bash
# Keep the stage exit code even when copying its output to a log
set -o pipefail
export LOG_LEVEL=0
mkdir -p output
uv run --no-sync python scripts/pipeline/stage_06_llm_review.py \
  --project templates/template_code_project --reviews-only 2>&1 | tee output/llm_review.log

# Review log file
rg -i 'error|skip|blocked' output/llm_review.log
```

---

## Performance Optimization

### Model Selection

**For speed:**
- Use smaller models: `smollm2`, `gemma2:2b`
- Faster response times
- Lower memory usage

**For quality:**
- Use larger models: `gemma3:4b`, `llama3-gradient`
- Better review quality
- Larger context windows

### Input Optimization

```bash
# For long manuscripts, limit input
export LLM_MAX_INPUT_LENGTH=250000  # ~62K tokens

# For short manuscripts, allow full content
export LLM_MAX_INPUT_LENGTH=0  # Unlimited
```

### Timeout Tuning

```bash
# For fast models
export LLM_REVIEW_TIMEOUT=180  # 3 minutes

# For slow models or long inputs
export LLM_REVIEW_TIMEOUT=600  # 10 minutes
```

---

## Common Error Patterns

**Connection errors:**
- Ollama not running → Start Ollama server
- Port blocked → Check firewall/network
- Wrong URL → Verify Ollama base URL

**Model errors:**
- No models installed → Install recommended model
- Model not loaded → Preload model or wait for auto-load
- Out of memory → Use smaller model or free memory

**Timeout errors:**
- Model too slow → Use faster model or increase timeout
- Input too long → Reduce input size or use larger context model
- System overloaded → Free system resources

---

## See Also

- [LLM Troubleshooting](llm-review.md) — Common issues and solutions
- [LLM Integration](../../../infrastructure/llm/AGENTS.md) — LLM system documentation
- [Configuration](../config/configuration.md) — Configuration system
- [LLM Standards](../../rules/llm_standards.md) — LLM development standards
