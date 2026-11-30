import { BaseChatModel } from '@langchain/core/language_models/chat_models';
import { AIMessage, ToolMessage } from '@langchain/core/messages';
import type { BaseMessage } from '@langchain/core/messages';
import { createAgent, createMiddleware, tool } from 'langchain';
import { z } from 'zod';
import { disableImplicitTracing } from '../src/domain.ts';

class ScriptedModel extends BaseChatModel {
  _llmType() { return 'langchain-interview-fixture'; }
  bindTools() { return this; }
  async _generate(messages: BaseMessage[]) {
    const message = messages.some((message) => message instanceof ToolMessage)
      ? new AIMessage('Fixture finished after receiving the tool result.')
      : new AIMessage({ content: '', tool_calls: [{ id: 'demo-call', name: 'read_policy', args: { id: 'returns' } }] });
    return { generations: [{ text: typeof message.content === 'string' ? message.content : '', message }] };
  }
}

// tenantId is injected by the host; it is not an argument exposed to the model.
export async function runLangChainInterview(tenantId: string) {
  disableImplicitTracing();
  const events: string[] = [];
  const readPolicy = tool(({ id }) => JSON.stringify(
    tenantId === 'demo-tenant' && id === 'returns' ? { found: true, days: 7 } : { found: false },
  ), { name: 'read_policy', description: 'Read a policy by ID within the current tenant.', schema: z.object({ id: z.string() }).strict() });
  const trace = createMiddleware({
    name: 'DemoTrace',
    wrapModelCall(request, handler) { events.push('model'); return handler(request); },
    wrapToolCall(request, handler) { events.push(`tool:${request.toolCall.name}`); return handler(request); },
  });
  const agent = createAgent({ model: new ScriptedModel({}), tools: [readPolicy], middleware: [trace] });
  const result = await agent.invoke({ messages: [{ role: 'user', content: 'Find the return policy.' }] }, { recursionLimit: 16 });
  const message = result.messages.find((item) => item instanceof ToolMessage);
  if (!message || typeof message.content !== 'string') throw new Error('Expected a JSON tool result');
  return { events, toolResult: JSON.parse(message.content) as unknown };
}

if (import.meta.main) {
  for (const tenant of ['demo-tenant', 'other-tenant']) {
    console.log(JSON.stringify({ tenant, ...await runLangChainInterview(tenant) }));
  }
}
