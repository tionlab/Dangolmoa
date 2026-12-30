'use client';

import { useEffect, useRef, useState } from 'react';
import { ExternalLink, LoaderCircle } from 'lucide-react';
import { fetchJSON } from '../../lib/api';

// 카카오 지도 — 우리 가게 위치 · 반경 원 · 같은 업종 가게. 키와 좌표는 백엔드(/api/map/*)에서 받는다.
// JavaScript 키는 카카오 개발자 사이트에 등록된 주소(도메인)에서만 동작한다. 실패하면 안내 + 카카오맵 링크로 대신한다.
let sdkPromise = null;
function loadSdk(key) {
  if (typeof window === 'undefined') return Promise.reject(new Error('no window'));
  if (window.kakao?.maps?.LatLng) return Promise.resolve(window.kakao);
  if (!sdkPromise) {
    sdkPromise = new Promise((resolve, reject) => {
      const s = document.createElement('script');
      s.src = `https://dapi.kakao.com/v2/maps/sdk.js?appkey=${encodeURIComponent(key)}&autoload=false`;
      s.async = true;
      const timer = setTimeout(() => reject(new Error('timeout')), 20000);
      s.onload = () => {
        const km = window.kakao?.maps;
        if (!km?.load) { clearTimeout(timer); reject(new Error('sdk')); return; }
        const done = () => km.load(() => { clearTimeout(timer); resolve(window.kakao); });
        // http 페이지면 SDK 가 지도 엔진 · 지도 그림을 http 로 받는데, 일부 네트워크(학교 · 회사 보안 장비)가 http 카카오 CDN 을
        // 차단 페이지로 바꿔치기해서 지도가 안 뜬다. 엔진은 https 로 직접 받고, TUNNELING 으로 지도 그림도 https 로 받게 한다.
        km.TUNNELING = true;
        if (window.location.protocol !== 'http:' || !km.version) { done(); return; }
        const eng = document.createElement('script');
        eng.src = `https://t1.kakaocdn.net/mapjsapi/js/main/${km.version}/kakao.js`;
        eng.async = true;
        eng.onload = () => { km.readyState = 2; done(); };
        eng.onerror = () => { clearTimeout(timer); reject(new Error('engine')); };
        document.head.appendChild(eng);
      };
      s.onerror = () => { clearTimeout(timer); reject(new Error('load')); };
      document.head.appendChild(s);
    }).catch((e) => { sdkPromise = null; throw e; });
  }
  return sdkPromise;
}

export default function KakaoMap({ address, biz, radius = 500, onPlaces }) {
  const box = useRef(null);
  const [state, setState] = useState({ status: 'idle' });

  useEffect(() => {
    if (!address) { setState({ status: 'idle' }); onPlaces?.([]); return undefined; }
    let alive = true;
    setState({ status: 'loading' });
    (async () => {
      try {
        const [cfg, loc] = await Promise.all([
          fetchJSON('/api/map/config'),
          fetchJSON(`/api/map/locate?address=${encodeURIComponent(address)}&biz=${encodeURIComponent(biz || '')}&radius=${radius}`),
        ]);
        if (!alive) return;
        if (!loc.ok) { setState({ status: 'error', message: loc.error }); onPlaces?.([]); return; }
        onPlaces?.(loc.nearby || [], loc.geo);
        if (!cfg.kakao_js_key) { setState({ status: 'nomap', geo: loc.geo, message: '카카오 JavaScript 키가 없습니다.' }); return; }
        const kakao = await loadSdk(cfg.kakao_js_key);
        if (!alive || !box.current) return;
        const { maps } = kakao;
        const center = new maps.LatLng(loc.geo.y, loc.geo.x);
        const map = new maps.Map(box.current, { center, level: radius > 700 ? 5 : 4 });
        map.addControl(new maps.ZoomControl(), maps.ControlPosition.RIGHT);
        new maps.Marker({ map, position: center, title: '우리 가게' });
        new maps.Circle({ map, center, radius, strokeWeight: 2, strokeColor: '#0f8a6a', strokeOpacity: 0.8, fillColor: '#0f8a6a', fillOpacity: 0.08 });
        new maps.CustomOverlay({ map, position: center, yAnchor: 2.6, content: '<div class="kmap-me">우리 가게</div>' });
        const info = new maps.InfoWindow({ removable: true });
        (loc.nearby || []).forEach((p) => {
          const m = new maps.Marker({ map, position: new maps.LatLng(p.y, p.x), title: p.name,
            image: new maps.MarkerImage('data:image/svg+xml;utf8,' + encodeURIComponent(
              '<svg xmlns="http://www.w3.org/2000/svg" width="14" height="14"><circle cx="7" cy="7" r="5.5" fill="#e0703a" stroke="white" stroke-width="2"/></svg>'),
            new maps.Size(14, 14)) });
          maps.event.addListener(m, 'click', () => {
            info.setContent(`<div class="kmap-info"><b>${p.name}</b><span>${p.distance}m · ${(p.category || '').split(' > ').pop()}</span></div>`);
            info.open(map, m);
          });
        });
        setState({ status: 'ready', geo: loc.geo, count: (loc.nearby || []).length });
        // 지도 칸이 화면에 보인 뒤 크기를 다시 재고 가게를 가운데로 (숨겨진 칸에서 만들면 중심이 어긋난다)
        [60, 300, 900].forEach((ms) => setTimeout(() => { if (alive) { map.relayout(); map.setCenter(center); } }, ms));
      } catch (e) {
        if (!alive) return;
        setState((s) => ({ status: 'nomap', geo: s.geo,
          message: '지도를 불러오지 못했습니다. 인터넷 연결을 확인하거나 아래 「카카오맵에서 열기」를 눌러 주세요.' }));
      }
    })();
    return () => { alive = false; };
  }, [address, biz, radius]); // eslint-disable-line react-hooks/exhaustive-deps

  const link = `https://map.kakao.com/?q=${encodeURIComponent(state.geo?.address || `제주 ${address || ''}`)}`;
  return (
    <div className="kmap-wrap">
      <div ref={box} className="kmap" style={{ display: state.status === 'ready' ? 'block' : 'none' }} />
      {state.status !== 'ready' && (
        <div className="map-ph">
          {state.status === 'loading' && <span><LoaderCircle size={15} className="spin" /> 지도를 불러오는 중…</span>}
          {state.status === 'idle' && <><b>주소를 넣어 주세요</b><span>「설정 › 내 가게」의 주소나 법정동을 고르면 가게 위치와 반경 {radius}m 같은 업종 가게를 지도에 그립니다.</span></>}
          {(state.status === 'error' || state.status === 'nomap') && (
            <>
              <b>{state.geo?.bjd || address}</b>
              {state.geo && <span>{state.geo.address}</span>}
              <em>{state.message}</em>
            </>
          )}
          {address && <a className="btn" href={link} target="_blank" rel="noreferrer"><ExternalLink size={14} /> 카카오맵에서 열기</a>}
        </div>
      )}
      {state.status === 'ready' && <div className="kmap-cap">{state.geo.address} · 반경 {radius}m 같은 업종 {state.count}곳 (카카오 장소 검색)</div>}
    </div>
  );
}
