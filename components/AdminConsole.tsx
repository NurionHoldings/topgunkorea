"use client";

import { useState } from "react";
import { distributionRoles, requestMutation, type Permission, type RoleId } from "../lib/access";
import { formatKrw, formatUsd, usStockLabel } from "../lib/format";

type ProductRow = {
  handle: string;
  title: string;
  price: number | null;
  compareAtPrice: number | null;
  onSale: boolean;
  usAvailability: "in_stock" | "sold_out" | "unknown";
  imageStatus: string;
  checkedAt: string | null;
  categories: string;
};

type AuditLine = { at: string; role: string; action: string; result: string; reason: string };

const actions: { label: string; permission: Permission; name: string }[] = [
  { label: "국내 판매 승인", permission: "sale.approve", name: "국내 판매 승인" },
  { label: "국내 재고 수정", permission: "inventory.write", name: "국내 재고 수정" },
  { label: "환율 변경", permission: "rate.write", name: "적용 환율 변경" },
  { label: "조직 승인", permission: "org.approve", name: "유통조직 승인" },
];

export default function AdminConsole({
  products,
  categories,
  rate,
  generatedAt,
}: {
  products: ProductRow[];
  categories: { handle: string; title: string; productCount: number }[];
  rate: { usdKrw: number; asOf: string; source: string; note?: string };
  generatedAt: string;
}) {
  const [panel, setPanel] = useState("products");
  const [query, setQuery] = useState("");
  const [apiBase, setApiBase] = useState(process.env.NEXT_PUBLIC_API_BASE || "");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [saleHandle, setSaleHandle] = useState("");
  const [token, setToken] = useState<string | null>(null);
  const [purpose, setPurpose] = useState<string | null>(null);
  const [nextPassword, setNextPassword] = useState("");
  const [otp, setOtp] = useState("");
  const [mfaSecret, setMfaSecret] = useState("");
  const [recoveryCodes, setRecoveryCodes] = useState<string[]>([]);
  const [serverRole, setServerRole] = useState<string | null>(null);
  const [notice, setNotice] = useState("서버에 로그인하기 전에는 데이터가 변경되지 않습니다.");
  const [audit, setAudit] = useState<AuditLine[]>([{
    at: generatedAt,
    role: "system",
    action: "화면 열람",
    result: "읽기",
    reason: "서버 세션이 없습니다.",
  }]);
  const current = distributionRoles.find((item) => item.id === (serverRole as RoleId)) || distributionRoles[0];
  const visible = products.filter((product) => product.title.toLowerCase().includes(query.trim().toLowerCase()));
  const priced = products.filter((product) => product.price != null);
  const onSale = products.filter((product) => product.onSale);

  function remember(action: string, result: string, reason: string) {
    setNotice(reason);
    setAudit((lines) => [{ at: new Date().toISOString(), role: serverRole || "anonymous", action, result, reason }, ...lines]);
    setPanel("audit");
  }

  function serverMessage(payload: { detail?: unknown }) {
    return typeof payload?.detail === "string" ? payload.detail : "서버가 요청을 거부했습니다.";
  }

  function apiHeaders(json = false): Record<string, string> {
    return {
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(json ? { "Content-Type": "application/json" } : {}),
      "X-Requested-With": "topgunkorea",
    };
  }

  async function login(event: React.FormEvent) {
    event.preventDefault();
    if (!apiBase.trim()) {
      remember("login", "거부", "서버 주소가 없어 로그인하지 않았습니다. API에 연결하지 못했습니다.");
      return;
    }
    try {
      const response = await fetch(`${apiBase.replace(/\/$/, "")}/api/auth/login`, {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Requested-With": "topgunkorea" },
        body: JSON.stringify({ email, password }),
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) {
        remember("login", "거부", serverMessage(payload));
        return;
      }
      setToken(payload.token);
      setPurpose(payload.purpose);
      setServerRole(payload.role);
      if (payload.purpose !== "setup") setPassword("");
      remember("login", "허용", payload.purpose === "setup" ? "초기 비밀번호와 다중인증을 먼저 설정해야 합니다." : `${payload.role} 세션이 시작되었습니다.`);
    } catch {
      remember("login", "거부", "API에 연결하지 못했습니다. 데이터는 변경되지 않았습니다.");
    }
  }

  async function finishSetup(event: React.FormEvent) {
    event.preventDefault();
    if (!token) return;
    const base = apiBase.replace(/\/$/, "");
    try {
      if (nextPassword) {
        const response = await fetch(`${base}/api/auth/password`, {
          method: "POST",
          headers: apiHeaders(true),
          body: JSON.stringify({ current: password, next: nextPassword }),
        });
        const payload = await response.json().catch(() => ({}));
        if (!response.ok) {
          remember("password", "거부", serverMessage(payload));
          return;
        }
        setPassword("");
        setNextPassword("");
      }
      if (!mfaSecret) {
        const response = await fetch(`${base}/api/auth/mfa/setup`, { method: "POST", headers: apiHeaders() });
        const payload = await response.json().catch(() => ({}));
        if (!response.ok) {
          remember("mfa", "거부", serverMessage(payload));
          return;
        }
        setMfaSecret(payload.secret);
        remember("mfa", "허용", "인증 앱에 키를 등록한 뒤 코드를 입력합니다. 키는 감사기록에 남기지 않습니다.");
        return;
      }
      const response = await fetch(`${base}/api/auth/mfa/confirm`, {
        method: "POST",
        headers: apiHeaders(true),
        body: JSON.stringify({ code: otp }),
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) {
        remember("mfa", "거부", serverMessage(payload));
        return;
      }
      setRecoveryCodes(payload.recoveryCodes || []);
      setPurpose(payload.purpose);
      setMfaSecret("");
      setOtp("");
      remember("mfa", "허용", "다중인증을 마쳤습니다. 복구 코드는 이 화면에만 표시되며 감사기록에 저장하지 않습니다.");
    } catch {
      remember("mfa", "거부", "API에 연결하지 못했습니다. 데이터는 변경되지 않았습니다.");
    }
  }

  async function act(action: string, permission: Permission) {
    if (!apiBase.trim() || !token) {
      const result = requestMutation("operator", action, permission);
      remember(action, "거부", result.reason);
      return;
    }
    const base = apiBase.replace(/\/$/, "");
    const headers = apiHeaders(true);
    let path = "";
    let method = "POST";
    let body: unknown = undefined;
    if (permission === "inventory.write") {
      path = "/api/inventory/counts";
      body = { productHandle: visible[0]?.handle || "", quantity: null, reason: "미확인 재고 확인" };
    } else     if (permission === "sale.approve") {
      if (!saleHandle.trim()) {
        remember(action, "거부", "상품을 지정하지 않아 국내 판매 상태를 바꾸지 않았습니다.");
        return;
      }
      path = `/api/products/${encodeURIComponent(saleHandle.trim())}/domestic-sale`;
      method = "PATCH";
      body = {
        status: action === "국내 판매 승인 취소" ? "pending" : "approved",
        reason: action === "국내 판매 승인 취소" ? "운영자 판매 승인 취소" : "운영자 판매 승인",
      };
    } else if (permission === "org.approve") {
      const listed = await fetch(`${base}/api/organizations`, { headers }).then((response) => response.json());
      const target = Array.isArray(listed) ? listed.find((item) => item.status === "submitted") : null;
      if (!target) {
        remember(action, "거부", "승인할 신청이 없습니다. 승인된 유통조직은 만들지 않았습니다.");
        return;
      }
      path = `/api/organizations/${target.id}/status`;
      body = { status: "reviewing", reason: "운영자 심사" };
    } else {
      remember(action, "거부", "환율은 출처와 기준일을 구분해서 입력해야 하며, 이 버튼은 값을 만들지 않습니다.");
      return;
    }
    try {
      const response = await fetch(`${base}${path}`, { method, headers, body: body ? JSON.stringify(body) : undefined });
      const payload = await response.json().catch(() => ({}));
      remember(action, response.ok ? "허용" : "거부", response.ok ? "서버가 응답했습니다." : serverMessage(payload));
    } catch {
      remember(action, "거부", "서버에 연결하지 못했습니다.");
    }
  }

  return (
    <section className="content console">
      <div className="warning">계약, 공급조건, 수수료, 재고 수량은 승인 전 확정하지 않습니다. 서버에 로그인하지 않으면 변경은 저장되지 않습니다.</div>
      <form className="console-bar" onSubmit={login}>
        <label>서버 주소<input value={apiBase} onChange={(event) => setApiBase(event.target.value)} placeholder="http://127.0.0.1:8000" /></label>
        <label>이메일<input value={email} onChange={(event) => setEmail(event.target.value)} autoComplete="username" /></label>
        <label>비밀번호<input type="password" value={password} onChange={(event) => setPassword(event.target.value)} autoComplete="current-password" /></label>
        <button type="submit">{token ? "다시 로그인" : "로그인"}</button>
        <p>{token ? `서버 역할 ${serverRole} · ${purpose === "setup" ? "초기 설정" : current.sees}` : "서버 세션 없음"}</p>
      </form>
      {purpose === "setup" ? (
        <form className="console-bar" onSubmit={finishSetup}>
          <label>새 비밀번호<input type="password" value={nextPassword} onChange={(event) => setNextPassword(event.target.value)} autoComplete="new-password" /></label>
          <label>인증 코드<input value={otp} onChange={(event) => setOtp(event.target.value)} inputMode="numeric" autoComplete="one-time-code" /></label>
          <button type="submit">{mfaSecret ? "다중인증 확인" : "비밀번호 변경 후 키 발급"}</button>
          {mfaSecret ? <p>인증 앱 키 {mfaSecret}</p> : null}
          {recoveryCodes.length ? <p>복구 코드 {recoveryCodes.join(" ")}</p> : null}
        </form>
      ) : null}
      <div className="tabs">
        {[
          ["products", "상품"],
          ["collections", "컬렉션"],
          ["prices", "가격·환율"],
          ["orgs", "유통조직"],
          ["audit", "감사기록"],
        ].map(([id, label]) => (
          <button type="button" key={id} className={panel === id ? "on" : ""} onClick={() => setPanel(id)}>{label}</button>
        ))}
      </div>
      <p className="notice">{notice}</p>

      {panel === "products" ? (
        <>
          <label className="finder">상품명<input value={query} onChange={(event) => setQuery(event.target.value)} /></label>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>상품</th><th>미국 본사 가격</th><th>원화 참고</th><th>미국 본사</th><th>국내 재고</th><th>국내 판매</th><th>이미지</th><th>가격 확인</th>
                </tr>
              </thead>
              <tbody>
                {visible.map((product) => (
                  <tr key={product.handle}>
                    <td>{product.title}<small>{product.categories}</small></td>
                    <td>
                      {product.onSale && product.compareAtPrice != null ? <s>{formatUsd(product.compareAtPrice)}</s> : null}
                      {product.price != null ? <strong> {formatUsd(product.price)}</strong> : "미확인"}
                    </td>
                    <td>{product.price != null ? formatKrw(product.price, rate.usdKrw) : "—"}</td>
                    <td>{usStockLabel(product.usAvailability)}</td>
                    <td>미확인</td>
                    <td>미승인</td>
                    <td>{product.imageStatus === "ready" ? "연결됨" : "없음"}</td>
                    <td>{product.checkedAt || "미확인"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      ) : null}

      {panel === "collections" ? (
        <div className="table-wrap">
          <table>
            <thead><tr><th>컬렉션</th><th>상품 수</th><th>국내 진열</th></tr></thead>
            <tbody>
              {categories.map((category) => (
                <tr key={category.handle}>
                  <td>{category.title}<small>{category.handle}</small></td>
                  <td>{category.productCount}</td>
                  <td>미리보기</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}

      {panel === "prices" ? (
        <div className="facts wide">
          <p>확인된 가격 {priced.length}개 · 할인 표시 {onSale.length}개 · 가격 이력은 {generatedAt} 수집본 1건입니다.</p>
          <p>적용 환율 USD 1 = KRW {rate.usdKrw.toLocaleString("ko-KR")} · 기준일 {rate.asOf}</p>
          <p>{rate.source}</p>
          {rate.note ? <p>{rate.note}</p> : null}
          <p>원화는 Math.round(달러 × {rate.usdKrw}) 로 표시하며 저장된 결제금액이 아닙니다.</p>
          {priced[0] ? <p>예: {priced[0].title} {formatUsd(priced[0].price || 0)} → {formatKrw(priced[0].price || 0, rate.usdKrw)}</p> : null}
        </div>
      ) : null}

      {panel === "orgs" ? (
        <div className="role-grid">
          {distributionRoles.map((item) => (
            <article key={item.id}>
              <p className="eyebrow">{item.code}</p>
              <h3>{item.name}</h3>
              <p>{item.holder}</p>
              <p>{item.sees}</p>
              <p>{item.changes}</p>
            </article>
          ))}
          <article>
            <p className="eyebrow">CONTRACT</p>
            <h3>계약·공급조건</h3>
            <p>승인된 조직 0곳</p>
            <p>계약 조건은 운영자 승인 전 확정하지 않습니다.</p>
          </article>
        </div>
      ) : null}

      {panel === "audit" ? (
        <div className="table-wrap">
          <table>
            <thead><tr><th>시각</th><th>역할</th><th>작업</th><th>결과</th><th>사유</th></tr></thead>
            <tbody>
              {audit.map((line, index) => (
                <tr key={`${line.at}-${index}`}>
                  <td>{line.at}</td><td>{line.role}</td><td>{line.action}</td><td>{line.result}</td><td>{line.reason}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}

      <div className="actions">
        <label>판매 승인 상품번호<input value={saleHandle} onChange={(event) => setSaleHandle(event.target.value)} placeholder="상품 핸들" /></label>
        {actions.map((action) => (
          <button type="button" key={action.permission} onClick={() => act(action.name, action.permission)}>{action.label}</button>
        ))}
        <button type="button" onClick={() => act("국내 판매 승인 취소", "sale.approve")}>국내 판매 승인 취소</button>
      </div>
    </section>
  );
}
