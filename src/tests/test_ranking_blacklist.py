import unittest

from oabot.ranking import is_blacklisted


class RankingBlacklistTests(unittest.TestCase):
    def test_future_medicine_publisher_is_blacklisted(self):
        for host in ('futuremedicine.com', 'www.futuremedicine.com'):
            with self.subTest(host=host):
                self.assertTrue(is_blacklisted('https://' + host + '/article'))

    def test_unrelated_domain_is_not_blacklisted(self):
        self.assertFalse(is_blacklisted('https://example.org/article'))
