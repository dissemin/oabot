import unittest
from unittest.mock import Mock, patch

from oabot import main


class UnpaywallResponseTests(unittest.TestCase):
    def test_null_landing_page_preserves_repository_url(self):
        url = 'https://example.org/paper.pdf'
        response = Mock()
        response.json.return_value = {
            'oa_status': 'green',
            'oa_locations': [{
                'url_for_landing_page': None,
                'url': url,
                'host_type': 'repository',
            }],
        }
        head = Mock(status_code=200, headers={})
        with patch.object(main.requests, 'get', return_value=response), \
             patch.object(main.SESSION, 'head', return_value=head), \
             patch.object(main, 'sleep'):
            self.assertEqual(main.get_oa_link({}, doi='10.1234/example'),
                             (url, 'open'))

    def test_retry_exhaustion_is_unknown(self):
        response = Mock()
        response.json.side_effect = ValueError('invalid JSON')
        with patch.object(main.requests, 'get', return_value=response) as get, \
             patch.object(main, 'sleep'):
            self.assertEqual(main.get_oa_link({}, doi='10.1234/example'),
                             (None, 'unknown'))
            self.assertEqual(get.call_count, 3)

    def test_non_object_response_can_recover(self):
        response = Mock()
        response.json.side_effect = [None, [], {'oa_status': 'closed'}]
        with patch.object(main.requests, 'get', return_value=response) as get, \
             patch.object(main, 'sleep'):
            self.assertEqual(main.get_oa_link({}, doi='10.1234/example'),
                             (None, 'closed'))
            self.assertEqual(get.call_count, 3)

    def test_null_location_list(self):
        response = Mock()
        response.json.return_value = {
            'oa_status': 'gold',
            'best_oa_location': {'host_type': 'publisher'},
            'oa_locations': None,
        }
        with patch.object(main.requests, 'get', return_value=response), \
             patch.object(main, 'sleep'):
            self.assertEqual(main.get_oa_link({}, doi='10.1234/example'),
                             (False, 'gold'))
