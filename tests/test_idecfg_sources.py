import json, sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
import idecfg


class EnabledSources(unittest.TestCase):
    def test_disabled_sources_are_dropped_including_exception_lists(self):
        s = {'a': {'url': 'u'}, 'b': {'url': 'u', 'enabled': True}, 'c': {'url': 'u', 'enabled': False},
             'ex': {'url': 'u', 'convert': 'exceptions', 'enabled': False}, 'ex2': {'url': 'u', 'convert': 'exceptions'}}
        self.assertEqual(sorted(idecfg.enabled_sources(s)), ['a', 'b', 'ex2'])

    def test_shipped_registry_disabled_entries_are_exceptions_lists_that_must_stay_unused(self):
        s = json.loads((Path(__file__).resolve().parents[1] / 'config' / 'sources.json').read_text())
        on = idecfg.enabled_sources(s)
        for k, v in s.items():
            if v.get('enabled') is False:
                self.assertNotIn(k, on)


if __name__ == '__main__':
    unittest.main()
