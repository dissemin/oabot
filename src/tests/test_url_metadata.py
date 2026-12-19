import unittest
from unittest.mock import Mock, patch

from oabot import main


class UrlMetadataTests(unittest.TestCase):
    def make_edit(self, citation):
        template = main.mwparserfromhell.parse(citation).filter_templates()[0]
        return main.TemplateEdit(template, 'Example')

    def propose(self, edit, link='https://repository.example.org/paper'):
        with patch.object(main, 'get_oa_link', return_value=(link, 'green')), \
             patch.object(main.SESSION, 'head', return_value=Mock(
                 status_code=404, headers={})):
            edit.propose_change()

    def apply(self, edit):
        for change in edit.proposed_change.split('|'):
            if change:
                edit.update_template(change)

    def test_replacement_removes_all_obsolete_url_fields(self):
        metadata = ['url-access', 'url-status', 'archive-url', 'archive-date',
                    'archiveurl', 'archivedate', 'access-date', 'accessdate',
                    'dead-url', 'deadurl']
        citation = ('{{cite journal|title=Example|doi=10.1234/example'
                    '|url=https://publisher.example.org/paper'
                    '|quote=Keep this' + ''.join('|' + p + '=old' for p in metadata)
                    + '}}')
        edit = self.make_edit(citation)
        self.propose(edit)
        self.assertEqual(edit.classification, 'link_replaced')
        self.apply(edit)
        for param in metadata:
            with self.subTest(param=param):
                self.assertFalse(edit.template.has(param))
        self.assertEqual(str(edit.template.get('url').value),
                         'https://repository.example.org/paper')
        self.assertEqual(str(edit.template.get('quote').value), 'Keep this')
        self.assertTrue(edit.template.has('doi'))

    def test_existing_url_from_same_domain_keeps_metadata(self):
        edit = self.make_edit('{{cite journal|title=Example|doi=10.1234/example'
                              '|url=https://repository.example.org/landing'
                              '|access-date=2020-01-01|archive-url=https://archive.example.org'
                              '}}')
        self.propose(edit)
        self.assertEqual(edit.classification, 'already_open')
        self.assertEqual(edit.proposed_change, '')
        self.assertEqual(str(edit.template), edit.orig_string)

    def test_identifier_addition_does_not_clear_url_metadata(self):
        edit = self.make_edit('{{cite journal|title=Example|doi=10.1234/example'
                              '|url=https://publisher.example.org/paper'
                              '|access-date=2020-01-01}}')
        self.propose(edit, 'https://arxiv.org/abs/1804.09042')
        self.apply(edit)
        self.assertTrue(edit.template.has('access-date'))
        self.assertEqual(str(edit.template.get('arxiv').value), '1804.09042')

    def test_uppercase_url_alias_replacement(self):
        edit = self.make_edit('{{cite journal|title=Example|doi=10.1234/example'
                              '|URL=https://publisher.example.org/paper'
                              '|access-date=2020-01-01}}')
        self.propose(edit)
        self.apply(edit)
        self.assertFalse(edit.template.has('URL'))
        self.assertFalse(edit.template.has('access-date'))
        self.assertEqual(str(edit.template.get('url').value),
                         'https://repository.example.org/paper')

    def test_removal_does_not_create_blank_fields(self):
        edit = self.make_edit('{{cite journal|title=Example|doi-access=free}}')
        edit.update_template('doi-access=')
        edit.update_template('archive-date=')
        self.assertFalse(edit.template.has('doi-access'))
        self.assertFalse(edit.template.has('archive-date'))

    def test_remove_duplicate_obsolete_parameters(self):
        edit = self.make_edit('{{cite journal|access-date=old|access-date=older}}')
        edit.update_template('access-date=')
        self.assertFalse(edit.template.has('access-date'))

    def test_keeps_unrelated_proposal_when_url_retained(self):
        edit = self.make_edit('{{cite journal|title=Example|doi=10.1234/example'
                              '|url=https://repository.example.org/landing'
                              '|access-date=2020-01-01}}')
        with patch.object(main, 'get_oa_link', return_value=(
                'https://repository.example.org/paper', 'gold')):
            edit.propose_change()
        self.assertEqual(edit.proposed_change, 'doi-access=free|')
