"""Bibliography processing and PDF success logging utilities."""

import os
import shutil
import subprocess
import time
from collections.abc import Sequence
from pathlib import Path

from infrastructure.core.logging.utils import get_logger
from infrastructure.rendering._pdf_unicode_remap import remap_prose_unicode

logger = get_logger(__name__)

_CYRILLIC_TRANSLIT: dict[str, str] = {
    "А": "A",
    "Б": "B",
    "В": "V",
    "Г": "G",
    "Д": "D",
    "Е": "E",
    "Ё": "E",
    "Ж": "Zh",
    "З": "Z",
    "И": "I",
    "Й": "I",
    "К": "K",
    "Л": "L",
    "М": "M",
    "Н": "N",
    "О": "O",
    "П": "P",
    "Р": "R",
    "С": "S",
    "Т": "T",
    "У": "U",
    "Ф": "F",
    "Х": "Kh",
    "Ц": "Ts",
    "Ч": "Ch",
    "Ш": "Sh",
    "Щ": "Shch",
    "Ъ": "",
    "Ы": "Y",
    "Ь": "",
    "Э": "E",
    "Ю": "Yu",
    "Я": "Ya",
    "а": "a",
    "б": "b",
    "в": "v",
    "г": "g",
    "д": "d",
    "е": "e",
    "ё": "e",
    "ж": "zh",
    "з": "z",
    "и": "i",
    "й": "i",
    "к": "k",
    "л": "l",
    "м": "m",
    "н": "n",
    "о": "o",
    "п": "p",
    "р": "r",
    "с": "s",
    "т": "t",
    "у": "u",
    "ф": "f",
    "х": "kh",
    "ц": "ts",
    "ч": "ch",
    "ш": "sh",
    "щ": "shch",
    "ъ": "",
    "ы": "y",
    "ь": "",
    "э": "e",
    "ю": "yu",
    "я": "ya",
}


def process_bibliography(tex_file: Path, output_dir: Path, bib_files: Sequence[Path]) -> bool:
    """Process bibliography using bibtex.

    Copies every ``.bib`` file into the compilation directory (BibTeX's
    paranoid mode restricts cross-directory access), then runs bibtex against
    the ``.aux`` file. The ``.aux`` ``\\bibdata{...}`` list must match the
    basenames of these files.
    """
    paths = [Path(p) for p in bib_files]
    if not paths:
        logger.warning("No bibliography files to copy (bibliography processing skipped)")
        return False
    for bib_file in paths:
        if not bib_file.exists():
            logger.warning(f"Bibliography file not found: {bib_file} (bibliography processing will be skipped)")
            return False

    bibtex_cmd = "bibtex"
    aux_file = output_dir / f"{tex_file.stem}.aux"

    if not aux_file.exists():
        logger.warning(f"Auxiliary file not found: {aux_file}")
        return False

    try:
        for bib_file in paths:
            local_bib = output_dir / bib_file.name
            shutil.copy2(str(bib_file), str(local_bib))
            logger.debug(f"Copied bibliography file to: {local_bib}")

        cmd = [bibtex_cmd, aux_file.name]
        logger.info(f"Processing bibliography with {bibtex_cmd}...")

        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            cwd=str(output_dir),
            timeout=(8 if os.environ.get("PYTEST_CURRENT_TEST") else 600),
        )

        if result.returncode != 0:
            diagnostic = result.stderr.strip() or result.stdout.strip()
            logger.warning(
                "Bibliography processing failed (exit %s): %s",
                result.returncode,
                diagnostic[:2000],
            )
            return False

        bbl_file = output_dir / f"{tex_file.stem}.bbl"
        if bbl_file.is_file():
            bbl_text = bbl_file.read_text(encoding="utf-8", errors="replace")
            bbl_text = remap_prose_unicode(bbl_text).content
            if any("\u0400" <= ch <= "\u04ff" for ch in bbl_text):
                bbl_text = "".join(_CYRILLIC_TRANSLIT.get(ch, ch) for ch in bbl_text)
            bbl_file.write_text(bbl_text, encoding="utf-8")
        logger.debug(f"✓ Bibliography processed: {bibtex_cmd} {aux_file.stem}")
        return True

    except (OSError, subprocess.SubprocessError) as e:
        logger.warning(f"Bibliography processing failed: {e}", exc_info=True)
        return False


def log_pdf_success(output_file: Path, source_files: list[Path], start_time: float) -> None:
    """Log successful PDF generation with size and duration metrics."""
    output_size_kb = output_file.stat().st_size / 1024
    logger.info(f"\nSuccessfully combined {len(source_files)} sections")
    logger.info(f"   Output: {output_file.name}")
    logger.info(f"   Size: {output_size_kb:.1f} KB ({output_size_kb / 1024:.2f} MB)")
    logger.info(f"   Location: {output_file.parent}")
    end_time = time.time()
    total_duration = end_time - start_time
    logger.info(f"   Duration: {total_duration:.2f} seconds")
