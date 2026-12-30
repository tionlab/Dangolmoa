'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import { ChevronsDown } from 'lucide-react';

// 끝까지 내려 본 적이 있는 영역 (브라우저에 기억). 한 번 본 곳에는 다시 표시하지 않는다.
const SEEN_KEY = 'jeju-agent-scroll-seen-v1';
let seen = null;
function seenSet() {
  if (seen) return seen;
  try { seen = new Set(JSON.parse(localStorage.getItem(SEEN_KEY) || '[]')); } catch (_) { seen = new Set(); }
  return seen;
}
function markSeen(key) {
  const s = seenSet();
  if (s.has(key)) return;
  s.add(key);
  try { localStorage.setItem(SEEN_KEY, JSON.stringify([...s].slice(-300))); } catch (_) { /* 저장 못 해도 이번 화면에선 기억 */ }
}

// 스크롤 영역 + "아래에 더 있음" 화살표. 내용이 영역보다 길고, 이 영역을 아직 끝까지 내려 본 적이 없을 때만 뜬다.
export default function Scrollable({ className = '', innerRef, onScroll, hintBottom = 12, label = '아래에 내용이 더 있어요', memoryKey, children }) {
  const own = useRef(null);
  const ref = innerRef || own;
  const key = memoryKey || `${className}|${label}`;
  const [more, setMore] = useState(false);

  const check = useCallback(() => {
    const el = ref.current;
    if (!el) return;
    const rest = el.scrollHeight - el.scrollTop - el.clientHeight;
    if (rest <= 28 && el.scrollHeight > el.clientHeight + 28) markSeen(key);
    setMore(rest > 28 && !seenSet().has(key));
  }, [ref, key]);

  useEffect(() => {
    const el = ref.current;
    if (!el) return undefined;
    check();
    const ro = new ResizeObserver(check);
    ro.observe(el);
    const mo = new MutationObserver(check);
    mo.observe(el, { childList: true, subtree: true, characterData: true });
    return () => { ro.disconnect(); mo.disconnect(); };
  }, [ref, check]);

  return (
    <div className={`scrollable ${className}`}>
      <div className="scrollable-in" ref={ref} onScroll={(e) => { check(); if (onScroll) onScroll(e); }}>
        {children}
      </div>
      {more && (
        <button type="button" className="scroll-hint" style={{ bottom: hintBottom }} aria-label={label} title={label}
          onClick={() => ref.current?.scrollBy({ top: ref.current.clientHeight * 0.8, behavior: 'smooth' })}>
          <ChevronsDown size={16} />
        </button>
      )}
    </div>
  );
}
