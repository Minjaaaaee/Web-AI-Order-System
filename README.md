# Web-AI Order System: QR로 접속하는 무설치형 AI 음료 추천 · 주문 · 결제 웹앱

> 소상공인 카페를 위한 **키오스크 대체 웹 서비스**입니다.
> 고객은 매장 QR 코드로 스마트폰 브라우저에서 바로 접속해 **AI 상담사와 대화하며 메뉴를 추천받고**, 장바구니에 담아 **카카오페이 · 네이버페이로 결제**합니다.
> 점주는 같은 웹앱의 **관리자 페이지**에서 메뉴 등록, 품절 처리, 주문 처리, 매출 확인, 결제 취소를 할 수 있습니다.

| 항목 | 내용 |
| --- | --- |
| 서비스 형태 | 무설치형 웹앱 (QR 접속, 앱 설치 불필요) |
| Backend | Python · FastAPI · SQLAlchemy · SQLite · Alembic |
| Frontend | Next.js 15 (App Router) · React 19 · TypeScript · Tailwind CSS · shadcn/ui(Radix UI) |
| AI | OpenAI GPT API (대화형 상담: `gpt-4`, 추천 메뉴 추출: `gpt-3.5-turbo`) |
| 결제 | 카카오페이 단건결제 API (테스트 CID), 네이버페이 결제 SDK + 승인/취소 API (개발 모드) |
| 검증 결과 | 내부 테스트 기준 **평균 5초 이내 추천 응답**, 주문 → 결제 → 승인 → 주문번호 발급 흐름 검증 |

---

## 목차

1. [문제 정의](#1-문제-정의)
2. [설계 결정과 근거](#2-설계-결정과-근거)
3. [핵심 기능](#3-핵심-기능)
4. [시스템 아키텍처](#4-시스템-아키텍처)
5. [주요 로직 상세](#5-주요-로직-상세)
6. [데이터 모델](#6-데이터-모델)
7. [API 명세 요약](#7-api-명세-요약)
8. [디렉토리 구조](#8-디렉토리-구조)
9. [실행 방법](#9-실행-방법)
10. [담당 역할과 AI 활용 범위](#10-담당-역할과-ai-활용-범위)
11. [한계와 개선 계획](#11-한계와-개선-계획)

---

## 1. 문제 정의

소상공인 카페가 기존 키오스크를 도입할 때 부딪히는 문제는 세 가지였습니다.

| 문제 | 현장 상황 | Web-AI Order System의 접근 |
| --- | --- | --- |
| 비용 | 전용 단말기 구매 · 설치비와 유지보수비가 소규모 매장에 부담 | 하드웨어 없이 **고객 스마트폰 + 웹 브라우저**로 주문 |
| 대기 시간 | 키오스크 한두 대 앞에 줄이 생기고, 메뉴 고민 시간이 대기를 늘림 | 고객이 **자리에서 각자** 주문 · 결제 |
| 정형화된 주문 | 메뉴판을 넘기며 직접 고르는 방식이라 취향이나 상황이 반영되지 않음 | **AI 상담사**가 대화로 취향(단맛, 온도, 카페인 등)을 묻고 메뉴를 추천 |

---

## 2. 설계 결정과 근거

| 결정 | 근거 | 코드에서의 반영 |
| --- | --- | --- |
| **무설치형 웹앱** | 전용 단말기는 비용 부담, 별도 앱 설치는 고객 이탈을 유발 | Next.js 반응형 웹. 카카오페이는 UA를 보고 모바일/PC 리다이렉트 URL을 골라 씀 (`checkout/page.tsx`) |
| **비회원 세션 기반 주문** | 매장 방문 고객에게 회원가입을 요구하면 주문까지의 단계가 늘어남 | 브라우저 `localStorage`의 UUID를 `X-Session-ID` 헤더와 `HttpOnly` 쿠키로 전달. 장바구니와 주문이 세션에 묶임 (`Order.user_id`는 nullable) |
| **SQLite** | 초기 시제품을 빠르게 검증하고 단일 매장 운영 데이터를 별도 DB 서버 없이 관리 | SQLAlchemy ORM + Alembic 마이그레이션. 사용자 · 메뉴 · 장바구니 · 주문 · 결제 설정을 관리 |
| **SaaS 확장 대비** | 추후 다수 매장 지원과 운영 DB 교체를 고려 | DB 접근을 ORM과 `crud/` 계층으로 분리해 DB 엔진 교체 시 영향 범위를 줄임. 결제사 설정을 `payment_configs` 테이블로 분리 |
| **대화용 LLM과 추천용 LLM 분리** | 자연스러운 응답과 장바구니에 연결할 구조화된 결과를 한 번의 호출로 동시에 안정적으로 얻기 어려움 | 대화 응답(`gpt-4`)과 메뉴 ID 추출(`gpt-3.5-turbo`, `temperature=0.3`)을 별도 호출로 분리 (`routers/chat.py`) |
| **메뉴 이미지 자동 생성** | 점주가 메뉴 사진을 촬영할 여력이 부족함 | 이미지 생성 모델로 메뉴 사진을 제작하는 방식으로 기획 (§10, §11 참고) |

---

## 3. 핵심 기능

### 고객

- **AI 상담사 대화형 추천** (`/chat`)
  - 고객이 "달달하고 시원한 거 마시고 싶어요"처럼 입력하면 AI 바리스타가 짧게 답하고, 화면 오른쪽에 추천 메뉴 카드를 띄웁니다.
  - 추천 카드에서 바로 장바구니에 담을 수 있습니다.
- **전체 메뉴 보기** (`/menu`): 카테고리 탭 필터링, 메뉴 카드에서 장바구니 담기
- **장바구니**: 헤더의 장바구니 버튼과 모달(`CartModal`), 수량 변경 · 삭제 · 비우기. 서버 DB에 세션 단위로 저장되므로 새로고침해도 유지됩니다.
- **간편결제** (`/checkout`): 카카오페이 · 네이버페이 선택 결제, 결제 성공(`/payments/success`) · 실패(`/payments/fail`) 페이지, 네이버페이 콜백 처리(`/payments/naver/callback`)

### 점주 (관리자 페이지 `/admin`)

- **JWT 로그인**: OAuth2 Password Flow, bcrypt 해시 비밀번호, `is_admin` 권한 검사
- **대시보드** (`/admin/dashboard`): 최근 7일 일별 매출 막대그래프(Recharts), 최근 주문 10건, 인기 메뉴 Top 5
- **메뉴 관리** (`/admin/menus`): 메뉴 등록 · 수정 · 삭제, **판매 가능 / 품절 토글**(`is_available`)로 재고 상황을 즉시 고객 화면에 반영
- **주문 관리** (`/admin/orders`): 캘린더로 날짜별 주문 조회, 주문 항목별 상태 변경(`pending` → `completed` / `cancelled`), **항목 취소 시 결제사 환불 API 자동 호출**

---

## 4. 시스템 아키텍처

```mermaid
flowchart LR
    subgraph Client["고객 / 점주 브라우저"]
        QR["매장 QR 코드"] --> Web
        Web["Next.js 15 웹앱<br/>(고객 화면 + /admin)"]
    end

    subgraph Backend["FastAPI 서버 :15026"]
        Routers["routers/<br/>chat · menus · cart · order · payment"]
        Admin["api/admin/<br/>auth · dashboard · menu · orders"]
        CRUD["crud/<br/>menu · cart · order · statistics"]
        Models["models/ + schemas/<br/>SQLAlchemy · Pydantic"]
        Routers --> CRUD
        Admin --> CRUD
        CRUD --> Models
    end

    DB[("SQLite<br/>app.db")]
    OpenAI["OpenAI GPT API"]
    Kakao["카카오페이 API<br/>ready / approve / cancel"]
    Naver["네이버페이 SDK + API<br/>apply / cancel"]

    Web -- "REST (X-Session-ID / Bearer JWT)" --> Routers
    Web -- "Bearer JWT" --> Admin
    Models --> DB
    Routers -- "대화 · 추천" --> OpenAI
    Routers -- "결제 준비 · 승인" --> Kakao
    Routers -- "결제 승인" --> Naver
    Admin -- "결제 취소(환불)" --> Kakao
    Admin -- "결제 취소(환불)" --> Naver
    Web -- "결제창 SDK" --> Naver
```

**백엔드 계층 구조**

| 계층 | 위치 | 역할 |
| --- | --- | --- |
| Entry | `app/main.py` | FastAPI 앱 생성, CORS 설정, 고객/관리자 라우터를 `/api`, `/api/admin` 아래 등록, `/health` 헬스체크 |
| Router | `app/routers/`, `app/api/admin/` | HTTP 요청 처리, 세션/JWT 확인, 외부 API(OpenAI, PG사) 호출 |
| CRUD | `app/crud/` | DB 조회 · 생성 · 수정 로직. 제네릭 `CRUDBase`를 상속해 모델별 CRUD 구성 |
| Model / Schema | `app/models/`, `app/schemas/` | SQLAlchemy 테이블 매핑, Pydantic 요청/응답 검증 |
| Core | `app/core/` | 설정(`pydantic-settings`), JWT 검증(`get_current_admin`), 보안 유틸 |
| Migration | `alembic/` | 스키마 변경 이력 (`order_number` 컬럼 추가, `order_items.status` 추가 등 4개 리비전) |

---

## 5. 주요 로직 상세

### 5.1 AI 상담사 추천 파이프라인 (`backend/app/routers/chat.py`)

```mermaid
sequenceDiagram
    participant U as 고객 (/chat)
    participant API as POST /api/chat/
    participant DB as SQLite
    participant GPT4 as GPT-4 (대화)
    participant GPT35 as GPT-3.5 (추천 추출)

    U->>API: message, session_id
    API->>API: session_id별 대화 기록에 사용자 발화 추가
    API->>DB: 현재 메뉴 목록 조회 (ID, 이름, 설명, 가격)
    API->>GPT4: 시스템 프롬프트(메뉴 목록 + 응대 규칙) + 최근 5턴
    GPT4-->>API: 25자 이내 짧은 응답
    API->>GPT35: 메뉴 목록 + 최근 3턴 → [RECOMMEND_MENU_IDS: ...]
    GPT35-->>API: 메뉴 ID 목록
    API->>API: 실제 DB에 있는 ID만 필터링
    alt 추천 결과 없음
        API->>DB: order_count 기준 인기 메뉴 3개
    end
    API-->>U: response, recommendations[], session_id
```

구현 포인트:

- **메뉴 데이터를 프롬프트에 주입(grounding)**: 매 요청마다 DB의 메뉴 목록을 `ID:{id}, 이름: 설명 (가격)` 형식으로 시스템 프롬프트에 넣습니다. 점주가 관리자 페이지에서 메뉴를 바꾸면 AI 추천에도 바로 반영됩니다.
- **역할 분리된 2단계 호출**
  - 대화용 호출: `temperature=0.5`, `max_tokens=100`, `presence_penalty=0.5`, `frequency_penalty=0.2`. 응대 규칙은 "25자 이내, 한 번에 메뉴 하나, 질문 하나"입니다.
  - 추천용 호출: `temperature=0.3`, `max_tokens=50`. `[RECOMMEND_MENU_IDS: 1,2,3]`이라는 고정 포맷만 출력하게 하고, 서버가 문자열을 파싱합니다.
- **응답 속도 관리**: 짧은 응답 규칙, 낮은 `max_tokens`, 대화 문맥 제한(대화 5턴, 추천 3턴)으로 생성 토큰과 입력 토큰을 줄였습니다. 이 구성으로 **내부 테스트에서 평균 5초 이내 추천 응답**을 확인했습니다.
- **환각 방지와 폴백**: LLM이 반환한 ID 중 실제 메뉴 딕셔너리에 있는 것만 사용합니다. 파싱에 실패하거나 결과가 비면 `order_count` 기준 인기 메뉴 3개를 추천하고, DB에 메뉴가 없으면 기본 메뉴 2개로 응답합니다.
- **장바구니 연동**: 응답의 `recommendations`를 `MenuCard` 컴포넌트로 렌더링하고, 카드의 담기 버튼이 `CartContext.addToCart`를 호출합니다.

### 5.2 비회원 세션과 장바구니 (`CartContext.tsx`, `routers/cart.py`, `crud/cart.py`)

- 첫 접속 시 프론트엔드가 `uuid v4`로 세션 ID를 만들어 `localStorage`에 저장합니다.
- 모든 장바구니 · 주문 요청은 `X-Session-ID` 헤더로 세션을 보내고, 서버는 `HttpOnly`, `Secure`, `SameSite=Strict` 쿠키(7일)로 다시 설정합니다. 서버는 헤더를 우선하고, 없으면 쿠키를 사용합니다.
- `carts.session_id`에 UNIQUE 제약을 두어 세션당 장바구니가 하나만 생깁니다. `get_or_create_cart`로 없으면 만듭니다.
- 같은 메뉴를 다시 담으면 새 행을 만들지 않고 수량을 더합니다.
- 장바구니 조회 시 `joinedload(Cart.items).joinedload(CartItem.menu)`로 메뉴 정보를 한 번에 가져와 N+1 쿼리를 피합니다.
- 주문 조회(`GET /api/orders/{id}`)는 주문의 `session_id`와 요청 세션이 다르면 **403**을 반환해, 다른 사람의 주문을 볼 수 없게 했습니다.

### 5.3 주문 생성과 결제 흐름 (`routers/payment.py`, `crud/order.py`)

**주문 생성 원칙**

- 주문은 먼저 `status="pending"`으로 만들고, **주문번호(`order_number`)는 결제 승인이 끝난 뒤에 발급**합니다. 결제를 중간에 포기한 주문이 번호를 차지하지 않으므로, 매장에서 부르는 번호가 결제 완료 건 기준으로 이어집니다.
- 주문번호 형식은 KST 기준 `YYYYMMDD-NNN`(예: `20250504-001`)입니다. 당일 마지막 번호를 조회해 1씩 증가시킵니다.
- 합계 금액은 **서버에서 DB의 메뉴 가격으로 다시 계산**합니다 (`crud.order.create_order`).
- 주문 항목은 정규화된 `order_items` 테이블과, 영수증/대시보드 표시용 JSON 스냅샷(`orders.items`)에 함께 저장합니다.

**카카오페이 (ready → approve)**

```mermaid
sequenceDiagram
    participant C as 고객 브라우저
    participant F as FastAPI
    participant K as 카카오페이

    C->>F: POST /api/order (장바구니 → pending 주문)
    F-->>C: order_id
    C->>F: POST /api/payment/kakao (order_id, 금액, 상품명)
    F->>K: /v1/payment/ready
    K-->>F: tid, next_redirect_(pc|mobile)_url
    F->>F: orders.payment_key = tid 저장
    F-->>C: 리다이렉트 URL (모바일/PC 자동 선택)
    C->>K: 카카오페이 결제창에서 인증
    K-->>C: /payments/success?order_id=..&pg_token=..
    C->>F: POST /api/payment/kakao/complete (tid, pg_token, order_id)
    F->>F: 저장된 tid와 요청 tid 비교 (불일치 시 400)
    F->>K: /v1/payment/approve
    K-->>F: 승인 결과
    F->>F: 주문번호 발급, status = paid
    F-->>C: 주문 상세 (주문번호, 항목, 금액)
```

**네이버페이 (SDK 결제창 → 서버 승인)**

- `POST /api/payment/naver/prepare`
  - 같은 세션에 **같은 메뉴 · 수량의 `pending` 주문이 이미 있으면 새로 만들지 않고 재사용**합니다. 결제창을 여러 번 열어도 중복 주문이 쌓이지 않습니다.
  - SDK용 파라미터(`merchantPayKey`=주문 ID, `productItems`, `totalPayAmount`, `returnUrl`)를 만들어 반환합니다.
- 프론트엔드는 `RootLayoutClient`에서 네이버페이 SDK를 동적으로 로드하고 `Naver.Pay.create(...)`로 인스턴스를 만든 뒤, 이 파라미터로 `open()`을 호출합니다.
- `GET /api/payment/naver/callback`
  1. `resultCode`와 필수 파라미터를 검증하고, 주문 상태를 확인합니다. 이미 `paid`이면 성공 페이지로 보냅니다.
  2. 승인 API를 호출할 때 **`X-NaverPay-Idempotency-Key`(UUID)** 헤더를 붙여, 재시도해도 이중 승인되지 않게 합니다. 409 응답도 처리합니다.
  3. **승인 상태가 `SUCCESS`이고 결제 금액이 DB의 주문 금액과 같을 때만** `paid`로 바꾸고 주문번호를 발급합니다. 다르면 승인 처리를 중단합니다.
  4. 실패하면 주문을 `payment_failed`로 기록합니다.

### 5.4 관리자 주문 처리와 자동 환불 (`api/admin/orders.py`)

`PUT /api/admin/orders/{order_id}/items/{item_id}/status`

- 주문 **항목 단위**로 상태를 바꿉니다 (`pending` / `completed` / `cancelled`).
- `cancelled`로 바꾸고, 주문이 `paid`이며 해당 항목이 아직 `pending`일 때 결제사 환불을 호출합니다.
  - 카카오페이: **해당 항목 금액만 부분 취소** (`cancel_amount = order_item.total_price`)
  - 네이버페이: 취소 API 호출 (멱등성 키 포함)
- 환불 API가 실패하면 DB 상태를 바꾸지 않고 오류를 그대로 돌려줘, 점주가 실패를 알 수 있게 했습니다.
- 모든 항목이 취소되면 주문 전체를 `CANCELLED`로 바꿉니다.

### 5.5 대시보드 집계 (`api/admin/dashboard.py`)

- 최근 7일 일별 매출: `func.date(created_at)`로 그룹핑해 `SUM(total_amount)` (취소 제외)
- 최근 주문 10건, `order_count` 기준 인기 메뉴 Top 5
- 프론트엔드는 Recharts `BarChart`로 시각화합니다.

---

## 6. 데이터 모델

```mermaid
erDiagram
    USERS ||--o{ ORDERS : "places (nullable, 비회원 허용)"
    ORDERS ||--|{ ORDER_ITEMS : contains
    MENUS ||--o{ ORDER_ITEMS : "ordered as"
    CARTS ||--o{ CART_ITEMS : contains
    MENUS ||--o{ CART_ITEMS : "added as"

    USERS {
        int id PK
        string email UK
        string hashed_password
        bool is_admin
        float sweetness "단맛 선호 0~1"
        float sourness "신맛 선호 0~1"
        float bitterness "쓴맛 선호 0~1"
        text taste_preference "자연어 취향"
        json preferences
    }
    MENUS {
        int id PK
        string name
        string description
        float price
        string category
        int order_count "인기 메뉴 집계"
        bool is_available "판매중/품절"
        bool is_active
    }
    CARTS {
        int id PK
        string session_id UK
    }
    CART_ITEMS {
        int id PK
        int cart_id FK
        int menu_id FK
        int quantity
        text special_requests
    }
    ORDERS {
        int id PK
        string order_number UK "YYYYMMDD-NNN, 결제 후 발급"
        int user_id FK
        float total_amount
        string status "pending/paid/payment_failed/CANCELLED"
        string payment_method "kakao/naver"
        string payment_key "카카오 tid / 네이버 paymentId"
        string session_id
        string items "JSON 스냅샷"
        datetime created_at
    }
    ORDER_ITEMS {
        int id PK
        int order_id FK
        int menu_id FK
        int quantity
        float unit_price
        float total_price
        string status "pending/completed/cancelled"
    }
    PAYMENT_CONFIGS {
        string provider PK "kakao/naver"
        bool is_active
    }
```

- `users`에는 단맛 · 신맛 · 쓴맛 선호도와 자연어 취향 필드가 있어, 회원 기반 개인화 추천으로 확장할 수 있게 스키마를 잡아 두었습니다.
- `payment_configs.is_active`로 결제 수단을 켜고 끌 수 있고, 주문 생성 시 이 값을 검사합니다.

---

## 7. API 명세 요약

FastAPI 자동 문서: 서버 실행 후 `http://localhost:15026/docs`

**고객용**

| Method | Path | 설명 |
| --- | --- | --- |
| POST | `/api/chat/` | AI 상담 대화 + 추천 메뉴 반환 |
| GET | `/api/menus/` | 메뉴 목록 (`category`, `skip`, `limit`) |
| GET · POST · DELETE | `/api/cart` | 세션 장바구니 조회 · 생성 · 비우기 |
| POST | `/api/cart/items` | 장바구니 담기 (같은 메뉴면 수량 합산) |
| PUT · DELETE | `/api/cart/items/{item_id}` | 수량 변경 · 항목 삭제 |
| POST | `/api/order` | 장바구니로 `pending` 주문 생성 |
| POST | `/api/payment/kakao` | 카카오페이 결제 준비(ready) |
| POST | `/api/payment/kakao/complete` | 카카오페이 승인(approve) + 주문번호 발급 |
| POST | `/api/payment/naver/prepare` | 네이버페이 SDK 파라미터 생성 (중복 주문 재사용) |
| GET | `/api/payment/naver/callback` | 네이버페이 승인 + 금액 검증 + 주문번호 발급 |
| GET | `/api/orders`, `/api/orders/{order_id}` | 세션 기준 주문 내역 / 상세 (소유권 검사) |

**관리자용** (`Authorization: Bearer <JWT>`)

| Method | Path | 설명 |
| --- | --- | --- |
| POST | `/api/admin/login` | 관리자 로그인, JWT 발급 |
| POST | `/api/admin/register` | 관리자 계정 생성 |
| GET | `/api/admin/dashboard` | 7일 매출, 최근 주문, 인기 메뉴 |
| GET · POST | `/api/admin/menus` | 메뉴 목록 · 등록 |
| GET · PUT · DELETE | `/api/admin/menus/{menu_id}` | 메뉴 상세 · 수정(품절 포함) · 삭제 |
| GET | `/api/admin/orders`, `/api/admin/orders/{order_id}` | 전체 주문 / 주문 상세 |
| PUT | `/api/admin/orders/{order_id}/items/{item_id}/status` | 항목 상태 변경 + 취소 시 PG 환불 |

---

## 8. 디렉토리 구조

```text
cafe-recommend/
├── backend/                         # FastAPI 백엔드
│   ├── app/
│   │   ├── main.py                  # 앱 진입점: CORS, 라우터 등록, /health
│   │   ├── routers/                 # 고객용 API
│   │   │   ├── chat.py              # GPT 대화 + 추천 메뉴 추출
│   │   │   ├── menus.py             # 메뉴 조회
│   │   │   ├── cart.py              # 세션 장바구니 CRUD
│   │   │   ├── order.py             # 세션 주문 내역 조회
│   │   │   └── payment.py           # 주문 생성, 카카오/네이버 결제 준비·승인·취소
│   │   ├── api/admin/               # 관리자 API
│   │   │   ├── auth.py              # 로그인/등록, JWT 발급, bcrypt
│   │   │   ├── dashboard.py         # 매출·인기 메뉴 집계
│   │   │   ├── menu.py              # 메뉴 등록·수정·삭제
│   │   │   └── orders.py            # 주문 관리, 항목별 상태 변경, PG 환불
│   │   ├── core/
│   │   │   ├── config.py            # pydantic-settings 기반 환경 설정
│   │   │   ├── auth.py              # get_current_admin (JWT 검증 + 권한)
│   │   │   └── security.py          # 해시·토큰 유틸
│   │   ├── crud/                    # DB 접근 계층 (CRUDBase 제네릭 상속)
│   │   ├── models/                  # SQLAlchemy 모델 (user, menu, cart, order, payment)
│   │   ├── schemas/                 # Pydantic 요청/응답 스키마
│   │   ├── db/                      # Base 클래스, 세션, 초기화
│   │   └── database.py              # 엔진·세션 팩토리
│   ├── alembic/versions/            # 마이그레이션 4개 (초기, order_number, order_items.status 등)
│   ├── scripts/                     # 테이블 생성, 관리자 생성, 결제 설정 초기화 스크립트
│   ├── init_menu.py, init_data.py   # 초기 메뉴 데이터 입력
│   └── requirements.txt
├── frontend/                        # Next.js 15 프론트엔드
│   └── src/
│       ├── app/
│       │   ├── page.tsx             # 랜딩: AI 상담 / 전체 메뉴 진입
│       │   ├── chat/                # AI 상담사 채팅 + 추천 카드
│       │   ├── menu/                # 카테고리별 메뉴
│       │   ├── cart/, checkout/     # 장바구니, 결제 수단 선택
│       │   ├── payments/            # success, fail, naver/callback
│       │   ├── admin/               # 로그인, dashboard, menus, orders
│       │   └── api/                 # 일부 요청을 백엔드로 중계하는 Route Handler
│       ├── contexts/CartContext.tsx # 세션 ID 발급 + 장바구니 전역 상태
│       ├── components/              # cart, menu, checkout, payment, admin, ui(shadcn)
│       └── config/index.ts          # API URL, 네이버페이 SDK 설정
├── scripts/
│   ├── start-server.sh              # 포트 정리 → 백엔드(15026)·프론트(15022) 백그라운드 실행 → 헬스체크
│   ├── stop-server.sh
│   └── script-guide.md
└── backend_architecture.md          # 백엔드 구성도 문서
```

---

## 9. 실행 방법

### 요구 사항

- Python 3.10 이상 (코드에 `str | None` 타입 표기 사용)
- Node.js 18 이상
- OpenAI API 키, 카카오페이 Admin 키(테스트 CID `TC0ONETIME`), 네이버페이 개발자 키(선택)

### 1) 백엔드

```bash
cd cafe-recommend/backend
python -m venv venv
source venv/bin/activate

pip install -r requirements.txt
# requirements.txt에 빠져 있지만 코드에서 import하는 패키지
pip install openai httpx requests pytz pydantic-settings
```

`backend/.env` 파일을 만들고 값을 채웁니다. `config.py`는 `case_sensitive=True`, `env_file=".env"`로 설정을 읽습니다.

```dotenv
OPENAI_API_KEY=sk-...                         # 필수: 없으면 chat 라우터 로딩 시 서버가 시작되지 않음
SQLALCHEMY_DATABASE_URL=sqlite:///./app.db    # 로컬 경로로 지정
SECRET_KEY=change-me                          # JWT 서명 키
FRONTEND_URL=http://localhost:15022           # 결제 후 리다이렉트 주소

KAKAO_ADMIN_KEY=...
KAKAO_CID=TC0ONETIME

NAVER_PAY_API_URL=https://dev-pub.apis.naver.com
NAVER_PAY_PARTNER_ID=...
NAVER_PAY_CLIENT_ID=...
NAVER_PAY_CLIENT_SECRET=...
NAVER_PAY_CHAIN_ID=...
```

DB와 초기 데이터를 준비한 뒤 서버를 실행합니다.

```bash
alembic upgrade head                      # 또는 python scripts/create_tables.py
python scripts/init_payment_config.py     # 결제 수단 설정(kakao 활성) 등록
python init_menu.py                       # 초기 메뉴 데이터 (필요 시)
python scripts/create_admin.py            # 관리자 계정 (또는 POST /api/admin/register)

uvicorn app.main:app --host 0.0.0.0 --port 15026 --reload
```

### 2) 프론트엔드

`frontend/.env` 파일에 네이버페이 SDK 값을 넣습니다.

```dotenv
NEXT_PUBLIC_NAVER_PAY_CLIENT_ID=...
NEXT_PUBLIC_NAVER_PAY_CHAIN_ID=...
```

```bash
cd cafe-recommend/frontend
npm install
npm run dev        # http://localhost:15022
```

> 현재 일부 컴포넌트(`CartContext.tsx`, `checkout/page.tsx`, `admin/orders/page.tsx`, `next.config.js`)에 배포 서버 주소 `116.124.191.174:15026`가 직접 적혀 있습니다. 로컬에서 실행할 때는 이 주소를 `http://localhost:15026`으로 바꾸고, `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_SITE_URL`, `NEXT_PUBLIC_NAVER_PAY_CLIENT_ID`, `NEXT_PUBLIC_NAVER_PAY_CHAIN_ID` 환경 변수를 설정하세요. 백엔드 CORS 허용 목록(`app/main.py`)에도 `http://localhost:15022`가 들어 있습니다.

### 3) 서버 스크립트로 한 번에 실행 (배포 서버 기준)

```bash
./scripts/start-server.sh   # 15026/15022 포트 정리 → 백엔드 실행 → /health 확인 → 프론트 실행
./scripts/stop-server.sh
```

스크립트는 프로젝트가 `$HOME/aiProj/cafe-recommend`에 있다고 가정하며, 로그와 PID는 `logs/`에 남깁니다.

### 4) 매장 QR 배포

고객 화면 주소(예: `http://<서버주소>:15022`)를 QR 코드로 만들어 테이블이나 카운터에 붙이면, 고객은 앱 설치 없이 카메라로 스캔해 바로 주문할 수 있습니다.

---

## 10. 담당 역할과 AI 활용 범위

### 본인 담당

| 영역 | 수행 내용 | 관련 코드 |
| --- | --- | --- |
| 서비스 기획 | 초기 아이디어 도출, 키오스크 대비 비용 · 대기 · 개인화 문제 정의, 기능 범위 설정 | `docs/`, 본 README |
| 아키텍처 설계 | 현장 비용 제약 분석을 바탕으로 무설치형 웹앱 + 비회원 세션 주문 구조 채택 | `CartContext.tsx`, `routers/cart.py` |
| 백엔드 · DB 구축 | FastAPI 라우터 · CRUD 계층 구성, SQLite 스키마 설계와 Alembic 마이그레이션 | `backend/app/**`, `alembic/` |
| AI 추천 연동 | GPT API 연동, 대화/추천 2단계 프롬프트 설계, 폴백 처리, 장바구니 연결 | `routers/chat.py`, `app/chat/page.tsx` |
| 결제 연동 | 카카오페이 · 네이버페이 결제 준비 · 승인 · 취소, 금액 검증, 멱등성 키, 결제 후 주문번호 발급 | `routers/payment.py`, `api/admin/orders.py` |
| 관리자 기능 | JWT 인증, 메뉴 등록 · 품절 관리, 주문 처리, 매출 대시보드 | `api/admin/*`, `app/admin/*` |
| 검증 | 추천 응답 속도(평균 5초 이내)와 주문 → 결제 → 승인 흐름 테스트 | - |

### AI 기술 활용 범위

- **GPT API**: 서비스 기능으로서 고객과의 대화형 메뉴 추천 응답을 생성합니다.
- **이미지 생성 모델**: 사진 촬영이 어려운 점주를 위해 메뉴 사진을 제작하는 용도로 사용했습니다. 현재 저장소의 메뉴 모델에는 이미지 필드가 없어, 웹앱 안에서 자동 생성 · 저장까지 연결하는 작업은 개선 계획(§11)에 포함했습니다.

---

## 11. 한계와 개선 계획

코드를 다시 검토하며 정리한, 시제품 단계에서 남은 과제입니다.

| 구분 | 현재 상태 | 개선 방향 |
| --- | --- | --- |
| 대화 기록 저장 | 서버 메모리 딕셔너리(`chat_histories`)에 저장되어 재시작 시 사라짐. 프론트 채팅 화면이 응답의 `session_id`를 다음 요청에 아직 보내지 않음 | 응답 `session_id`를 재전송하도록 수정, Redis 또는 DB 테이블로 대화 기록 영속화 |
| 설정 | API 키는 `.env`로 분리했지만, 배포 서버 IP가 여러 프론트 파일에 직접 적혀 있음 | 프론트 API 주소를 `config/index.ts`의 `API_URL` 하나로 통일 |
| 주문번호 동시성 | `with_for_update()`를 쓰지만 SQLite는 행 잠금을 지원하지 않음 | 일자별 시퀀스 테이블 또는 PostgreSQL 전환 후 행 잠금 적용 |
| 다매장(SaaS) | 단일 매장 기준 스키마 | `stores` 테이블과 `store_id` FK 추가, 매장별 메뉴 · 재고 · 주문 분리 |
| 재고 | `is_available` 판매중/품절 토글 방식 | 수량 기반 재고 차감과 품절 자동 전환 |
| 인기 메뉴 집계 | `order_count` 증가 함수(`increment_order_count`)가 결제 완료 흐름에 아직 연결되지 않음 | 결제 승인 시점에 항목 수량만큼 증가 |
| 메뉴 이미지 | 메뉴 모델에 이미지 필드 없음 | `image_url` 컬럼 추가, 관리자 메뉴 등록 시 이미지 생성 API 호출 후 저장 |
| 의존성 | `requirements.txt`에 `openai`, `httpx`, `pytz`, `pydantic-settings` 누락 | 실제 import 기준으로 의존성 목록 정리 |
| 추천 고도화 | 프롬프트에 메뉴 전체를 넣는 방식 | `users`의 취향 필드와 메뉴 임베딩 검색을 결합해 메뉴가 많아져도 프롬프트 길이를 유지 |
