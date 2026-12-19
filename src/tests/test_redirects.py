import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import Mock, mock_open, patch


class RedirectTests(unittest.TestCase):
    def setUp(self):
        # Use the actual Flask application without production config or DB.
        stats = types.ModuleType('oabot.userstats')
        stats.UserStats = Mock()
        source = Path(__file__).resolve().parents[1] / 'app.py'
        config = source.parent / 'oabot' / 'config' / 'config.yaml'
        real_open = open

        def open_config(path, *args, **kwargs):
            if isinstance(path, (str, os.PathLike)) and Path(path) == config:
                return mock_open(read_data='SECRET_KEY: test-key\n')()
            return real_open(path, *args, **kwargs)

        spec = importlib.util.spec_from_file_location('redirect_app_under_test', source)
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

    def test_case_insensitive_multi_hop_redirect_with_fragment(self):
        pages = {'Alias': '  #redirect: [[Middle#Part|label]]',
                 'Middle': '#REDIRECT [[Final_page]]',
                 'Final_page': 'article text'}
        edit = Mock(proposed_change='pmc=123|')
        edit.json.return_value = {'orig_hash': 'example'}
        with patch.object(self.module.main, 'get_page_over_api',
                          side_effect=pages.__getitem__) as get, \
             patch.object(self.module.main, 'add_oa_links_in_references',
                          return_value=[edit]) as propose:
            context = self.module.get_proposed_edits('Alias', True, only_doi=True)
        self.assertEqual(context['page_name'], 'Final_page')
        self.assertEqual([c.args[0] for c in get.call_args_list],
                         ['Alias', 'Middle', 'Final_page'])
        propose.assert_called_once_with('article text', 'Final_page', True)
        self.assertTrue(Path('cache/Final_page.json').exists())
        self.assertFalse(Path('cache/Alias.json').exists())

    def test_do_not_follow_redirect(self):
        Path('cache/Alias.json').write_text('{"proposed_edits": ["stale"]}')
        with patch.object(self.module.main, 'get_page_over_api',
                          return_value='#REDIRECT [[Destination]]') as get, \
             patch.object(self.module.main, 'add_oa_links_in_references') as propose:
            context = self.module.get_proposed_edits('Alias', False, False)
        self.assertEqual(context['page_name'], 'Alias')
        self.assertEqual(context['proposed_edits'], [])
        get.assert_called_once_with('Alias')
        propose.assert_not_called()

    def test_normalized_cycle_detected_before_second_fetch(self):
        with patch.object(self.module.main, 'get_page_over_api',
                          return_value='#redirect [[example_page]]') as get:
            with self.assertRaises(self.module.InvalidUsage) as error:
                self.module.get_proposed_edits('Example page', True)
            self.assertIn('Circular', error.exception.message)
        get.assert_called_once_with('Example page')

    def test_redirect_chain_is_bounded(self):
        def next_page(title):
            return '#REDIRECT [[Page %d]]' % (int(title.split()[-1]) + 1)
        with patch.object(self.module.main, 'get_page_over_api',
                          side_effect=next_page) as get:
            with self.assertRaises(self.module.InvalidUsage) as error:
                self.module.get_proposed_edits('Page 0', True)
            self.assertIn('Too many', error.exception.message)
        self.assertEqual(get.call_count, self.module.MAX_REDIRECTS + 1)

    def test_fragment_only_redirect_does_not_fetch_empty_title(self):
        with patch.object(self.module.main, 'get_page_over_api',
                          return_value='#REDIRECT [[#Section]]') as get:
            with self.assertRaises(self.module.InvalidUsage) as error:
                self.module.get_proposed_edits('Alias', True)
            self.assertIn('no destination', error.exception.message)
        get.assert_called_once_with('Alias')

    def test_normal_article_is_not_a_redirect(self):
        with patch.object(self.module.main, 'get_page_over_api',
                          return_value='Article text\n#REDIRECT [[Other]]'), \
             patch.object(self.module.main, 'add_oa_links_in_references',
                          return_value=[]) as propose:
            context = self.module.get_proposed_edits('Article', True)
        self.assertEqual(context['page_name'], 'Article')
        propose.assert_called_once()

    def test_reject_edit_uses_resolved_destination_cache(self):
        context = {'page_name': 'Destination', 'proposed_edits': [
            {'orig_hash': 'example', 'classification': 'link_added'}]}
        with self.module.app.test_request_context('/reject-edit', method='POST',
                data={'name': 'Alias', 'example-addlink': 'checked', 'example': 'pmc=123'}), \
             patch.object(self.module, 'get_proposed_edits', return_value=context):
            self.assertEqual(self.module.reject_edit(), 'NoMoreSuggestions')
        self.assertFalse(Path('cache/Alias.json').exists())
        saved = json.loads(Path('cache/Destination.json').read_text())
        self.assertEqual(saved['proposed_edits'][0]['classification'], 'rejected')
