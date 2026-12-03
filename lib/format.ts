export function formatUsd(value: number) {
  return `US$ ${value.toFixed(2)}`;
}

export function formatKrw(usd: number, rate: number) {
  return `${Math.round(usd * rate).toLocaleString("ko-KR")}원`;
}

export function usStockLabel(value: "in_stock" | "sold_out" | "unknown") {
  if (value === "in_stock") return "미국 본사 판매 중";
  if (value === "sold_out") return "미국 본사 품절";
  return "미국 본사 재고 미확인";
}
