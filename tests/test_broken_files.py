#!/usr/bin/env python3
"""Broken files on purpose (1.9.7): every one of Kit's own desks whose record is read by load() and saved by save() is given a damaged
record, an empty one, and a full disk, and must lose nothing. The harness is tests/brokenfiles.py, which says what each try is.

Run: python3 tests/test_broken_files.py [NAME...]
"""
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import brokenfiles  # noqa: E402

sys.exit(brokenfiles.main([HERE.parent / "shared" / "bin"], sys.argv[1:]))
