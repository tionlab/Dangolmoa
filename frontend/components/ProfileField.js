'use client';

import { useEffect, useState } from 'react';
import { CircleAlert, CircleCheck, LoaderCircle } from 'lucide-react';
import { fetchJSON } from '../lib/api';
import { applySeed } from '../lib/seed';
import { TIMES } from '../lib/tools';

// 사업자등록번호: 10자리가 되면 저절로 조회해서 아는 정보를 모두 채운다 (onPatch 로 여러 칸을 한 번에)
function BrnField({ def, value, onChange, onPatch, cls, label }) {
  const [msg, setMsg] = useState(null);
  const digits = String(value || '').replace(/\D/g, '');
  useEffect(() => {
    if (digits.length !== 10) { setMsg(null); return undefined; }
    let alive = true;
    setMsg({ state: 'loading', text: '번호를 확인하는 중…' });
    fetchJSON(`/api/biz/lookup?brn=${digits}`).then((r) => {
      if (!alive) return;
      if (!r.ok) { setMsg({ state: 'bad', text: r.error }); return; }
      setMsg({ state: 'ok', text: `${r.kind}${r.status?.status ? ` · ${r.status.status}` : ''} · ${r.message}` });
      if (r.found && onPatch) { onPatch({ ...r.profile, brn: r.brn }); applySeed(r.seed); }
      else onChange(r.brn);
    }).catch(() => alive && setMsg({ state: 'bad', text: '지금은 확인할 수 없습니다. 잠시 뒤 다시 넣어 주세요.' }));
    return () => { alive = false; };
  }, [digits]);   // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <label className={cls}>{label}
      <input type="text" inputMode="numeric" value={value ?? ''} placeholder={def.placeholder} onChange={(e) => onChange(e.target.value)} />
      {msg && <span className={`brn-msg ${msg.state}`}>{msg.state === 'loading' ? <LoaderCircle size={13} className="spin" /> : msg.state === 'ok' ? <CircleCheck size={13} /> : <CircleAlert size={13} />} {msg.text}</span>}
    </label>
  );
}

// 가게 정보 입력 칸 한 개 (온보딩 · 내 가게 공용)
export default function ProfileField({ def, value, onChange, onPatch, options }) {
  const cls = `field${def.wide ? ' wide' : ''}`;
  const label = <span className="f-label">{def.label}{def.must && <em className="must">필수</em>}</span>;
  if (def.type === 'brn') return <BrnField def={def} value={value} onChange={onChange} onPatch={onPatch} cls={cls} label={label} />;
  if (def.type === 'select') {
    return (
      <label className={cls}>{label}
        <select value={value ?? ''} onChange={(e) => onChange(e.target.value)}>
          <option value="">{def.blank || '선택'}</option>
          {(def.choices || options?.[def.options] || []).map((o) => <option key={o} value={o}>{o}</option>)}
        </select>
      </label>
    );
  }
  if (def.type === 'multi') {
    const cur = Array.isArray(value) ? value : [];
    const toggle = (c) => onChange(cur.includes(c) ? cur.filter((x) => x !== c) : [...cur, c]);
    return (
      <div className={cls}>{label}
        <div className="multi">
          {def.choices.map((c) => <button key={c} type="button" className={cur.includes(c) ? 'on' : ''} onClick={() => toggle(c)}>{c}</button>)}
        </div>
      </div>
    );
  }
  if (def.type === 'shares') {
    const v = value || {};
    return (
      <div className={cls}>{label}
        <div className="shares">
          {TIMES.map((t) => (
            <label key={t}>
              <span>{t}</span>
              <input type="number" min="0" max="100" inputMode="numeric" value={v[t] ?? ''} onChange={(e) => onChange({ ...v, [t]: e.target.value })} />
            </label>
          ))}
        </div>
      </div>
    );
  }
  if (def.type === 'textarea') {
    return (
      <label className={cls}>{label}
        <textarea rows={2} value={value ?? ''} placeholder={def.placeholder} onChange={(e) => onChange(e.target.value)} />
      </label>
    );
  }
  return (
    <label className={cls}>{label}
      <span className="with-unit">
        <input list={def.type === 'combo' ? `pf-${def.id}` : undefined} type={def.type === 'number' ? 'number' : 'text'}
          inputMode={def.type === 'number' ? 'decimal' : undefined} value={value ?? ''} placeholder={def.placeholder}
          onChange={(e) => onChange(e.target.value)} />
        {def.unit && <i>{def.unit}</i>}
      </span>
      {def.type === 'combo' && <datalist id={`pf-${def.id}`}>{(options?.[def.options] || []).map((o) => <option key={o} value={o} />)}</datalist>}
    </label>
  );
}
