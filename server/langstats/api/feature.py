from abc import ABC, abstractmethod
import argparse
import sqlite3


class Feature(ABC):
    name: str

    @abstractmethod
    def setup(self, parser: argparse.ArgumentParser) -> None:
        """Register feature-specific CLI arguments."""

    @abstractmethod
    def schema(self) -> str:
        """Return SQL DDL for this feature's tables."""

    @abstractmethod
    def reload(self, con: sqlite3.Connection, dataset_id: int) -> None:
        """Delete this feature's data for a dataset (called on --force)."""

    @abstractmethod
    def load(
        self,
        con: sqlite3.Connection,
        dataset_id: int,
        codebook,
        corpus,
        args: argparse.Namespace,
    ) -> None:
        """Populate this feature's tables for a dataset."""
