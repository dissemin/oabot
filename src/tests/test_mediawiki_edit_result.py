import importlib.util
import os
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import Mock, mock_open, patch


class MediaWikiEditResultTests(unittest.TestCase):
    def setUp(self):
        # Load an isolated app with no production config or stats database.
        stats = types.ModuleType('oabot.userstats')
        stats.UserStats = Mock()
        source = Path(__file__).resolve().parents[1] / 'app.py'
        config_path = source.parent / 'oabot' / 'config' / 'config.yaml'
        real_open = open
        def open_config(path, *args, **kwargs):
            if isinstance(path, (str, os.PathLike)) and Path(path) == config_path:
                return mock_open(read_data=(
                    'SECRET_KEY: test-key\nCONSUMER_KEY: test\n'
                    'CONSUMER_SECRET: test\n'))()
            return real_open(path, *args, **kwargs)
        spec = importlib.util.spec_from_file_location('app_under_test', source)
        self.module = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {'oabot.userstats': stats,
                                       spec.name: self.module}), \
             patch('builtins.open', side_effect=open_config):
            spec.loader.exec_module(self.module)
        self.module.app.config['TESTING'] = True

    def test_edit_result_validation(self):
        token = Mock()
        token.json.return_value = {'query': {'tokens': {'csrftoken': 'test'}}}
        response = Mock()
        credentials = {'key': 'test', 'secret': 'test'}
        with patch.object(self.module.requests, 'get', return_value=token), \
             patch.object(self.module.requests, 'post', return_value=response):
            for payload in ({'error': {'code': 'editconflict'}},
                            {'edit': {'result': 'Failure'}}, {}, None):
                with self.subTest(payload=payload):
                    response.json.return_value = payload
                    with self.assertRaises(ValueError):
                        self.module.edit_wiki_page('Example', 'text', credentials)
            response.json.return_value = {'edit': {'result': 'Success'}}
            self.module.edit_wiki_page('Example', 'text', credentials)

    def test_failed_edit_preserves_cache_and_stats(self):
        module = self.module
        with module.app.test_request_context(
                '/perform-edit', method='POST',
                data={'name': 'Example', 'summary': 'summary'}):
            module.flask.session['access_token'] = {'key': 'test', 'secret': 'test'}
            with patch.object(module.main, 'get_page_over_api', return_value='old'), \
                 patch.object(module, 'make_new_wikicode', return_value=('new', True)), \
                 patch.object(module, 'edit_wiki_page', side_effect=ValueError), \
                 patch.object(module.os.path, 'isfile', return_value=True), \
                 patch.object(module.os, 'remove') as remove:
                with self.assertRaises(ValueError):
                    module.perform_edit()
                remove.assert_not_called()
                module.UserStats.increment_user.assert_not_called()
