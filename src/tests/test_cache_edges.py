from datetime import date, timedelta
from unittest.mock import Mock

import pytest

from oabot.ondiskcache import OnDiskCache


def test_prune_at_exact_ttl_boundary(monkeypatch):
    class FixedDate(date):
        @classmethod
        def today(cls):
            return cls(2024, 3, 1)

    monkeypatch.setattr('oabot.ondiskcache.datetime.date', FixedDate)
    cache = OnDiskCache(None)
    cache.ttl = timedelta(days=2)
    cache.store.update({
        'fresh': (date(2024, 2, 29), 'keep'),
        'boundary': (date(2024, 2, 28), 'expire'),
        'older': (date(2024, 2, 27), 'expire'),
    })
    assert cache.get('boundary') is None
    cache.prune()
    assert set(cache.store) == {'fresh'}
    assert cache.get('fresh') == 'keep'


@pytest.mark.parametrize('value', [False, 0, '', []])
def test_falsey_results_are_cache_hits(value):
    lookup = Mock(return_value=value)
    cached = OnDiskCache(None).cached(lookup)
    assert cached('key') == value
    assert cached('key') == value
    lookup.assert_called_once_with('key')


def test_failed_lookup_can_be_retried_and_keys_are_independent():
    lookup = Mock(side_effect=[TimeoutError, 'first', 'second'])
    cached = OnDiskCache(None).cached(lookup)
    with pytest.raises(TimeoutError):
        cached('a')
    assert cached('a') == 'first'
    assert cached('b') == 'second'
    assert cached('a') == 'first'
    assert lookup.call_count == 3


def test_disk_round_trip_preserves_distinct_keys_and_unicode(tmp_path):
    path = tmp_path / 'cache.pkl'
    first = OnDiskCache(path)
    second = OnDiskCache(path)
    first.set('café', 'Δ')
    second.set('other', False)
    first.save()
    second.save()
    saved = OnDiskCache(path)
    assert saved.get('café') == 'Δ'
    assert saved.get('other') is False
