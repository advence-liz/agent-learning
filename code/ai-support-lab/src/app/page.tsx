'use client';
import { useChat } from '@ai-sdk/react';
import { DefaultChatTransport } from 'ai';
import { useEffect, useMemo, useRef, useState } from 'react';
import type { SupportMessage, SupportResult } from '../shared/contracts.ts';
type Actor = 'lin' | 'qiao';
const questions = ['拆封了还能退货吗？', '查订单 SUP-1001', '查订单 SUP-2002', '我要找人工'];
async function post(path: string, body: object) {
  return fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
}
function Result({ result }: { result: SupportResult }) {
  const [ticket, setTicket] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  if (result.kind === 'policy') return <div className="evidence">{result.sources.map((source) => <details key={source.id}><summary>{source.title} <small>{source.version}</small></summary>{source.text}</details>)}</div>;
  if (result.kind === 'order') return <div className="evidence"><strong>{result.order.status}</strong>　{result.order.item} <small>{result.order.id}</small></div>;
  if (result.kind !== 'handoff') return null;
  const intentId = result.intentId;
  async function confirm() {
    setBusy(true);
    setError('');
    try {
      const response = await post('/api/tickets', { intentId });
      const data = await response.json();
      if (!response.ok) { setError(data.error || '确认失败，请重试'); return; }
      setTicket(data.id);
    } catch { setError('未收到结果。请重试同一次确认。'); }
    finally { setBusy(false); }
  }
  return <div className="evidence">{ticket ? <><strong role="status">工单已创建</strong><br /><small>{ticket}</small></> : <button disabled={busy} onClick={() => void confirm()}>{busy ? '正在确认…' : '确认创建工单'}</button>}{error && <p role="alert">{error}</p>}</div>;
}
export default function Page() {
  const [actor, setActor] = useState<Actor>();
  const [switching, setSwitching] = useState(false);
  const [accountError, setAccountError] = useState('');
  const [input, setInput] = useState('');
  const [mode, setMode] = useState('workflow');
  const [fault, setFault] = useState('none');
  const end = useRef<HTMLDivElement>(null);
  const transport = useMemo(() => new DefaultChatTransport<SupportMessage>({
    api: '/api/chat', prepareSendMessagesRequest: ({ messages, body }) => ({ body: { ...body, messages: messages.slice(-8).map(({ role, parts }) => ({ role, parts: parts.filter((p) => p.type === 'text').map(({ type, text }) => ({ type, text: text.slice(0, 1000) })) })) } }),
  }), []);
  const { messages, sendMessage, setMessages, stop, status, error, clearError } = useChat<SupportMessage>({ transport });
  const busy = status === 'submitted' || status === 'streaming';
  useEffect(() => { end.current?.scrollIntoView({ block: 'nearest' }); }, [messages]);
  async function switchActor(next: Actor) {
    setSwitching(true);
    setAccountError('');
    try {
      if (!(await post('/api/demo-session', { actor: next })).ok) throw new Error('session');
      setActor(next); setMessages([]); clearError();
    } catch { setAccountError('无法切换账号，请重试。'); }
    finally { setSwitching(false); }
  }
  function send(value: string) {
    if (!value.trim() || !actor || busy || switching) return;
    clearError(); setInput('');
    void sendMessage({ text: value.trim() }, { body: { mode, fault } });
  }
  return <main>
    <aside>
      <div className="mark" aria-hidden="true">售</div>
      <h1>售后服务<br />实验室</h1>
      <p>从政策原文到工单回执。<br />这里使用虚构账号与订单。</p>
      <fieldset><legend>切换演示账号</legend>{(['lin', 'qiao'] as const).map((id) => <button key={id} aria-pressed={actor === id} disabled={busy || switching} onClick={() => void switchActor(id)}>{id === 'lin' ? '小林 · SUP-1001' : '小乔 · SUP-2002'}</button>)}</fieldset>
      {accountError && <p role="alert">{accountError}</p>}
      <details className="lab"><summary>实验选项</summary><label>路由<select value={mode} onChange={(e) => setMode(e.target.value)}><option value="workflow">固定工作流</option><option value="tools">只读工具对照</option></select></label><label>故障注入<select value={fault} onChange={(e) => setFault(e.target.value)}><option value="none">无</option><option value="timeout">处理超时</option><option value="model-error">模型错误</option></select></label></details>
    </aside>
    <section className="desk" aria-label="客服对话">
      <header>客服对话 <small>{actor ? `当前账号：${actor === 'lin' ? '小林' : '小乔'}` : '尚未选择账号'}</small></header>
      <div className="transcript" role="log" aria-label="消息记录">
        {!messages.length && <div className="empty"><h2>今天想处理什么？</h2><p>{actor ? '从下面选一个问题，或输入自己的问题。' : '先选择一个演示账号。'}</p><div className="examples">{questions.map((q) => <button key={q} disabled={!actor || switching} onClick={() => send(q)}>{q}</button>)}</div></div>}
        {messages.map((message) => <article key={message.id} className={message.role === 'user' ? 'user' : 'assistant'}><strong>{message.role === 'user' ? '你' : '客服'}</strong>{message.parts.map((part, i) => part.type === 'text' ? <p key={i}>{part.text}</p> : part.type === 'data-result' && <Result key={i} result={part.data} />)}</article>)}
        <div ref={end} />
      </div>
      <form onSubmit={(e) => { e.preventDefault(); send(input); }}>
        {error && <p role="alert">连接失败或请求被拒绝。请检查账号或稍后重试。</p>}
        <div className="composer"><input aria-label="输入客服问题" placeholder="输入售后问题…" value={input} maxLength={1000} onChange={(e) => setInput(e.target.value)} disabled={!actor || switching} />{busy ? <button type="button" onClick={() => void stop()}>停止回复</button> : <button disabled={!actor || !input.trim() || switching}>发送</button>}</div>
      </form>
    </section>
  </main>;
}
