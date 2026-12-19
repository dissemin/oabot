import unittest
from unittest.mock import Mock, patch

from oabot import main
from oabot.arguments import pmc_argument
from oabot.ranking import sort_links


class PmcUrlTests(unittest.TestCase):
    def test_extract_modern_and_legacy_urls(self):
        for url in (
            'https://pmc.ncbi.nlm.nih.gov/articles/PMC1234567/',
            'https://pmc.ncbi.nlm.nih.gov/articles/PMC1234567/pdf/paper.pdf',
            'https://pmc.ncbi.nlm.nih.gov/articles/PMC1234567?report=classic',
            'https://pmc.ncbi.nlm.nih.gov/articles/PMC1234567#sec1',
            'https://www.ncbi.nlm.nih.gov/pmc/articles/PMC1234567/',
            'https://ncbi.nlm.nih.gov/pmc/articles/PMC1234567/',
            'https://pmc.ncbi.nlm.nih.gov/articles/pmc1234567/',
        ):
            with self.subTest(url=url):
                self.assertEqual(pmc_argument.extract(url), '1234567')

    def test_does_not_extract_malformed_identifiers(self):
        for url in (
            'https://pmc.ncbi.nlm.nih.gov/articles/PMC/',
            'https://pmc.ncbi.nlm.nih.gov/articles/PMCabc/',
            'https://pmc.ncbi.nlm.nih.gov/articles/PMC123abc/',
            'https://pmc.ncbi.nlm.nih.gov/articles/',
            'https://example.org/articles/PMC1234567/',
        ):
            with self.subTest(url=url):
                self.assertIsNone(pmc_argument.extract(url))

    def test_pmc_priority_is_preserved(self):
        modern = 'https://pmc.ncbi.nlm.nih.gov/articles/PMC1234567/'
        legacy = 'https://www.ncbi.nlm.nih.gov/pmc/articles/PMC1234567/'
        arxiv = 'https://arxiv.org/abs/1234.5678'
        self.assertEqual(sort_links([arxiv, modern, legacy]), [modern, legacy, arxiv])

    def test_modern_url_proposes_pmc_parameter(self):
        template = main.mwparserfromhell.parse(
            '{{cite journal|title=Example|doi=10.1234/example}}').filter_templates()[0]
        edit = main.TemplateEdit(template, 'Example')
        with patch.object(main, 'get_oa_link', return_value=(
                'https://pmc.ncbi.nlm.nih.gov/articles/PMC1234567/', 'green')):
            edit.propose_change()
        self.assertEqual(edit.proposed_change, 'pmc=1234567|')

    def test_historical_weak_match_filter_applies_to_modern_url(self):
        # Historical Unpaywall responses included an evidence field.
        url = 'https://pmc.ncbi.nlm.nih.gov/articles/PMC1234567/'
        response = Mock()
        response.json.return_value = {
            'oa_status': 'green', 'year': 1922,
            'oa_locations': [{
                'url': url, 'url_for_landing_page': url,
                'host_type': 'repository',
                'evidence': 'oa repository (via OAI-PMH title and first author match)',
            }],
        }
        with patch.object(main.requests, 'get', return_value=response), \
             patch.object(main, 'sleep'), \
             patch.object(main.SESSION, 'head') as head:
            self.assertEqual(main.get_oa_link({}, doi='10.1234/example'),
                             (None, 'green'))
        head.assert_not_called()
