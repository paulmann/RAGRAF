"""Тест C0: .blocked не двигает corpus_hash и не попадает в индекс."""

from pathlib import Path
from ragraf import config
from ragraf import util

def test_blocked_excluded_by_default():
    patterns = config.DEFAULT_EXCLUDES
    assert util.matches_any(".blocked/claims/x.md", patterns) == "**/.blocked/**"
    assert util.prune_dir(".blocked", patterns) == "**/.blocked/**"

def test_blocked_similar_names_not_excluded():
    patterns = config.DEFAULT_EXCLUDES
    assert util.matches_any(".blockedx/claims/x.md", patterns) is None
    assert util.matches_any("src/.blocked/claims/x.md", patterns) == "**/.blocked/**"
    assert util.prune_dir("src/.blocked", patterns) == "**/.blocked/**"
