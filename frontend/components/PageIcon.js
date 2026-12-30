'use client';

import { ICON_IMAGES } from '../lib/iconImages';

// 메인 로고 · 페이지 대표 로고 — 생성 이미지(public/icons/*.png)가 있으면 그것을, 없으면 Lucide 아이콘을 쓴다.
export default function PageIcon({ id, icon: Icon, size = 22, className = '' }) {
  if (ICON_IMAGES.includes(id)) {
    // eslint-disable-next-line @next/next/no-img-element
    return <img className={`gen-icon ${className}`} src={`/icons/${id}.png`} alt="" draggable={false} />;
  }
  return Icon ? <Icon size={size} /> : null;
}
