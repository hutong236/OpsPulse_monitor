import type { Grant } from "../stores/session";

export type ScopeDirectoryEntry = {
  id: string;
  name: string;
  code: string;
};

export type ScopeChoice = {
  id: string;
  code: string;
  name: string;
  /** 下拉显示文本：默认名称；同名附加唯一代码；名称缺失回退代码 */
  label: string;
};

/** 目录未随会话返回（旧响应/降级）时的提示文案 */
export const SCOPE_DIRECTORY_MISSING_HINT = "范围信息不可用，请刷新后重试";

function displayBase(scope: ScopeDirectoryEntry): string {
  const name = scope.name.trim();
  return name === "" ? scope.code : name;
}

/**
 * 给目录标注显示文本。同名（按显示基名统计）附加唯一代码以区分，
 * 如"订单系统（order-prod）""订单系统（order-test）"；名称为空显示代码。
 */
export function annotateScopes(directory: readonly ScopeDirectoryEntry[] | undefined): ScopeChoice[] {
  const scopes = directory ?? [];
  const counts = new Map<string, number>();
  for (const scope of scopes) {
    const base = displayBase(scope);
    counts.set(base, (counts.get(base) ?? 0) + 1);
  }
  return scopes.map((scope) => {
    const base = displayBase(scope);
    const ambiguous = (counts.get(base) ?? 0) > 1;
    return {
      id: scope.id,
      code: scope.code,
      name: scope.name,
      label: ambiguous ? `${base}（${scope.code}）` : base,
    };
  });
}

/**
 * 按权限成对筛出授权 scope，再关联目录名称。目录只提供显示信息，
 * 授权仍以 grants 为准；目录缺失时返回空数组，由调用方提示。
 */
export function scopeChoicesFor(
  grants: readonly Grant[],
  directory: readonly ScopeDirectoryEntry[] | undefined,
  permissions: readonly string[],
): ScopeChoice[] {
  const allowed = new Set(
    grants.filter((grant) => permissions.includes(grant.permission)).map((grant) => grant.scope),
  );
  return annotateScopes(directory).filter((choice) => allowed.has(choice.id));
}

/** 全目录标注（管理视图用）：按 id 关联名称，未命中返回 null */
export function scopeLabelById(
  directory: readonly ScopeDirectoryEntry[] | undefined,
  scopeId: string,
): string | null {
  const hit = annotateScopes(directory).find((choice) => choice.id === scopeId);
  return hit ? hit.label : null;
}
