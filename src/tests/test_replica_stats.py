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
