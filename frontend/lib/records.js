// 업종 특화 업무 탭 — 목록형 자료(재료 · 예약 · 주문 · 단골 …)의 칸 정의. 화면(components/pages/RecordsPage.js)과
// 에이전트 툴(backend/tools/base/records.py)이 같은 자료 이름(key)과 칸 이름을 쓴다. 자료는 가게 자료 저장소(store_data)에 목록으로.
import { BedDouble, CalendarCheck, Package, Scissors, Truck, Users } from 'lucide-react';

const today = () => new Date().toISOString().slice(0, 10);

export const RECORDS = {
  inventory: {
    label: '재료 · 발주', icon: Package, noun: '재료', key: 'inventory', say: '재료 추가해 줘: ', example: '재료 추가해 줘: 원두 3kg 남음, 1kg 아래면 주문, 거래처 제주커피',
    fields: [
      { id: 'name', label: '이름', type: 'text', must: true, placeholder: '예: 원두, 감귤청, 우유' },
      { id: 'qty', label: '지금 남은 양', type: 'number' }, { id: 'unit', label: '단위', type: 'text', placeholder: '예: kg, 병, 개' },
      { id: 'min', label: '이만큼 남으면 주문', type: 'number' }, { id: 'supplier', label: '거래처', type: 'text' },
      { id: 'memo', label: '메모', type: 'textarea' },
    ],
    title: (r) => r.name, line: (r) => `${r.qty ?? '-'}${r.unit || ''} 남음${r.supplier ? ` · ${r.supplier}` : ''}`,
    alert: (r) => r.min !== undefined && r.min !== '' && Number(r.qty) <= Number(r.min) && '주문할 때',
    stats: (l) => [['전체', `${l.length}가지`], ['주문할 것', `${l.filter((r) => Number(r.qty) <= Number(r.min)).length}가지`]],
  },
  bookings: {
    label: '객실 · 예약', icon: BedDouble, noun: '예약', key: 'bookings', say: '객실 예약 넣어 줘: ', example: '객실 예약 넣어 줘: 김민지 님, 독채 A동, 12월 20일부터 2박, 2명',
    fields: [
      { id: 'guest', label: '예약자', type: 'text', must: true }, { id: 'room', label: '객실', type: 'text', placeholder: '예: 독채 A동' },
      { id: 'checkin', label: '들어오는 날', type: 'date', must: true, def: today }, { id: 'checkout', label: '나가는 날', type: 'date' },
      { id: 'people', label: '인원', type: 'number' }, { id: 'channel', label: '예약 경로', type: 'choice', choices: ['전화', '네이버', '예약 앱', '현장'] },
      { id: 'status', label: '상태', type: 'choice', choices: ['예약', '입실', '퇴실', '취소'], def: () => '예약' }, { id: 'memo', label: '메모', type: 'textarea' },
    ],
    date: 'checkin', title: (r) => `${r.guest}${r.room ? ` · ${r.room}` : ''}`, line: (r) => `${r.checkin || ''}${r.checkout ? ` ~ ${r.checkout}` : ''}${r.people ? ` · ${r.people}명` : ''}${r.channel ? ` · ${r.channel}` : ''}`,
    badge: (r) => r.status,
    stats: (l) => [['오늘 들어옴', `${l.filter((r) => r.checkin === today() && r.status !== '취소').length}건`], ['오늘 나감', `${l.filter((r) => r.checkout === today() && r.status !== '취소').length}건`],
      ['앞으로 예약', `${l.filter((r) => (r.checkin || '') >= today() && r.status === '예약').length}건`]],
  },
  reservations: {
    label: '체험 예약', icon: CalendarCheck, noun: '예약', key: 'reservations', say: '체험 예약 넣어 줘: ', example: '체험 예약 넣어 줘: 박준호 님, 토요일 10시, 4명, 승마 체험',
    fields: [
      { id: 'name', label: '예약자', type: 'text', must: true }, { id: 'date', label: '날짜', type: 'date', must: true, def: today },
      { id: 'time', label: '시간', type: 'text', placeholder: '예: 10:00' }, { id: 'people', label: '인원', type: 'number' },
      { id: 'program', label: '프로그램', type: 'text' }, { id: 'status', label: '상태', type: 'choice', choices: ['예약', '완료', '취소'], def: () => '예약' },
      { id: 'memo', label: '메모 (연락처 등)', type: 'textarea' },
    ],
    date: 'date', title: (r) => `${r.name}${r.people ? ` · ${r.people}명` : ''}`, line: (r) => `${r.date || ''} ${r.time || ''}${r.program ? ` · ${r.program}` : ''}`, badge: (r) => r.status,
    stats: (l, p) => [['오늘 예약 인원', `${l.filter((r) => r.date === today() && r.status !== '취소').reduce((a, r) => a + (Number(r.people) || 0), 0)}명`],
      ['1회 정원', p?.capacity ? `${p.capacity}명` : '-'], ['앞으로 예약', `${l.filter((r) => (r.date || '') >= today() && r.status === '예약').length}건`]],
  },
  orders: {
    label: '택배 주문', icon: Truck, noun: '주문', key: 'orders', say: '택배 주문 넣어 줘: ', example: '택배 주문 넣어 줘: 이수진 님, 감귤 5kg 2상자, 서울 마포구',
    fields: [
      { id: 'customer', label: '받는 분', type: 'text', must: true }, { id: 'item', label: '상품', type: 'text', must: true }, { id: 'qty', label: '수량', type: 'number' },
      { id: 'date', label: '주문 날짜', type: 'date', def: today }, { id: 'status', label: '상태', type: 'choice', choices: ['접수', '포장', '발송', '완료', '취소'], def: () => '접수' },
      { id: 'address', label: '주소 · 연락처', type: 'textarea' },
    ],
    date: 'date', title: (r) => `${r.customer} · ${r.item}${r.qty ? ` ${r.qty}개` : ''}`, line: (r) => r.date || '', badge: (r) => r.status,
    stats: (l) => [['보낼 것', `${l.filter((r) => ['접수', '포장'].includes(r.status)).length}건`], ['이번 달 주문', `${l.filter((r) => (r.date || '').slice(0, 7) === today().slice(0, 7)).length}건`]],
  },
  appointments: {
    label: '예약 손님', icon: Scissors, noun: '예약', key: 'appointments', say: '예약 손님 넣어 줘: ', example: '예약 손님 넣어 줘: 최유나 님, 금요일 오후 3시, 커트',
    fields: [
      { id: 'name', label: '손님', type: 'text', must: true }, { id: 'date', label: '날짜', type: 'date', must: true, def: today },
      { id: 'time', label: '시간', type: 'text', placeholder: '예: 14:30' }, { id: 'service', label: '받을 서비스', type: 'text', placeholder: '예: 커트' },
      { id: 'status', label: '상태', type: 'choice', choices: ['예약', '완료', '취소'], def: () => '예약' }, { id: 'memo', label: '메모', type: 'textarea' },
    ],
    date: 'date', title: (r) => `${r.name}${r.service ? ` · ${r.service}` : ''}`, line: (r) => `${r.date || ''} ${r.time || ''}`, badge: (r) => r.status,
    stats: (l) => [['오늘 예약', `${l.filter((r) => r.date === today() && r.status === '예약').length}건`], ['이번 주 예약', `${l.filter((r) => (r.date || '') >= today() && r.status === '예약').length}건`]],
  },
  customers: {
    label: '단골 손님', icon: Users, noun: '손님', key: 'customers', say: '단골 손님 넣어 줘: ', example: '단골 손님 넣어 줘: 김민지 님, 010-1234-5678, 아메리카노 연하게',
    fields: [
      { id: 'name', label: '이름', type: 'text', must: true }, { id: 'contact', label: '연락처', type: 'text' },
      { id: 'last', label: '마지막 방문', type: 'date', def: today }, { id: 'visits', label: '방문 횟수', type: 'number' },
      { id: 'likes', label: '좋아하는 것', type: 'text', placeholder: '예: 귤피차, 창가 자리' }, { id: 'memo', label: '메모', type: 'textarea' },
    ],
    date: 'last', title: (r) => r.name, line: (r) => `${r.visits ? `${r.visits}번 방문` : ''}${r.last ? ` · 마지막 ${r.last}` : ''}${r.likes ? ` · ${r.likes}` : ''}`,
    stats: (l) => [['단골 손님', `${l.length}명`], ['한 달 넘게 안 옴', `${l.filter((r) => r.last && (Date.now() - new Date(r.last)) / 86400000 > 30).length}명`]],
  },
};

// 업종 갈래 → 왼쪽 메뉴에 붙는 특화 탭 (lib/segments.js 의 갈래 이름)
export const SEGMENT_TABS = {
  cafe: ['inventory', 'customers'], food: ['inventory', 'customers'], stay: ['bookings', 'customers'],
  activity: ['reservations', 'customers'], retail: ['inventory', 'orders'], service: ['appointments', 'customers'], general: ['customers'],
};
