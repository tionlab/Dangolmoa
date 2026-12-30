// 업무 페이지 id → 화면. 목록 정의는 lib/pages.js
import CalendarPage from './CalendarPage';
import MapPage from './MapPage';
import NewsroomPage from './NewsroomPage';
import SalesPage from './SalesPage';
import StoreHub from './StoreHub';
import { RECORDS } from '../../lib/records';

export const PAGE_VIEWS = {
  calendar: CalendarPage,
  sales: SalesPage,
  map: MapPage,
  newsroom: NewsroomPage,
  // 가게 정보: 메뉴 + 업종 특화 탭을 한 화면에서 전환 (하위 탭 id 로 열면 그 탭이 골라진 채로 열린다)
  shop: (props) => <StoreHub tab="products" {...props} />,
  products: (props) => <StoreHub tab="products" {...props} />,
  ...Object.fromEntries(Object.keys(RECORDS).map((k) => [k, (props) => <StoreHub tab={k} {...props} />])),
};
