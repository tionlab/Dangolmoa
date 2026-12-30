'use client';

import { useEffect, useRef, useState } from 'react';
import { ArrowLeft, CircleAlert, LoaderCircle, RefreshCw, RotateCcw, Settings2, Sparkles, Wrench } from 'lucide-react';
import { runTool } from '../../lib/api';
import { segmentOf, titleFor } from '../../lib/segments';
import { TIMES } from '../../lib/tools';
import PageIcon from '../PageIcon';
import ResultTabs from '../ResultTabs';
import { GameButton } from '../GameBox';
import ToolHistory, { MAKERS, snapshot, useToolHistory } from './ToolHistory';
import { estimateOf, human, isLong } from '../../lib/estimate';
import { filled, planFor, showValue } from './toolPlan';
import Mascot from '../Mascot';

const KEEP = Symbol('keep');

// 툴 화면 — 들어오면 바로 시작한다. 저장된 가게 정보로 채울 수 있는 칸은 묻지 않고, 꼭 필요한 빈칸만 화면 가운데에서 하나씩 묻는다.
// 선택 칸이 있으면 「~맞춤화하시겠어요?」를 한 번 묻고 「예」일 때만 이어서 묻는다. 다 모이면 저절로 실행하고 결과를 보여 준다.
// 가게 정보에 해당하는 답은 가게 정보에도 저장해 다음부터는 묻지 않는다 (입력 관리는 설정 · 가게 등록에서).
export default function ToolChat({ tool, profile, setProfile, options, run, setRun, onAsk, onOpen, ready = true }) {
  const seg = segmentOf(profile.biz);
  const title = titleFor(tool.live || tool.id, tool.title, seg);
  const plan = planFor(tool, profile);
  const [values, setValues] = useState({});
  const [steps, setSteps] = useState(null);           // [{type:'field', f} | {type:'custom'}]
  const [idx, setIdx] = useState(0);
  const started = useRef(false);
  const maker = Boolean(MAKERS[tool.id]);                        // 만드는 툴이면 「이전에 만든 것」 · 「다시 만들기」
  const [history, addHistory, removeHistory] = useToolHistory(tool.id);

  const execute = async (vals) => {
    const meta = { values: vals, title, startedAt: Date.now() };              // 다른 화면으로 나가도 계속된다 (run 은 ChatApp 이 들고 있음)
    setRun({ status: 'running', ...meta });
    try {
      const result = await runTool(tool.id, plan.toArgs(vals, profile));
      setRun({ status: 'done', ...meta, result, seen: false });
      if (maker) addHistory({ values: vals, ...snapshot(result) });
    } catch (e) {
      setRun({ status: 'error', ...meta, error: e.message, seen: false });
    }
  };

  // all=false: 처음 들어올 때 (빈 필수 칸만 + 맞춤화 질문) · all=true: 「다시 묻기」 (모든 칸을 지금 값과 함께, 「그대로 두기」 가능)
  const [allMode, setAllMode] = useState(false);
  const keepOf = (f) => run?.values?.[f.key] ?? f.auto;
  const start = (all = false) => {
    const req = all ? plan.fields.filter((f) => f.required) : plan.ask;
    const opt = all ? plan.fields.filter((f) => !f.required) : plan.optional;
    const s = [...req.map((f) => ({ type: 'field', f, optional: all && filled(keepOf(f)), keep: all ? keepOf(f) : undefined })), ...(opt.length ? [{ type: 'custom' }] : [])];
    setAllMode(all);
    setValues(all ? { ...(run?.values || {}) } : {});
    setIdx(0);
    setSteps(s);
    if (!s.length) { execute(all ? { ...(run?.values || {}) } : {}); return; }
    setRun({ status: 'asking' });                        // 결과 화면을 닫고 질문 화면으로
  };

  useEffect(() => {                                      // 들어오면 바로 (가게 정보를 다 불러온 뒤): 지난 결과가 있으면 보여 주고, 없으면 시작
    if (started.current || !ready) return;
    started.current = true;
    if (!run || run.status !== 'done') start();
  }, [ready]);   // eslint-disable-line react-hooks/exhaustive-deps

  const next = (vals, list = steps, at = idx) => {
    if (at + 1 >= list.length) { setSteps(list); execute(vals); return; }
    setSteps(list);
    setIdx(at + 1);
  };
  const answer = (f, v) => {
    if (v === KEEP) { next(values); return; }                // 「그대로 두기」
    const vals = { ...values, [f.key]: v };
    setValues(vals);
    if (f.profKey && filled(v)) setProfile({ ...profile, [f.profKey]: v });   // 다음부터는 묻지 않게 가게 정보에도 저장
    next(vals);
  };
  const custom = (yes) => {
    if (!yes) { execute(values); return; }
    const opt = allMode ? plan.fields.filter((f) => !f.required) : plan.optional;
    const list = [...steps.slice(0, idx + 1), ...opt.map((f) => ({ type: 'field', f, optional: true, keep: allMode ? keepOf(f) : undefined }))];
    next(values, list, idx);
  };

  useEffect(() => { if (run && run.status !== 'running' && run.seen === false) setRun({ ...run, seen: true }); }, [run?.status]);   // eslint-disable-line react-hooks/exhaustive-deps
  const step = steps && run?.status !== 'running' && run?.status !== 'done' ? steps[idx] : null;
  const used = plan.fields.map((f) => [f, filled(run?.values?.[f.key]) ? run.values[f.key] : f.auto]).filter(([, v]) => filled(v));

  if (!ready) return <div className="page tchat-page"><div className="tchat"><div className="tchat-card center"><LoaderCircle size={20} className="spin" /> 가게 정보를 불러오는 중…</div></div></div>;
  return (
    <div className="page tchat-page">
      {step && (
        <div className="tchat">
          <div className="tchat-card">
            <div className="tchat-who">
              <span className="tchat-ava"><PageIcon id={tool.iconId || tool.id} icon={tool.icon || Wrench} size={18} /></span>
              <b>{title}</b>
              {steps.length > 1 && <span className="tchat-step">{idx + 1} / {steps.length}</span>}
            </div>
            {idx === 0 && plan.fields.some((f) => f.auto !== undefined) && (
              <p className="tchat-known">저장된 가게 정보({plan.fields.filter((f) => f.auto !== undefined).map((f) => f.label).join(' · ')})는 그대로 씁니다.</p>
            )}
            {step.type === 'custom'
              ? <Bubble q={plan.custom}><Choices items={[{ value: true, label: '예, 맞춤화할게요' }, { value: false, label: '아니요, 바로 볼게요' }]} onPick={custom} /></Bubble>
              : <Bubble q={step.f.q}><Answer key={`${idx}-${step.f.key}`} f={step.f} options={options} optional={step.optional} keep={step.keep} onDone={(v) => answer(step.f, v)} /></Bubble>}
            {idx > 0 && <button type="button" className="btn link tchat-back" onClick={() => setIdx(idx - 1)}><ArrowLeft size={13} /> 이전 질문</button>}
          </div>
        </div>
      )}
      {run?.status === 'running' && <Waiting title={title} est={estimateOf(tool.id)} startedAt={run.startedAt} long={isLong(tool.id)} />}
      {run?.status === 'error' && !step && (
        <div className="tchat"><div className="tchat-card"><div className="error"><CircleAlert size={15} /> {run.error}</div>
          <button type="button" className="btn" onClick={() => start(false)}><RotateCcw size={14} /> 다시 하기</button></div></div>
      )}
      {run?.status === 'done' && run.result && (
        <div className="tchat-result">
          <div className="tchat-bar">
            <span className="tchat-ava"><PageIcon id={tool.iconId || tool.id} icon={tool.icon || Wrench} size={18} /></span>
            <b>{title}</b>
            <span className="tchat-used">{used.map(([f, v]) => <i key={f.key}>{f.label} {showValue(f, v)}</i>)}</span>
            <span className="tchat-acts">
              {maker && <button type="button" className="btn primary" onClick={() => execute(run.values || {})}><RefreshCw size={14} /> 같은 내용으로 다시 만들기</button>}
              <button type="button" className="btn" onClick={() => start(true)}><RotateCcw size={14} /> {maker ? '바꿔서 만들기' : '다시 묻기'}</button>
              <button type="button" className="btn" onClick={() => onOpen('settings')}><Settings2 size={14} /> 가게 정보 바꾸기</button>
              {tool.ask && <button type="button" className="btn" onClick={() => onAsk(tool.ask(profile))}><Sparkles size={14} /> AI 도우미에게 설명 듣기</button>}
            </span>
          </div>
          <ResultTabs r={run.result} toolId={tool.id} />
          {maker && <ToolHistory toolId={tool.id} list={history.slice(1)} remove={removeHistory} onRemake={(v) => execute(v)} />}
        </div>
      )}
      {maker && run?.status !== 'done' && run?.status !== 'running' && <ToolHistory toolId={tool.id} list={history} remove={removeHistory} onRemake={(v) => execute(v)} />}
    </div>
  );
}

// 기다리는 화면: 대충 걸리는 시간 · 지난 시간 · (오래 걸리면) 게임 한 판. 다른 화면으로 가도 오른쪽 아래에서 계속 보인다.
function Waiting({ title, est, startedAt, long }) {
  const [, tick] = useState(0);
  useEffect(() => { const t = setInterval(() => tick((x) => x + 1), 1000); return () => clearInterval(t); }, []);
  const sec = Math.round((Date.now() - (startedAt || Date.now())) / 1000);
  return (
    <div className="tchat">
      <div className="tchat-card tchat-wait">
        <Mascot kind="body" size={104} bob />
        <b>{title} · 살펴보는 중</b>
        <p>보통 {human(est)} 걸려요 · 지금 {sec}초 지났어요</p>
        <p>다른 화면으로 가셔도 계속 진행되고, 끝나면 오른쪽 아래에 알려 드려요.</p>
        {long && <GameButton />}
      </div>
    </div>
  );
}

function Bubble({ q, children }) {
  return (
    <>
      <div className="tchat-qrow"><Mascot size={36} /><div className="tchat-q">{q}</div></div>
      <div className="tchat-a">{children}</div>
    </>
  );
}

function Choices({ items, onPick, multi = false, picked = [], current }) {
  return (
    <div className="tchat-choices">
      {items.map((c) => (
        <button key={String(c.value)} type="button" className={(multi && picked.includes(c.value)) || (!multi && current === c.value) ? 'on' : ''} onClick={() => onPick(c.value)}>{c.label}</button>
      ))}
    </div>
  );
}

// 답 한 개 입력: 선택지면 누르는 즉시, 글 · 숫자면 Enter 나 「다음」. 동네 · 업종은 적는 대로 아래에 후보 버튼이 뜬다.
function Answer({ f, options, optional, keep, onDone }) {
  const has = filled(keep);
  const [v, setV] = useState(has && typeof keep !== 'object' ? String(keep) : has ? keep : f.kind === 'multi' ? [] : f.kind === 'shares' ? {} : '');
  const now = has ? <p className="tchat-now">지금 값: <b>{showValue(f, keep)}</b></p> : null;
  const skip = has
    ? <button type="button" className="btn link" onClick={() => onDone(KEEP)}>그대로 두기</button>
    : optional && <button type="button" className="btn link" onClick={() => onDone(undefined)}>건너뛰기</button>;
  const go = () => { if (filled(v) || optional) onDone(filled(v) ? v : undefined); };
  const keys = (e) => { if (e.key === 'Enter' && !e.shiftKey && f.kind !== 'textarea' && !e.nativeEvent.isComposing) { e.preventDefault(); go(); } };

  if (f.kind === 'choice' || f.kind === 'yesno') return <>{now}<Choices items={f.choices} onPick={onDone} current={keep} /><div className="tchat-row end">{skip}</div></>;
  if (f.kind === 'multi') {
    return (
      <>
        {now}
        <Choices items={f.choices} multi picked={Array.isArray(v) ? v : []} onPick={(x) => setV((Array.isArray(v) ? v : []).includes(x) ? v.filter((y) => y !== x) : [...(Array.isArray(v) ? v : []), x])} />
        <div className="tchat-row end">{skip}<button type="button" className="btn primary" disabled={!filled(v) && !optional} onClick={go}>다음</button></div>
      </>
    );
  }
  if (f.kind === 'shares') {
    const cur = v && typeof v === 'object' ? v : {};
    return (
      <>
        <div className="tchat-shares">{TIMES.map((t) => (
          <label key={t}><span>{t}</span><span className="tchat-pct"><input type="number" min="0" max="100" inputMode="numeric" value={cur[t] ?? ''} onChange={(e) => setV({ ...cur, [t]: e.target.value })} /><i>%</i></span></label>
        ))}</div>
        <div className="tchat-row end">{skip}<button type="button" className="btn primary" onClick={go}>다음</button></div>
      </>
    );
  }
  const pool = f.kind === 'select' ? options?.bjd || [] : f.kind === 'combo' ? options?.biz || [] : [];
  const q = String(v || '').trim();
  const sugg = pool.length ? (q ? pool.filter((o) => o.includes(q) && o !== q) : pool).slice(0, 8) : [];
  return (
    <>
      {now}
      <div className="tchat-row">
        {f.kind === 'textarea'
          ? <textarea className="tchat-input" rows={4} autoFocus value={v} onChange={(e) => setV(e.target.value)} />
          : <span className="tchat-field"><input className="tchat-input" autoFocus type={f.kind === 'number' ? 'number' : 'text'} inputMode={f.kind === 'number' ? 'decimal' : undefined}
            value={v} placeholder={f.kind === 'select' ? '동네 이름을 적어 주세요 (예: 애월)' : f.kind === 'combo' ? '업종을 적어 주세요 (예: 카페)' : ''} onChange={(e) => setV(e.target.value)} onKeyDown={keys} />
            {f.unit && <i className="tchat-unit">{f.unit}</i>}</span>}
        <button type="button" className="btn primary" disabled={!filled(v) && !optional} onClick={go}>다음</button>
      </div>
      {sugg.length > 0 && <Choices items={sugg.map((x) => ({ value: x, label: x }))} onPick={onDone} />}
      {skip && <div className="tchat-row end">{skip}</div>}
    </>
  );
}
