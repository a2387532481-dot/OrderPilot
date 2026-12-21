"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  Activity,
  AlertCircle,
  Cpu,
  Database,
  Layers,
  Plug,
  RefreshCw,
  Terminal,
} from "lucide-react";

import { useRole } from "@/components/RoleContext";
import { StatusPill, formatTime } from "@/components/StatusBadges";
import {
  fetchAgentLogs,
  fetchAgentTasks,
  fetchDashboardMetrics,
  fetchIntegrationsStatus,
} from "@/lib/api";
import type {
  AgentLogItem,
  AgentTaskItem,
  DashboardMetrics,
  IntegrationStatusItem,
} from "@/types/orderpilot";

export function MaintenanceView() {
  const { health, healthError, refreshHealth } = useRole();
  const [activeTab, setActiveTab] = useState<"logs" | "tasks">("logs");
  const [logs, setLogs] = useState<AgentLogItem[]>([]);
  const [tasks, setTasks] = useState<AgentTaskItem[]>([]);
  const [metrics, setMetrics] = useState<DashboardMetrics | null>(null);
  const [integrations, setIntegrations] = useState<IntegrationStatusItem[]>([]);
  const [agentFilter, setAgentFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [expandedLogId, setExpandedLogId] = useState<number | null>(null);
  const [expandedTaskId, setExpandedTaskId] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [l, t, m, integ] = await Promise.all([
        fetchAgentLogs({
          agent_name: agentFilter || undefined,
          status: statusFilter || undefined,
          limit: 40,
        }),
        fetchAgentTasks({
          agent_name: agentFilter || undefined,
          limit: 40,
        }),
        fetchDashboardMetrics(),
        fetchIntegrationsStatus(),
      ]);
      setLogs(l.items);
      setTasks(t.items);
      setMetrics(m);
      setIntegrations(integ.items);
      setErrorMsg(null);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "加载系统维护数据失败");
    } finally {
      setLoading(false);
    }
  }, [agentFilter, statusFilter]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-900">系统维护与可观测台</h1>
          <p className="text-sm text-slate-500 mt-0.5">
            面向研发与运维：查看大模型引擎、业务 Skill 规则、多 Agent 任务树与 MCP 脱敏审计日志
          </p>
        </div>
        <button
          type="button"
          onClick={() => {
            void refreshHealth();
            void loadData();
          }}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          刷新状态
        </button>
      </div>

      {(errorMsg || healthError) && (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 flex items-center gap-2 text-sm text-red-700">
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span>{errorMsg || healthError}</span>
        </div>
      )}

      {/* 技术状态卡片组 */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="rounded-xl border border-slate-200 bg-white p-5 space-y-2">
          <div className="flex items-center justify-between text-xs text-slate-500">
            <span>LLM 执行引擎</span>
            <Cpu className="h-4 w-4 text-brand" />
          </div>
          <div className="text-base font-semibold text-slate-900">
            {health
              ? health.engine_mode === "real_llm"
                ? "真实大模型（OpenAI 兼容）"
                : "本地确定性兜底引擎"
              : "检测中…"}
          </div>
          <div className="font-mono text-xs text-slate-500">
            model: {health?.model_name || "—"} · mode: {health?.llm_mode || "—"}
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 space-y-2">
          <div className="flex items-center justify-between text-xs text-slate-500">
            <span>存储与协议状态</span>
            <Database className="h-4 w-4 text-slate-500" />
          </div>
          <div className="text-base font-semibold text-slate-900">
            {health?.database === "connected" ? "SQLite 已连接（WAL + 外键）" : "未连接"}
          </div>
          <div className="font-mono text-xs text-slate-500">
            总工具调用 {metrics?.agent_metrics.total_tool_calls ?? 0} 次 · 均值{" "}
            {metrics?.agent_metrics.avg_duration_ms ?? 0}ms
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 space-y-2">
          <div className="flex items-center justify-between text-xs text-slate-500">
            <span>运行时业务 Skill</span>
            <Layers className="h-4 w-4 text-brand" />
          </div>
          <div className="flex flex-wrap gap-1.5 pt-1">
            {health?.loaded_skills?.length ? (
              health.loaded_skills.map((sk) => (
                <span
                  key={sk}
                  className="rounded-md border border-slate-200 bg-slate-50 px-2 py-1 font-mono text-xs text-slate-700"
                >
                  {sk}
                </span>
              ))
            ) : (
              <span className="text-xs text-slate-400">暂无已加载 Skill</span>
            )}
          </div>
        </div>
      </div>

      {/* 外部平台接入位点与状态（飞鸽 / 抖店 / 吉客云） */}
      <section className="rounded-xl border border-slate-200 bg-white p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Plug className="h-4 w-4 text-brand" />
            <h2 className="text-sm font-semibold text-slate-900">外部平台接口接入位点（飞鸽 / 抖店 / 吉客云）</h2>
          </div>
          <span className="text-xs text-slate-400">详见 docs/integrations_guide.md</span>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-3">
          {integrations.map((item) => (
            <div key={item.key} className="rounded-lg border border-slate-200 bg-slate-50/50 p-4 space-y-2">
              <div className="flex items-center justify-between gap-2">
                <span className="text-sm font-medium text-slate-900">{item.name}</span>
                <span
                  className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${
                    item.configured
                      ? "bg-emerald-50 text-emerald-700 border border-emerald-200"
                      : "bg-slate-100 text-slate-500"
                  }`}
                >
                  {item.configured ? "已配置密钥" : "待接入"}
                </span>
              </div>
              <p className="text-xs text-slate-600 leading-5">{item.role}</p>
              <div className="text-[11px] text-slate-500">
                代码位置：<span className="font-mono text-slate-700">{item.code_location}</span>
              </div>
              <div className="flex flex-wrap gap-1 pt-0.5">
                {item.env_vars.map((envName) => (
                  <span
                    key={envName}
                    className="rounded bg-white border border-slate-200 px-1.5 py-0.5 font-mono text-[10px] text-slate-600"
                  >
                    {envName}
                  </span>
                ))}
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* 工具日志与任务树切换 */}
      <section className="rounded-xl border border-slate-200 bg-white overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-100 flex flex-wrap items-center justify-between gap-3">
          <div className="inline-flex rounded-lg border border-slate-200 bg-slate-50 p-0.5">
            <button
              type="button"
              onClick={() => setActiveTab("logs")}
              className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition ${
                activeTab === "logs" ? "bg-white text-slate-900 shadow-sm" : "text-slate-500"
              }`}
            >
              <Activity className="h-3.5 w-3.5" />
              Agent 与 MCP 工具日志
            </button>
            <button
              type="button"
              onClick={() => setActiveTab("tasks")}
              className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition ${
                activeTab === "tasks" ? "bg-white text-slate-900 shadow-sm" : "text-slate-500"
              }`}
            >
              <Terminal className="h-3.5 w-3.5" />
              多 Agent 编排任务树
            </button>
          </div>

          <div className="flex items-center gap-2">
            <select
              value={agentFilter}
              onChange={(e) => setAgentFilter(e.target.value)}
              className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700"
            >
              <option value="">全部 Agent / MCP</option>
              <option value="SupervisorAgent">SupervisorAgent</option>
              <option value="OrderAgent">OrderAgent</option>
              <option value="LogisticsAgent">LogisticsAgent</option>
              <option value="AfterSalesAgent">AfterSalesAgent</option>
              <option value="ResponseAgent">ResponseAgent</option>
              <option value="mcp_server">mcp_server</option>
            </select>

            {activeTab === "logs" && (
              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700"
              >
                <option value="">全部状态</option>
                <option value="success">成功</option>
                <option value="blocked">已拦截</option>
                <option value="failed">失败</option>
              </select>
            )}
          </div>
        </div>

        {loading ? (
          <div className="p-10 text-center text-sm text-slate-400">正在加载运行追踪记录…</div>
        ) : activeTab === "logs" ? (
          logs.length === 0 ? (
            <div className="p-10 text-center text-sm text-slate-400">暂无匹配的工具日志</div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="border-b border-slate-100 bg-slate-50/60 text-xs font-medium text-slate-500">
                    <th className="py-3 px-4">时间</th>
                    <th className="py-3 px-4">执行 Agent</th>
                    <th className="py-3 px-4">工具名称</th>
                    <th className="py-3 px-4">状态</th>
                    <th className="py-3 px-4">耗时</th>
                    <th className="py-3 px-4">摘要（点击展开 JSON）</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 text-xs">
                  {logs.map((log) => {
                    const open = expandedLogId === log.id;
                    return (
                      <React.Fragment key={log.id}>
                        <tr
                          onClick={() => setExpandedLogId(open ? null : log.id)}
                          className="hover:bg-slate-50 cursor-pointer"
                        >
                          <td className="py-3 px-4 font-mono text-slate-500 whitespace-nowrap">
                            {formatTime(log.created_at)}
                          </td>
                          <td className="py-3 px-4 font-mono font-medium text-slate-800">
                            {log.agent_name}
                          </td>
                          <td className="py-3 px-4 font-mono text-slate-700">{log.tool_name}</td>
                          <td className="py-3 px-4">
                            <StatusPill kind="step" value={log.status} />
                          </td>
                          <td className="py-3 px-4 font-mono text-slate-500">{log.duration_ms}ms</td>
                          <td className="py-3 px-4 font-mono text-slate-600 max-w-xs truncate">
                            {log.error_summary || log.output_summary || log.input_summary || "—"}
                          </td>
                        </tr>
                        {open && (
                          <tr className="bg-slate-50/70">
                            <td colSpan={6} className="px-5 py-3 space-y-2 font-mono text-[11px] text-slate-700">
                              <div>
                                <span className="text-slate-400">入参（已脱敏）：</span>
                                {log.input_summary || "无"}
                              </div>
                              <div>
                                <span className="text-slate-400">出参（已脱敏）：</span>
                                {log.output_summary || "无"}
                              </div>
                              {log.error_summary && (
                                <div className="text-rose-700">
                                  <span className="text-rose-400">错误/拦截：</span>
                                  {log.error_summary}
                                </div>
                              )}
                            </td>
                          </tr>
                        )}
                      </React.Fragment>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )
        ) : tasks.length === 0 ? (
          <div className="p-10 text-center text-sm text-slate-400">暂无编排任务记录</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="border-b border-slate-100 bg-slate-50/60 text-xs font-medium text-slate-500">
                  <th className="py-3 px-4">时间</th>
                  <th className="py-3 px-4">任务 ID</th>
                  <th className="py-3 px-4">Agent</th>
                  <th className="py-3 px-4">任务类型</th>
                  <th className="py-3 px-4">状态</th>
                  <th className="py-3 px-4">耗时</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 text-xs">
                {tasks.map((task) => {
                  const open = expandedTaskId === task.task_id;
                  return (
                    <React.Fragment key={task.task_id}>
                      <tr
                        onClick={() => setExpandedTaskId(open ? null : task.task_id)}
                        className="hover:bg-slate-50 cursor-pointer"
                      >
                        <td className="py-3 px-4 font-mono text-slate-500 whitespace-nowrap">
                          {formatTime(task.created_at)}
                        </td>
                        <td className="py-3 px-4 font-mono text-slate-700">{task.task_id}</td>
                        <td className="py-3 px-4 font-mono font-medium text-slate-800">
                          {task.agent_name}
                        </td>
                        <td className="py-3 px-4 font-mono text-slate-600">{task.task_type}</td>
                        <td className="py-3 px-4">
                          <StatusPill kind="step" value={task.status} />
                        </td>
                        <td className="py-3 px-4 font-mono text-slate-500">
                          {task.duration_ms != null ? `${task.duration_ms}ms` : "—"}
                        </td>
                      </tr>
                      {open && (
                        <tr className="bg-slate-50/70">
                          <td colSpan={6} className="px-5 py-3 space-y-2 font-mono text-[11px] text-slate-700">
                            <div>
                              <span className="text-slate-400">父任务：</span>
                              {task.parent_task_id || "根任务"}
                            </div>
                            <div>
                              <span className="text-slate-400">输入（已脱敏）：</span>
                              {task.input_payload}
                            </div>
                            <div>
                              <span className="text-slate-400">输出（已脱敏）：</span>
                              {task.output_payload || "无"}
                            </div>
                          </td>
                        </tr>
                      )}
                    </React.Fragment>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
