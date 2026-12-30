'use client';

import { useEffect, useState } from 'react';
import { CircleAlert, Download, LoaderCircle } from 'lucide-react';
import { API_BASE } from '../lib/api';
import { trackJob } from '../lib/jobs';
import { GameButton } from './GameBox';

// D5 발표 영상 카드 — 백그라운드 작업의 status.json 을 3초마다 물어 진행률을 보여 주고, 끝나면 바로 재생한다.
export default function VideoJob({ ui }) {
  const [st, setSt] = useState(null);

  useEffect(() => { trackJob({ id: ui.status_url, title: `홍보 영상 · ${ui.title || '만들기'}`, status_url: ui.status_url, estimate: 120, where: window.location.hash.replace(/^#\/?/, '') || 'chat' }); }, [ui.status_url]);   // 다른 화면에 가도 오른쪽 아래에서 지켜본다
  useEffect(() => {
    let alive = true;
    let timer = null;
    const poll = async () => {
      try {
        const r = await fetch(`${API_BASE}${ui.status_url}`, { cache: 'no-store' });
        const j = await r.json();
        if (!alive) return;
        setSt(j);
        if (j.status === 'done' || j.status === 'failed') return;
      } catch (_) { /* 잠깐 끊겨도 다시 묻는다 */ }
      timer = setTimeout(poll, 3000);
    };
    poll();
    return () => { alive = false; clearTimeout(timer); };
  }, [ui.status_url]);

  const tall = ui.ratio === '9:16';
  const stale = st && st.status !== 'done' && st.status !== 'failed' && Date.now() / 1000 - (st.updated || 0) > 600;
  return (
    <div className="blk vjob">
      {ui.title && <div className="blk-title">{ui.title}</div>}
      {st?.status === 'done' ? (
        <>
          {/* eslint-disable-next-line jsx-a11y/media-has-caption */}
          <video className={`vjob-player${tall ? ' tall' : ''}`} controls preload="metadata" poster={st.poster ? `${API_BASE}${st.poster}` : undefined}
            src={`${API_BASE}${st.mp4 || ui.src}`} />
          <div className="vjob-meta">
            <span>{st.duration}초 · {st.size_mb}MB · 배경 {st.background} · 만든 시간 {st.seconds_taken}초</span>
            <a className="btn primary file-link" href={`${API_BASE}${st.mp4 || ui.src}`} download><Download size={14} /> 영상 내려받기</a>
          </div>
        </>
      ) : st?.status === 'failed' ? (
        <div className="error"><CircleAlert size={15} /> 영상을 만들지 못했습니다. {st.error}</div>
      ) : (
        <>
          <div className="vjob-step">
            <LoaderCircle size={15} className="spin" /> {stale ? '오래 멈춰 있습니다. 서버가 다시 시작됐다면 다시 요청해 주세요.' : (st?.step || '시작하는 중')}
          </div>
          <div className="vjob-bar"><i style={{ width: `${Math.round((st?.progress || 0) * 100)}%` }} /></div>
          <div className="vjob-wait"><span>보통 1~3분 걸려요. 다른 화면으로 가셔도 계속 만들어요.</span><GameButton /></div>
          {st?.slides?.length > 0 && (
            <div className={`vjob-thumbs${tall ? ' tall' : ''}`}>
              {/* eslint-disable-next-line @next/next/no-img-element */}
              {st.slides.map((s) => <img key={s} src={`${API_BASE}${s}`} alt="" loading="lazy" />)}
            </div>
          )}
        </>
      )}
    </div>
  );
}
