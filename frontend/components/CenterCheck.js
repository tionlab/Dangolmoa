'use client';

import { useEffect, useRef, useState } from 'react';
import { Loader2, Store } from 'lucide-react';
import { PARTIAL_HINT, postCenterMode, scanCenter } from '../lib/desktop';
import PageIcon from './PageIcon';
import Mascot from './Mascot';

// 처음 실행할 때 센터 PC인지 확인하는 전체 화면 단계
export default function CenterCheck({ onDone }) {
  const [step, setStep] = useState('scan');     // scan | found | partial | normal
  const [count, setCount] = useState(0);
  const ctl = useRef(null);
  const done = useRef(false);
  const finish = () => { if (!done.current) { done.current = true; onDone(); } };

  useEffect(() => {
    ctl.current = new AbortController();
    scanCenter(ctl.current.signal).then(async (r) => {
      if (r.aborted || done.current) return;
      if (r.found) { await postCenterMode('on'); setCount(r.count); setStep('found'); }
      else if (r.partial?.length) { await postCenterMode('off'); setStep('partial'); }   // 자동 「아니요」: 다시 받으면 앱이 알아서 찾음
      else { await postCenterMode('off'); setStep('normal'); setTimeout(finish, 1400); }
    });
    return () => ctl.current?.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const skip = async () => { ctl.current?.abort(); await postCenterMode('off', 'user'); finish(); };   // 사용자가 고름: 다시 찾지 않음

  return (
    <div className="center-check">
      <div className="cc-card card">
        <span className="hero-logo"><Mascot kind="body" size={110} /></span>
        {step === 'scan' && (
          <>
            <Loader2 size={26} className="cc-spin" />
            <h1>이 PC가 제주빅데이터센터 PC인지 확인하고 있어요</h1>
            <button type="button" className="btn" onClick={skip}>센터 PC에서 실행 중이지 않아요</button>
          </>
        )}
        {step === 'found' && (
          <>
            <h1>센터 PC로 확인했어요</h1>
            <p>센터 자료 {count}종을 찾았어요. 공개 자료에 없는 항목에만 쓰고, 숫자는 AI에게 보내지 않아요.</p>
            <button type="button" className="btn primary" onClick={finish}>계속하기</button>
          </>
        )}
        {step === 'partial' && (
          <>
            <h1>센터 자료를 다시 받아 주세요</h1>
            <p>{PARTIAL_HINT} 다시 받으면 앱을 켤 때 알아서 찾아 써요.</p>
            <button type="button" className="btn primary" onClick={finish}>계속하기</button>
          </>
        )}
        {step === 'normal' && <h1>일반 PC로 시작할게요</h1>}
      </div>
    </div>
  );
}
