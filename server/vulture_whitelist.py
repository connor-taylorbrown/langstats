"""Vulture whitelist — intentional public API and framework patterns."""

from langstats.analysis.corpus import CorpusConfig

# Public API: fluent builder for cutoff
CorpusConfig.with_cutoff
