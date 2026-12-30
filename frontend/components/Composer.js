'use client';

import { useEffect, useRef, useState } from 'react';
import { ArrowUp, Check, ChevronDown, Square, Store } from 'lucide-react';
import PageIcon from './PageIcon';
import Mascot from './Mascot';

const NEAR_PX = 120;   // 화면 아래에서 이만큼 안으로 마우스가 들어오면 입력창을 펼친다

// 알약 모양 입력창. floating 이면 홈 · 작업 화면 아래에 떠 있는데, 평소에는 선 하나로 접혀 있다가
// 마우스가 가까이 오거나 포커스가 가면 펼쳐진다. 보내면 채팅으로 넘어간다.
// 입력창 안의 모델 선택기 (채팅 앱 입력창처럼): 누르면 위로 목록이 열린다
function ModePicker({ modes, mode, onMode }) {
  const [open, setOpen] = useState(false);
  const cur = modes.find((m) => m.id === mode) || modes[0];
  useEffect(() => {
    if (!open) return undefined;
    const close = () => setOpen(false);
    window.addEventListener('click', close);
    return () => window.removeEventListener('click', close);
  }, [open]);
  if (!cur) return null;
  return (
    <div className="mode-pick" onClick={(e) => e.stopPropagation()}>
      <button type="button" className="mode-btn" onClick={() => setOpen(!open)}>{cur.label} <ChevronDown size={14} /></button>
      {open && (
        <div className="mode-menu" role="menu">
          {modes.map((m) => (
            <button key={m.id} type="button" role="menuitemradio" aria-checked={m.id === cur.id} onClick={() => { onMode(m.id); setOpen(false); }}>
              <span><b>{m.label}</b><em>{m.desc}</em></span>{m.id === cur.id && <Check size={16} />}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

export default function Composer({ onSend, onStop, streaming, floating = false, placeholder, modes = [], mode, onMode, draft }) {
  const [value, setValue] = useState('');
  const [near, setNear] = useState(false);
  const [focus, setFocus] = useState(false);
  const ref = useRef(null);
  const wrapRef = useRef(null);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    el.style.height = 'auto';
    el.style.height = `${Math.min(el.scrollHeight, 220)}px`;
  }, [value]);

  // 다른 화면의 「말로 넣기」 같은 버튼: 보내지 않고 입력창에 첫 문장만 채운 뒤 커서를 끝에 둔다
  useEffect(() => {
    if (!draft) return;
    setValue(draft.text);
    requestAnimationFrame(() => {
      const el = ref.current;
      if (!el) return;
      el.focus();
      el.setSelectionRange(draft.text.length, draft.text.length);
    });
  }, [draft]);

  useEffect(() => {
    if (!floating) return undefined;
    const onMove = (e) => {
      const host = wrapRef.current?.parentElement;
      if (!host) return;
      const r = host.getBoundingClientRect();
      setNear(e.clientX >= r.left && e.clientX <= r.right && e.clientY <= r.bottom && e.clientY >= r.bottom - NEAR_PX);
    };
    window.addEventListener('mousemove', onMove);
    return () => window.removeEventListener('mousemove', onMove);
  }, [floating]);

  const submit = () => {
    const text = value.trim();
    if (!text || streaming) return;
    onSend(text);
    setValue('');
  };

  const open = !floating || near || focus || Boolean(value.trim());

  return (
    <div ref={wrapRef} className={`composer-wrap${floating ? ` floating ${open ? 'open' : 'shut'}` : ''}`}>
      {floating && (
        <button type="button" className="composer-line" aria-label="AI 도우미에게 부탁하기 열기" tabIndex={-1}
          onClick={() => { setNear(true); ref.current?.focus(); }} />
      )}
      <div className="composer">
        <span className="orb"><Mascot size={34} /></span>
        <textarea
          ref={ref}
          rows={1}
          value={value}
          placeholder={placeholder || '가게 고민이나 할 일을 적어 주세요'}
          onChange={(e) => setValue(e.target.value)}
          onFocus={() => setFocus(true)}
          onBlur={() => setFocus(false)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault();
              submit();
            }
          }}
        />
        {!floating && modes.length > 0 && <ModePicker modes={modes} mode={mode} onMode={onMode} />}
        {streaming && !floating
          ? <button type="button" className="stop" onClick={onStop}><Square size={12} fill="currentColor" /> 중지</button>
          : <button type="button" className="send" disabled={!value.trim() || streaming} onClick={submit} aria-label="보내기"><ArrowUp size={18} strokeWidth={2.4} /></button>}
      </div>
      {!floating && <div className="disclaimer">단골모아는 AI이므로 실수를 할 수 있습니다. 중요한 내용은 다시 확인해 주세요.</div>}
    </div>
  );
}
