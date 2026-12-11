"""EXPERIMENT ONLY: run the Bitroot CLI with file words indexed for more languages.

Bitroot indexes the words inside files only for Python, TS/JS and Markdown
(``WORD_LANGUAGES`` in services/indexing.py), so a Java or Rust file is found by its
path alone. This wrapper widens that set in-process to measure what the change would
do on the real-world repositories. It changes nothing in Bitroot's source.

    BITROOT_BIN="python scripts/realworld/bitroot_more_words.py" RW_HOME_TAG=-words …
"""

import sys

import bitroot.services.doctor as doctor
import bitroot.services.indexing as indexing

EXTRA = {
    "java",
    "kotlin",
    "rust",
    "go",
    "csharp",
    "cpp",
    "c",
    "ruby",
    "php",
    "scala",
    "swift",
    "vue",
    "svelte",
}
indexing.WORD_LANGUAGES = frozenset(indexing.WORD_LANGUAGES | EXTRA)
doctor.WORD_LANGUAGES = indexing.WORD_LANGUAGES

from bitroot.interfaces.cli.app import main  # noqa: E402

sys.exit(main())
