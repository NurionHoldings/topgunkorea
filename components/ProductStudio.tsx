"use client";

import { useState, type FormEvent } from "react";

const SHOTS = [
  ["front", "정면"],
  ["back", "후면"],
  ["side", "측면"],
  ["patch", "패치·자수"],
  ["material", "소재"],
  ["label", "라벨"],
  ["worn", "착용 사진"],
] as const;

export default function ProductStudio({ apiBase, token, onNotice }: { apiBase: string; token: string | null; onNotice: (message: string, result?: "허용" | "거부") => void }) {
  const [title, setTitle] = useState("");
  const [sku, setSku] = useState("");
  const [color, setColor] = useState("");
  const [material, setMaterial] = useState("");
  const [batch, setBatch] = useState("");
  const [categoryMode, setCategoryMode] = useState("auto");
  const [registrationMode, setRegistrationMode] = useState("B");
  const [usHandle, setUsHandle] = useState("");
  const [files, setFiles] = useState<Record<string, File | undefined>>({});
  const ready = SHOTS.filter(([role]) => files[role]).length;
  const missing = SHOTS.filter(([role]) => !files[role]).map(([, label]) => label);

  async function save(event: FormEvent) {
    event.preventDefault();
    const gaps = [!title.trim() ? "상품명" : "", !sku.trim() ? "국내 상품 식별번호" : "", registrationMode === "A" && !usHandle.trim() ? "미국 오리지널 상품" : "", ...missing].filter(Boolean);
    if (!apiBase.trim() || !token) {
      onNotice(gaps.length ? `등록하지 않았습니다. 누락: ${gaps.join(", ")}` : "미리보기에는 저장 API가 연결되어 있지 않습니다. 사진과 입력값은 서버에 올리지 않았습니다.");
      return;
    }
    if (gaps.length) {
      onNotice(`등록하지 않았습니다. 누락: ${gaps.join(", ")}`);
      return;
    }
    const base = apiBase.replace(/\/$/, "");
    const headers = { Authorization: `Bearer ${token}`, "Content-Type": "application/json" };
    const response = await fetch(`${base}/api/studio/drafts`, {
      method: "POST",
      headers,
      body: JSON.stringify({ title, sku, color, material, mode: registrationMode, usHandle: usHandle || null }),
    });
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) {
      onNotice(payload.detail || "초안을 저장하지 못했습니다.");
      return;
    }
    for (const [role, file] of Object.entries(files)) {
      if (!file) continue;
      const uploaded = await fetch(`${base}/api/studio/drafts/${payload.id}/photos?role=${role}`, {
        method: "POST",
        headers: { Authorization: `Bearer ${token}`, "x-sku": sku },
        body: await file.arrayBuffer(),
      });
      if (!uploaded.ok) {
        const failed = await uploaded.json().catch(() => ({}));
        onNotice(failed.detail || "사진을 저장하지 못했습니다. 공개 페이지는 바꾸지 않았습니다.");
        return;
      }
    }
    if (categoryMode === "auto") {
      await fetch(`${base}/api/studio/drafts/${payload.id}/classify`, { method: "POST", headers });
    }
    let analysis = "이미지 모델이 꺼져 있으면 분석 완료로 기록하지 않습니다. 수동 등록은 유지됩니다.";
    if (files.front) {
      const matched = await fetch(`${base}/api/studio/drafts/${payload.id}/index-match`, { method: "POST", headers });
      const result = await matched.json().catch(() => ({}));
      if (matched.ok && result.visionModelExecuted) {
        analysis = `분석 요청 ${result.requestId}. 대응 후보 ${(result.proposals || []).length}건은 제안입니다. 공개하지 않습니다.`;
      } else {
        analysis = result.reason || result.detail || analysis;
      }
    }
    onNotice(`초안만 저장했습니다. ${analysis}`);
  }

  async function saveBatch() {
    if (!apiBase.trim() || !token) {
      onNotice("미리보기에는 저장 API가 연결되어 있지 않습니다. 일괄 등록은 서버에 올리지 않았습니다.");
      return;
    }
    const products = batch.split("\n").map((line) => line.trim()).filter(Boolean).map((line) => {
      const [skuLine, ...name] = line.split(/\s+/);
      return { sku: skuLine, title: name.join(" ") };
    });
    const response = await fetch(`${apiBase.replace(/\/$/, "")}/api/studio/batches`, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
      body: JSON.stringify({ products }),
    });
    const payload = await response.json().catch(() => ({}));
    onNotice(response.ok ? `초안 ${payload.ids.length}건을 저장했습니다. 공개하지 않습니다.` : payload.detail || "일괄 등록을 저장하지 못했습니다.");
  }

  return (
    <form className="studio" onSubmit={save}>
      <p>ARKAON PRODUCT STUDIO</p>
      <p>라이선스 미확정 · 공개 판매 차단</p>
      <p>상품 분석은 건강 확인과 별도입니다. 엔진 버전과 요청 번호가 없으면 연결로 보지 않습니다.</p>
      <p>이미지 모델을 실행하지 않으면 사진 분석 완료로 보지 않습니다.</p>
      <p>소재와 원산지는 직원이 확인합니다. 배치 제안은 공개 홈페이지를 바꾸지 않습니다.</p>
      <p>상품명과 사진의 유형이 다르면 자동 매칭과 자동 배치를 멈춥니다.</p>
      <button type="button" onClick={async () => {
        if (!apiBase.trim() || !token) {
          onNotice("상품 분석 API에 연결하지 못했습니다. 건강 확인만으로는 연결로 보지 않습니다.");
          return;
        }
        const response = await fetch(`${apiBase.replace(/\/$/, "")}/api/arkaon/commerce/verify`, {
          method: "POST",
          headers: { Authorization: `Bearer ${token}` },
        });
        const payload = await response.json().catch(() => ({}));
        onNotice(payload.reason || "상품 분석 응답이 없습니다.", payload.connected ? "허용" : "거부");
      }}>상품 분석 연결 확인</button>
      <button type="button" onClick={async () => {
        if (!apiBase.trim() || !token) {
          onNotice("이미지 모델이 꺼져 있으면 분석 완료로 기록하지 않습니다. 수동 등록은 유지됩니다.");
          return;
        }
        onNotice("상품 등록 초안을 저장하면 서버에서 인덱스와 비교합니다. 이 버튼만으로는 사진을 올리지 않습니다.");
      }}>인덱스 비교</button>
      <p>합성 이미지 시험만으로는 실제 의류 편집을 완료로 보지 않습니다.</p>
      <fieldset>
        <legend>등록 방식</legend>
        <label><input type="radio" name="registration" checked={registrationMode === "A"} onChange={() => setRegistrationMode("A")} />오리지널 대응 상품</label>
        <label><input type="radio" name="registration" checked={registrationMode === "B"} onChange={() => setRegistrationMode("B")} />자동 분석 등록</label>
        <label><input type="radio" name="registration" checked={registrationMode === "C"} onChange={() => setRegistrationMode("C")} />국내 독자 상품</label>
      </fieldset>
      <label>미국 오리지널 상품<input value={usHandle} onChange={(event) => setUsHandle(event.target.value)} placeholder="상품 주소 이름" /></label>
      <p>촬영 항목 확인 {ready}/7</p>
      <div className="studio-shots">
        {SHOTS.map(([role, label]) => (
          <label key={role}>
            {label} {files[role] ? "선택" : "미확인"}
            <input type="file" accept="image/jpeg,image/png,image/webp" capture="environment" onChange={(event) => setFiles((current) => ({ ...current, [role]: event.target.files?.[0] }))} />
          </label>
        ))}
      </div>
      {missing.length ? <p>누락된 촬영: {missing.join(", ")}</p> : null}
      <label>여러 장 선택<input type="file" accept="image/*" multiple onChange={() => onNotice("여러 장을 골라도 촬영 구분이 없으면 저장하지 않습니다.")} /></label>
      <label>상품명<input value={title} onChange={(event) => setTitle(event.target.value)} /></label>
      <label>국내 상품 식별번호<input value={sku} onChange={(event) => setSku(event.target.value)} placeholder="KR-" /></label>
      <label>색상<input value={color} onChange={(event) => setColor(event.target.value)} /></label>
      <label>소재<input value={material} onChange={(event) => setMaterial(event.target.value)} /></label>
      <fieldset>
        <legend>상품 카테고리</legend>
        <label><input type="radio" name="category" checked={categoryMode === "auto"} onChange={() => setCategoryMode("auto")} />아르카온 자동 분류</label>
        <label><input type="radio" name="category" checked={categoryMode === "operator"} onChange={() => setCategoryMode("operator")} />운영자 직접 지정</label>
      </fieldset>
      <label>일괄 등록<textarea value={batch} onChange={(event) => setBatch(event.target.value)} placeholder="한 줄에 식별번호와 상품명" /></label>
      <button type="button" onClick={saveBatch}>일괄 초안 저장</button>
      <div className="studio-compare">
        <p>변경 전 · 미국 오리지널</p>
        <p>변경 후 · 국내 초안은 공개되지 않습니다</p>
      </div>
      <p>PC와 모바일 미리보기는 승인 전에는 공개 페이지를 바꾸지 않습니다.</p>
      <button type="submit">상품 등록 초안</button>
    </form>
  );
}
