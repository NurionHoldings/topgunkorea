# TOP GUN KOREA 아키텍처 초안

## 목적
미국 TOP GUN 브랜드의 시각적 정체성은 한국에서 계승하되, 한국 총판이 상품·조직·입점·결제·정산을 독립 운영하는 플랫폼.

## 유통 채널
D2C(직영) / REGIONAL(지역총판·지사) / DEALER(대리점) / MARKET(입점업체) / CORPORATE(기업·단체)

## 데이터 설계 후보
organizations, memberships, partners, partner_contracts, products, variants, warehouses, inventories, orders, order_items, shipments, returns, payments, payment_events, refunds, settlements, ledger_entries, audit_events.

## 필수 운영 통제
- 본사 관리자 / 직원 / 지역총판 / 대리점 / 입점업체 / 물류 / 회계 / 소비자 권한 분리
- 서버 측 권한 검증, 조직별 데이터 격리, 상품가 검증, 승인 없는 상품 공개 차단
- 결제 웹훅 서명 검증, 승인 금액/주문 금액 대조, 멱등 처리
- 부분취소·전체취소·배송비·반품·정산 보류 및 원장 역분개
- PG사 하위가맹점 정산 지원 여부 및 계약 주체 확인

## 브랜드 이미지
운영자가 사용권을 확보한 본사 원본 로고·사진을 CDN 자산으로 수급. 현재 페이지에는 실제 본사 상품 사진을 포함하지 않음.

## 현재 구현 범위
브랜드 랜딩 / 파트너 구조 안내 / 공개 읽기 전용 운영 구조 미리보기. 회원, 주문, 결제, 입점 신청 및 실정산 미구현. 운영 배포 금지.

## 국내 운영 법인
수입·배급 및 운영사: (주)아세아홀딩스 (운영자 지정). 사업자등록번호 및 기타 법정 표시사항은 별도 확인 후 등록.

- 운영사 주소: 서울 강동구 동남로 885, 2층 (운영자 제공).

- 대표이사: 고 윤
- 대표전화: 010-5342-5301
