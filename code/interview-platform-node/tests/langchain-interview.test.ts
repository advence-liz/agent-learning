import assert from 'node:assert/strict';
import { test } from 'node:test';
import { runLangChainInterview } from '../scripts/langchain-interview.ts';

test('离线工具循环：模型调用两次，宿主读取一次', async () => {
  const result = await runLangChainInterview('demo-tenant');
  assert.deepEqual(result.events, ['model', 'tool:read_policy', 'model']);
  assert.deepEqual(result.toolResult, { found: true, days: 7 });
});

test('同一个模型工具请求不能绕过宿主的租户限制', async () => {
  const result = await runLangChainInterview('other-tenant');
  assert.deepEqual(result.events, ['model', 'tool:read_policy', 'model']);
  assert.deepEqual(result.toolResult, { found: false });
});
