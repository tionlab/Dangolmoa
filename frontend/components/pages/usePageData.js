'use client';

import { useEffect, useRef, useState } from 'react';
import { fetchPageData, savePageData } from '../../lib/api';
import { loadLocal, saveLocal } from '../../lib/pages';
import { storeId } from '../../lib/store';

// 업무 페이지 자료 한 덩어리 (예: 캘린더 일정 목록). 원본은 서버 DB(MariaDB store_data), 브라우저에는 사본만 둔다.
// 반환: [값, 바꾸기, 상태('loading' | 'saved' | 'saving' | 'error')]
export default function usePageData(key, fallback) {
  const [value, setValue] = useState(fallback);
  const [state, setState] = useState('loading');
  const timer = useRef(null);

  useEffect(() => {
    const local = loadLocal(key, null);
    if (local !== null) setValue(local);                       // 사본으로 먼저 그린다
    fetchPageData(storeId(), key).then((r) => {
      if (r.value !== null && r.value !== undefined) { setValue(r.value); saveLocal(key, r.value); }
      else if (local !== null) savePageData(storeId(), key, local).catch(() => {});   // 예전 브라우저 자료를 DB 로 옮김
      setState('saved');
    }).catch(() => setState('error'));
    const onChanged = (e) => {                                 // 에이전트가 이 자료를 바꿨으면 서버 값으로 다시 그린다
      if (!(e.detail || []).includes(key)) return;
      fetchPageData(storeId(), key).then((r) => { const v = r.value ?? fallback; setValue(v); saveLocal(key, v); setState('saved'); }).catch(() => {});
    };
    window.addEventListener('jeju-store-changed', onChanged);
    return () => { clearTimeout(timer.current); window.removeEventListener('jeju-store-changed', onChanged); };
  }, [key]);   // eslint-disable-line react-hooks/exhaustive-deps

  const update = (next) => {
    setValue(next); saveLocal(key, next); setState('saving');
    clearTimeout(timer.current);                               // 잇달아 바꾸면 마지막 것만 저장
    timer.current = setTimeout(() => {
      savePageData(storeId(), key, next).then(() => setState('saved')).catch(() => setState('error'));
    }, 400);
  };
  return [value, update, state];
}
