"use client";

import React from "react";

const ORDER_STATUS_MAP: Record<string, { label: string; cls: string }> = {
  paid: { label: "已支付", cls: "bg-slate-100 text-slate-700" },
  pending_shipment: { label: "待发货", cls: "bg-amber-50 text-amber-800 border border-amber-200" },
  shipped: { label: "已发货", cls: "bg-sky-50 text-sky-800 border border-sky-200" },
  delivered: { label: "已签收", cls: "bg-emerald-50 text-emerald-800 border border-emerald-200" },
  cancelled: { label: "已取消", cls: "bg-slate-100 text-slate-500" },
  after_sales: { label: "售后中", cls: "bg-rose-50 text-rose-700 border border-rose-200" },
};

const LOGISTICS_STATUS_MAP: Record<string, { label: string; cls: string }> = {
  not_shipped: { label: "未揽收", cls: "bg-slate-100 text-slate-700" },
  in_transit: { label: "在途运输", cls: "bg-sky-50 text-sky-800" },
  out_for_delivery: { label: "派送中", cls: "bg-teal-50 text-teal-800" },
  delivered: { label: "已签收", cls: "bg-emerald-50 text-emerald-800" },
  customs_hold: { label: "清关滞留", cls: "bg-amber-50 text-amber-800 border border-amber-200" },
  exception: { label: "承运异常", cls: "bg-rose-50 text-rose-700 border border-rose-200" },
  lost: { label: "确认丢件", cls: "bg-red-50 text-red-700 border border-red-200" },
};

const RISK_MAP: Record<string, { label: string; cls: string }> = {
  none: { label: "正常", cls: "bg-slate-100 text-slate-600" },
  low: { label: "低风险", cls: "bg-emerald-50 text-emerald-700 border border-emerald-200" },
  medium: { label: "中风险", cls: "bg-amber-50 text-amber-800 border border-amber-200" },
  high: { label: "高风险", cls: "bg-red-50 text-red-700 border border-red-200" },
};

const RESHIP_STATUS_MAP: Record<string, { label: string; cls: string }> = {
  pending: { label: "待审批", cls: "bg-amber-50 text-amber-800 border border-amber-200" },
  approved: { label: "已批准", cls: "bg-emerald-50 text-emerald-800 border border-emerald-200" },
  rejected: { label: "已驳回", cls: "bg-slate-100 text-slate-600 border border-slate-200" },
};

const STEP_STATUS_MAP: Record<string, { label: string; cls: string }> = {
  completed: { label: "已完成", cls: "bg-emerald-50 text-emerald-700" },
  success: { label: "成功", cls: "bg-emerald-50 text-emerald-700" },
  skipped: { label: "已拦截", cls: "bg-amber-50 text-amber-800" },
  blocked: { label: "已拦截", cls: "bg-amber-50 text-amber-800" },
  failed: { label: "失败", cls: "bg-red-50 text-red-700" },
  running: { label: "处理中", cls: "bg-teal-50 text-teal-800" },
};

const CHANNEL_LABEL_MAP: Record<string, string> = {
  Tmall: "天猫",
  JD: "京东",
  Amazon: "亚马逊",
  TikTok: "抖音海外",
  Shopify: "独立站",
};

const ACTOR_LABEL_MAP: Record<string, string> = {
  after_sales_agent: "智能售后助手",
  op_lin: "客服运营（林）",
  op_zhou: "客服运营（周）",
  mgr_chen: "审批主管（陈）",
  mcp_client: "外部工具接入",
};

export function formatChannel(channel: string | null | undefined): string {
  if (!channel) return "未知渠道";
  return CHANNEL_LABEL_MAP[channel] || channel;
}

export function formatActorName(actorId: string | null | undefined): string {
  if (!actorId) return "—";
  if (ACTOR_LABEL_MAP[actorId]) return ACTOR_LABEL_MAP[actorId];
  if (actorId.startsWith("mcp:")) return "外部工具接入";
  if (actorId.startsWith("op_")) return "客服运营";
  if (actorId.startsWith("mgr_")) return "审批主管";
  return actorId;
}

export function formatRiskLabel(risk: string | null | undefined): string {
  if (!risk) return "—";
  return RISK_MAP[risk]?.label || risk;
}

export function StatusPill({
  kind,
  value,
}: {
  kind: "order" | "logistics" | "risk" | "reship" | "step";
  value: string | null | undefined;
}) {
  if (!value) {
    return (
      <span className="inline-flex items-center rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-500">
        —
      </span>
    );
  }
  const map =
    kind === "order"
      ? ORDER_STATUS_MAP
      : kind === "logistics"
      ? LOGISTICS_STATUS_MAP
      : kind === "risk"
      ? RISK_MAP
      : kind === "reship"
      ? RESHIP_STATUS_MAP
      : STEP_STATUS_MAP;

  const entry = map[value] || { label: value, cls: "bg-slate-100 text-slate-700" };
  return (
    <span className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium ${entry.cls}`}>
      {entry.label}
    </span>
  );
}

export function formatTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
}
