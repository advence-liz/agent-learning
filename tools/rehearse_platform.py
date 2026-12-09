"""用全新 Docker 项目验证离线报告的 PostgreSQL / S3 备份恢复；不操作默认实验数据。"""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
COMPOSE = ROOT / 'code/interview-platform-node/compose.yaml'

SNAPSHOT_JS = r"""
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { createHash } from 'node:crypto';
import { readFileSync, writeFileSync } from 'node:fs';
const [phase, project, snapshotFile] = process.argv.slice(2);
const require = createRequire(project + '/package.json');
const { Client } = require('pg');
const { S3Client, ListObjectsV2Command, GetObjectCommand, PutObjectCommand } = require('@aws-sdk/client-s3');
const hash = value => createHash('sha256').update(value).digest('hex');
const db = new Client({ connectionString: process.env.DATABASE_URL, connectionTimeoutMillis: 5000, query_timeout: 10000 });
const s3 = new S3Client({ endpoint: process.env.S3_ENDPOINT, region: 'us-east-1', forcePathStyle: true, maxAttempts: 1,
  credentials: { accessKeyId: 'agent-demo-access', secretAccessKey: 'local-demo-only-storage' } });
const Bucket = 'agent-reports';
const send = command => s3.send(command, { abortSignal: AbortSignal.timeout(15000) });
const quote = value => '"' + value.replaceAll('"', '""') + '"';
try {
  await db.connect();
  const tables = (await db.query("SELECT schemaname,tablename FROM pg_tables WHERE schemaname IN ('public','agent_graph') ORDER BY 1,2")).rows;
  const state = [];
  for (const table of tables) {
    const name = quote(table.schemaname) + '.' + quote(table.tablename);
    state.push([name, (await db.query(`SELECT row_to_json(t)::text AS row FROM ${name} t ORDER BY 1`)).rows]);
  }
  const databaseHash = hash(JSON.stringify(state));
  const listing = await send(new ListObjectsV2Command({ Bucket, MaxKeys: 1000 }));
  assert.ok(!listing.IsTruncated, 'Fixture exceeded the rehearsal object limit');
  const objects = [];
  for (const object of (listing.Contents ?? []).sort((a,b) => a.Key.localeCompare(b.Key))) {
    const result = await send(new GetObjectCommand({ Bucket, Key: object.Key }));
    const bytes = Buffer.from(await result.Body.transformToByteArray());
    objects.push({ key: object.Key, body: bytes.toString('base64'), sha256: hash(bytes), metadata: result.Metadata, contentType: result.ContentType });
  }
  if (phase === 'export') {
    assert.ok(tables.length > 0 && objects.length > 0, 'Expected real demo data');
    assert.ok((await db.query("SELECT id FROM agent_runs WHERE status='completed'")).rowCount > 0);
    writeFileSync(snapshotFile, JSON.stringify({ databaseHash, tables: tables.length, objects }), { flag: 'wx', mode: 0o600 });
    console.log(`PASS exported ${tables.length} database tables and ${objects.length} report objects`);
  } else if (phase === 'restore') {
    assert.equal(objects.length, 0, 'Refuse a nonempty destination bucket');
    const backup = JSON.parse(readFileSync(snapshotFile, 'utf8'));
    for (const object of backup.objects) {
      const bytes = Buffer.from(object.body, 'base64');
      assert.equal(hash(bytes), object.sha256);
      await send(new PutObjectCommand({ Bucket, Key: object.key, Body: bytes, Metadata: object.metadata,
        ContentType: object.contentType, IfNoneMatch: '*' }));
    }
  } else {
    assert.equal(phase, 'verify');
    const backup = JSON.parse(readFileSync(snapshotFile, 'utf8'));
    assert.equal(databaseHash, backup.databaseHash, 'Restored SQL rows differ');
    assert.equal(tables.length, backup.tables);
    assert.deepEqual(objects.map(o => [o.key, o.sha256, o.metadata, o.contentType]), backup.objects.map(o => [o.key, o.sha256, o.metadata, o.contentType]));
    console.log(`PASS restored ${tables.length} database tables and ${objects.length} original report objects; all hashes match`);
  }
} finally { await db.end(); s3.destroy(); }
"""


def project_name():
    return 'kb-recovery-' + uuid4().hex[:16]


def fixture_environment(database_port, storage_port):
    env = {key: value for key, value in os.environ.items() if key in ('PATH', 'HOME', 'USER', 'TMPDIR', 'DOCKER_CONTEXT', 'DOCKER_HOST', 'DOCKER_CONFIG')}
    env.update({
        'DATABASE_URL': f'postgresql://agent_demo:local-demo-only@127.0.0.1:{database_port}/agent_platform',
        'S3_ENDPOINT': f'http://127.0.0.1:{storage_port}', 'S3_BUCKET': 'agent-reports', 'S3_REGION': 'us-east-1',
        'S3_ACCESS_KEY_ID': 'agent-demo-access', 'S3_SECRET_ACCESS_KEY': 'local-demo-only-storage',
        'LANGFUSE_BASE_URL': '', 'LANGFUSE_PUBLIC_KEY': '', 'LANGFUSE_SECRET_KEY': '',
        'ALLOW_LIVE_MODEL': 'false', 'ALLOW_EXTERNAL_DATABASE': 'false', 'ALLOW_EXTERNAL_STORAGE': 'false',
        'ALLOW_EXTERNAL_GATEWAY': 'false', 'ALLOW_EXTERNAL_TELEMETRY': 'false',
    })
    return env


def main():
    endpoint = os.environ.get('DOCKER_HOST') or subprocess.check_output(['docker', 'context', 'inspect', '--format', '{{.Endpoints.docker.Host}}'], text=True, timeout=15).strip()
    if not endpoint.startswith('unix://'):
        raise ValueError('恢复演练只允许本机 Unix socket Docker 引擎')
    if not (ROOT / 'code/interview-platform-node/node_modules').is_dir():
        raise ValueError('请先运行 python3 tools/maintain.py setup --project interview-platform-node')
    source, restored = project_name(), project_name()
    with tempfile.TemporaryDirectory(prefix='kb-platform-recovery-') as directory:
        directory = Path(directory)
        override = directory / 'ports.yaml'
        override.write_text('services:\n  postgres:\n    ports: !override ["127.0.0.1::5432"]\n  store:\n    ports: !override ["127.0.0.1::9000"]\n')
        helper = directory / 'snapshot.mjs'
        helper.write_text(SNAPSHOT_JS)
        snapshot = directory / 'objects.json'
        dump = directory / 'database.dump'

        def compose(project, *args):
            return ['docker', 'compose', '--project-name', project, '--env-file', '/dev/null', '-f', str(COMPOSE), '-f', str(override), *args]

        def execute(command, **kwargs):
            return subprocess.run(command, cwd=ROOT, check=True, timeout=600, **kwargs)

        def environment(project):
            ports = []
            for service, port in (('postgres', '5432'), ('store', '9000')):
                address = execute(compose(project, 'port', service, port), capture_output=True, text=True).stdout.strip()
                ports.append(int(address.rsplit(':', 1)[1]))
            return fixture_environment(*ports)

        def snapshot_command(phase, env):
            execute(['node', str(helper), phase, str(ROOT / 'code/interview-platform-node'), str(snapshot)], env=env)

        try:
            print('Creating isolated source:', source, flush=True)
            execute(compose(source, 'up', '-d', '--wait', '--wait-timeout', '120', 'postgres', 'store'))
            source_env = environment(source)
            execute(['npm', 'run', 'demo', '--prefix', 'code/interview-platform-node'], env=source_env)
            snapshot_command('export', source_env)
            with dump.open('xb') as output:
                execute(compose(source, 'exec', '-T', 'postgres', 'pg_dump', '-U', 'agent_demo', '-d', 'agent_platform', '-Fc'), stdout=output)
            assert dump.stat().st_size > 0
            print('Creating independent restore target:', restored, flush=True)
            execute(compose(restored, 'up', '-d', '--wait', '--wait-timeout', '120', 'postgres', 'store'))
            with dump.open('rb') as source_dump:
                execute(compose(restored, 'exec', '-T', 'postgres', 'pg_restore', '--exit-on-error', '--no-owner', '-U', 'agent_demo', '-d', 'agent_platform'), stdin=source_dump)
            restored_env = environment(restored)
            snapshot_command('restore', restored_env)
            snapshot_command('verify', restored_env)
        finally:
            failures = []
            for project in (restored, source):
                try:
                    execute(compose(project, 'down', '--volumes', '--remove-orphans', '--timeout', '10'))
                except (subprocess.SubprocessError, OSError):
                    failures.append(project)
            if failures:
                raise RuntimeError('演练资源清理失败，请检查这些独立项目：' + ', '.join(failures))
    print('PASS platform recovery rehearsal complete; only generated fixture resources were removed')
    return 0


if __name__ == '__main__':
    sys.exit(main())
