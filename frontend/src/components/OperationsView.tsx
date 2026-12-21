"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  Check,
  CheckCircle2,
  Package,
  RefreshCw,
  Search,
  ShieldAlert,
  Truck,
  X,
} from "lucide-react";

import { useRole } from "@/components/RoleContext";
import {
  StatusPill,
  formatActorName,
  formatChannel,
  formatTime,
} from "@/components/StatusBadges";
import {
  approveReshipRequest,
  createReshipRequest,
  fetchOrderDetail,
  fetchOrders,
  fetchReshipRequests,
  rejectReshipRequest,
} from "@/lib/api";
import type { OrderDetail, OrderSummary, ReshipRequestDetail } from "@/types/orderpilot";

const CHANNEL_OPTIONS = [
  { value: "", label: "全部渠道" },
  { value: "Tmall", label: "天猫" },
  { value: "JD", label: "京东" },
  { value: "Amazon", label: "亚马逊" },
  { value: "TikTok", label: "抖音海外" },
  { value: "Shopify", label: "独立站" },
];

export function OperationsView() {
  const { actor, setRole } = useRole();
  const [activeTab, setActiveTab] = useState<"approvals" | "orders">("approvals");

  const [reshipStatus, setReshipStatus] = useState<string>("");
  const [reships, setReships] = useState<ReshipRequestDetail[]>([]);
  const [reshipLoading, setReshipLoading] = useState(true);
  const [commentMap, setCommentMap] = useState<Record<number, string>>({});
  const [actingId, setActingId] = useState<number | null>(null);

  const [orders, setOrders] = useState<OrderSummary[]>([]);
  const [ordersLoading, setOrdersLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [channel, setChannel] = useState("");
  const [exceptionOnly, setExceptionOnly] = useState(false);

  const [selectedOrderNo, setSelectedOrderNo] = useState<string | null>(null);
  const [orderDetail, setOrderDetail] = useState<OrderDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [manualReason, setManualReason] = useState("");
  const [submittingReship, setSubmittingReship] = useState(false);

  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  const loadReships = useCallback(async () => {
    setReshipLoading(true);
    try {
      const data = await fetchReshipRequests({ status: reshipStatus || undefined });
      setReships(data.items);
      setErrorMsg(null);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "加载审批队列失败");
    } finally {
      setReshipLoading(false);
    }
  }, [reshipStatus]);

  const loadOrders = useCallback(async () => {
    setOrdersLoading(true);
    try {
      const data = await fetchOrders({
        channel: channel || undefined,
        exception_only: exceptionOnly,
        search: search.trim() || undefined,
        limit: 50,
      });
      setOrders(data.items);
      setErrorMsg(null);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "加载订单列表失败");
    } finally {
      setOrdersLoading(false);
    }
  }, [channel, exceptionOnly, search]);

  useEffect(() => {
    void loadReships();
  }, [loadReships]);

  useEffect(() => {
    void loadOrders();
  }, [loadOrders]);

  const openOrderDetail = async (orderNo: string) => {
    setSelectedOrderNo(orderNo);
    setDetailLoading(true);
    setManualReason("");
    try {
      const detail = await fetchOrderDetail(orderNo);
      setOrderDetail(detail);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "加载订单详情失败");
    } finally {
      setDetailLoading(false);
    }
  };

  const handleDecision = async (reqId: number, action: "approve" | "reject") => {
    setActingId(reqId);
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      const comment = commentMap[reqId] || "";
      const updated =
        action === "approve"
          ? await approveReshipRequest(reqId, comment, actor)
          : await rejectReshipRequest(reqId, comment, actor);
      setSuccessMsg(
        `申请单 ${updated.request_no} 已${action === "approve" ? "批准" : "驳回"}（处理人：${formatActorName(updated.approver)}）`
      );
      await Promise.all([loadReships(), loadOrders()]);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "审批操作失败");
    } finally {
      setActingId(null);
    }
  };

  const handleCreateManualReship = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!orderDetail || !manualReason.trim()) return;
    setSubmittingReship(true);
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      const created = await createReshipRequest(
        { order_no: orderDetail.order_no, reason: manualReason.trim() },
        actor
      );
      setSuccessMsg(`已提交补发申请 ${created.request_no}，等待审批主管确认`);
      setManualReason("");
      await Promise.all([openOrderDetail(orderDetail.order_no), loadReships(), loadOrders()]);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "创建补发申请失败");
    } finally {
      setSubmittingReship(false);
    }
  };

  const pendingCount = reships.filter((r) => r.status === "pending").length;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-900">审批与订单</h1>
          <p className="text-sm text-slate-500 mt-0.5">
            集中处理待审批补发申请，快速筛选与查看异常订单详情
          </p>
        </div>

        <div className="inline-flex rounded-lg border border-slate-200 bg-white p-1">
          <button
            type="button"
            onClick={() => setActiveTab("approvals")}
            className={`rounded-md px-3.5 py-1.5 text-sm font-medium transition ${
              activeTab === "approvals"
                ? "bg-brand text-white"
                : "text-slate-600 hover:text-slate-900"
            }`}
          >
            补发审批 {pendingCount > 0 ? `(${pendingCount})` : ""}
          </button>
          <button
            type="button"
            onClick={() => setActiveTab("orders")}
            className={`rounded-md px-3.5 py-1.5 text-sm font-medium transition ${
              activeTab === "orders"
                ? "bg-brand text-white"
                : "text-slate-600 hover:text-slate-900"
            }`}
          >
            全部订单
          </button>
        </div>
      </div>

      {errorMsg && (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 flex items-center justify-between gap-2 text-sm text-red-700">
          <div className="flex items-center gap-2">
            <AlertCircle className="h-4 w-4 shrink-0" />
            <span>{errorMsg}</span>
          </div>
          <button type="button" onClick={() => setErrorMsg(null)} className="text-red-500 hover:text-red-700">
            <X className="h-4 w-4" />
          </button>
        </div>
      )}

      {successMsg && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 flex items-center justify-between gap-2 text-sm text-emerald-800">
          <div className="flex items-center gap-2">
            <CheckCircle2 className="h-4 w-4 shrink-0" />
            <span>{successMsg}</span>
          </div>
          <button type="button" onClick={() => setSuccessMsg(null)} className="text-emerald-600">
            <X className="h-4 w-4" />
          </button>
        </div>
      )}

      {activeTab === "approvals" && (
        <div className="space-y-4">
          {actor.role !== "approver" && (
            <div className="rounded-xl border border-amber-200 bg-amber-50/70 px-4 py-3 flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-2 text-xs text-amber-900">
                <ShieldAlert className="h-4 w-4 shrink-0 text-amber-700" />
                <span>当前为「客服运营」身份，仅可提交补发申请；审批操作需切换为「审批主管」。</span>
              </div>
              <button
                type="button"
                onClick={() => setRole("approver")}
                className="rounded-lg border border-amber-300 bg-white px-3 py-1 text-xs font-medium text-amber-900 hover:bg-amber-50"
              >
                切换为审批主管
              </button>
            </div>
          )}

          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-1.5">
              {[
                { key: "", label: "全部" },
                { key: "pending", label: "待审批" },
                { key: "approved", label: "已批准" },
                { key: "rejected", label: "已驳回" },
              ].map((item) => (
                <button
                  key={item.key}
                  type="button"
                  onClick={() => setReshipStatus(item.key)}
                  className={`rounded-lg px-3 py-1.5 text-xs font-medium border transition ${
                    reshipStatus === item.key
                      ? "border-brand bg-brand-soft text-brand"
                      : "border-slate-200 bg-white text-slate-600 hover:bg-slate-50"
                  }`}
                >
                  {item.label}
                </button>
              ))}
            </div>
            <button
              type="button"
              onClick={() => void loadReships()}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs text-slate-600 hover:bg-slate-50"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              刷新
            </button>
          </div>

          {reshipLoading ? (
            <div className="rounded-xl border border-slate-200 bg-white p-10 text-center text-sm text-slate-400">
              正在加载补发申请…
            </div>
          ) : reships.length === 0 ? (
            <div className="rounded-xl border border-slate-200 bg-white p-12 text-center text-sm text-slate-400">
              当前暂无补发申请记录
            </div>
          ) : (
            <div className="space-y-3">
              {reships.map((req) => (
                <div
                  key={req.id}
                  className="rounded-xl border border-slate-200 bg-white p-5 space-y-3"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-semibold text-slate-900">
                        {req.request_no}
                      </span>
                      <button
                        type="button"
                        onClick={() => void openOrderDetail(req.order_no)}
                        className="text-xs font-medium text-brand hover:underline"
                      >
                        订单 {req.order_no}
                      </button>
                      <StatusPill kind="reship" value={req.status} />
                      <StatusPill kind="risk" value={req.risk_level} />
                      {req.order_channel && (
                        <span className="rounded bg-slate-100 px-2 py-0.5 text-xs text-slate-600">
                          {formatChannel(req.order_channel)} · {req.order_amount} {req.order_currency}
                        </span>
                      )}
                    </div>
                    <div className="text-xs text-slate-400">
                      发起：{formatActorName(req.requested_by)} · {formatTime(req.created_at)}
                    </div>
                  </div>

                  <p className="text-sm text-slate-700 leading-6">{req.reason}</p>

                  {req.status === "pending" ? (
                    <div className="pt-3 border-t border-slate-100 flex flex-col sm:flex-row items-stretch sm:items-center gap-2.5">
                      <input
                        type="text"
                        value={commentMap[req.id] || ""}
                        onChange={(e) =>
                          setCommentMap((prev) => ({ ...prev, [req.id]: e.target.value }))
                        }
                        placeholder="填写审批意见（选填）"
                        className="flex-1 rounded-lg border border-slate-200 bg-slate-50/50 px-3 py-2 text-xs text-slate-900 focus:border-brand focus:bg-white focus:outline-none"
                      />
                      <div className="flex items-center gap-2">
                        <button
                          type="button"
                          disabled={actingId === req.id}
                          onClick={() => void handleDecision(req.id, "approve")}
                          className="inline-flex items-center gap-1 rounded-lg bg-brand px-3.5 py-2 text-xs font-medium text-white hover:bg-brand-hover disabled:opacity-50"
                        >
                          <Check className="h-3.5 w-3.5" />
                          批准补发
                        </button>
                        <button
                          type="button"
                          disabled={actingId === req.id}
                          onClick={() => void handleDecision(req.id, "reject")}
                          className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
                        >
                          <X className="h-3.5 w-3.5" />
                          驳回
                        </button>
                      </div>
                    </div>
                  ) : (
                    <div className="pt-2 border-t border-slate-100 text-xs text-slate-500 flex flex-wrap justify-between gap-2">
                      <span>审批意见：{req.approval_comment || "无"}</span>
                      <span>
                        审批人：{formatActorName(req.approver)} · {formatTime(req.approved_at)}
                      </span>
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {activeTab === "orders" && (
        <div className="space-y-4">
          <div className="rounded-xl border border-slate-200 bg-white p-4 flex flex-wrap items-center gap-3">
            <div className="relative flex-1 min-w-[200px]">
              <Search className="h-4 w-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="搜索订单号或商品名称…"
                className="w-full rounded-lg border border-slate-200 bg-slate-50/50 pl-9 pr-3 py-2 text-xs text-slate-900 focus:border-brand focus:bg-white focus:outline-none"
              />
            </div>

            <select
              value={channel}
              onChange={(e) => setChannel(e.target.value)}
              className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs text-slate-700 focus:border-brand focus:outline-none"
            >
              {CHANNEL_OPTIONS.map((c) => (
                <option key={c.value || "all"} value={c.value}>
                  {c.label}
                </option>
              ))}
            </select>

            <label className="inline-flex items-center gap-2 text-xs text-slate-700 cursor-pointer">
              <input
                type="checkbox"
                checked={exceptionOnly}
                onChange={(e) => setExceptionOnly(e.target.checked)}
                className="rounded border-slate-300 text-brand focus:ring-brand"
              />
              仅看异常订单
            </label>

            <button
              type="button"
              onClick={() => void loadOrders()}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-3 py-2 text-xs text-slate-600 hover:bg-slate-50"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              刷新
            </button>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white overflow-hidden">
            {ordersLoading ? (
              <div className="p-10 text-center text-sm text-slate-400">正在加载订单…</div>
            ) : orders.length === 0 ? (
              <div className="p-12 text-center text-sm text-slate-400">未找到匹配的订单</div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left border-collapse">
                  <thead>
                    <tr className="border-b border-slate-100 bg-slate-50/60 text-xs font-medium text-slate-500">
                      <th className="py-3 px-4">订单号</th>
                      <th className="py-3 px-4">销售渠道 / 地区</th>
                      <th className="py-3 px-4">商品</th>
                      <th className="py-3 px-4">金额</th>
                      <th className="py-3 px-4">订单状态</th>
                      <th className="py-3 px-4">物流状态</th>
                      <th className="py-3 px-4">风险判断</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 text-xs">
                    {orders.map((order) => (
                      <tr
                        key={order.order_no}
                        onClick={() => void openOrderDetail(order.order_no)}
                        className="hover:bg-slate-50/80 cursor-pointer transition"
                      >
                        <td className="py-3 px-4 font-medium text-brand">{order.order_no}</td>
                        <td className="py-3 px-4 text-slate-600">
                          {formatChannel(order.channel)} · {order.shipping_region}
                        </td>
                        <td className="py-3 px-4 text-slate-800 max-w-[220px] truncate">
                          {order.primary_product}
                          {order.item_count > 1 ? ` 等 ${order.item_count} 件` : ""}
                        </td>
                        <td className="py-3 px-4 text-slate-800">
                          {order.total_amount} {order.currency}
                        </td>
                        <td className="py-3 px-4">
                          <StatusPill kind="order" value={order.status} />
                        </td>
                        <td className="py-3 px-4">
                          <StatusPill kind="logistics" value={order.logistics_status} />
                        </td>
                        <td className="py-3 px-4">
                          <div className="flex items-center gap-1.5">
                            <StatusPill kind="risk" value={order.risk_level} />
                            {order.has_active_reship && (
                              <span className="rounded bg-amber-50 border border-amber-200 px-1.5 py-0.5 text-[11px] text-amber-800">
                                已有补发单
                              </span>
                            )}
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}

      {/* 右侧订单详情抽屉 */}
      {selectedOrderNo && (
        <div className="fixed inset-0 z-50 bg-slate-900/25 flex justify-end">
          <div className="w-full max-w-lg bg-white h-full shadow-xl border-l border-slate-200 flex flex-col">
            <div className="px-6 py-4 border-b border-slate-100 flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Package className="h-4 w-4 text-brand" />
                <span className="text-sm font-semibold text-slate-900">
                  订单详情 · {selectedOrderNo}
                </span>
              </div>
              <button
                type="button"
                onClick={() => {
                  setSelectedOrderNo(null);
                  setOrderDetail(null);
                }}
                className="text-slate-400 hover:text-slate-700"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <div className="flex-1 overflow-y-auto p-6 space-y-5">
              {detailLoading || !orderDetail ? (
                <div className="py-12 text-center text-sm text-slate-400">正在加载订单详情…</div>
              ) : (
                <>
                  <div
                    className={`rounded-xl border p-4 space-y-1.5 ${
                      orderDetail.exception.is_exception
                        ? "border-amber-200 bg-amber-50/70"
                        : "border-slate-200 bg-slate-50/60"
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-semibold text-slate-900">
                        状态判断：{orderDetail.exception.exception_label}
                      </span>
                      <StatusPill kind="risk" value={orderDetail.exception.risk_level} />
                    </div>
                    <p className="text-xs text-slate-700 leading-5">
                      {orderDetail.exception.reason}
                    </p>
                    <p className="text-xs text-slate-500">
                      建议：{orderDetail.exception.suggested_action}
                    </p>
                  </div>

                  <div className="grid grid-cols-2 gap-3 text-xs">
                    <div className="rounded-lg border border-slate-200 p-3 space-y-1">
                      <div className="text-slate-400">销售渠道与地区</div>
                      <div className="font-medium text-slate-900">
                        {formatChannel(orderDetail.channel)} · {orderDetail.shipping_region}
                      </div>
                      <div className="text-slate-500">收货客户：{orderDetail.customer_name}</div>
                    </div>
                    <div className="rounded-lg border border-slate-200 p-3 space-y-1">
                      <div className="text-slate-400">订单金额与状态</div>
                      <div className="font-semibold text-slate-900">
                        {orderDetail.total_amount} {orderDetail.currency}
                      </div>
                      <div>
                        <StatusPill kind="order" value={orderDetail.status} />
                      </div>
                    </div>
                  </div>

                  {orderDetail.logistics && (
                    <div className="rounded-lg border border-slate-200 p-4 space-y-2 text-xs">
                      <div className="flex items-center justify-between">
                        <span className="font-medium text-slate-900 flex items-center gap-1.5">
                          <Truck className="h-3.5 w-3.5 text-brand" />
                          物流信息（{orderDetail.logistics.carrier}）
                        </span>
                        <StatusPill kind="logistics" value={orderDetail.logistics.status} />
                      </div>
                      <div className="text-slate-600">
                        快递单号：{orderDetail.logistics.tracking_no || "暂未出库"}
                      </div>
                      <div className="text-slate-600">
                        最新进展：{orderDetail.logistics.last_location || "—"} ·{" "}
                        {orderDetail.logistics.last_event || "—"}
                      </div>
                      <div className="text-slate-400">
                        更新时间：{formatTime(orderDetail.logistics.last_updated_at)}
                      </div>
                    </div>
                  )}

                  <div className="space-y-2">
                    <div className="text-xs font-medium text-slate-500">购买商品</div>
                    <div className="rounded-lg border border-slate-200 divide-y divide-slate-100">
                      {orderDetail.items.map((item) => (
                        <div key={item.id} className="p-3 flex items-center justify-between text-xs">
                          <div className="font-medium text-slate-900">{item.product_name}</div>
                          <div className="text-slate-700">
                            {item.unit_price} × {item.quantity}
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>

                  <div className="space-y-2">
                    <div className="text-xs font-medium text-slate-500">
                      补发记录（{orderDetail.reship_requests.length}）
                    </div>
                    {orderDetail.reship_requests.length === 0 ? (
                      <div className="text-xs text-slate-400">暂无补发记录</div>
                    ) : (
                      <div className="space-y-2">
                        {orderDetail.reship_requests.map((r) => (
                          <div key={r.id} className="rounded-lg border border-slate-200 p-3 text-xs space-y-1">
                            <div className="flex items-center justify-between">
                              <span className="font-medium text-slate-900">{r.request_no}</span>
                              <StatusPill kind="reship" value={r.status} />
                            </div>
                            <div className="text-slate-600">{r.reason}</div>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>

                  <form onSubmit={handleCreateManualReship} className="pt-3 border-t border-slate-100 space-y-2.5">
                    <div className="text-xs font-medium text-slate-900">提交补发申请</div>
                    <textarea
                      rows={2}
                      value={manualReason}
                      onChange={(e) => setManualReason(e.target.value)}
                      placeholder="请简述需要补发的原因（至少 4 个字）"
                      className="w-full rounded-lg border border-slate-200 bg-slate-50/50 p-2.5 text-xs text-slate-900 focus:border-brand focus:bg-white focus:outline-none"
                    />
                    <button
                      type="submit"
                      disabled={submittingReship || manualReason.trim().length < 4}
                      className="w-full rounded-lg bg-brand py-2 text-xs font-medium text-white hover:bg-brand-hover disabled:opacity-40"
                    >
                      {submittingReship ? "提交中..." : "提交给主管审批"}
                    </button>
                  </form>
                </>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
