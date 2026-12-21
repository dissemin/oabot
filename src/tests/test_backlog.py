import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from jinja2 import Environment, FileSystemLoader, select_autoescape

from oabot import backlog


def suggestion(key='hash', change='pmc=123|', classification='link_added'):
    return {
        'orig_hash': key,
        'proposed_change': change,
        'classification': classification,
    }


class BacklogTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.cache = self.root / 'cache'
        self.cache.mkdir()
        self.snapshot = self.root / 'backlog-summary.json'

    def write_page(self, name, edits):
        path = self.cache / (name + '.json')
        path.write_text(json.dumps({'proposed_edits': edits}), encoding='utf-8')
        return path

    def test_counts_suggestions_and_pages_separately(self):
        self.write_page('Café', [suggestion('one'), suggestion('two')])
        self.write_page('Other', [
            suggestion('three'), suggestion('four', classification='rejected'),
            suggestion('five', change=''),
        ])
        self.write_page('Rejected', [suggestion(classification='rejected')])
        self.write_page('Empty', [])
        self.write_page('No change', [suggestion(change='  ')])
        (self.cache / 'notes.txt').write_text('not a cache file', encoding='utf-8')
        (self.cache / 'subdirectory.json').mkdir()
        bot_cache = self.root / 'bot_cache'
        bot_cache.mkdir()
        (bot_cache / 'bot.json').write_text(
            json.dumps({'proposed_edits': [suggestion()]}), encoding='utf-8')

        summary = backlog.summarize(self.cache)
        self.assertEqual((summary['pages'], summary['suggestions']), (2, 3))
        self.assertEqual(summary['skipped_files'], 0)

    def test_partial_and_invalid_entries_are_reported(self):
        self.write_page('Partial', [suggestion(), None, suggestion(key=None)])
        (self.cache / 'not-json.json').write_text('{', encoding='utf-8')
        (self.cache / 'bad-utf8.json').write_bytes(b'\xff')
        (self.cache / 'wrong-shape.json').write_text('[]', encoding='utf-8')
        (self.cache / 'wrong-list.json').write_text(
            '{"proposed_edits": {}}', encoding='utf-8')

        summary = backlog.summarize(self.cache)
        self.assertEqual((summary['pages'], summary['suggestions']), (1, 1))
        self.assertEqual(summary['skipped_files'], 5)

    def test_empty_cache_has_zero_counts(self):
        summary = backlog.refresh_summary(self.cache, self.snapshot)
        self.assertEqual((summary['pages'], summary['suggestions']), (0, 0))
        self.assertEqual(backlog.read_summary(self.snapshot), summary)

    def test_consecutive_snapshots_reflect_additions_and_removals(self):
        first = self.write_page('First', [suggestion()])
        previous = backlog.refresh_summary(self.cache, self.snapshot)
        self.assertEqual(previous['suggestions'], 1)

        first.unlink()
        self.write_page('Next', [suggestion('a'), suggestion('b')])
        self.assertEqual(backlog.read_summary(self.snapshot), previous)
        refreshed = backlog.refresh_summary(self.cache, self.snapshot)
        self.assertEqual(refreshed['suggestions'], 2)
        self.assertEqual(backlog.read_summary(self.snapshot), refreshed)

    def test_missing_cache_does_not_replace_previous_snapshot(self):
        old = backlog.refresh_summary(self.cache, self.snapshot)
        self.cache.rmdir()
        with self.assertRaises(FileNotFoundError):
            backlog.refresh_summary(self.cache, self.snapshot)
        self.assertEqual(backlog.read_summary(self.snapshot), old)

    def test_failed_replacement_preserves_snapshot_and_cleans_temp_file(self):
        old = backlog.refresh_summary(self.cache, self.snapshot)
        self.write_page('Page', [suggestion()])
        with patch.object(backlog.os, 'replace', side_effect=OSError('failure')):
            with self.assertRaises(OSError):
                backlog.refresh_summary(self.cache, self.snapshot)
        self.assertEqual(backlog.read_summary(self.snapshot), old)
        self.assertEqual(list(self.root.glob('.backlog-summary-*.tmp')), [])

    def test_snapshot_read_never_scans_cache(self):
        summary = backlog.refresh_summary(self.cache, self.snapshot)
        with patch.object(backlog.os, 'scandir', side_effect=AssertionError('scan')):
            self.assertEqual(backlog.read_summary(self.snapshot), summary)

    def test_missing_or_malformed_snapshot_returns_unavailable(self):
        self.assertIsNone(backlog.read_summary(self.snapshot))
        for bad in ('{', '[]', '{}',
                    '{"pages": 2, "suggestions": 1, "skipped_files": 0}'):
            with self.subTest(bad=bad):
                self.snapshot.write_text(bad, encoding='utf-8')
                self.assertIsNone(backlog.read_summary(self.snapshot))
        summary = backlog.summarize(self.cache)
        for invalid in (True, -1, '1', None):
            with self.subTest(invalid=invalid):
                self.snapshot.write_text(json.dumps({
                    **summary, 'suggestions': invalid,
                }), encoding='utf-8')
                self.assertIsNone(backlog.read_summary(self.snapshot))
        summary['updated_at'] = 'not a date'
        self.snapshot.write_text(json.dumps(summary), encoding='utf-8')
        self.assertIsNone(backlog.read_summary(self.snapshot))

    def test_files_removed_while_scanning_do_not_fail_refresh(self):
        path = self.write_page('Gone', [suggestion()])
        real_open = open

        def open_file(filename, *args, **kwargs):
            if Path(filename) == path:
                path.unlink()
            return real_open(filename, *args, **kwargs)

        with patch('builtins.open', side_effect=open_file):
            summary = backlog.summarize(self.cache)
        self.assertEqual((summary['pages'], summary['suggestions']), (0, 0))
        self.assertEqual(summary['skipped_files'], 0)


class BacklogTemplateTests(unittest.TestCase):
    def setUp(self):
        template_dir = Path(__file__).resolve().parents[1] / 'oabot' / 'templates'
        self.env = Environment(
            loader=FileSystemLoader(str(template_dir)),
            autoescape=select_autoescape(['html']),
        )
        self.env.filters['wikirender'] = str
        self.env.globals['url_for'] = lambda *args, **kwargs: '/'
        self.summary = {
            'pages': 1,
            'suggestions': 2,
            'skipped_files': 0,
            'updated_at': '2026-01-01 12:00 UTC',
        }
        self.env.globals['read_backlog_summary'] = lambda: self.summary

    def test_all_three_pages_use_shared_snapshot(self):
        for name in ('index.html', 'change.html', 'one-edit.html'):
            with self.subTest(name=name):
                output = self.env.get_template(name).render(page_name='Example')
                self.assertIn('2 pending citation suggestions', output)
                self.assertIn('across 1 page (as of', output)
                self.assertIn('2026-01-01 12:00 UTC', output)

    def test_unavailable_partial_and_zero_states(self):
        template = self.env.get_template('backlog.html')
        self.summary['skipped_files'] = 3
        self.assertIn('Estimate incomplete: 3', template.render())
        self.summary.update(pages=0, suggestions=0, skipped_files=0)
        self.assertIn('0 pending citation suggestions', template.render())
        self.assertNotIn('unavailable', template.render())
        self.summary = None
        self.assertIn('unavailable', template.render())
