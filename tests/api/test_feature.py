import argparse
import sqlite3

from langstats.api.feature import Feature
from langstats.api.features import FEATURES


class TestFeatureInterface:
    def test_has_name(self):
        for feature in FEATURES:
            assert isinstance(feature.name, str)
            assert len(feature.name) > 0

    def test_setup_accepts_parser(self):
        for feature in FEATURES:
            parser = argparse.ArgumentParser()
            feature.setup(parser)

    def test_schema_returns_valid_sql(self):
        for feature in FEATURES:
            sql = feature.schema()
            assert isinstance(sql, str)
            con = sqlite3.connect(":memory:")
            con.executescript(sql)
            con.close()

    def test_reload_on_empty_db(self):
        for feature in FEATURES:
            con = sqlite3.connect(":memory:")
            con.executescript(feature.schema())
            feature.reload(con, dataset_id=999)
            con.close()

    def test_schema_tables_are_unique(self):
        all_tables = []
        for feature in FEATURES:
            con = sqlite3.connect(":memory:")
            con.executescript(feature.schema())
            tables = [
                r[0]
                for r in con.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                )
            ]
            all_tables.extend(tables)
            con.close()
        assert len(all_tables) == len(set(all_tables))

    def test_is_feature_subclass(self):
        for feature in FEATURES:
            assert isinstance(feature, Feature)
