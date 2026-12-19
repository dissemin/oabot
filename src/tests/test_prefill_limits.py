import importlib.util
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import Mock, patch


class PrefillTests(unittest.TestCase):
    def setUp(self):
        fake_app = types.ModuleType('app')
        fake_app.app = Mock()
        fake_app.get_proposed_edits = Mock()
        wiki = types.ModuleType('pywikibot')
        wiki.Site = Mock()
        wiki.Page = Mock()
        spec = importlib.util.spec_from_file_location(
            'prefill_under_test', Path(__file__).resolve().parents[1] / 'prefill.py')
        self.module = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {'app': fake_app, 'pywikibot': wiki}):
            spec.loader.exec_module(self.module)
        pages = [Mock() for _ in range(3)]
        for index, page in enumerate(pages):
            page.title.return_value = str(index)
        wiki.Page.return_value.backlinks.return_value = pages

    def test_limit_and_completion(self):
        module = self.module
        pool = Mock()
        result = pool.map_async.return_value
        # Guard against endless looping while also exercising retry.
        result.get.side_effect = [module.TimeoutError(), [None, None],
                                  AssertionError('did not stop')]
        with patch.object(module, 'Pool') as factory, \
             patch.object(module.random, 'shuffle'):
            factory.return_value.__enter__.return_value = pool
            module.prefill_cache(2)
        pool.map_async.assert_called_once_with(module.worker, ['0', '1'], 100)
        self.assertEqual(result.get.call_count, 2)

    def test_zero_limit_does_not_connect(self):
        self.module.prefill_cache(0)
        self.module.pywikibot.Site.assert_not_called()

    def test_cli_limit(self):
        with patch.object(self.module, 'prefill_cache') as prefill:
            self.module.main(['42'])
            prefill.assert_called_once_with(42)

    def test_cli_default_preserved(self):
        with patch.object(self.module, 'prefill_cache') as prefill:
            self.module.main([])
            prefill.assert_called_once_with(5000000)

    def test_negative_limit_rejected(self):
        with self.assertRaises(ValueError):
            self.module.prefill_cache(-1)

    def test_worker_continues_after_failed_lookup_without_real_delays(self):
        module = self.module
        module.get_proposed_edits.side_effect = [TimeoutError, {}]
        with patch.object(module, 'sleep') as sleep:
            module.worker('Timed out')
            module.worker('Next')
        self.assertEqual([call.kwargs['page_name']
                          for call in module.get_proposed_edits.call_args_list],
                         ['Timed out', 'Next'])
        self.assertTrue(sleep.called)

    def test_cli_negative_limit_exits_before_starting_pool(self):
        with patch.object(self.module, 'prefill_cache') as prefill:
            with self.assertRaises(SystemExit) as error:
                self.module.main(['-1'])
            self.assertEqual(error.exception.code, 2)
            prefill.assert_not_called()
