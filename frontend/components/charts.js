'use client';

// 결과 블록 그림 — 외부 차트 라이브러리 없이 HTML · SVG 로 직접 그린다 (평면, 그림자 없음).
const SERIES = ['var(--sea)', 'var(--plum)', 'var(--leaf)', 'var(--tang)'];

export function Bars({ block }) {
  const items = (block.items || []).filter((i) => i.value !== null && i.value !== undefined);
  const max = Math.max(1e-9, ...items.map((i) => Math.abs(Number(i.value) || 0)));
  const hasNeg = items.some((i) => Number(i.value) < 0);
  return (
    <div className="blk">
      {block.title && <div className="blk-title">{block.title}</div>}
      <div className={`bars${hasNeg ? ' signed' : ''}`}>
        {items.map((i, n) => {
          const v = Number(i.value) || 0;
          const w = `${Math.max(1.5, (Math.abs(v) / max) * 100)}%`;
          return (
            <div key={n} className="bar-row">
              <span className="bar-label" title={i.label}>{i.label}</span>
              <span className="bar-track">
                <span className={`bar-fill ${v < 0 ? 'neg' : i.tone || ''}`} style={{ width: w }} />
              </span>
              <span className="bar-val">{i.display ?? v}</span>
            </div>
          );
        })}
      </div>
      {block.note && <div className="blk-note">{block.note}</div>}
    </div>
  );
}

export function Compare({ block }) {
  return (
    <div className="blk">
      <div className="blk-head">
        {block.title && <div className="blk-title">{block.title}</div>}
        <div className="legend">
          <span><i className="dot a" /> {block.a_label}</span>
          <span><i className="dot b" /> {block.b_label}</span>
        </div>
      </div>
      <div className="cmp">
        {(block.items || []).map((i, n) => {
          const max = block.shared
            ? Math.max(1e-9, ...block.items.flatMap((k) => [Number(k.a) || 0, Number(k.b) || 0]))
            : Math.max(1e-9, Number(i.a) || 0, Number(i.b) || 0);
          return (
            <div key={n} className="cmp-row">
              <span className="bar-label">{i.label}</span>
              <div className="cmp-bars">
                <div className="cmp-line">
                  <span className="bar-track"><span className="bar-fill a" style={{ width: `${Math.max(1.5, ((Number(i.a) || 0) / max) * 100)}%` }} /></span>
                  <span className="bar-val">{i.a_display}</span>
                </div>
                <div className="cmp-line">
                  <span className="bar-track"><span className="bar-fill b" style={{ width: `${Math.max(1.5, ((Number(i.b) || 0) / max) * 100)}%` }} /></span>
                  <span className="bar-val">{i.b_display}</span>
                </div>
              </div>
            </div>
          );
        })}
      </div>
      {block.note && <div className="blk-note">{block.note}</div>}
    </div>
  );
}

export function Radar({ block }) {
  const axes = block.axes || [];
  const n = axes.length;
  if (n < 3) return null;
  const cx = 170; const cy = 165; const R = 100;
  const pt = (i, v) => {
    const ang = (Math.PI * 2 * i) / n - Math.PI / 2;
    const r = (R * Math.max(0, Math.min(100, v))) / 100;
    return [cx + r * Math.cos(ang), cy + r * Math.sin(ang)];
  };
  const poly = (key) => axes.map((a, i) => pt(i, Number(a[key]) || 0).join(',')).join(' ');
  const hasRef = axes.some((a) => a.ref !== undefined && a.ref !== null);
  return (
    <div className="blk">
      <div className="blk-head">
        {block.title && <div className="blk-title">{block.title}</div>}
        <div className="legend">
          {block.a_label && <span><i className="dot a" /> {block.a_label}</span>}
          {hasRef && block.b_label && <span><i className="dot ref" /> {block.b_label}</span>}
        </div>
      </div>
      <div className="radar-wrap">
        <svg viewBox="0 0 340 330" className="radar" role="img" aria-label={block.title}>
          {[25, 50, 75, 100].map((lv) => (
            <polygon key={lv} points={axes.map((_, i) => pt(i, lv).join(',')).join(' ')} className="radar-grid" />
          ))}
          {axes.map((_, i) => { const [x, y] = pt(i, 100); return <line key={i} x1={cx} y1={cy} x2={x} y2={y} className="radar-grid" />; })}
          {hasRef && <polygon points={poly('ref')} className="radar-ref" />}
          <polygon points={poly('value')} className="radar-area" />
          {axes.map((a, i) => { const [x, y] = pt(i, Number(a.value) || 0); return <circle key={i} cx={x} cy={y} r="3.5" className="radar-dot" />; })}
          {axes.map((a, i) => {
            const [x, y] = pt(i, 134);
            return (
              <text key={i} x={x} y={y} textAnchor="middle" dominantBaseline="middle" className="radar-label">
                <tspan x={x} dy="-0.45em">{a.label}</tspan>
                <tspan x={x} dy="1.25em" className="radar-num">{Math.round(Number(a.value) || 0)}</tspan>
              </text>
            );
          })}
        </svg>
      </div>
      {block.note && <div className="blk-note">{block.note}</div>}
    </div>
  );
}

export function Lines({ block }) {
  const series = (block.series || []).filter((s) => (s.points || []).length > 1);
  if (!series.length) return null;
  const all = series.flatMap((s) => s.points);
  const lo = Math.min(...all); const hi = Math.max(...all);
  const W = 640; const H = 200; const L = 36; const T = 12; const B = 26; const Rr = 10;
  const n = series[0].points.length;
  const x = (i) => L + ((W - L - Rr) * i) / (n - 1);
  const y = (v) => T + (H - T - B) * (1 - (v - lo) / Math.max(1e-9, hi - lo));
  const ticks = [lo, (lo + hi) / 2, hi];
  return (
    <div className="blk">
      <div className="blk-head">
        {block.title && <div className="blk-title">{block.title}</div>}
        <div className="legend">
          {series.map((s, i) => <span key={s.label}><i className="dot" style={{ background: SERIES[i % SERIES.length] }} /> {s.label}</span>)}
        </div>
      </div>
      <svg viewBox={`0 0 ${W} ${H}`} className="lines" role="img" aria-label={block.title}>
        {ticks.map((t, i) => (
          <g key={i}>
            <line x1={L} x2={W - Rr} y1={y(t)} y2={y(t)} className="lines-grid" />
            <text x={L - 6} y={y(t)} textAnchor="end" dominantBaseline="middle" className="lines-tick">{hi - lo < 10 ? Number(t.toFixed(hi - lo < 1 ? 2 : 1)) : Math.round(t)}</text>
          </g>
        ))}
        {(block.x || []).map((lab, i) => (
          (n <= 12 || i % 2 === 0) && <text key={i} x={x(i)} y={H - 8} textAnchor="middle" className="lines-tick">{lab}</text>
        ))}
        {series.map((s, i) => (
          <polyline key={s.label} fill="none" stroke={SERIES[i % SERIES.length]} strokeWidth="2.2" strokeLinejoin="round" strokeLinecap="round"
            points={s.points.map((v, k) => `${x(k)},${y(v)}`).join(' ')} />
        ))}
      </svg>
      {block.note && <div className="blk-note">{block.note}</div>}
    </div>
  );
}
