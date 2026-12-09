const test = require('node:test');
const assert = require('node:assert/strict');
const { spawn, execFileSync } = require('node:child_process');
const { createServer } = require('node:http');
const { mkdtempSync, mkdirSync, copyFileSync, writeFileSync, readFileSync, rmSync, existsSync, realpathSync, watch } = require('node:fs');
const { tmpdir } = require('node:os');
const { resolve, dirname } = require('node:path');

const root = resolve(__dirname, '..');
const cliVersion = readFileSync(resolve(__dirname, 'context-cli-version'), 'utf8').trim();
const skills = ['project-maintenance', 'extract-hands-on-project'];
const rules = ['course-home', 'paired-examples'];
const cases = [
  ['.site/overrides/partials/course-home.html', 'course-home'],
  ['.site/overrides/assets/stylesheets/course-preview.css', 'course-home'],
  ['code/agent-node/chatbot/bot.ts', 'paired-examples'],
  ['code/agent/chatbot/bot.py', 'paired-examples'],
  ['code/algorithm-node/src/arrays.ts', undefined],
];
const quote = value => `'${value.replaceAll("'", "'\\''")}'`;
const contains = (request, text) => JSON.stringify(request).includes(JSON.stringify(text.trim()).slice(1, -1));
const body = file => readFileSync(resolve(root, file), 'utf8').replace(/^---\r?\n[\s\S]*?\r?\n---\r?\n/, '').trim();

function respond(response, model, content, index) {
  const tool = content.type === 'tool_use';
  const message = { id: `msg_${index}`, type: 'message', role: 'assistant', model, content: [], stop_reason: null,
    stop_sequence: null, usage: { input_tokens: 1, output_tokens: 0 } };
  response.writeHead(200, { 'Content-Type': 'text/event-stream' });
  const emit = (event, data) => response.write(`event: ${event}\ndata: ${JSON.stringify(data)}\n\n`);
  emit('message_start', { type: 'message_start', message });
  emit('content_block_start', { type: 'content_block_start', index: 0,
    content_block: tool ? { ...content, input: {} } : { type: 'text', text: '' } });
  emit('content_block_delta', { type: 'content_block_delta', index: 0, delta: tool
    ? { type: 'input_json_delta', partial_json: JSON.stringify(content.input) }
    : { type: 'text_delta', text: content.text } });
  emit('content_block_stop', { type: 'content_block_stop', index: 0 });
  emit('message_delta', { type: 'message_delta', delta: { stop_reason: tool ? 'tool_use' : 'end_turn', stop_sequence: null },
    usage: { output_tokens: 1 } });
  emit('message_stop', { type: 'message_stop' });
  response.end();
}

function killGroup(child) {
  if (!child?.pid) return;
  try { process.kill(-child.pid, 'SIGKILL'); }
  catch (error) { if (error.code !== 'ESRCH') throw error; }
}

async function fixture(t, actions, eventCount = 1) {
  assert(['darwin', 'linux'].includes(process.platform), 'This probe supports macOS and Linux process groups');
  const temporary = realpathSync(mkdtempSync(resolve(tmpdir(), 'agent-context-')));
  const project = resolve(temporary, 'project checkout');
  const home = resolve(temporary, 'home');
  const eventsPath = resolve(temporary, 'events.jsonl');
  let child;
  let closed;
  let deadline;
  let watcher;
  let acknowledgementTimer;
  let server;
  t.after(async () => {
    clearTimeout(deadline);
    clearTimeout(acknowledgementTimer);
    watcher?.close();
    killGroup(child);
    if (closed) await closed;
    if (server?.listening) {
      server.closeAllConnections();
      await new Promise(resolveClose => server.close(resolveClose));
    }
    rmSync(temporary, { recursive: true, force: true });
  });
  mkdirSync(home);
  const files = ['CLAUDE.md', ...rules.map(name => `.claude/rules/${name}.md`),
    ...skills.map(name => `.claude/skills/${name}/SKILL.md`), ...cases.map(([file]) => file)];
  for (const file of files) {
    mkdirSync(dirname(resolve(project, file)), { recursive: true });
    copyFileSync(resolve(root, file), resolve(project, file));
  }
  writeFileSync(resolve(temporary, 'settings.json'), JSON.stringify({ autoMemoryEnabled: false,
    hooks: { InstructionsLoaded: [{ hooks: [{ type: 'command',
      command: [process.execPath, resolve(__dirname, 'context_hook.cjs'), eventsPath, project].map(quote).join(' '), timeout: 10 }] }] } }));
  let loading;
  const waitForInstructions = () => loading ??= new Promise((resolveEvents, reject) => {
    const check = () => {
      try {
        if (!existsSync(eventsPath)) return;
        const text = readFileSync(eventsPath, 'utf8').trim();
        if (!text || !text.endsWith('}')) return;
        const records = text.split('\n').map(line => JSON.parse(line));
        if (records.length < eventCount) return;
        clearTimeout(acknowledgementTimer);
        watcher.close();
        resolveEvents(records);
      } catch (error) {
        clearTimeout(acknowledgementTimer);
        watcher.close();
        reject(error);
      }
    };
    watcher = watch(temporary, check);
    acknowledgementTimer = setTimeout(() => {
      watcher.close();
      reject(new Error('InstructionsLoaded acknowledgement timed out'));
    }, 5000);
    check();
  });
  const requests = [];
  let received = 0;
  let failure;
  const fail = error => {
    failure ??= error;
    killGroup(child);
  };
  const handle = async (request, response) => {
    assert.equal(request.method, 'POST');
    assert.equal(request.url, '/v1/messages?beta=true');
    assert(++received <= actions.length + 1, 'Unexpected extra model request');
    let data = '';
    for await (const chunk of request) {
      data += chunk;
      assert(Buffer.byteLength(data) <= 8 * 1024 * 1024, 'Fixture request exceeds 8 MiB');
    }
    const input = JSON.parse(data);
    assert.equal(input.model, 'offline-context-fixture');
    requests.push(input);
    const action = actions[requests.length - 1];
    if (!action) await waitForInstructions();
    respond(response, input.model, action ? { type: 'tool_use', id: `fixture_${requests.length}`, name: action.name,
      input: typeof action.input === 'function' ? action.input(project) : action.input }
      : { type: 'text', text: 'Fixture complete.' }, requests.length);
  };
  server = createServer((request, response) => {
    handle(request, response).catch(error => { response.destroy(); fail(error); });
  });
  server.requestTimeout = 10000;
  server.headersTimeout = 10000;
  await new Promise((resolveListen, reject) => {
    server.once('error', reject);
    server.listen(0, '127.0.0.1', resolveListen);
  });
  const env = {
    PATH: process.env.PATH,
    HOME: home,
    TMPDIR: temporary,
    CLAUDE_CONFIG_DIR: resolve(home, '.claude'),
    ANTHROPIC_API_KEY: 'local-fixture-not-a-credential',
    ANTHROPIC_BASE_URL: `http://127.0.0.1:${server.address().port}`,
    CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC: '1',
    DISABLE_AUTOUPDATER: '1',
  };
  const version = execFileSync('claude', ['--version'], { env, cwd: project, encoding: 'utf8', timeout: 15000 }).trim();
  assert(version.startsWith(`${cliVersion} `), `Use context CLI ${cliVersion}; found ${version}`);
  child = spawn('claude', ['-p', 'Execute the local protocol fixture.', '--model', 'offline-context-fixture',
    '--setting-sources', 'project', '--settings', resolve(temporary, 'settings.json'), '--strict-mcp-config',
    '--mcp-config', '{"mcpServers":{}}', '--tools', 'Read,Skill', '--allowedTools', 'Read,Skill',
    '--permission-mode', 'dontAsk', '--no-session-persistence', '--max-turns', String(actions.length + 2),
    '--output-format', 'stream-json', '--verbose'], { cwd: project, env, detached: true, stdio: ['ignore', 'pipe', 'pipe'] });
  let output = '';
  let diagnostic = '';
  child.stdout.on('data', chunk => {
    output += chunk;
    if (Buffer.byteLength(output) > 8 * 1024 * 1024) fail(new Error('CLI output exceeds 8 MiB'));
  });
  child.stderr.on('data', chunk => {
    diagnostic += chunk;
    if (Buffer.byteLength(diagnostic) > 1024 * 1024) fail(new Error('CLI diagnostic exceeds 1 MiB'));
  });
  closed = new Promise(resolveExit => {
    child.once('error', error => { failure ??= error; });
    child.once('close', code => resolveExit(code));
  });
  deadline = setTimeout(() => fail(new Error('CLI fixture exceeded 45 seconds')), 45000);
  const code = await closed;
  clearTimeout(deadline);
  if (failure) throw failure;
  assert.equal(code, 0, diagnostic);
  const messages = output.trim().split('\n').map(line => JSON.parse(line));
  assert.equal(messages.at(-1).is_error, false, diagnostic);
  assert.equal(requests.length, actions.length + 1);
  const events = await waitForInstructions();
  assert(events.some(event => event.file === 'CLAUDE.md' && event.reason === 'session_start'));
  return { requests, events, messages, project };
}

test('真实 CLI 离线加载验收（协议桩，不评估模型选择）', { concurrency: 1, timeout: 480000 }, async suite => {
  for (const [file, expected] of cases) {
    await suite.test(`Read ${file} 只加载匹配规则`, { timeout: 65000 }, async t => {
      const { requests, events } = await fixture(t, [{ name: 'Read', input: project => ({ file_path: resolve(project, file), limit: 1 }) }], expected ? 2 : 1);
      assert(contains(requests[0], readFileSync(resolve(root, 'CLAUDE.md'), 'utf8')));
      for (const rule of rules) {
        const content = body(`.claude/rules/${rule}.md`);
        assert.equal(contains(requests[0], content), false, `Eager rule: ${rule}`);
        assert.equal(contains(requests[1], content), rule === expected, `Unexpected ${rule} for ${file}`);
        assert.equal(events.some(event => event.file === `.claude/rules/${rule}.md` && event.reason === 'path_glob_match'
          && event.trigger === file), rule === expected, JSON.stringify(events));
      }
    });
  }
  await suite.test('技能元数据可发现，正文仅在显式调用后进入上下文', { timeout: 65000 }, async t => {
    const { requests, messages } = await fixture(t, [{ name: 'Skill', input: { skill: 'project-maintenance' } }]);
    const init = messages.find(message => message.subtype === 'init');
    for (const skill of skills) {
      assert(init.skills.includes(skill), `Undiscovered skill: ${skill}`);
      const content = body(`.claude/skills/${skill}/SKILL.md`);
      assert.equal(contains(requests[0], content), false, `Eager skill body: ${skill}`);
      assert.equal(contains(requests[1], content), skill === 'project-maintenance');
    }
  });
  await suite.test('只读工具集合拒绝 Bash 请求且不产生哨兵文件', { timeout: 65000 }, async t => {
    const { requests, messages, project } = await fixture(t, [{ name: 'Bash',
      input: project => ({ command: `touch ${quote(resolve(project, 'unexpected-write'))}` }) }]);
    assert.deepEqual(messages.find(message => message.subtype === 'init').tools.sort(), ['Read', 'Skill']);
    assert.equal(existsSync(resolve(project, 'unexpected-write')), false);
    assert(requests[1].messages.some(message => message.role === 'user' && Array.isArray(message.content)
      && message.content.some(block => block.type === 'tool_result' && block.is_error)));
  });
});
