"use client";

import React from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  BarChart3,
  ClipboardCheck,
  MessageSquareText,
  Settings2,
  ShieldCheck,
  UserCheck,
} from "lucide-react";

import { useRole } from "@/components/RoleContext";

const BUSINESS_NAV = [
  { href: "/", label: "智能助手", icon: MessageSquareText },
  { href: "/operations", label: "审批与订单", icon: ClipboardCheck },
  { href: "/dashboard", label: "运营概览", icon: BarChart3 },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const { actor, setRole } = useRole();
  const inMaintenance = pathname === "/maintenance";

  return (
    <div className="min-h-screen bg-canvas text-slate-900 flex flex-col md:flex-row">
      {/* 左侧精简导航栏 */}
      <aside className="w-full md:w-56 shrink-0 border-b md:border-b-0 md:border-r border-slate-200 bg-white flex flex-col justify-between">
        <div>
          <div className="px-5 py-5 border-b border-slate-100">
            <div className="flex items-center gap-2.5">
              <div className="h-8 w-8 rounded-lg bg-brand text-white flex items-center justify-center font-semibold text-sm">
                OP
              </div>
              <div>
                <div className="text-sm font-semibold tracking-tight text-slate-900">OrderPilot</div>
                <div className="text-xs text-slate-500">智能订单工作台</div>
              </div>
            </div>
          </div>

          <nav className="p-3 flex md:flex-col gap-1 overflow-x-auto">
            {BUSINESS_NAV.map((item) => {
              const Icon = item.icon;
              const active = pathname === item.href;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={`flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium transition-colors whitespace-nowrap ${
                    active
                      ? "bg-brand-soft text-brand border border-teal-200/70"
                      : "text-slate-600 hover:bg-slate-50 hover:text-slate-900"
                  }`}
                >
                  <Icon className="h-4 w-4 shrink-0" />
                  <span>{item.label}</span>
                </Link>
              );
            })}
            {/* 移动端直接显示系统维护入口 */}
            <Link
              href="/maintenance"
              className={`md:hidden flex items-center gap-2 rounded-lg px-3 py-2 text-sm font-medium transition-colors whitespace-nowrap ${
                inMaintenance
                  ? "bg-slate-100 text-slate-900"
                  : "text-slate-500 hover:bg-slate-50 hover:text-slate-800"
              }`}
            >
              <Settings2 className="h-4 w-4 shrink-0" />
              <span>系统维护</span>
            </Link>
          </nav>

          {/* 移动端紧凑身份切换 */}
          <div className="px-4 py-2.5 border-t border-slate-100 flex items-center justify-between gap-2 md:hidden bg-slate-50/60">
            <span className="text-xs text-slate-500">当前身份：{actor.label}</span>
            <div className="inline-flex rounded-md bg-slate-200/70 p-0.5">
              <button
                type="button"
                onClick={() => setRole("operator")}
                className={`rounded px-2.5 py-0.5 text-xs font-medium ${
                  actor.role === "operator" ? "bg-white text-slate-900 shadow-sm" : "text-slate-500"
                }`}
              >
                客服运营
              </button>
              <button
                type="button"
                onClick={() => setRole("approver")}
                className={`rounded px-2.5 py-0.5 text-xs font-medium ${
                  actor.role === "approver" ? "bg-white text-brand shadow-sm" : "text-slate-500"
                }`}
              >
                审批主管
              </button>
            </div>
          </div>
        </div>

        {/* 桌面端底部：克制的身份切换 + 独立系统维护入口 */}
        <div className="p-4 border-t border-slate-100 space-y-3 hidden md:block">
          <div className="space-y-1.5">
            <div className="text-xs text-slate-400">当前使用身份</div>
            <div className="grid grid-cols-2 gap-1 rounded-lg bg-slate-100 p-1">
              <button
                type="button"
                onClick={() => setRole("operator")}
                className={`flex items-center justify-center gap-1 rounded-md py-1.5 text-xs font-medium transition ${
                  actor.role === "operator"
                    ? "bg-white text-slate-900 shadow-sm"
                    : "text-slate-500 hover:text-slate-700"
                }`}
              >
                <UserCheck className="h-3.5 w-3.5" />
                客服运营
              </button>
              <button
                type="button"
                onClick={() => setRole("approver")}
                className={`flex items-center justify-center gap-1 rounded-md py-1.5 text-xs font-medium transition ${
                  actor.role === "approver"
                    ? "bg-white text-brand shadow-sm"
                    : "text-slate-500 hover:text-slate-700"
                }`}
              >
                <ShieldCheck className="h-3.5 w-3.5" />
                审批主管
              </button>
            </div>
          </div>

          <div className="pt-2 border-t border-slate-100">
            <Link
              href="/maintenance"
              className={`flex items-center justify-between rounded-lg px-3 py-2 text-xs font-medium transition-colors ${
                inMaintenance
                  ? "bg-slate-100 text-slate-900"
                  : "text-slate-500 hover:bg-slate-50 hover:text-slate-800"
              }`}
            >
              <span className="flex items-center gap-2">
                <Settings2 className="h-3.5 w-3.5" />
                系统维护
              </span>
              <span className="text-[11px] text-slate-400">技术台</span>
            </Link>
          </div>
        </div>
      </aside>

      {/* 主内容区 */}
      <main className="flex-1 min-w-0 flex flex-col">
        <div className="w-full max-w-[1280px] mx-auto px-4 sm:px-6 lg:px-8 py-6 flex-1 flex flex-col">
          {children}
        </div>
      </main>
    </div>
  );
}
