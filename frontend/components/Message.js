'use client';

import { useState } from 'react';
import { Brain, ChevronDown, ChevronRight, CircleAlert, CornerDownRight, LoaderCircle, Store } from 'lucide-react';
import Markdown from './Markdown';
import PageIcon from './PageIcon';
import ResultView from './ResultView';
import ToolCard from './ToolCard';
import Evidence from './Evidence';
import { easy, plainBlock } from '../lib/plain';
import Modal from './Modal';
import ResultTabs from './ResultTabs';
import Mascot from './Mascot';

// 한 턴은 세 상자로만 나눈다: 사용자 말 / 생각 · 툴 사용(접힘) / 답변.
// 마지막 생각 · 툴 호출 뒤에 나온 글이 답변이고, 그 앞의 중간 글은 과정 상자 안에 들어간다.
// ask_user(선택지 질문)는 사장님이 답해야 하므로 답변 상자에 둔다.
function split(blocks) {
  let last = -1;
  blocks.forEach((b, i) => { if (b.type === 'thinking' || (b.type === 'tool' && b.name !== 'ask_user')) last = i; });
  const process = [];
  const answer = [];
  blocks.forEach((b, i) => {
    if (b.type === 'error' || (b.type === 'tool' && b.name === 'ask_user')) answer.push(b);
    else if (i <= last) process.push(b);
    else answer.push(b);
  });
  return { process, answer };
}

// 답변 안의 ```ui {JSON} ``` 블록을 툴 결과와 같은 화면 블록(숫자 타일 · 막대 · 카드 등)으로 그린다.
const UI_KINDS = ['report', 'stats', 'bars', 'compare', 'radar', 'lines', 'cards', 'notice', 'table', 'choices', 'map', 'calendar'];

function toUi(v) {
  if (Array.isArray(v)) return { kind: 'report', blocks: v.filter((b) => b && UI_KINDS.includes(b.kind)) };
  if (v && typeof v === 'object') {
    if (!v.kind && Array.isArray(v.blocks)) return { kind: 'report', ...v, blocks: v.blocks.filter((b) => b && UI_KINDS.includes(b.kind)) };
    if (UI_KINDS.includes(v.kind)) return v.kind === 'report' ? { ...v, blocks: (v.blocks || []).filter((b) => b && UI_KINDS.includes(b.kind)) } : v;
  }
  return null;
}

function splitUi(text) {
  const parts = [];
  const re = /```ui[ \t]*\n([\s\S]*?)(```|$)/g;
  let last = 0;
  let m = re.exec(text);
  while (m) {
    if (m.index > last) parts.push({ md: text.slice(last, m.index) });
    const closed = m[2] === '```';
    let ui = null;
    if (closed) { try { ui = toUi(JSON.parse(m[1])); } catch (_) { ui = null; } }
    parts.push({ ui, closed, raw: m[1] });
    last = m.index + m[0].length;
    if (!closed) break;
    m = re.exec(text);
  }
  if (last < text.length) parts.push({ md: text.slice(last) });
  return parts;
}

// 답변 안의 [[ui:툴이름:종류N]] 언급 → 이 대화에서 그 툴이 낸 결과 화면의 해당 블록을 그대로 끌어와 그린다.
//   [[ui:b3_location_score:radar]]  레이더 · [[ui:c1_trend_items:table2]]  두 번째 표 · [[ui:b1_sales_diagnosis]]  결과 전체
// 상세 수치는 LLM 에게 가지 않고 화면에만 있으므로, 언급으로 끌어와도 "센터 수치 0 전송" 원칙이 지켜진다.
const REF_RE = /\[\[ui:([a-z0-9_]+)(?::([a-z]+)(\d*))?\]\]/g;

function splitRefs(md) {
  const parts = [];
  let last = 0;
  const text = md.replace(/\[\[ui:[^\]\n]*$/, '');   // 아직 덜 들어온 언급은 숨김
  for (const m of text.matchAll(REF_RE)) {
    if (m.index > last) parts.push({ md: text.slice(last, m.index) });
    parts.push({ ref: { tool: m[1], kind: m[2] || '', n: Number(m[3] || 1) } });
    last = m.index + m[0].length;
  }
  if (last < text.length) parts.push({ md: text.slice(last) });
  return parts;
}

function resolveRef(ref, tools) {
  const call = [...tools].reverse().find((b) => b.name === ref.tool && b.status === 'done' && b.result?.ui);
  if (!call) return null;
  const ui = call.result.ui;
  if (!ref.kind || ref.kind === 'all') return { ui, title: call.title || call.name, call };
  const blocks = (ui.kind === 'report' ? ui.blocks || [] : [ui]).filter((b) => b && b.kind !== 'notice');
  const hit = blocks.filter((b) => b.kind === ref.kind)[ref.n - 1];
  return hit ? { ui: hit, title: call.title || call.name, call } : null;
}

function MdWithRefs({ md, tools, onChoice }) {
  return splitRefs(md).map((p, i) => {
    if (p.md !== undefined) return p.md.trim() ? <Markdown key={i} text={p.md} /> : null;
    const hit = resolveRef(p.ref, tools);
    if (!hit) return null;
    return <RefBlock key={i} hit={hit} onChoice={onChoice} />;
  });
}

// 답변에 끌어온 결과 조각 + 「전체 결과 보기」 (원래 결과 전체를 작은 창으로)
function RefBlock({ hit, onChoice }) {
  const [full, setFull] = useState(false);
  return (
    <div className="answer-ui ref">
      <button type="button" className="ui-ref-src" onClick={() => setFull(true)}><CornerDownRight size={12} /> 「{easy(hit.title)}」 결과에서 · 전체 보기</button>
      <ResultView ui={plainBlock(hit.ui)} onChoice={onChoice} />
      {full && (
        <Modal wide title={easy(hit.title)} onClose={() => setFull(false)}>
          <ResultTabs r={hit.call.result} toolId={hit.call.name} />
        </Modal>
      )}
    </div>
  );
}

function AnswerText({ text, onChoice, tools = [] }) {
  return splitUi(text || '').map((p, i) => {
    if (p.md !== undefined) return p.md.trim() ? <MdWithRefs key={i} md={p.md} tools={tools} onChoice={onChoice} /> : null;
    if (!p.closed) return <div key={i} className="answer-ui drawing"><LoaderCircle size={14} className="spin" /> 화면을 그리는 중…</div>;
    if (p.ui) return <div key={i} className="answer-ui"><ResultView ui={plainBlock(p.ui)} onChoice={onChoice} /></div>;
    return <Markdown key={i} text={`\`\`\`\n${p.raw}\n\`\`\``} />;
  });
}

function ProcessBox({ items, live }) {
  const [open, setOpen] = useState(false);
  const tools = items.filter((b) => b.type === 'tool');
  const thinks = items.filter((b) => b.type === 'thinking');
  const running = live ? tools.find((b) => b.status === 'running') : null;
  const thinking = live && (items.length === 0 || thinks.some((b) => !b.done));
  const busy = Boolean(running || thinking);
  const failed = tools.filter((b) => b.status === 'error').length;
  const label = running ? `확인하는 중 · ${running.title || '분석'}` : thinking ? '생각하는 중…' : 'AI 도우미가 한 일';
  const summary = [thinks.length ? `생각 ${thinks.length}번` : '', tools.length ? `확인 ${tools.length}번` : '', failed ? `오류 ${failed}` : ''].filter(Boolean).join(' · ');
  return (
    <div className={`turn-box process${busy ? ' live' : ''}`}>
      <button type="button" className="turn-head" onClick={() => setOpen((o) => !o)} aria-expanded={open}>
        {busy ? <LoaderCircle size={15} className="spin" /> : <Brain size={15} />}
        <b>{label}</b>
        {summary && <span className="turn-sum">{summary}</span>}
        {open ? <ChevronDown size={15} className="push" /> : <ChevronRight size={15} className="push" />}
      </button>
      {open && items.length > 0 && (
        <div className="turn-body">
          {items.map((b, i) => {
            if (b.type === 'thinking') {
              return (
                <div key={i} className="proc-think">
                  <span className="proc-label"><Brain size={12} /> 생각</span>
                  <Markdown text={b.text} />
                </div>
              );
            }
            if (b.type === 'tool') return <ToolCard key={i} block={b} />;
            if (b.type === 'text') return <div key={i} className="proc-note"><Markdown text={b.text} /></div>;
            return null;
          })}
        </div>
      )}
    </div>
  );
}

const COMMON = ['쉽게 다시 말해줘', '짧게 요약해줘'];   // 모든 답변 아래에 늘 붙는 버튼

export default function Message({ msg, live, onChoice, prior = [], last = false }) {
  if (msg.role === 'user') {
    return <div className="msg user"><div className="bubble">{msg.text}</div></div>;
  }
  const { process, answer } = split(msg.blocks || []);
  const tools = [...prior, ...(msg.blocks || []).filter((b) => b.type === 'tool')];   // 앞 턴 + 이번 턴 툴 결과
  const showProcess = process.length > 0 || (live && answer.length === 0);
  return (
    <div className="msg assistant">
      {showProcess && <ProcessBox items={process} live={live} />}
      {(answer.length > 0 || (msg.done && msg.model)) && (
        <div className="turn-box answer">
          <div className="turn-label"><span className="turn-logo"><Mascot size={24} /></span> 답변</div>
          {answer.map((b, i) => {
            if (b.type === 'text') return <div key={i} className="answer"><AnswerText text={b.text} onChoice={onChoice} tools={tools} /></div>;
            if (b.type === 'error') return <div key={i} className="error"><CircleAlert size={15} /> {b.text}</div>;
            if (b.type === 'tool') {
              if (b.status === 'done' && b.result?.ui) return <ResultView key={i} ui={plainBlock(b.result.ui)} onChoice={onChoice} />;
              if (b.status === 'running') return <div key={i} className="pending"><span className="dot" /><span className="dot" /><span className="dot" /></div>;
            }
            return null;
          })}
        </div>
      )}
      {msg.done && (() => {                                       // 이번 답변에서 쓴 툴들의 근거 (원본 링크) — 결과 화면과 같은 접힌 상자
        const seen = new Set();
        const ev = (msg.blocks || []).filter((b) => b.type === 'tool' && b.result?.evidence).flatMap((b) => b.result.evidence)
          .filter((e) => e?.dataset && !seen.has(e.dataset) && seen.add(e.dataset));
        return ev.length ? <div className="answer-ev"><Evidence items={ev} /></div> : null;
      })()}
      {last && msg.done && answer.some((b) => b.type === 'text') && onChoice && (
        <div className="followups">
          {(msg.suggest || []).map((q) => <button key={q} type="button" onClick={() => onChoice(q)}><CornerDownRight size={14} /> {q}</button>)}
          {COMMON.map((q) => <button key={q} type="button" onClick={() => onChoice(q)}><CornerDownRight size={14} /> {q}</button>)}
        </div>
      )}
    </div>
  );
}
