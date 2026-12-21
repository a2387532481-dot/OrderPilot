import type { Metadata } from "next";

import { AppShell } from "@/components/AppShell";
import { RoleProvider } from "@/components/RoleContext";
import "./globals.css";

export const metadata: Metadata = {
  title: "OrderPilot — 多 Agent 电商订单自动化工作台",
  description: "基于多 Agent 协作、Skill 策略注入、MCP 协议与人工审批闭环的电商订单自动化工作台",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="zh-CN">
      <body className="font-sans">
        <RoleProvider>
          <AppShell>{children}</AppShell>
        </RoleProvider>
      </body>
    </html>
  );
}
