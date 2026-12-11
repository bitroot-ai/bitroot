"""Repository Scanner: lists a project's files and fingerprints them.

The scanner only reads the filesystem (and asks git which files it tracks). It never
writes, and it knows nothing about storage — callers decide what to persist.
"""

from bitroot.scanner.scanner import SCANNER_VERSION, ScanOptions, ScanResult, scan_repository

__all__ = ["SCANNER_VERSION", "ScanOptions", "ScanResult", "scan_repository"]
