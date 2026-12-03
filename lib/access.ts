export type RoleId = "operator" | "regional" | "dealer" | "vendor";

export type Permission =
  | "catalog.read"
  | "sale.approve"
  | "inventory.read"
  | "inventory.write"
  | "rate.read"
  | "rate.write"
  | "org.approve"
  | "audit.read";

export type DistributionRole = {
  id: RoleId;
  code: string;
  name: string;
  holder: string;
  sees: string;
  changes: string;
  permissions: Permission[];
};

export const distributionRoles: DistributionRole[] = [
  {
    id: "operator",
    code: "OPERATOR",
    name: "통합 운영자",
    holder: "(주)아세아홀딩스",
    sees: "전체 상품, 컬렉션, 환율, 조직 승인, 감사기록",
    changes: "서버 인증 후 국내 판매 승인, 국내 재고, 적용 환율, 조직 승인",
    permissions: ["catalog.read", "sale.approve", "inventory.read", "inventory.write", "rate.read", "rate.write", "org.approve", "audit.read"],
  },
  {
    id: "regional",
    code: "REGIONAL",
    name: "지역 총판",
    holder: "승인 전 · 조직 없음",
    sees: "배정된 상품과 자기 조직의 재고, 자기 조직의 감사기록",
    changes: "서버 인증 후 자기 조직의 재고만 수정. 다른 조직의 재고와 가격은 볼 수 없음",
    permissions: ["catalog.read", "inventory.read", "inventory.write", "audit.read"],
  },
  {
    id: "dealer",
    code: "DEALER",
    name: "공식 대리점",
    holder: "승인 전 · 조직 없음",
    sees: "배정된 상품과 자기 매장의 재고",
    changes: "가격, 환율, 다른 대리점 데이터는 변경할 수 없음",
    permissions: ["catalog.read", "inventory.read"],
  },
  {
    id: "vendor",
    code: "VENDOR",
    name: "입점업체",
    holder: "승인 전 · 조직 없음",
    sees: "자기 입점 상품",
    changes: "본사 가격, 다른 입점업체 주문과 재고는 볼 수 없음",
    permissions: ["catalog.read"],
  },
];

export type MutationRequest = {
  at: string;
  role: RoleId;
  action: string;
  allowed: false;
  reason: string;
};

export function requestMutation(role: RoleId, action: string, permission: Permission): MutationRequest {
  const roleAllows = distributionRoles.find((item) => item.id === role)?.permissions.includes(permission) ?? false;
  const reason = roleAllows
    ? "서버 인증 세션이 없어 변경을 거부했습니다. 화면에서 권한이 보여도 저장되지 않습니다."
    : "이 역할에는 해당 변경 권한이 없습니다.";
  return { at: new Date().toISOString(), role, action, allowed: false, reason };
}
