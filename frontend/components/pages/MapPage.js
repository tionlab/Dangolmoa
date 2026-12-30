'use client';

import { useEffect, useState } from 'react';
import { Sparkles } from 'lucide-react';
import KakaoMap from './KakaoMap';
import ToolRunPanel from './ToolRunPanel';
import useToolRun from './useToolRun';

const RADII = [300, 500, 1000];

// 지도 — 들어오면 바로: 우리 가게 위치 · 같은 업종 가게(카카오 지도)와 우리 동네 자리 점수. 고를 것은 지도 위 거리 버튼 하나뿐이다.
// 동네 · 업종은 가게 정보(설정 › 내 가게)에서 가져온다.
export default function MapPage({ profile, onAsk, onOpen }) {
  const [radius, setRadius] = useState(500);
  const [places, setPlaces] = useState([]);
  const [run, execute] = useToolRun('b3_location_score');
  useEffect(() => { if (profile.bjd || profile.biz) execute({ bjd: profile.bjd, biz: profile.biz, focus: '균형' }); }, [profile.bjd, profile.biz]);   // eslint-disable-line react-hooks/exhaustive-deps
  const address = profile.address || profile.bjd || '';
  return (
    <div className="page plist">
      <div className="gcal-bar">
        <h2>지도</h2>
        <span className="plist-count">{profile.address || profile.bjd || ''}</span>
        <span className="gcal-sp" />
        <button type="button" className="btn" onClick={() => onAsk(`${profile.bjd || '우리 동네'}에서 ${profile.biz || '가게'}를 하기에 자리가 어떤지 쉽게 설명해 주고, 비교해 볼 만한 동네도 알려 줘.`)}><Sparkles size={15} /> 설명 듣기</button>
      </div>
      {!address ? (
        <section className="card idle">
          <p>가게 주소를 넣으면 지도에 가게와 주변 같은 업종 가게를 보여 드려요.</p>
          <button type="button" className="btn primary" onClick={() => onOpen('settings')}>주소 넣으러 가기</button>
        </section>
      ) : (
        <section className="card map-box map-solo">
          <div className="map-radius" role="group" aria-label="거리">
            {RADII.map((r) => <button key={r} type="button" className={radius === r ? 'on' : ''} onClick={() => setRadius(r)}>{r >= 1000 ? `${r / 1000}km` : `${r}m`} 안</button>)}
          </div>
          <KakaoMap address={address} biz={profile.biz} radius={radius} onPlaces={setPlaces} />
          {places.length > 0 && (
            <div className="kmap-list">
              <b>가까운 같은 업종 가게 {places.length}곳</b>
              <ul>{places.slice(0, 8).map((p) => <li key={`${p.name}-${p.x}`}><a href={p.url} target="_blank" rel="noreferrer">{p.name}</a><span>{p.distance}m</span></li>)}</ul>
            </div>
          )}
        </section>
      )}
      <ToolRunPanel run={run} toolId="b3_location_score" idle="우리 동네 자리 점수를 계산하고 있어요." />
    </div>
  );
}
