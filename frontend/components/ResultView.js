'use client';

import { ArrowRight, CircleDot, Download, ExternalLink, Info, Square, SquareCheck, TriangleAlert } from 'lucide-react';
import { API_BASE } from '../lib/api';
import Markdown from './Markdown';
import VideoJob from './VideoJob';
import KakaoMap from './pages/KakaoMap';
import CalendarBlock from './CalendarBlock';
import { Bars, Compare, Lines, Radar } from './charts';
import { linkParts, openTool } from '../lib/plain';

// 글 속 「툴 이름」은 눌러서 그 툴을 열 수 있게
function Linked({ text }) {
  return linkParts(text).map((p, i) => (p.tool
    ? <button key={i} type="button" className="tool-link" onClick={() => openTool(p.tool)}>「{p.label}」</button>
    : <span key={i}>{p.text}</span>));
}

// 툴의 화면용 결과(ui): report(블록 묶음) / stats / bars / compare / radar / lines / cards / notice
//                      / table / markdown / text / choices / todos / json / images(생성 이미지 묶음) / link(파일 열기) / video(발표 영상 작업)
export default function ResultView({ ui, onChoice }) {
  if (!ui) return null;
  switch (ui.kind) {
    case 'report':
      return (
        <div className="report">
          {(ui.title || ui.summary) && (
            <div className="report-head">
              {ui.title && <div className="report-title">{ui.title}</div>}
              {ui.summary && <div className="report-sub">{ui.summary}</div>}
            </div>
          )}
          {(ui.blocks || []).map((b, i) => <ResultView key={i} ui={b} onChoice={onChoice} />)}
        </div>
      );
    case 'stats':
      return (
        <div className="stats">
          {(ui.items || []).map((s, i) => (
            <div key={i} className={`stat ${s.tone || ''}`}>
              <div className="stat-label">{s.label}</div>
              <div className={`stat-value${String(s.value ?? '').length > 7 ? ' long' : ''}`}><b>{s.value}</b>{s.unit && <span>{s.unit}</span>}</div>
              {s.sub && <div className="stat-sub">{s.sub}</div>}
            </div>
          ))}
        </div>
      );
    case 'bars': return <Bars block={ui} />;
    case 'compare': return <Compare block={ui} />;
    case 'radar': return <Radar block={ui} />;
    case 'lines': return <Lines block={ui} />;
    case 'cards':
      return (
        <div className="blk">
          {ui.title && <div className="blk-title">{ui.title}</div>}
          <div className="pcards">
            {(ui.items || []).map((c, i) => (
              <div key={i} className={`pcard ${c.tone || ''}`}>
                {c.tag && <span className="pcard-tag">{c.tag}</span>}
                <div className="pcard-title">{c.title}</div>
                {(c.lines || []).length > 0 && <ul className="pcard-lines">{c.lines.map((l, k) => <li key={k}><Linked text={l} /></li>)}</ul>}
                {(c.meta || []).length > 0 && (
                  <dl className="pcard-meta">
                    {c.meta.map(([k, v], n) => <div key={n}><dt>{k}</dt><dd>{v}</dd></div>)}
                  </dl>
                )}
              </div>
            ))}
          </div>
          {ui.note && <div className="blk-note">{ui.note}</div>}
        </div>
      );
    case 'notice': {
      const Icon = ui.tone === 'warn' ? TriangleAlert : Info;
      return <div className={`notice ${ui.tone || 'info'}`}><Icon size={15} /> <span><Linked text={ui.text} /></span></div>;
    }
    case 'table':
      return (
        <div className="rtable blk">
          {ui.title && <div className="blk-title">{ui.title}</div>}
          <div className="rtable-wrap">
            <table>
              <thead><tr>{(ui.columns || []).map((c) => <th key={c}>{c}</th>)}</tr></thead>
              <tbody>
                {(ui.rows || []).map((row, i) => (
                  <tr key={i}>{row.map((v, j) => <td key={j}>{v === null || v === undefined ? '' : String(v)}</td>)}</tr>
                ))}
              </tbody>
            </table>
          </div>
          {ui.note && <div className="blk-note">{ui.note}</div>}
        </div>
      );
    case 'images':
      return (
        <div className="blk">
          {ui.title && <div className="blk-title">{ui.title}</div>}
          <div className="gallery">
            {(ui.items || []).map((im, i) => (
              <a key={i} href={`${API_BASE}${im.src}`} target="_blank" rel="noreferrer" title="크게 보기">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={`${API_BASE}${im.src}`} alt={im.caption || ''} loading="lazy" />
                {im.caption && <span>{im.caption}</span>}
              </a>
            ))}
          </div>
          {ui.download && <a className="btn primary file-link" href={`${API_BASE}${ui.download.href}`} download><Download size={14} /> {ui.download.label}</a>}
        </div>
      );
    case 'video': return <VideoJob ui={ui} />;
    case 'calendar': return <CalendarBlock ui={ui} />;
    case 'map': return <div className="rv-map"><KakaoMap address={ui.address} biz={ui.biz} radius={ui.radius || 500} /></div>;
    case 'link':
      return (
        <div className="blk">
          {ui.title && <div className="blk-title">{ui.title}</div>}
          <a className="btn primary file-link" href={`${API_BASE}${ui.href}`} target="_blank" rel="noreferrer"><ExternalLink size={14} /> {ui.label}</a>
          {ui.note && <div className="blk-note">{ui.note}</div>}
        </div>
      );
    case 'markdown': return <Markdown text={ui.text} />;
    case 'text': return <pre className="text">{ui.text}</pre>;
    case 'choices':
      return (
        <div className="choices">
          <div className="q">{ui.question}</div>
          <div className="opts">
            {(ui.options || []).map((o) => (
              <button key={o} type="button" onClick={() => onChoice && onChoice(o)}>{o} <ArrowRight size={13} /></button>
            ))}
          </div>
        </div>
      );
    case 'todos': {
      const Mark = { done: SquareCheck, in_progress: CircleDot, pending: Square };
      return (
        <ul className="todos">
          {(ui.items || []).map((t, i) => {
            const Icon = Mark[t.status] || Square;
            return <li key={i} className={t.status}><Icon size={15} /> {t.content}</li>;
          })}
        </ul>
      );
    }
    default:
      return <pre className="json">{JSON.stringify(ui.data ?? ui, null, 2)}</pre>;
  }
}
