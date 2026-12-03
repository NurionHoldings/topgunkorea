"use client";

import { useEffect, useState } from "react";

type Readiness = {
  merchantRegistered: boolean;
  encryptionKeyRegistered: boolean;
  hashKeyRegistered: boolean;
  notiUrlHttps: boolean;
  settingsComplete: boolean;
  connectionApproved: boolean;
  externalCallBlocked: boolean;
  officialCompatibilityConfirmed: boolean;
  unconfirmed: string[];
};

export default function PaymentReadiness({ apiBase, token }: { apiBase: string; token: string | null }) {
  const [status, setStatus] = useState<Readiness | null>(null);
  useEffect(() => {
    if (!apiBase.trim() || !token) {
      setStatus(null);
      return;
    }
    fetch(`${apiBase.replace(/\/$/, "")}/api/payments/readiness`, { headers: { Authorization: `Bearer ${token}` } })
      .then((response) => (response.ok ? response.json() : null))
      .then((payload) => setStatus(payload))
      .catch(() => setStatus(null));
  }, [apiBase, token]);
  const mark = (value: boolean) => (value ? "등록" : "미등록");
  return (
    <div className="facts wide">
      <p>헥토파이낸셜 결제 준비. 외부 PG 통신은 차단되어 있습니다. 결제창 스크립트는 불러오지 않습니다.</p>
      <p>설정 완료와 PG 연결 승인은 별개입니다. 키 값은 표시하지 않습니다.</p>
      {status ? (
        <>
          <p>가맹점 ID {mark(status.merchantRegistered)}</p>
          <p>암호화 키 {mark(status.encryptionKeyRegistered)}</p>
          <p>해시 키 {mark(status.hashKeyRegistered)}</p>
          <p>HTTPS 결과 주소 {status.notiUrlHttps ? "등록" : "미등록"}</p>
          <p>설정 완료 {status.settingsComplete ? "예" : "아니오"}</p>
          <p>PG 연결 승인 {status.connectionApproved ? "승인" : "미승인"}</p>
          <p>외부 통신 {status.externalCallBlocked ? "차단" : "확인 필요"}</p>
          <p>공식 호환 {status.officialCompatibilityConfirmed ? "확인" : "미확정"}</p>
          <p>{(status.unconfirmed || []).join(" · ")}</p>
        </>
      ) : (
        <p>서버 세션이 없으면 등록 여부를 조회하지 않습니다.</p>
      )}
    </div>
  );
}
