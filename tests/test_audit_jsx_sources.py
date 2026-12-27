import importlib.util
from pathlib import Path
import unittest


class AuditJsxSourcesTests(unittest.TestCase):
    def test_importing_module_does_not_parse_command_line_arguments(self):
        spec = importlib.util.spec_from_file_location(
            'audit_jsx_sources', Path(__file__).resolve().parents[1] / 'tools' / 'audit_jsx_sources.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.assertTrue(callable(module.main))


if __name__ == '__main__':
    unittest.main()
