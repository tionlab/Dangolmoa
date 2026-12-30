'use client';

import { ExternalLink } from 'lucide-react';
import { easy } from '../lib/plain';

// 근거 자료: 접힌 상자. 펼치면 자료마다 원본 페이지로 가는 링크 (백엔드 tools/_sources.py 가 url 을 붙인다)
export default function Evidence({ items = [], caveats = [] }) {
  if (!items.length && !caveats.length) return null;
  return (
    <details className="ev-box">
      <summary>근거 자료 {items.length}개{caveats.length ? ` · 알아 두실 점 ${caveats.length}개` : ''}</summary>
      {items.length > 0 && (
        <ul className="ev-links">
          {items.map((e, i) => {
            const name = String(e.dataset || '').replace(' [DUMMY]', ' (예시 자료)');
            return (
              <li key={i}>
                {e.url ? <a href={e.url} target="_blank" rel="noreferrer">{name} <ExternalLink size={12} /></a> : <span>{name}</span>}
                {e.period && <em>{e.period}</em>}
              </li>
            );
          })}
        </ul>
      )}
      {caveats.length > 0 && <ul className="ev-notes">{caveats.map((c, i) => <li key={i}>{easy(c)}</li>)}</ul>}
    </details>
  );
}
