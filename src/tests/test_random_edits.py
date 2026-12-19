import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import Mock, mock_open, patch


class RandomEditTests(unittest.TestCase):
    def setUp(self):
        stats = types.ModuleType('oabot.userstats')
        stats.UserStats = Mock()
        source = Path(__file__).resolve().parents[1] / 'app.py'
        config = source.parent / 'oabot' / 'config' / 'config.yaml'
        real_open = open

        def open_config(path, *args, **kwargs):
            if isinstance(path, (str, os.PathLike)) and Path(path) == config:
                return mock_open(read_data='SECRET_KEY: test-key\n')()
            return real_open(path, *args, **kwargs)

        spec = importlib.util.spec_from_file_location('random_app_under_test', source)
        self.module = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {'oabot.userstats': stats,
                                       spec.name: self.module}), \
             patch('builtins.open', side_effect=open_config):
            spec.loader.exec_module(self.module)
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        cwd = os.getcwd()
        self.addCleanup(os.chdir, cwd)
        os.chdir(self.temp.name)
        Path('cache').mkdir()

    def cache(self, name, edits):
        Path('cache', name + '.json').write_text(json.dumps({'proposed_edits': edits}))

    def test_single_eligible_page_is_always_selected(self):
        edit = {'orig_hash': 'one', 'classification': 'link_added'}
        self.cache('One', [edit])
        for _ in range(20):
            self.assertEqual(self.module.get_random_proposed_edits(), ('One', [edit]))

    def test_skips_rejected_and_malformed_entries(self):
        self.cache('Rejected', [{'orig_hash': 'old', 'classification': 'rejected'}])
        Path('cache/Bad.json').write_text('{')
        edit = {'orig_hash': 'one', 'classification': 'link_added'}
        self.cache('Good', [None, {}, edit])
        with patch.object(self.module, 'shuffle', side_effect=lambda pages: pages.sort(
                key=['Rejected', 'Bad', 'Good'].index)):
            self.assertEqual(self.module.get_random_proposed_edits(), ('Good', [edit]))

    def test_no_eligible_page_returns_empty_pair(self):
        self.cache('Rejected', [{'orig_hash': 'old', 'classification': 'rejected'}])
        self.assertEqual(self.module.get_random_proposed_edits(), (None, []))

    def test_missing_cache_directory_returns_empty_pair(self):
        Path('cache').rmdir()
        self.assertEqual(self.module.get_random_proposed_edits(), (None, []))

    def test_deleted_cache_entry_does_not_hide_next_page(self):
        edit = {'orig_hash': 'one', 'classification': 'link_added'}
        self.cache('Good', [edit])
        with patch.object(self.module, 'list_cache_contents', return_value=['Gone', 'Good']), \
             patch.object(self.module, 'shuffle'):
            self.assertEqual(self.module.get_random_proposed_edits(), ('Good', [edit]))

    def test_logged_in_empty_cache_does_not_redirect_loop(self):
        with self.module.app.test_request_context('/get-random-edit'):
            self.module.flask.session['access_token'] = {'key': 'test'}
            self.module.flask.session['username'] = 'Example'
            with patch.object(self.module.flask, 'render_template', return_value='empty') as render:
                self.assertEqual(self.module.get_random_edit(), 'empty')
            render.assert_called_once_with('index.html', username='Example', success='empty-cache')
