from contextlib import chdir
import importlib.util
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import types
import unittest
from unittest.mock import Mock, patch

import mwparserfromhell

from oabot import main


class BotBatchEditTests(unittest.TestCase):
    def setUp(self):
        # Do not load the production Flask config or log into Wikipedia.
        app = types.ModuleType('app')
        app.main = Mock()
        app.app = Mock()
        app.json = json
        app.re = re
        app.mwparserfromhell = mwparserfromhell
        app.os = os
        app.to_cache_name = lambda name: name + '.json'
        app.edit_wiki_page = Mock()
        app.main.get_page_over_api.return_value = 'original'
        wiki = types.ModuleType('pywikibot')
        wiki.exceptions = types.ModuleType('pywikibot.exceptions')
        spec = importlib.util.spec_from_file_location(
            'bot_under_test', Path(__file__).resolve().parents[1] / 'bot.py')
        self.bot = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {
            'app': app, 'pywikibot': wiki,
            'pywikibot.exceptions': wiki.exceptions,
        }):
            spec.loader.exec_module(self.bot)

    def test_success_followed_by_stale_citation_is_saved(self):
        with patch.object(self.bot, 'make_new_wikicode_for_bot') as edit, \
             patch.object(self.bot.os.path, 'isfile', return_value=False):
            edit.side_effect = [('updated', True), ('updated', False)]
            self.assertTrue(self.bot.perform_bot_edit(
                'Example', 'summary', {'first': 'x=1', 'stale': 'x=2'},
                access_token='token'))
            self.bot.edit_wiki_page.assert_called_once_with(
                'Example', 'updated', 'token', 'summary', bot='yes')

    def test_all_stale_citations_are_not_saved(self):
        with patch.object(self.bot, 'make_new_wikicode_for_bot',
                          return_value=('original', False)):
            self.assertFalse(self.bot.perform_bot_edit(
                'Example', 'summary', {'stale': 'x=2'}))
            self.bot.edit_wiki_page.assert_not_called()

    def test_empty_batch(self):
        self.assertFalse(self.bot.perform_bot_edit('Example', 'summary', {}))
        self.bot.main.get_page_over_api.assert_not_called()
        self.bot.edit_wiki_page.assert_not_called()

    def test_removal_requires_explicit_opt_in(self):
        page = {'page_name': 'Example', 'proposed_edits': [
            {'orig_hash': 'a', 'proposed_change': 'doi-access=|url=other|'}]}
        with patch.object(self.bot, 'perform_bot_edit', return_value=True) as save:
            self.assertFalse(self.bot.run_bot_on_page(page, 'doi-access'))
            save.assert_not_called()
            self.assertTrue(self.bot.run_bot_on_page(page, 'doi-access', remove=True))
            self.assertEqual(save.call_args.args[2], {'a': 'doi-access='})

    def test_rejected_edit_is_not_counted(self):
        page = {'page_name': 'Example', 'proposed_edits': [
            {'orig_hash': 'a', 'proposed_change': 'pmc=123|'}]}
        with patch.object(self.bot, 'perform_bot_edit', side_effect=ValueError):
            self.assertFalse(self.bot.run_bot_on_page(page, 'pmc'))

    def test_only_matching_citation_changes(self):
        first = '{{cite journal|title=A}}'
        second = '{{cite journal|title=B}}'
        template = mwparserfromhell.parse(second).filter_templates()[0]
        key = main.TemplateEdit(template, 'Example').orig_hash
        with patch.object(self.bot, 'main', main):
            result, changed = self.bot.make_new_wikicode_for_bot(
                first + ' ' + second, key, 'pmc=123|', 'Example')
        self.assertTrue(changed)
        self.assertTrue(result.startswith(first + ' '))
        templates = mwparserfromhell.parse(result).filter_templates()
        self.assertEqual(str(templates[1].get('pmc').value).strip(), '123')

    def test_limit_counts_only_successful_edits(self):
        pages = ['Skipped', 'Saved', 'Beyond limit']
        with tempfile.TemporaryDirectory() as directory, chdir(directory):
            Path('bot_cache').mkdir()
            for name in pages[:2]:
                (Path('bot_cache') / (name + '.json')).write_text(
                    json.dumps({'page_name': name}), encoding='utf-8')
            with patch.object(self.bot, 'list_cache_contents', create=True,
                              return_value=pages), \
                 patch.object(self.bot, 'run_bot_on_page', side_effect=[False, True]) as edit, \
                 patch.object(self.bot, 'sleep') as sleep:
                self.bot.run_bot('pmc', max_edits=1)
            self.assertEqual([c.args[0]['page_name'] for c in edit.call_args_list],
                             pages[:2])
            sleep.assert_called_once()
