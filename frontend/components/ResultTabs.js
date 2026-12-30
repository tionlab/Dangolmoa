'use client';

import { useState } from 'react';
import ResultView from './ResultView';
import { easy, isMeta, plainBlocks } from '../lib/plain';
import Evidence from './Evidence';
import Scrollable from './Scrollable';

const TAB_OF = { map: 'summary', calendar: 'summary', images: 'summary', link: 'summary', notice: 'summary', stats: 'summary', cards: 'summary', bars: 'chart', compare: 'chart', radar: 'chart', lines: 'chart', table: 'table' };
const TABS = [['summary', '한눈에'], ['chart', '그래프'], ['table', '표'], ['proof', '계산 방법']];

// 결과를 요약 / 그래프 / 표 / 근거 탭으로 나눠 한 화면에 들어오게 한다.
export default function ResultTabs({ r, toolId }) {
  const [tab, setTab] = useState('summary');
  const { list: blocks, notes } = plainBlocks(r.ui?.kind === 'report' ? (r.ui.blocks || []) : [r.ui].filter(Boolean));
  const groups = { summary: [], chart: [], table: [] };
  blocks.forEach((b) => groups[TAB_OF[b.kind] || 'summary'].push(b));
  const tabs = TABS.filter(([id]) => (id === 'proof' ? notes.length > 0 : groups[id].length > 0));
  const cur = tabs.some(([id]) => id === tab) ? tab : tabs[0]?.[0] || 'summary';
  return (
    <div className="card result">
      <div className="result-top">
        <div>
          <div className="report-title">{easy(r.ui?.title || '결과')}</div>
          {r.ui?.summary && !isMeta(r.ui.summary) && <div className="report-sub">{r.ui.summary}</div>}
        </div>
        <div className="result-bar">
          {r.dummy && <span className="badge dummy">예시 자료</span>}
        </div>
      </div>
      <div className="tabs" role="tablist">
        {tabs.map(([id, name]) => (
          <button key={id} type="button" role="tab" aria-selected={cur === id} className={cur === id ? 'on' : ''} onClick={() => setTab(id)}>
            {name}{id !== 'proof' && groups[id].length > 1 && <i>{groups[id].length}</i>}
          </button>
        ))}
      </div>
      <Scrollable className="result-body" key={cur}>
        {cur !== 'proof' && (
          <div className={`report tab-${cur}`}>
            {groups[cur].map((b, i) => <ResultView key={i} ui={b} />)}
          </div>
        )}
        {cur === 'proof' && (
          <div className="proof">
            <ul className="ev">{notes.map((n) => <li key={n}>{n}</li>)}</ul>
          </div>
        )}
      </Scrollable>
      <div className="result-ev"><Evidence items={r.evidence || []} caveats={r.caveats || []} /></div>
    </div>
  );
}
