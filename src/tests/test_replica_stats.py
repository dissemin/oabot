import importlib.util
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import MagicMock, Mock, patch

from sqlalchemy import create_engine, text


class ReplicaStatsTests(unittest.TestCase):
    def setUp(self):
        config = types.ModuleType('oabot.dbconfig')
        config.get_engine_replica = Mock()
        source = Path(__file__).resolve().parents[1] / 'oabot' / 'userstats.py'
        spec = importlib.util.spec_from_file_location('replica_stats_under_test', source)
        self.stats = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {'oabot.dbconfig': config,
                                      spec.name: self.stats}):
            spec.loader.exec_module(self.stats)

    def test_executes_query_and_decodes_bytes_or_text(self):
        # Actual SQLAlchemy connection using only an in-memory database.
        engine = create_engine('sqlite://')
        self.addCleanup(engine.dispose)
        with engine.begin() as conn:
            conn.execute(text('CREATE TABLE examples (nb_edits INTEGER, user_name)'))
            conn.execute(text('INSERT INTO examples VALUES (:count, :name)'), [
                {'count': 3, 'name': 'Example'},
                {'count': 8, 'name': 'Jos\u00e9'.encode('utf-8')},
            ])
        with patch.object(self.stats, 'get_engine_replica', return_value=engine), \
             patch.object(self.stats, 'replica_stats_query_sql',
                          'SELECT nb_edits, user_name FROM examples'):
            self.assertEqual(self.stats.get_stats_from_replica(), {'Example': 3, 'Jos\u00e9': 8})

    def test_queries_replica_and_releases_connection(self):
        replica = MagicMock()
        connection = replica.connect.return_value.__enter__.return_value
        connection.execute.return_value = []
        with patch.object(self.stats, 'get_engine_replica', return_value=replica):
            self.assertEqual(self.stats.get_stats_from_replica(), {})
        replica.connect.assert_called_once_with()
        connection.execute.assert_called_once()
        self.assertEqual(str(connection.execute.call_args.args[0]),
                         self.stats.replica_stats_query_sql)
        replica.connect.return_value.__exit__.assert_called_once()

    def local_stats(self):
        engine = create_engine('sqlite://')
        self.addCleanup(engine.dispose)
        self.stats.Base.metadata.create_all(engine)
        self.stats.get_engine = lambda: engine
        return self.stats.UserStats

    def test_increments_are_isolated_by_wiki(self):
        stats = self.local_stats()
        stats.increment_user('en', 'José', 1, 3)
        stats.increment_user('en', 'José', 2, 4)
        stats.increment_user('fr', 'José', 1, 2)
        english = stats.get('en', 'José')
        french = stats.get('fr', 'José')
        self.assertEqual((english.nb_edits, english.nb_links), (3, 7))
        self.assertEqual((french.nb_edits, french.nb_links), (1, 2))
        self.assertEqual(english.unicode_name(), 'José')

    def test_sync_replaces_counts_and_leaderboard_excludes_zero(self):
        stats = self.local_stats()
        missing = stats.get('en', 'Missing')
        self.assertEqual((missing.nb_edits, missing.nb_links), (0, 0))
        stats.sync_from_wikipedia('en', {'A': 9, 'B': 0})
        stats.sync_from_wikipedia('en', {'A': 2, 'C': 5})
        self.assertEqual([(u.user_name, u.nb_edits, u.nb_links)
                          for u in stats.get_leaderboard()],
                         [('C', 5, 5), ('A', 2, 2)])
