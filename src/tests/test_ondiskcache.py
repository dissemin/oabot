import datetime
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from oabot.ondiskcache import OnDiskCache


class OnDiskCacheTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / 'cache.pkl'

    def test_updated_value_survives_save(self):
        cache = OnDiskCache(self.path)
        cache.set('url', 'old')
        cache.save()
        cache.set('url', 'new')
        cache.save()
        self.assertEqual(OnDiskCache(self.path).get('url'), 'new')

    def test_independent_updates_merge_without_restoring_stale_values(self):
        first = OnDiskCache(self.path)
        first.set('shared', 'old')
        first.save()
        second = OnDiskCache(self.path)
        first.set('shared', 'new')
        first.set('first', 1)
        first.save()
        second.set('second', 2)
        second.save()
        result = OnDiskCache(self.path)
        self.assertEqual(result.get('shared'), 'new')
        self.assertEqual(result.get('first'), 1)
        self.assertEqual(result.get('second'), 2)

    def test_create_on_save(self):
        cache = OnDiskCache(self.path)
        cache.set('url', 'value')
        cache.save()
        self.assertEqual(OnDiskCache(self.path).get('url'), 'value')

    def test_expired_entries_are_pruned(self):
        cache = OnDiskCache(self.path)
        cache.set('expired', 'value')
        cache.save()
        cache.ttl = datetime.timedelta(days=0)
        cache.save()
        self.assertNotIn('expired', OnDiskCache(self.path).store)

    def test_save_without_reload_replaces_snapshot(self):
        cache = OnDiskCache(self.path)
        cache.set('local', 1)
        cache.save()
        other = OnDiskCache(self.path)
        other.set('remote', 2)
        other.save()
        cache.save(reload_before=False)
        self.assertNotIn('remote', OnDiskCache(self.path))
        self.assertEqual(OnDiskCache(self.path).get('local'), 1)

    def test_load_discards_unsaved_changes(self):
        cache = OnDiskCache(self.path)
        cache.set('url', 'saved')
        cache.save()
        cache.set('url', 'unsaved')
        cache.load()
        other = OnDiskCache(self.path)
        other.set('url', 'updated')
        other.save()
        cache.save()
        self.assertEqual(OnDiskCache(self.path).get('url'), 'updated')

    def test_failed_write_leaves_previous_cache_and_allows_retry(self):
        cache = OnDiskCache(self.path)
        cache.set('url', 'old')
        cache.save()
        original = self.path.read_bytes()
        cache.set('url', 'new')

        for target in ('pickle.dump', 'os.replace'):
            with self.subTest(target=target):
                with patch(target,
                           side_effect=OSError('write failed')):
                    with self.assertRaises(OSError):
                        cache.save()
                self.assertEqual(self.path.read_bytes(), original)
                self.assertEqual(list(self.path.parent.iterdir()), [self.path])
                self.assertEqual(cache.get('url'), 'new')

        cache.save()
        self.assertEqual(OnDiskCache(self.path).get('url'), 'new')
