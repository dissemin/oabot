import unittest
from unittest.mock import Mock, patch

from oabot import main


class OpenAccessStatusTests(unittest.TestCase):
    def response(self, status, url):
        response = Mock()
        response.json.return_value = {
            'oa_status': status,
            'oa_locations': [{
                'url': url,
                'url_for_landing_page': url,
                'host_type': 'repository',
            }],
        }
        return response

    def test_publisher_status_survives_repository_selection(self):
        url = 'https://arxiv.org/abs/1804.09042'
        for status in ('gold', 'hybrid'):
            with self.subTest(status=status), \
                 patch.object(main.requests, 'get', return_value=self.response(status, url)), \
                 patch.object(main.SESSION, 'head', return_value=Mock(
                     status_code=200, headers={})), patch.object(main, 'sleep'):
                self.assertEqual(main.get_oa_link({}, doi='10.1234/example'),
                                 (url, status))

    def test_repository_only_remains_open_without_free_doi_annotation(self):
        url = 'https://arxiv.org/abs/1804.09042'
        with patch.object(main.requests, 'get', return_value=self.response('green', url)), \
             patch.object(main.SESSION, 'head', return_value=Mock(
                 status_code=200, headers={})), patch.object(main, 'sleep'):
            self.assertEqual(main.get_oa_link({}, doi='10.1234/example'), (url, 'open'))

    def test_gold_and_hybrid_propose_both_parameters(self):
        url = 'https://arxiv.org/abs/1804.09042'
        for status in ('gold', 'hybrid'):
            with self.subTest(status=status):
                template = main.mwparserfromhell.parse(
                    '{{cite journal|title=Example|doi=10.1234/example}}').filter_templates()[0]
                edit = main.TemplateEdit(template, 'Example')
                with patch.object(main.requests, 'get', return_value=self.response(status, url)), \
                     patch.object(main.SESSION, 'head', return_value=Mock(
                         status_code=200, headers={})), patch.object(main, 'sleep'):
                    edit.propose_change()
                self.assertEqual(edit.proposed_change, 'doi-access=free|arxiv=1804.09042|')
