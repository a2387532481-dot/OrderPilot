import type {
  ActorProfile,
  AgentLogItem,
  AgentStepSummary,
  AgentTaskItem,
  ChatResponse,
  DashboardMetrics,
  HealthResponse,
  IntegrationStatusItem,
  OrderDetail,
  OrderSummary,
  ReshipRequestDetail,
  StreamStartPayload,
} from "@/types/orderpilot";

const API_BASE =
  (process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8000").replace(/\/$/, "");

export class ApiError extends Error {
  code: string;
  status: number;

  constructor(message: string, code: string, status: number) {
    super(message);
    this.code = code;
    this.status = status;
  }
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers || {}),
    },
    cache: "no-store",
  });

  if (!response.ok) {
    let code = `HTTP_${response.status}`;
    let message = `请求失败（HTTP ${response.status}）`;
    try {
      const errBody = await response.json();
      if (errBody?.error) {
        code = errBody.error.code || code;
        message = errBody.error.message || message;
      }
    } catch {
      // 保持默认中文错误提示
    }
    throw new ApiError(message, code, response.status);
  }

  return (await response.json()) as T;
}

function actorHeaders(actor: ActorProfile): Record<string, string> {
  return {
    "X-User-Role": actor.role,
    "X-Auth-Token": actor.token,
    "X-User-Id": actor.userId,
  };
}

export async function fetchHealth(): Promise<HealthResponse> {
  return requestJson<HealthResponse>("/health");
}

export async function fetchOrders(params?: {
  status?: string;
  channel?: string;
  exception_only?: boolean;
  search?: string;
  limit?: number;
}): Promise<{ items: OrderSummary[]; total: number }> {
  const qs = new URLSearchParams();
  if (params?.status) qs.set("status", params.status);
  if (params?.channel) qs.set("channel", params.channel);
  if (params?.exception_only) qs.set("exception_only", "true");
  if (params?.search) qs.set("search", params.search);
  qs.set("limit", String(params?.limit ?? 50));
  return requestJson(`/api/v1/orders?${qs.toString()}`);
}

export async function fetchOrderDetail(orderNo: string): Promise<OrderDetail> {
  return requestJson<OrderDetail>(`/api/v1/orders/${encodeURIComponent(orderNo)}`);
}

export async function fetchReshipRequests(params?: {
  status?: string;
  order_no?: string;
}): Promise<{ items: ReshipRequestDetail[]; total: number }> {
  const qs = new URLSearchParams();
  if (params?.status) qs.set("status", params.status);
  if (params?.order_no) qs.set("order_no", params.order_no);
  qs.set("limit", "50");
  return requestJson(`/api/v1/reship-requests?${qs.toString()}`);
}

export async function createReshipRequest(
  payload: { order_no: string; reason: string },
  actor: ActorProfile
): Promise<ReshipRequestDetail> {
  return requestJson<ReshipRequestDetail>("/api/v1/reship-requests", {
    method: "POST",
    headers: actorHeaders(actor),
    body: JSON.stringify(payload),
  });
}

export async function approveReshipRequest(
  requestId: number,
  comment: string,
  actor: ActorProfile
): Promise<ReshipRequestDetail> {
  return requestJson<ReshipRequestDetail>(`/api/v1/reship-requests/${requestId}/approve`, {
    method: "POST",
    headers: actorHeaders(actor),
    body: JSON.stringify({ comment }),
  });
}

export async function rejectReshipRequest(
  requestId: number,
  comment: string,
  actor: ActorProfile
): Promise<ReshipRequestDetail> {
  return requestJson<ReshipRequestDetail>(`/api/v1/reship-requests/${requestId}/reject`, {
    method: "POST",
    headers: actorHeaders(actor),
    body: JSON.stringify({ comment }),
  });
}

export async function fetchDashboardMetrics(): Promise<DashboardMetrics> {
  return requestJson<DashboardMetrics>("/api/v1/dashboard/metrics");
}

export async function fetchIntegrationsStatus(): Promise<{ items: IntegrationStatusItem[] }> {
  return requestJson("/api/v1/integrations/status");
}

export async function fetchAgentTasks(params?: {
  agent_name?: string;
  limit?: number;
}): Promise<{ items: AgentTaskItem[]; total: number }> {
  const qs = new URLSearchParams();
  if (params?.agent_name) qs.set("agent_name", params.agent_name);
  qs.set("limit", String(params?.limit ?? 30));
  return requestJson(`/api/v1/agent-tasks?${qs.toString()}`);
}

export async function fetchAgentLogs(params?: {
  agent_name?: string;
  status?: string;
  limit?: number;
}): Promise<{ items: AgentLogItem[]; total: number }> {
  const qs = new URLSearchParams();
  if (params?.agent_name) qs.set("agent_name", params.agent_name);
  if (params?.status) qs.set("status", params.status);
  qs.set("limit", String(params?.limit ?? 30));
  return requestJson(`/api/v1/agent-logs?${qs.toString()}`);
}

export interface StreamHandlers {
  onStart?: (payload: StreamStartPayload) => void;
  onStep?: (step: AgentStepSummary) => void;
  onFinal?: (response: ChatResponse) => void;
  onError?: (message: string) => void;
}

/**
 * 连接 POST /api/v1/assistant/chat/stream（SSE），逐节点实时接收多 Agent 协作轨迹。
 */
export async function streamAssistantChat(
  payload: { message: string; session_id?: string | null; allow_reship_proposal: boolean },
  handlers: StreamHandlers
): Promise<void> {
  const response = await fetch(`${API_BASE}/api/v1/assistant/chat/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
    cache: "no-store",
  });

  if (!response.ok || !response.body) {
    let message = `连接智能协作服务失败（HTTP ${response.status}）`;
    try {
      const errBody = await response.json();
      if (errBody?.error?.message) {
        message = errBody.error.message;
      }
    } catch {
      // ignore
    }
    throw new ApiError(message, `HTTP_${response.status}`, response.status);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder("utf-8");
  let buffer = "";

  const dispatchBlock = (block: string) => {
    const lines = block.split(/\r?\n/);
    let eventName = "";
    const dataLines: string[] = [];
    for (const line of lines) {
      if (line.startsWith("event:")) {
        eventName = line.slice(6).trim();
      } else if (line.startsWith("data:")) {
        dataLines.push(line.slice(5).trim());
      }
    }
    if (!eventName || dataLines.length === 0) return;
    const rawJson = dataLines.join("\n");
    try {
      const parsed = JSON.parse(rawJson);
      if (eventName === "start") {
        handlers.onStart?.(parsed as StreamStartPayload);
      } else if (eventName === "step") {
        handlers.onStep?.(parsed as AgentStepSummary);
      } else if (eventName === "final") {
        handlers.onFinal?.(parsed as ChatResponse);
      } else if (eventName === "error") {
        handlers.onError?.(parsed?.message || "编排执行出错");
      }
    } catch {
      // 忽略残片
    }
  };

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const parts = buffer.split(/\r?\n\r?\n/);
    buffer = parts.pop() ?? "";
    for (const part of parts) {
      if (part.trim()) dispatchBlock(part);
    }
  }
  if (buffer.trim()) {
    dispatchBlock(buffer);
  }
}
