'use client';

import { useEffect, useRef, useState } from 'react';
import { ArrowLeft, Check, CircleAlert, LoaderCircle, Pencil, Send, Sparkles } from 'lucide-react';
import { onboardChat } from '../lib/api';
import { derive, fieldOf, showValue } from '../lib/profile';
import PageIcon from './PageIcon';
import Mascot from './Mascot';

// 값을 화면 칸 모양으로 맞춘다 (동네는 서버가 아는 목록 안에서만)
function fit(id, v, options) {
  if (id === 'bjd') {
    const list = options?.bjd || [];
    if (!list.length || list.includes(v)) return v;
    return list.find((o) => o.includes(v) || v.includes(o)) || null;
  }
  return v;
}

// 이번에 채운 값 하나: 작게 보여 주고, 눌러서 고칠 수 있다 (비우면 지워진다)
function Got({ id, value, onEdit }) {
  const def = fieldOf(id);
  const [open, setOpen] = useState(false);
  const [v, setV] = useState('');
  if (!def) return null;
  const editable = def.type !== 'shares';
  const begin = () => { setV(Array.isArray(value) ? value.join(', ') : String(value ?? '')); setOpen(true); };
  const save = () => {
    const t = v.trim();
    const next = !t ? (def.type === 'multi' ? [] : '') : def.type === 'number' ? Number(t.replace(/,/g, '')) : def.type === 'multi' ? t.split(/[,·]/).map((x) => x.trim()).filter(Boolean) : t;
    if (!(typeof next === 'number' && Number.isNaN(next))) onEdit(id, next);
    setOpen(false);
  };
  if (open) {
    return (
      <span className="oc-got edit">
        <b>{def.label}</b>
        <input autoFocus value={v} onChange={(e) => setV(e.target.value)} onKeyDown={(e) => { if (e.key === 'Enter' && !e.nativeEvent.isComposing) save(); }} />
        <button type="button" onClick={save} title="저장"><Check size={13} /></button>
      </span>
    );
  }
  return (
    <span className="oc-got">
      <b>{def.label}</b> {showValue(def, value)}
      {editable && <button type="button" onClick={begin} title="고치기"><Pencil size={12} /></button>}
    </span>
  );
}

// 가게 등록 — AI와 대화로 채우기. 한 번에 질문 하나, 답하면 칸을 채우고 다음 빈 곳을 묻는다.
export default function OnboardChat({ profile, setProfile, options, onClose, onFinish }) {
  const [turn, setTurn] = useState(null);             // {ask, choices, target, done, optional}
  const [got, setGot] = useState({});                 // 이번 답으로 채운 값
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(true);
  const [err, setErr] = useState('');
  const [skipped, setSkipped] = useState([]);
  const [more, setMore] = useState(false);
  const live = useRef(profile);
  live.current = profile;
  const started = useRef(false);

  const apply = (patch) => {
    const clean = {};
    Object.entries(patch).forEach(([k, v]) => { const f = fit(k, v, options); if (f !== null) clean[k] = f; });
    if (Object.keys(clean).length) setProfile(derive(live.current, { ...live.current, ...clean }));
    live.current = { ...live.current, ...clean };
    return clean;
  };

  const send = async ({ answer = '', skip = false, wantMore = more } = {}) => {
    const nextSkipped = skip && turn?.target ? [...skipped, turn.target] : skipped;
    setBusy(true); setErr('');
    try {
      const r = await onboardChat({ profile: live.current, answer, target: turn?.target || null, skipped: nextSkipped, more: wantMore });
      setSkipped(nextSkipped);
      setMore(wantMore);
      setGot(apply(r.filled || {}));
      setTurn(r);
      setText('');
    } catch (e) { setErr(e.message); }
    setBusy(false);
  };

  useEffect(() => { if (!started.current) { started.current = true; send(); } }, []);   // eslint-disable-line react-hooks/exhaustive-deps

  const edit = (id, v) => { apply({ [id]: v }); setGot((g) => { const n = { ...g }; if (v === '' || (Array.isArray(v) && !v.length)) delete n[id]; else n[id] = v; return n; }); };
  const submit = () => { if (text.trim() && !busy) send({ answer: text.trim() }); };
  const gotIds = Object.keys(got);

  return (
    <div className="page tchat-page">
      <div className="tchat">
        <div className="tchat-card oc-card">
          <div className="tchat-who">
            <Mascot size={36} />
            <b>가게 등록 도우미</b>
            <button type="button" className="btn link oc-close" onClick={onClose}><ArrowLeft size={13} /> 칸으로 직접 적기</button>
          </div>

          {gotIds.length > 0 && (
            <div className="oc-gots">
              <span className="oc-label">방금 적어 둔 내용</span>
              {gotIds.map((id) => <Got key={`${id}-${JSON.stringify(got[id])}`} id={id} value={got[id]} onEdit={edit} />)}
            </div>
          )}

          {turn && <div className="tchat-qrow"><Mascot size={36} /><div className="tchat-q">{turn.ask}</div></div>}
          {!turn && busy && <div className="tchat-qrow wait"><Mascot size={36} bob /><div className="tchat-q oc-wait"><LoaderCircle size={16} className="spin" /> 가게 정보를 살펴보는 중…</div></div>}
          {err && <div className="error"><CircleAlert size={15} /> {err} <button type="button" className="btn link" onClick={() => send({ answer: text.trim() })}>다시 시도</button></div>}

          {turn && !turn.done && (
            <div className="tchat-a">
              {turn.choices?.length > 0 && (
                <div className="tchat-choices">
                  {turn.choices.map((c) => <button key={c} type="button" disabled={busy} onClick={() => send({ answer: c })}>{c}</button>)}
                </div>
              )}
              <div className="tchat-row">
                <span className="tchat-field">
                  <input className="tchat-input" autoFocus value={text} disabled={busy} placeholder="편하게 말하듯 적어 주세요"
                    onChange={(e) => setText(e.target.value)} onKeyDown={(e) => { if (e.key === 'Enter' && !e.nativeEvent.isComposing) { e.preventDefault(); submit(); } }} />
                </span>
                <button type="button" className="btn primary" disabled={busy || !text.trim()} onClick={submit}>{busy ? <LoaderCircle size={14} className="spin" /> : <Send size={14} />} 보내기</button>
              </div>
              <div className="tchat-row end">
                <button type="button" className="btn link" disabled={busy} onClick={() => send({ skip: true })}>잘 모르겠어요 · 건너뛰기</button>
                <button type="button" className="btn link" onClick={onFinish}>여기까지 할게요</button>
              </div>
            </div>
          )}
          {turn?.done && (
            <div className="tchat-a">
              <div className="tchat-row end">
                {turn.optional?.length > 0 && <button type="button" className="btn" disabled={busy} onClick={() => send({ wantMore: true })}>더 이야기하기</button>}
                <button type="button" className="btn primary" onClick={onFinish}><Check size={14} /> 등록 마치기</button>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
