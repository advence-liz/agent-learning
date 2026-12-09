from pathlib import Path
import unittest

from check_context import parse_rule

ROOT = Path(__file__).resolve().parents[1]


class ContextTests(unittest.TestCase):
    def test_yaml_list_and_csv_have_the_same_paths(self):
        for metadata in ('paths: "code/a.py,code/b.py"', 'paths:\n  - code/a.py\n  - code/b.py',
                         'paths: [code/a.py, code/b.py] # inline list'):
            with self.subTest(metadata=metadata):
                paths, body = parse_rule(f'---\n{metadata}\n---\n# Scope\n\nApplies to examples.\n')
                self.assertEqual(paths, ['code/a.py', 'code/b.py'])
                self.assertIn('Applies to examples.', body)

    def test_invalid_yaml_types_keys_and_broad_paths_are_rejected(self):
        for metadata in ('paths: [unterminated', 'paths: code/a.py\npaths: code/b.py',
                         '- paths', 'paths: 1', 'paths: [1]', 'paths: []', 'paths: ""',
                         'paths: "code/a.py,,code/b.py"', 'paths: "**/*"',
                         'paths: /Users/example/code.py', 'paths: ../outside.py',
                         'paths: code/a.py\nwhen: edit examples'):
            with self.subTest(metadata=metadata), self.assertRaises(ValueError):
                parse_rule(f'---\n{metadata}\n---\n# Scope\n')

    def test_missing_frontmatter_is_rejected(self):
        with self.assertRaises(ValueError):
            parse_rule('# Unscoped rule')

    def test_repository_rules_have_no_ignored_metadata(self):
        for rule in (ROOT / '.claude/rules').glob('*.md'):
            with self.subTest(rule=rule.name):
                paths, body = parse_rule(rule.read_text())
                self.assertTrue(paths)
                self.assertIn('适用场景：', body)


if __name__ == '__main__':
    unittest.main()
