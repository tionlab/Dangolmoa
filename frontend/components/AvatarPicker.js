'use client';

import { useRef, useState } from 'react';
import { Camera, LoaderCircle } from 'lucide-react';
import { API_BASE } from '../lib/api';
import { storeId } from '../lib/store';

// 프로필 사진: 누르면 사진을 고르고, 화면에서 256px 정사각형으로 잘라 줄인 뒤 올린다. 주소는 가게 정보(avatar)에 저장.
export function Avatar({ profile, size = 34, className = '' }) {
  const style = { width: size, height: size };
  if (profile?.avatar) {
    // eslint-disable-next-line @next/next/no-img-element
    return <img className={`avatar-img ${className}`} style={style} src={`${API_BASE}${profile.avatar}`} alt="" />;
  }
  return <span className={`avatar-s ${className}`} style={style}>{(profile?.name || '사장').slice(0, 2)}</span>;
}

function shrink(file) {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => {
      const s = Math.min(img.width, img.height);
      const c = document.createElement('canvas');
      c.width = 256; c.height = 256;
      c.getContext('2d').drawImage(img, (img.width - s) / 2, (img.height - s) / 2, s, s, 0, 0, 256, 256);
      URL.revokeObjectURL(img.src);
      resolve(c.toDataURL('image/jpeg', 0.88));
    };
    img.onerror = () => reject(new Error('사진을 열지 못했어요.'));
    img.src = URL.createObjectURL(file);
  });
}

export default function AvatarPicker({ profile, setProfile }) {
  const input = useRef(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const pick = async (file) => {
    if (!file) return;
    setBusy(true); setErr('');
    try {
      const image = await shrink(file);
      const res = await fetch(`${API_BASE}/api/store/${storeId()}/avatar`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ image }) });
      const j = await res.json();
      if (!j.ok) throw new Error(j.error);
      setProfile({ ...profile, avatar: j.url });
    } catch (e) { setErr(e.message || '올리지 못했어요.'); }
    setBusy(false);
  };
  return (
    <div className="avatar-pick">
      <button type="button" className="avatar-btn" onClick={() => input.current?.click()} title="프로필 사진 바꾸기">
        <Avatar profile={profile} size={64} />
        <span className="avatar-cam">{busy ? <LoaderCircle size={14} className="spin" /> : <Camera size={14} />}</span>
      </button>
      <input ref={input} type="file" accept="image/*" hidden onChange={(e) => { pick(e.target.files?.[0]); e.target.value = ''; }} />
      {profile?.avatar && <button type="button" className="btn link" onClick={() => setProfile({ ...profile, avatar: '' })}>사진 빼기</button>}
      {err && <span className="f-hint warn">{err}</span>}
    </div>
  );
}
