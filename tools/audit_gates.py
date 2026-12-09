"""只读回读 main 的合并门禁配置；不把绿色 CI 当作权限约束。"""
import argparse
import base64
import json
from pathlib import Path
import subprocess
import sys
from urllib.parse import quote

import yaml


def gh_get(endpoint, *, pages=False):
    command = ['gh', 'api', '--method', 'GET']
    if pages:
        command += ['--paginate', '--slurp']
    result = subprocess.run(command + [endpoint], check=True, capture_output=True, text=True, timeout=30)
    return json.loads(result.stdout)


def workflow_contracts(repo, sha):
    endpoint = 'repos/' + repo + '/contents/.github/workflows'
    entries = gh_get(endpoint + '?ref=' + sha)
    if len(entries) > 50:
        raise ValueError('工作流数量超过本检查的 50 条上限，未完成审计')
    result = {}
    for entry in entries:
        if entry['type'] != 'file' or Path(entry['name']).suffix not in ('.yml', '.yaml'):
            continue
        content = gh_get(endpoint + '/' + quote(entry['name'], safe='') + '?ref=' + sha)
        data = yaml.load(base64.b64decode(content['content']).decode(), Loader=yaml.BaseLoader)
        if (not isinstance(data, dict) or not isinstance(data.get('jobs'), dict)
                or any(not isinstance(job, dict) for job in data['jobs'].values())
                or not isinstance(data.get('on'), (str, list, dict)) or not data['on']):
            raise ValueError('无法读取工作流结构：' + entry['name'])
        if any(not isinstance(job.get(field, ''), str)
               for job in data['jobs'].values() for field in ('name', 'if')):
            raise ValueError('工作流 job 名称或条件不是标量：' + entry['name'])
        events = data['on']
        if isinstance(events, str):
            events = [events]
        if any(not isinstance(event, str) for event in events):
            raise ValueError('工作流触发器名称无效：' + entry['name'])
        result[entry['name']] = {
            'events': events,
            'jobs': {name: {'name': job.get('name', name), 'if': job.get('if')}
                     for name, job in data.get('jobs', {}).items()},
        }
    return result


def inspect_gates(repo, branch):
    base = 'repos/' + repo
    branch_path = base + '/branches/' + quote(branch, safe='')
    current = gh_get(branch_path)
    rules = [rule for page in gh_get(base + '/rules/branches/' + quote(branch, safe='') + '?per_page=100', pages=True) for rule in page]
    summaries = [item for page in gh_get(base + '/rulesets?includes_parents=true&per_page=100', pages=True) for item in page]
    if len(summaries) > 50:
        raise ValueError('ruleset 数量超过本检查的 50 条上限，未完成审计')
    if any('ruleset_id' not in rule for rule in rules):
        raise ValueError('有效分支规则缺少 ruleset_id，无法确认绕过范围')
    applicable_ids = {rule['ruleset_id'] for rule in rules}
    details = []
    for summary in summaries:
        if summary['id'] not in applicable_ids:
            continue
        if summary['source_type'] == 'Repository':
            source = base
        elif summary['source_type'] == 'Organization':
            source = 'orgs/' + repo.split('/')[0]
        else:
            raise ValueError('无法审计该来源的 ruleset：' + summary['source_type'])
        details.append(gh_get(source + '/rulesets/' + str(int(summary['id']))))
    legacy = None
    enabled = current.get('protection', {}).get('enabled')
    if enabled:
        legacy = gh_get(branch_path + '/protection')
    required = set()
    requirements = set()
    if legacy:
        status = legacy.get('required_status_checks') or {}
        bound_names = {check['context'] for check in status.get('checks', [])}
        requirements.update((name, None) for name in status.get('contexts', []) if name not in bound_names)
        requirements.update((check['context'], check.get('app_id')) for check in status.get('checks', []))
    for rule in rules:
        if rule['type'] == 'required_status_checks':
            requirements.update((check['context'], check.get('integration_id'))
                                for check in rule['parameters']['required_status_checks'])
    required.update(name for name, _ in requirements)
    sha = current['commit']['sha']
    checks = [check for page in gh_get(base + '/commits/' + sha + '/check-runs?per_page=100', pages=True) for check in page['check_runs']]
    statuses = [status for page in gh_get(base + '/commits/' + sha + '/statuses?per_page=100', pages=True) for status in page]
    if applicable_ids != {item['id'] for item in details}:
        raise ValueError('生效 ruleset 详情不完整')
    if any(not isinstance(item.get('bypass_actors'), list) for item in details):
        raise ValueError('生效 ruleset 的 bypass_actors 不可见')
    warnings = ['这是配置回读，不是实际合并阻断试验；需结合精确 job 名、条件跳过和绕过策略判断。']
    if not required:
        warnings.append('未配置可见的 required checks；CI 成功不等于强制合并门禁。')
    if enabled is None and current['protected']:
        raise ValueError('未确认传统分支保护详情')
    if legacy and not legacy.get('enforce_admins', {}).get('enabled'):
        warnings.append('传统保护未强制约束管理员；注意管理员绕过。')
    if any(item['bypass_actors'] for item in details):
        warnings.append('生效 ruleset 存在绕过主体，见 bypass_actors。')
    missing = {
        name + (f' (app_id={app_id})' if app_id not in (None, -1) else '')
        for name, app_id in requirements
        if not any(check['name'] == name and (app_id in (None, -1) or (check.get('app') or {}).get('id') == app_id)
                   for check in checks)
        and not (app_id in (None, -1) and any(status['context'] == name for status in statuses))
    }
    if any(app_id not in (None, -1) and any(status['context'] == name for status in statuses)
           and not any(check['name'] == name and (check.get('app') or {}).get('id') == app_id for check in checks)
           for name, app_id in requirements):
        warnings.append('Commit Status API 不提供来源 App ID；绑定 App 的检查仅以可核实的 check-run 匹配。')
    if missing:
        warnings.append('必需检查未在当前提交观察到：' + ', '.join(sorted(missing)))
    workflows = workflow_contracts(repo, sha)
    if any(rule['type'] == 'merge_queue' for rule in rules) and not any('merge_group' in item['events'] for item in workflows.values()):
        warnings.append('启用了合并队列，但该 SHA 的远端工作流没有 merge_group 触发器。')
    return {
        'repository': repo, 'branch': branch, 'sha': sha, 'evidence': 'configuration_only',
        'protected': current['protected'], 'legacy_protection': legacy,
        'effective_rules': rules, 'rulesets': details, 'required_checks': sorted(required),
        'observed_checks': [{'name': check['name'], 'conclusion': check['conclusion'],
                             'app_id': (check.get('app') or {}).get('id')} for check in checks],
        'observed_statuses': [{'context': status['context'], 'state': status['state'],
                               'creator': (status.get('creator') or {}).get('login')} for status in statuses],
        'workflow_contracts': workflows, 'warnings': warnings,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', default='advence-liz/agent-learning')
    parser.add_argument('--branch', default='main')
    args = parser.parse_args(argv)
    try:
        report = inspect_gates(args.repo, args.branch)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if report['required_checks'] else 1
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, FileNotFoundError,
            ValueError, KeyError, TypeError, UnicodeError, yaml.YAMLError) as error:
        print('UNKNOWN 门禁配置未完整读取：' + str(error), file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
