'use client';

import { useEffect, useMemo, useState } from 'react';
import { ArrowRight, ChevronLeft, ChevronRight, ExternalLink, LoaderCircle, Plus, RefreshCw, Search, Sparkles, Trash2 } from 'lucide-react';
import { API_BASE, fetchJSON } from '../../lib/api';
import { SEGMENTS, segmentOf } from '../../lib/segments';
import { splitMenus } from '../../lib/pages';
import Markdown from '../Markdown';
import Modal from '../Modal';
import usePageData from './usePageData';
import Mascot from '../Mascot';

// 만들 수 있는 콘텐츠 종류. room 이름이 붙은 대화가 뉴스룸 목록에 나온다.
const PRESETS = [
  { room: '업종 뉴스', hint: '우리 업종 최근 소식 5가지', text: (p) => `우리 업종(${p.biz || '소상공인'}) 관련 최근 뉴스를 찾아서 사장님이 알아야 할 것 5개를 제목 · 한 줄 요약 · 우리 가게에 주는 의미로 정리해 줘.` },
  { room: '동네 소식', hint: '행사 · 공사 · 새 가게 · 관광객 흐름', text: (p) => `${p.bjd || '제주'} 주변의 최근 소식(행사 · 공사 · 새 가게 · 관광 동향)을 찾아서 우리 가게에 영향을 줄 만한 것만 정리해 줘.` },
  { room: '지원 사업', hint: '지금 신청할 수 있는 지원금 · 교육', text: (p) => `제주 ${p.biz || '소상공인'}이 지금 신청할 수 있는 지원 사업 · 정책 자금 · 교육을 찾아서 마감일과 함께 정리해 줘.` },
  { room: '업무 요약', hint: '이번 주 챙길 일 정리', text: () => '이번 주에 우리 가게가 챙겨야 할 일을 매출 진단과 뜨는 품목을 바탕으로 업무 요약으로 정리해 줘.' },
];

const answerOf = (c) => {
  const last = [...(c.messages || [])].reverse().find((m) => m.role === 'assistant');
  return (last?.blocks || []).filter((b) => b.type === 'text').map((b) => b.text).join('').replace(/```ui[\s\S]*?```/g, '').replace(/\[\[ui:[^\]]*\]\]/g, '').trim();
};

// 뉴스 시각 → 「오늘 · 어제 · N일 전」
const ago = (d) => {
  if (!d) return '';
  const days = Math.round((new Date().setHours(0, 0, 0, 0) - new Date(d).setHours(0, 0, 0, 0)) / 86400000);
  return days <= 0 ? '오늘' : days === 1 ? '어제' : `${days}일 전`;
};
const TABS = ['전체', '우리 가게 관련', '뉴스', '블로그', '카페', '지식iN', 'AI 정리'];
const SRC_CLASS = { 블로그: 'blog', 카페: 'cafe', 뉴스: 'news', 지식iN: 'kin' };
const PER = 10;                                               // 한 쪽에 보일 글 수

// 블로그 · 네이버 뉴스 글 대표 사진 (보일 때 한 번만 찾는다 · server/news_routes.py). 없으면 자리를 비운다.
const thumbs = {};
function Thumb({ link }) {
  const [src, setSrc] = useState(thumbs[link]);
  useEffect(() => {
    if (!/blog\.naver\.com|n\.news\.naver\.com/.test(link || '') || thumbs[link] !== undefined) return undefined;
    let alive = true;
    fetchJSON(`/api/news/thumb?url=${encodeURIComponent(link)}`).then((r) => { thumbs[link] = r.img || null; if (alive) setSrc(thumbs[link]); }).catch(() => { thumbs[link] = null; });
    return () => { alive = false; };
  }, [link]);
  // eslint-disable-next-line @next/next/no-img-element
  return src ? <img className="nthumb" src={`${API_BASE}${src}`} alt="" loading="lazy" onError={(e) => { e.currentTarget.style.display = 'none'; }} /> : null;
}

// 우리 가게와 얼마나 관련 있나: 동네 · 업종 · 메뉴 · 강점 낱말이 제목 · 요약에 있으면 점수 (높을수록 위)
function scorer(profile) {
  const area = (profile.bjd || '').replace(/(읍|면|동)$/, '');
  const seg = segmentOf(profile.biz);
  const words = SEGMENTS[seg]?.words;
  const menus = splitMenus(profile.menus).concat(profile.signature ? [profile.signature] : []).map((m) => m.replace(/\s/g, '')).filter((m) => m.length >= 2);
  return (text) => {
    const t = String(text || '');
    const flat = t.replace(/\s/g, '');
    const why = [];
    if (area && t.includes(area)) why.push('우리 동네');
    if ((profile.biz && t.includes(profile.biz)) || (words && words.test(t))) why.push('우리 업종');
    if (menus.some((m) => flat.includes(m))) why.push('우리 메뉴');
    return { score: why.length * 3, why };
  };
}

// 뉴스룸 — 네이버 뉴스 첫 화면처럼 하나의 목록: 맨 위 「우리 가게 관련」 머리기사, 지금 많이 나오는 말, 그 아래 전체 소식.
// 소식은 두 곳에서 모은다: 제주 블로그 · 카페 · 뉴스 · 지식iN 최신 글(e5_jeju_buzz, 제주 전체 · 우리 업종 · 우리 동네로 세 번 찾음) + AI 도우미가 정리한 글(가게 자료 newsroom).
export default function NewsroomPage({ profile, convs, onAsk, onSelectConv }) {
  // AI 정리 글은 서버 DB 에 쌓는다. 대화가 끝나면 그 답변을 옮겨 적으므로 대화를 지워도 남는다.
  const [items, setItems, sync] = usePageData('newsroom', []);   // [{id(대화 id), room, title, body, createdAt}]
  useEffect(() => {
    if (sync === 'loading') return;
    const fresh = (convs || []).filter((c) => c.room && c.messages?.at(-1)?.done && answerOf(c))
      .map((c) => ({ id: c.id, room: c.room, title: c.title, body: answerOf(c), createdAt: c.createdAt }))
      .filter((n) => { const old = items.find((x) => x.id === n.id); return !old || old.body !== n.body; });
    if (fresh.length) setItems([...fresh, ...items.filter((x) => !fresh.some((n) => n.id === x.id))].slice(0, 100));
  }, [convs, sync]);   // eslint-disable-line react-hooks/exhaustive-deps

  // 지난 목록을 바로 보여 주고(브라우저 사본) 뒤에서 새로 고친다. 서버도 15분 동안 저장해 둔다 (server/news_routes.py /api/news/feed).
  const CACHE = 'jeju-agent-news-feed-v2';
  const [feed, setFeed] = useState(() => {
    try { const c = JSON.parse(localStorage.getItem(CACHE) || 'null'); if (c?.list?.length) return { status: 'stale', list: c.list, words: c.words || [] }; } catch (_) { /* 없음 */ }
    return { status: 'loading', list: [], words: [] };
  });
  const [tick, setTick] = useState(0);
  useEffect(() => {
    let alive = true;
    setFeed((f) => ({ ...f, status: f.list.length ? 'stale' : 'loading' }));
    const topics = [profile.biz, profile.bjd].filter(Boolean).join('|');
    fetchJSON(`/api/news/feed?topics=${encodeURIComponent(topics)}${tick ? `&_=${tick}` : ''}`).then((r) => {
      if (!alive) return;
      if (r.feed?.length) {
        setFeed({ status: 'done', list: r.feed, words: r.keywords || [] });
        try { localStorage.setItem(CACHE, JSON.stringify({ list: r.feed, words: r.keywords || [], at: Date.now() })); } catch (_) { /* quota */ }
      } else setFeed((f) => ({ ...f, status: f.list.length ? 'done' : 'error' }));
    }).catch(() => alive && setFeed((f) => ({ ...f, status: f.list.length ? 'done' : 'error' })));
    return () => { alive = false; };
  }, [tick, profile.biz, profile.bjd]);

  const [tab, setTab] = useState('전체');
  const [word, setWord] = useState('');
  const [openId, setOpenId] = useState(null);
  const [making, setMaking] = useState(false);
  const [page, setPage] = useState(0);
  const [q, setQ] = useState('');
  const score = useMemo(() => scorer(profile), [profile.bjd, profile.biz, profile.menus, profile.signature]);   // eslint-disable-line react-hooks/exhaustive-deps

  // 하나의 목록으로: 블로그 · 카페 · 뉴스 · 지식iN 글 + AI 정리 글
  const all = [
    ...feed.list.map((x) => ({ key: x.link, kind: x.source, title: x.title, summary: x.summary, by: x.writer, at: x.date, link: x.link, ...score(`${x.title} ${x.summary}`) })),
    ...items.map((c) => {
      const title = c.body.split('\n').find((l) => l.trim())?.replace(/[#*]/g, '').trim().slice(0, 70) || c.title;
      const s = score(`${title} ${c.body.slice(0, 400)}`);
      return { key: c.id, kind: 'AI 정리', room: c.room, title, summary: c.body.replace(/[#*>`|-]/g, ' ').replace(/\s+/g, ' ').trim().slice(0, 120),
        by: `AI 도우미 · ${c.room}`, at: c.createdAt ? new Date(c.createdAt).toISOString().slice(0, 10) : '', ai: c.id,
        score: s.score + 2, why: s.why.length ? s.why : ['가게 맞춤'] };   // AI 정리 글은 가게에 맞춰 쓴 것이라 기본 점수
    }),
  ].filter((x) => (!word || `${x.title} ${x.summary}`.includes(word)) && (!q.trim() || `${x.title} ${x.summary} ${x.by}`.includes(q.trim())));
  const byTime = (a, b) => String(b.at || '').localeCompare(String(a.at || ''));
  const mine = all.filter((x) => x.score > 0).sort((a, b) => b.score - a.score || byTime(a, b));
  const shown = (tab === '전체' ? [...all].sort(byTime) : tab === '우리 가게 관련' ? mine : tab === 'AI 정리' ? all.filter((x) => x.ai) : all.filter((x) => x.kind === tab).sort(byTime));
  const top = tab === '전체' && !word && !q.trim() ? mine.slice(0, 6) : [];
  const rest = shown.filter((x) => !top.some((t) => t.key === x.key));
  const cur = items.find((c) => c.id === openId) || null;
  const openItem = (x) => (x.ai ? setOpenId(x.ai) : window.open(x.link, '_blank', 'noopener'));

  const pages = Math.max(1, Math.ceil(rest.length / PER));
  const cur0 = Math.min(page, pages - 1);
  const Row = ({ x }) => (
    <button type="button" className="nrow" onClick={() => openItem(x)}>
      <span className={`nsrc ${x.ai ? 'ai' : SRC_CLASS[x.kind] || 'blog'}`}>{x.ai ? x.room : x.kind}</span>
      <span className="nbody">
        <b>{x.title}</b>
        {x.summary && <em>{x.summary}</em>}
        <small>{x.by}{x.at ? ` · ${ago(x.at)}` : ''}{x.why?.length ? ` · ${x.why.join(' · ')}` : ''}{!x.ai && <ExternalLink size={11} />}</small>
      </span>
    </button>
  );

  return (
    <div className="page plist news">
      <div className="gcal-bar">
        <h2>뉴스룸</h2>
        <span className="plist-count">{all.length ? `${all.length}건` : ''}{feed.status === 'loading' || feed.status === 'stale' ? <LoaderCircle size={14} className="spin" style={{ marginLeft: 6 }} /> : null}</span>
        <span className="gcal-sp" />
        <label className="rec-search"><Search size={15} /><input value={q} placeholder="소식 찾기" onChange={(e) => { setQ(e.target.value); setPage(0); }} /></label>
        <button type="button" className="icon-btn" title="새로 불러오기" onClick={() => setTick((t) => t + 1)}><RefreshCw size={17} /></button>
        <button type="button" className="btn primary" onClick={() => setMaking(true)}><Sparkles size={15} /> AI 정리 받기</button>
      </div>
      <div className="chips-pick">{TABS.map((t) => <button key={t} type="button" className={tab === t ? 'on' : ''} onClick={() => { setTab(t); setPage(0); }}>{t}</button>)}</div>

      {top.length > 0 && (
        <section className="card ntop">
          <div className="ntop-label">우리 가게 관련 소식</div>
          <div className="ntop-grid">
            <button type="button" className="ntop-main" onClick={() => openItem(top[0])}>
              <span className={`nsrc ${top[0].ai ? 'ai' : SRC_CLASS[top[0].kind] || 'blog'}`}>{top[0].ai ? top[0].room : top[0].kind}</span>
              <b>{top[0].title}</b>
              {top[0].summary && <em>{top[0].summary}</em>}
              <small>{top[0].by}{top[0].at ? ` · ${ago(top[0].at)}` : ''} · {top[0].why.join(' · ')}</small>
            </button>
            <ul className="ntop-list">
              {top.slice(1).map((x) => (
                <li key={x.key}><button type="button" onClick={() => openItem(x)}><span className="dot" />{x.title}<small>{x.why.join(' · ')}</small></button></li>
              ))}
            </ul>
          </div>
        </section>
      )}

      {feed.words.length > 0 && (
        <div className="nwords">
          <span>지금 많이 나오는 말</span>
          {feed.words.slice(0, 10).map((w, i) => (
            <button key={w.word} type="button" className={`${i < 3 ? 'hot' : ''}${word === w.word ? ' on' : ''}`} onClick={() => { setWord(word === w.word ? '' : w.word); setPage(0); }}>#{w.word}</button>
          ))}
          {feed.words.length > 0 && <button type="button" className="nwords-ask" onClick={() => onAsk(`요즘 제주 블로그 · 카페 · 뉴스에서 ${feed.words.slice(0, 6).map((w) => w.word).join(', ')} 같은 말이 많이 나와. 이 흐름을 우리 가게(${profile.biz || '가게'}, ${profile.bjd || '제주'})에 어떻게 쓸지 아이디어 3가지로 알려 줘.`)}><Sparkles size={13} /> 우리 가게 아이디어로</button>}
        </div>
      )}

      <section className="card nlist">
        {feed.status === 'error' && !items.length && <p className="card-sub">소식을 불러오지 못했어요. 잠시 뒤 새로 불러오기를 눌러 주세요.</p>}
        {feed.status === 'loading' && !rest.length && Array.from({ length: 6 }, (_, i) => (
          <div key={i} className="nrow skel"><span className="nbody"><i className="sk w60" /><i className="sk w90" /><i className="sk w40" /></span><i className="sk thumb" /></div>
        ))}
        {rest.length === 0 && feed.status !== 'loading' && <p className="card-sub center-col"><Mascot kind="body" size={88} />{word ? `「${word}」 소식이 없어요.` : '아직 소식이 없어요. 「AI 정리 받기」로 우리 업종 뉴스를 받아 보세요.'}</p>}
        {rest.slice(cur0 * PER, cur0 * PER + PER).map((x) => <Row key={x.key} x={x} />)}
        {pages > 1 && (
          <div className="npager">
            <button type="button" className="icon-btn" disabled={cur0 === 0} onClick={() => setPage(cur0 - 1)} aria-label="이전 쪽"><ChevronLeft size={18} /></button>
            {Array.from({ length: pages }, (_, i) => i).filter((i) => Math.abs(i - cur0) <= 3 || i === 0 || i === pages - 1).map((i, k, arr) => (
              <span key={i}>{k > 0 && i - arr[k - 1] > 1 && <em>…</em>}<button type="button" className={i === cur0 ? 'on' : ''} onClick={() => setPage(i)}>{i + 1}</button></span>
            ))}
            <button type="button" className="icon-btn" disabled={cur0 >= pages - 1} onClick={() => setPage(cur0 + 1)} aria-label="다음 쪽"><ChevronRight size={18} /></button>
          </div>
        )}
      </section>
      <p className="card-sub">블로그 · 카페 · 뉴스 · 지식iN 글은 네이버 검색으로 모은 제주 글이에요(광고 · 다른 지역 글은 뺐어요). 누르면 원문이 새 창으로 열려요.</p>
      {making && (
        <Modal title="어떤 글을 받아 볼까요?" onClose={() => setMaking(false)}>
          <div className="topic-grid">
            {PRESETS.map((p) => (
              <button key={p.room} type="button" className="topic" onClick={() => { setMaking(false); onAsk(p.text(profile), { room: p.room }); }}>
                <Sparkles size={18} /><b>{p.room}</b><em>{p.hint}</em>
              </button>
            ))}
          </div>
        </Modal>
      )}

      {cur && (
        <Modal wide title={cur.room} onClose={() => setOpenId(null)}
          actions={<>
            <button type="button" className="btn danger-link" onClick={() => { setItems(items.filter((x) => x.id !== cur.id)); setOpenId(null); }}><Trash2 size={14} /> 지우기</button>
            <span className="gcal-sp" />
            {(convs || []).some((c) => c.id === cur.id) && <button type="button" className="btn primary" onClick={() => onSelectConv(cur.id)}>대화에서 이어 묻기 <ArrowRight size={14} /></button>}
          </>}>
          <div className="news-read"><Markdown text={cur.body} /></div>
        </Modal>
      )}
    </div>
  );
}
