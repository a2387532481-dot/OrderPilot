"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  AlertCircle,
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  ClipboardList,
  Package,
  RefreshCw,
} from "lucide-react";

import { formatChannel } from "@/components/StatusBadges";
import { fetchDashboardMetrics } from "@/lib/api";
import type { DashboardMetrics } from "@/types/orderpilot";

export function DashboardView() {
  const [metrics, setMetrics] = useState<DashboardMetrics | null>(null);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const loadMetrics = useCallback(async () => {
    setLoading(true);
    try {
      const m = await fetchDashboardMetrics();
      setMetrics(m);
      setErrorMsg(null);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "加载运营数据失败");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadMetrics();
  }, [loadMetrics]);

  const maxExcCount = Math.max(
    1,
    ...(metrics?.exception_breakdown.map((e) => e.count) || [1])
  );

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-900">运营概览</h1>
          <p className="text-sm text-slate-500 mt-0.5">
            一目了然掌握全渠道订单履约状态、异常分布与补发审批进展
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Link
            href="/maintenance"
            className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs text-slate-600 hover:bg-slate-50"
          >
            系统运行日志
            <ArrowRight className="h-3.5 w-3.5" />
          </Link>
          <button
            type="button"
            onClick={() => void loadMetrics()}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            刷新
          </button>
        </div>
      </div>

      {errorMsg && (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 flex items-center justify-between text-sm text-red-700">
          <div className="flex items-center gap-2">
            <AlertCircle className="h-4 w-4 shrink-0" />
            <span>{errorMsg}</span>
          </div>
          <button
            type="button"
            onClick={() => void loadMetrics()}
            className="rounded-lg bg-white border border-red-200 px-3 py-1 text-xs"
          >
            重试
          </button>
        </div>
      )}

      {/* 4 张纯业务核心指标卡 */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="rounded-xl border border-slate-200 bg-white p-5">
          <div className="flex items-center justify-between text-xs text-slate-500">
            <span>当前订单总数</span>
            <Package className="h-4 w-4 text-slate-400" />
          </div>
          <div className="mt-2 text-2xl font-semibold text-slate-900">
            {metrics ? metrics.total_orders : "—"}
          </div>
          <div className="mt-1 text-xs text-slate-400">
            {metrics ? `覆盖 ${metrics.channel_breakdown.length} 个销售渠道` : "加载中…"}
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5">
          <div className="flex items-center justify-between text-xs text-slate-500">
            <span>需跟进异常单</span>
            <AlertTriangle className="h-4 w-4 text-amber-600" />
          </div>
          <div className="mt-2 text-2xl font-semibold text-amber-700">
            {metrics ? metrics.exception_orders : "—"}
          </div>
          <div className="mt-1 text-xs text-slate-400">
            异常占比{" "}
            {metrics && metrics.total_orders > 0
              ? `${Math.round((metrics.exception_orders / metrics.total_orders) * 100)}%`
              : "—"}
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5">
          <div className="flex items-center justify-between text-xs text-slate-500">
            <span>待主管审批</span>
            <ClipboardList className="h-4 w-4 text-brand" />
          </div>
          <div className="mt-2 text-2xl font-semibold text-slate-900">
            {metrics ? metrics.pending_approvals : "—"}
          </div>
          <div className="mt-1 text-xs text-slate-400">
            已批准 {metrics?.approved_reships ?? 0} · 已驳回 {metrics?.rejected_reships ?? 0}
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5">
          <div className="flex items-center justify-between text-xs text-slate-500">
            <span>智能核查成功率</span>
            <CheckCircle2 className="h-4 w-4 text-emerald-600" />
          </div>
          <div className="mt-2 text-2xl font-semibold text-emerald-700">
            {metrics ? `${metrics.agent_metrics.success_rate}%` : "—"}
          </div>
          <div className="mt-1 text-xs text-slate-400">
            已协助核查 {metrics?.agent_metrics.total_tasks ?? 0} 次业务请求
          </div>
        </div>
      </div>

      {/* 业务分布双栏 */}
      {loading && !metrics ? (
        <div className="rounded-xl border border-slate-200 bg-white p-10 text-center text-sm text-slate-400">
          正在加载运营统计…
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <section className="rounded-xl border border-slate-200 bg-white p-5 space-y-4">
            <h2 className="text-sm font-semibold text-slate-900">异常原因分布</h2>
            <div className="space-y-3.5">
              {metrics?.exception_breakdown.map((item) => {
                const widthPct = Math.round((item.count / maxExcCount) * 100);
                return (
                  <div key={item.exception_type} className="space-y-1.5">
                    <div className="flex items-center justify-between text-xs">
                      <span className="text-slate-700">{item.label}</span>
                      <span className="font-medium text-slate-600">{item.count} 笔</span>
                    </div>
                    <div className="h-2 rounded-full bg-slate-100 overflow-hidden">
                      <div
                        className="h-full rounded-full bg-brand transition-all"
                        style={{ width: `${widthPct}%` }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          </section>

          <section className="rounded-xl border border-slate-200 bg-white p-5 space-y-4">
            <h2 className="text-sm font-semibold text-slate-900">各销售渠道异常占比</h2>
            <div className="space-y-3.5">
              {metrics?.channel_breakdown.map((ch) => {
                const rate =
                  ch.total_orders > 0
                    ? Math.round((ch.exception_orders / ch.total_orders) * 100)
                    : 0;
                return (
                  <div key={ch.channel} className="space-y-1.5">
                    <div className="flex items-center justify-between text-xs">
                      <span className="font-medium text-slate-800">{formatChannel(ch.channel)}</span>
                      <span className="text-slate-500">
                        异常 {ch.exception_orders} / 总计 {ch.total_orders}（{rate}%）
                      </span>
                    </div>
                    <div className="h-2 rounded-full bg-slate-100 overflow-hidden">
                      <div
                        className="h-full rounded-full bg-amber-500 transition-all"
                        style={{ width: `${rate}%` }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          </section>
        </div>
      )}
    </div>
  );
}
