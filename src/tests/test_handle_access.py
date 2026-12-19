import unittest
from unittest.mock import patch

from oabot import main


class HandleAccessTests(unittest.TestCase):
    def propose(self, handle, access=''):
        template = main.mwparserfromhell.parse(
            '{{cite journal|title=Example|doi=10.1234/example|hdl='
            + handle + access + '}}').filter_templates()[0]
        edit = main.TemplateEdit(template, 'Example')
        with patch.object(main, 'get_oa_link', return_value=(
                'https://hdl.handle.net/1234/5678', 'green')):
            edit.propose_change()
        return edit.proposed_change

    def test_matching_handle(self):
        self.assertEqual(self.propose('1234/5678'), 'hdl-access=free|')

    def test_different_handle(self):
        self.assertEqual(self.propose('1234/9999'), '')

    def test_existing_access_is_not_overwritten(self):
        self.assertEqual(self.propose('1234/5678', '|hdl-access=subscription'), '')
