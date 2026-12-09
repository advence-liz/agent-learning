import base64
import subprocess
import unittest
from unittest.mock import patch

from audit_gates import inspect_gates, main


class GateAuditTests(unittest.TestCase):
    def fixture(self, protected=False, protection=None, rules=None, rulesets=None):
        rules = [dict(rule, ruleset_id=rule.get('ruleset_id', 7)) for rule in (rules or [])]
        if rulesets is None:
            rulesets = [{'id': 7, 'source_type': 'Repository'}] if rules else []
        return {
            'repos/owner/repo/rulesets/7': {'id': 7, 'enforcement': 'active', 'bypass_actors': []},
            'repos/owner/repo/branches/main': {
                'protected': protected, 'commit': {'sha': 'test-sha'},
                'protection': {'enabled': protection is not None},
            },
            'repos/owner/repo/branches/main/protection': protection,
            'repos/owner/repo/rules/branches/main?per_page=100': [rules or []],
            'repos/owner/repo/rulesets?includes_parents=true&per_page=100': [rulesets or []],
            'repos/owner/repo/contents/.github/workflows?ref=test-sha': [],
            'repos/owner/repo/commits/test-sha/statuses?per_page=100': [[]],
            'repos/owner/repo/commits/test-sha/check-runs?per_page=100': [
                {'check_runs': [{'name': 'discover', 'conclusion': 'success'}]},
            ],
        }

    def test_green_checks_are_not_a_merge_gate(self):
        fixture = self.fixture()
        with patch('audit_gates.gh_get', side_effect=lambda endpoint, **kwargs: fixture[endpoint]):
            result = inspect_gates('owner/repo', 'main')
        self.assertEqual(result['required_checks'], [])
        self.assertEqual(result['observed_checks'][0]['conclusion'], 'success')
        self.assertIn('未配置', ' '.join(result['warnings']))
        self.assertEqual(result['evidence'], 'configuration_only')

    def test_classic_protection_reports_admin_bypass_and_exact_names(self):
        fixture = self.fixture(True, {
            'required_status_checks': {'strict': True, 'contexts': ['discover']},
            'enforce_admins': {'enabled': False},
            'required_pull_request_reviews': {'bypass_pull_request_allowances': {'teams': [{'id': 1}]}},
        })
        with patch('audit_gates.gh_get', side_effect=lambda endpoint, **kwargs: fixture[endpoint]):
            result = inspect_gates('owner/repo', 'main')
        self.assertEqual(result['required_checks'], ['discover'])
        self.assertFalse(result['legacy_protection']['enforce_admins']['enabled'])
        self.assertIn('管理员', ' '.join(result['warnings']))

    def test_effective_rules_and_ruleset_bypass_are_preserved(self):
        fixture = self.fixture(True, rules=[{
            'type': 'required_status_checks', 'ruleset_id': 7,
            'parameters': {'required_status_checks': [{'context': 'context-runtime', 'integration_id': 1}]},
        }], rulesets=[{'id': 7, 'source_type': 'Repository', 'source': 'owner/repo'}])
        fixture['repos/owner/repo/rulesets/7'] = {
            'id': 7, 'enforcement': 'active',
            'bypass_actors': [{'actor_type': 'RepositoryRole', 'bypass_mode': 'always', 'actor_id': 5}],
        }
        with patch('audit_gates.gh_get', side_effect=lambda endpoint, **kwargs: fixture[endpoint]):
            result = inspect_gates('owner/repo', 'main')
        self.assertEqual(result['required_checks'], ['context-runtime'])
        self.assertTrue(result['rulesets'][0]['bypass_actors'])
        self.assertIn('未在当前提交', ' '.join(result['warnings']))

    def test_workflow_triggers_are_read_at_the_audited_remote_sha(self):
        fixture = self.fixture(True, rules=[{'type': 'merge_queue'}])
        fixture['repos/owner/repo/contents/.github/workflows?ref=test-sha'] = [
            {'type': 'file', 'name': 'tests.yml'},
        ]
        fixture['repos/owner/repo/contents/.github/workflows/tests.yml?ref=test-sha'] = {
            'content': base64.b64encode(b'name: Tests\non: [push, pull_request]\njobs: {}\n').decode(),
        }
        with patch('audit_gates.gh_get', side_effect=lambda endpoint, **kwargs: fixture[endpoint]):
            result = inspect_gates('owner/repo', 'main')
        self.assertEqual(result['workflow_contracts']['tests.yml']['events'], ['push', 'pull_request'])
        self.assertIn('merge_group', ' '.join(result['warnings']))

    def test_hidden_effective_bypass_is_unknown_but_unrelated_ruleset_is_not(self):
        fixture = self.fixture(True, rules=[{'type': 'pull_request', 'ruleset_id': 7}],
                               rulesets=[{'id': 7, 'source_type': 'Repository'}])
        fixture['repos/owner/repo/rulesets/7'] = {'id': 7, 'enforcement': 'active'}
        with patch('audit_gates.gh_get', side_effect=lambda endpoint, **kwargs: fixture[endpoint]):
            with self.assertRaisesRegex(ValueError, 'bypass_actors'):
                inspect_gates('owner/repo', 'main')
        fixture['repos/owner/repo/rules/branches/main?per_page=100'] = [[]]
        fixture['repos/owner/repo/rulesets/7']['bypass_actors'] = [{'actor_id': 5}]
        with patch('audit_gates.gh_get', side_effect=lambda endpoint, **kwargs: fixture[endpoint]):
            result = inspect_gates('owner/repo', 'main')
        self.assertNotIn('生效 ruleset', ' '.join(result['warnings']))

    def test_app_bound_check_requires_the_configured_app(self):
        fixture = self.fixture(True, protection={
            'required_status_checks': {'checks': [{'context': 'discover', 'app_id': 42}]},
        })
        fixture['repos/owner/repo/commits/test-sha/check-runs?per_page=100'][0]['check_runs'][0]['app'] = {'id': 8}
        with patch('audit_gates.gh_get', side_effect=lambda endpoint, **kwargs: fixture[endpoint]):
            result = inspect_gates('owner/repo', 'main')
        self.assertIn('未在当前提交', ' '.join(result['warnings']))
        self.assertEqual(result['observed_checks'][0]['app_id'], 8)
        fixture['repos/owner/repo/commits/test-sha/check-runs?per_page=100'][0]['check_runs'][0]['app'] = {'id': 42}
        with patch('audit_gates.gh_get', side_effect=lambda endpoint, **kwargs: fixture[endpoint]):
            self.assertNotIn('未在当前提交', ' '.join(inspect_gates('owner/repo', 'main')['warnings']))

    def test_commit_status_is_observed_for_unbound_context(self):
        fixture = self.fixture(True, protection={'required_status_checks': {'contexts': ['legacy-ci']}})
        fixture['repos/owner/repo/commits/test-sha/statuses?per_page=100'] = [[{
            'context': 'legacy-ci', 'state': 'success', 'creator': {'login': 'ci-bot'},
        }]]
        with patch('audit_gates.gh_get', side_effect=lambda endpoint, **kwargs: fixture[endpoint]):
            result = inspect_gates('owner/repo', 'main')
        self.assertNotIn('未在当前提交', ' '.join(result['warnings']))
        self.assertEqual(result['observed_statuses'][0]['context'], 'legacy-ci')

    def test_invalid_workflow_returns_unknown(self):
        for text in ('on: [', '', 'jobs: []', 'jobs: {test: null}',
                     'jobs: {}', 'on: push\njobs: {test: {name: [a]}}',
                     'on: push\njobs: {test: {if: [true]}}'):
            fixture = self.fixture()
            fixture['repos/owner/repo/contents/.github/workflows?ref=test-sha'] = [{'type': 'file', 'name': 'ci.yml'}]
            fixture['repos/owner/repo/contents/.github/workflows/ci.yml?ref=test-sha'] = {
                'content': base64.b64encode(text.encode()).decode(),
            }
            with self.subTest(text=text), patch('audit_gates.gh_get', side_effect=lambda endpoint, **kwargs: fixture[endpoint]):
                self.assertEqual(main(['--repo', 'owner/repo']), 2)

    def test_ruleset_details_must_cover_effective_ids_and_list_bypass(self):
        for bypass in (None, 'unknown'):
            fixture = self.fixture(True, rules=[{'type': 'pull_request'}])
            fixture['repos/owner/repo/rulesets/7']['bypass_actors'] = bypass
            with self.subTest(bypass=bypass), patch('audit_gates.gh_get', side_effect=lambda endpoint, **kwargs: fixture[endpoint]):
                with self.assertRaises(ValueError):
                    inspect_gates('owner/repo', 'main')
        fixture = self.fixture(True, rules=[{'type': 'pull_request'}], rulesets=[])
        with patch('audit_gates.gh_get', side_effect=lambda endpoint, **kwargs: fixture[endpoint]):
            with self.assertRaises(ValueError):
                inspect_gates('owner/repo', 'main')

    def test_unrelated_ruleset_details_are_not_requested(self):
        fixture = self.fixture(rulesets=[{'id': 99, 'source_type': 'Organization'}])
        with patch('audit_gates.gh_get', side_effect=lambda endpoint, **kwargs: fixture[endpoint]):
            self.assertEqual(inspect_gates('owner/repo', 'main')['rulesets'], [])

    def test_merge_group_event_is_matched_exactly_and_missing_content_is_unknown(self):
        fixture = self.fixture(True, rules=[{'type': 'merge_queue'}])
        fixture['repos/owner/repo/contents/.github/workflows?ref=test-sha'] = [{'type': 'file', 'name': 'ci.yml'}]
        endpoint = 'repos/owner/repo/contents/.github/workflows/ci.yml?ref=test-sha'
        fixture[endpoint] = {'content': base64.b64encode(b'on: not_merge_group\njobs: {}').decode()}
        with patch('audit_gates.gh_get', side_effect=lambda endpoint, **kwargs: fixture[endpoint]):
            self.assertIn('没有 merge_group', ' '.join(inspect_gates('owner/repo', 'main')['warnings']))
        fixture[endpoint] = {'encoding': 'none'}
        with patch('audit_gates.gh_get', side_effect=lambda endpoint, **kwargs: fixture[endpoint]):
            self.assertEqual(main(['--repo', 'owner/repo']), 2)

    def test_api_failure_is_not_reported_as_no_protection(self):
        with patch('audit_gates.gh_get', side_effect=subprocess.CalledProcessError(1, ['gh'])):
            with self.assertRaises(subprocess.CalledProcessError):
                inspect_gates('owner/repo', 'main')


if __name__ == '__main__':
    unittest.main()
