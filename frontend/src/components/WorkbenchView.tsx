"use client";

import React, { useRef, useState } from "react";
import Link from "next/link";
import {
  AlertCircle,
  ArrowRight,
  CheckCircle2,
  Clock,
  Send,
  ShieldAlert,
  Sparkles,
} from "lucide-react";

import { StatusPill, formatRiskLabel } from "@/components/StatusBadges";
import { streamAssistantChat } from "@/lib/api";
import type {
  AgentStepSummary,
  ChatResponse,
  CreatedReshipSummary,
} from "@/types/orderpilot";

interface MessageItem {
  id: string;
  role: "user" | "assistant";
  content: string;
  createdAt: string;
  steps?: AgentStepSummary[];
  recommendations?: string[];
  createdReship?: CreatedReshipSummary | null;
}

const QUICK_PROMPTS = [
  "我的订单 ORD001 三天没有发货了，帮我查一下并评估补发",
  "帮我排查 ORD003 的清关滞留风险",
  "汇总当前所有异常订单",
  "查看当前有哪些待审批的补发申请",
];

const FRIENDLY_STEP_TITLE: Record<string, string> = {
  SupervisorAgent: "理解诉求与分配步骤",
  OrderAgent: "核对订单与商品信息",
  LogisticsAgent: "检查物流与履约异常",
  AfterSalesAgent: "风控核验与补发申请",
  ResponseAgent: "整理结论与处理建议",
};

function renderFormattedReply(text: string) {
  return text.split("\n").map((line, idx) => {
    const trimmed = line.trim();
    if (!trimmed) return <div key={idx} className="h-2" />;
    if (trimmed.startsWith("### ")) {
      return (
        <div key={idx} className="text-sm font-semibold text-slate-900 mt-1 mb-1.5">
          {trimmed.slice(4)}
        </div>
      );
    }
    const isBullet = trimmed.startsWith("- ");
    const content = isBullet ? trimmed.slice(2) : trimmed;
    const segments = content.split(/(\*\*.*?\*\*|`[^`]+`)/g);
    return (
      <div
        key={idx}
        className={`text-sm leading-6 text-slate-700 ${
          isBullet
            ? "pl-3 relative before:content-['•'] before:absolute before:left-0 before:text-slate-400"
            : ""
        }`}
      >
        {segments.map((seg, sIdx) => {
          if (seg.startsWith("**") && seg.endsWith("**")) {
            return (
              <strong key={sIdx} className="font-semibold text-slate-900">
                {seg.slice(2, -2)}
              </strong>
            );
          }
          if (seg.startsWith("`") && seg.endsWith("`")) {
            return (
              <span key={sIdx} className="font-medium text-slate-900">
                {seg.slice(1, -1)}
              </span>
            );
          }
          return <React.Fragment key={sIdx}>{seg}</React.Fragment>;
        })}
      </div>
    );
  });
}

export function WorkbenchView() {
  const [messages, setMessages] = useState<MessageItem[]>([]);
  const [input, setInput] = useState("");
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [allowReship, setAllowReship] = useState(true);
  const [streaming, setStreaming] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [lastPrompt, setLastPrompt] = useState<string>("");

  // 右栏当前展示的中文处理进度
  const [activeSteps, setActiveSteps] = useState<AgentStepSummary[]>([]);
  const [selectedMsgId, setSelectedMsgId] = useState<string | null>(null);
  const chatEndRef = useRef<HTMLDivElement | null>(null);

  const handleSend = async (promptText?: string) => {
    const text = (promptText ?? input).trim();
    if (!text || streaming) return;

    setErrorMsg(null);
    setLastPrompt(text);
    if (!promptText) setInput("");

    const userMsg: MessageItem = {
      id: `user-${Date.now()}`,
      role: "user",
      content: text,
      createdAt: new Date().toLocaleTimeString("zh-CN", {
        hour: "2-digit",
        minute: "2-digit",
        hour12: false,
      }),
    };

    setMessages((prev) => [...prev, userMsg]);
    setStreaming(true);
    setActiveSteps([]);
    setSelectedMsgId(null);

    let streamedSteps: AgentStepSummary[] = [];
    let finalData: ChatResponse | null = null;
    let streamErr: string | null = null;

    try {
      await streamAssistantChat(
        {
          message: text,
          session_id: sessionId,
          allow_reship_proposal: allowReship,
        },
        {
          onStart: (start) => {
            setSessionId(start.session_id);
          },
          onStep: (step) => {
            streamedSteps = [...streamedSteps, step];
            setActiveSteps(streamedSteps);
          },
          onFinal: (res) => {
            finalData = res;
            setSessionId(res.session_id);
            setActiveSteps(res.steps);
          },
          onError: (msg) => {
            streamErr = msg;
          },
        }
      );

      if (streamErr) {
        setErrorMsg(streamErr);
        return;
      }

      if (finalData) {
        const res: ChatResponse = finalData;
        const assistantId = `ai-${Date.now()}`;
        const assistantMsg: MessageItem = {
          id: assistantId,
          role: "assistant",
          content: res.reply,
          createdAt: new Date().toLocaleTimeString("zh-CN", {
            hour: "2-digit",
            minute: "2-digit",
            hour12: false,
          }),
          steps: res.steps,
          recommendations: res.recommendations,
          createdReship: res.created_reship_request,
        };
        setMessages((prev) => [...prev, assistantMsg]);
        setSelectedMsgId(assistantId);
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "服务连接失败，请稍后重试");
    } finally {
      setStreaming(false);
      setTimeout(() => chatEndRef.current?.scrollIntoView({ behavior: "smooth" }), 50);
    }
  };

  const selectMessageTrace = (msg: MessageItem) => {
    if (!msg.steps) return;
    setSelectedMsgId(msg.id);
    setActiveSteps(msg.steps);
  };

  return (
    <div className="flex flex-col flex-1 gap-5">
      {/* 极简页头 */}
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-slate-900">智能助手</h1>
        <p className="text-sm text-slate-500 mt-0.5">
          直接输入订单号或业务问题，自动核查订单、诊断物流异常并协助发起补发审批
        </p>
      </div>

      {/* 错误恢复横幅 */}
      {errorMsg && (
        <div className="rounded-xl border border-red-200 bg-red-50/90 px-4 py-3 flex items-center justify-between gap-3">
          <div className="flex items-center gap-2 text-sm text-red-700">
            <AlertCircle className="h-4 w-4 shrink-0" />
            <span>{errorMsg}</span>
          </div>
          {lastPrompt && (
            <button
              type="button"
              onClick={() => void handleSend(lastPrompt)}
              className="rounded-lg border border-red-200 bg-white px-3 py-1 text-xs font-medium text-red-700 hover:bg-red-50"
            >
              重试
            </button>
          )}
        </div>
      )}

      {/* 双栏主区 */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 flex-1 min-h-[620px]">
        {/* 左栏：极简纯中文对话 */}
        <section className="lg:col-span-8 rounded-xl border border-slate-200 bg-white flex flex-col overflow-hidden">
          <div className="px-5 py-3.5 border-b border-slate-100 flex items-center justify-between">
            <span className="text-sm font-medium text-slate-900">业务对话</span>
            <label className="inline-flex items-center gap-2 text-xs text-slate-600 cursor-pointer select-none">
              <input
                type="checkbox"
                checked={allowReship}
                onChange={(e) => setAllowReship(e.target.checked)}
                className="rounded border-slate-300 text-brand focus:ring-brand"
              />
              符合规则时自动提交待审批补发单
            </label>
          </div>

          <div className="flex-1 overflow-y-auto p-5 space-y-4">
            {messages.length === 0 ? (
              <div className="h-full flex flex-col items-center justify-center text-center py-10 px-4">
                <div className="h-10 w-10 rounded-xl bg-brand-soft border border-teal-200/70 text-brand flex items-center justify-center mb-3">
                  <Sparkles className="h-5 w-5" />
                </div>
                <h2 className="text-base font-medium text-slate-900">有什么订单问题需要帮忙处理？</h2>
                <p className="text-xs text-slate-500 mt-1 max-w-md">
                  可以查询单笔订单与物流状态、巡检所有异常订单，或协助发起需要主管审批的补发申请。
                </p>
                <div className="mt-6 grid grid-cols-1 sm:grid-cols-2 gap-2.5 w-full max-w-xl">
                  {QUICK_PROMPTS.map((prompt) => (
                    <button
                      key={prompt}
                      type="button"
                      onClick={() => void handleSend(prompt)}
                      className="text-left rounded-lg border border-slate-200 bg-slate-50/70 hover:bg-white hover:border-brand/50 px-3.5 py-2.5 text-xs text-slate-700 transition flex items-center justify-between gap-2"
                    >
                      <span>{prompt}</span>
                      <ArrowRight className="h-3.5 w-3.5 shrink-0 text-slate-400" />
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              messages.map((msg) => (
                <div
                  key={msg.id}
                  className={`flex flex-col ${msg.role === "user" ? "items-end" : "items-start"}`}
                >
                  <div
                    onClick={() => msg.role === "assistant" && selectMessageTrace(msg)}
                    className={`max-w-[92%] rounded-xl px-4 py-3 ${
                      msg.role === "user"
                        ? "bg-brand text-white text-sm"
                        : `border bg-slate-50/60 cursor-pointer transition ${
                            selectedMsgId === msg.id
                              ? "border-brand/50 bg-white ring-1 ring-brand/10"
                              : "border-slate-200 hover:border-slate-300"
                          }`
                    }`}
                  >
                    {msg.role === "user" ? (
                      <p className="leading-6 whitespace-pre-wrap">{msg.content}</p>
                    ) : (
                      <div className="space-y-2.5">
                        <div className="space-y-1">{renderFormattedReply(msg.content)}</div>

                        {/* 内嵌待审批提醒卡（纯中文） */}
                        {msg.createdReship && (
                          <div className="rounded-lg border border-amber-200 bg-amber-50/80 p-3 flex flex-wrap items-center justify-between gap-2">
                            <div className="flex items-start gap-2">
                              <ShieldAlert className="h-4 w-4 text-amber-700 shrink-0 mt-0.5" />
                              <div className="text-xs space-y-0.5">
                                <div className="font-medium text-amber-900">
                                  已提交补发申请：{msg.createdReship.request_no}
                                </div>
                                <div className="text-amber-800/80">
                                  订单 {msg.createdReship.order_no} ·{" "}
                                  {formatRiskLabel(msg.createdReship.risk_level)} · 等待审批主管确认后出库
                                </div>
                              </div>
                            </div>
                            <Link
                              href="/operations"
                              className="inline-flex items-center gap-1 rounded-md bg-white border border-amber-300 px-2.5 py-1 text-xs font-medium text-amber-900 hover:bg-amber-100/50"
                            >
                              前往审批
                              <ArrowRight className="h-3 w-3" />
                            </Link>
                          </div>
                        )}

                        {msg.recommendations && msg.recommendations.length > 0 && (
                          <div className="pt-2 border-t border-slate-200/70 space-y-1">
                            <div className="text-[11px] font-medium text-slate-400">建议下一步</div>
                            {msg.recommendations.map((rec, i) => (
                              <div key={i} className="text-xs text-slate-600 flex items-start gap-1.5">
                                <CheckCircle2 className="h-3.5 w-3.5 text-brand shrink-0 mt-0.5" />
                                <span>{rec}</span>
                              </div>
                            ))}
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                  <div className="mt-1 px-1 flex items-center gap-2 text-[11px] text-slate-400">
                    <span>{msg.createdAt}</span>
                    {msg.role === "assistant" && msg.steps && (
                      <span>· 已完成 {msg.steps.length} 步核查</span>
                    )}
                  </div>
                </div>
              ))
            )}

            {streaming && (
              <div className="flex items-center gap-2 text-xs text-brand px-1 py-2">
                <span className="h-2 w-2 rounded-full bg-brand animate-ping" />
                <span>正在核查订单与物流信息…</span>
              </div>
            )}
            <div ref={chatEndRef} />
          </div>

          {/* 输入栏 */}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              void handleSend();
            }}
            className="p-3.5 border-t border-slate-100 bg-white"
          >
            <div className="flex items-center gap-2">
              <input
                type="text"
                value={input}
                onChange={(e) => setInput(e.target.value)}
                disabled={streaming}
                placeholder="输入订单号或问题，例如：我的订单 ORD001 三天没发货了，帮我看看…"
                className="flex-1 rounded-lg border border-slate-200 bg-slate-50/50 px-3.5 py-2.5 text-sm text-slate-900 placeholder:text-slate-400 focus:border-brand focus:bg-white focus:outline-none"
              />
              <button
                type="submit"
                disabled={streaming || !input.trim()}
                className="inline-flex items-center gap-1.5 rounded-lg bg-brand px-4 py-2.5 text-sm font-medium text-white hover:bg-brand-hover disabled:opacity-40 transition"
              >
                <Send className="h-4 w-4" />
                发送
              </button>
            </div>
          </form>
        </section>

        {/* 右栏：极简纯中文处理进度（隐藏技术字段与 JSON） */}
        <section className="lg:col-span-4 rounded-xl border border-slate-200 bg-white flex flex-col overflow-hidden">
          <div className="px-5 py-3.5 border-b border-slate-100 flex items-center justify-between">
            <span className="text-sm font-medium text-slate-900">处理进度</span>
            {streaming && (
              <span className="inline-flex items-center gap-1 rounded-full bg-brand-soft px-2 py-0.5 text-[11px] font-medium text-brand">
                <span className="h-1.5 w-1.5 rounded-full bg-brand animate-pulse" />
                核查中
              </span>
            )}
          </div>

          <div className="flex-1 overflow-y-auto p-5">
            {activeSteps.length === 0 ? (
              <div className="h-full flex flex-col items-center justify-center text-center text-slate-400 py-12">
                <Clock className="h-7 w-7 mb-2 stroke-[1.5]" />
                <p className="text-xs leading-5">发送问题后，这里会实时显示每一步的核查与处理结果</p>
              </div>
            ) : (
              <ol className="relative border-l border-slate-200 ml-2.5 space-y-4">
                {activeSteps.map((step, index) => (
                  <li key={`${step.task_id}-${index}`} className="pl-5 relative">
                    <span className="absolute -left-[6.5px] top-1.5 h-3 w-3 rounded-full border-2 border-white bg-brand" />
                    <div className="rounded-lg border border-slate-200 bg-slate-50/40 p-3 space-y-1.5">
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-semibold text-slate-900">
                          {index + 1}. {FRIENDLY_STEP_TITLE[step.agent_name] || "业务核查"}
                        </span>
                        <StatusPill kind="step" value={step.status} />
                      </div>
                      <p className="text-xs text-slate-600 leading-5">{step.summary}</p>
                    </div>
                  </li>
                ))}
              </ol>
            )}
          </div>

          <div className="px-5 py-3 border-t border-slate-100 bg-slate-50/50 text-[11px] text-slate-400 flex items-center justify-between">
            <span>全部核查基于真实订单与物流记录</span>
            <Link href="/maintenance" className="text-slate-500 hover:text-brand">
              技术日志 →
            </Link>
          </div>
        </section>
      </div>
    </div>
  );
}
