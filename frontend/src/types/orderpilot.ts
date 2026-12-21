export type UserRole = "operator" | "approver";

export interface ActorProfile {
  role: UserRole;
  userId: string;
  label: string;
  token: string;
}

export interface HealthResponse {
  status: string;
  database: string;
  llm_mode: "auto" | "real" | "mock";
  engine_mode: "real_llm" | "mock_fallback";
  model_name: string;
  loaded_skills: string[];
}

export interface OrderItem {
  id: number;
  sku: string;
  product_name: string;
  quantity: number;
  unit_price: string;
}

export interface LogisticsInfo {
  order_no: string;
  tracking_no: string | null;
  carrier: string;
  status: string;
  last_location: string | null;
  last_event: string | null;
  last_updated_at: string;
}

export interface OrderExceptionResult {
  order_no: string;
  is_exception: boolean;
  exception_type:
    | "unshipped_timeout"
    | "transit_stalled"
    | "customs_hold"
    | "carrier_exception"
    | "package_lost"
    | null;
  exception_label: string;
  risk_level: "none" | "low" | "medium" | "high";
  stalled_hours: number;
  reason: string;
  suggested_action: string;
}

export interface ReshipRequestDetail {
  id: number;
  request_no: string;
  order_no: string;
  reason: string;
  risk_level: string;
  requested_by: string;
  status: "pending" | "approved" | "rejected";
  approver: string | null;
  approval_comment: string | null;
  approved_at: string | null;
  created_at: string;
  order_channel?: string | null;
  order_amount?: string | null;
  order_currency?: string | null;
}

export interface OrderSummary {
  order_no: string;
  customer_id: string;
  customer_name: string;
  channel: string;
  total_amount: string;
  currency: string;
  status: string;
  shipping_region: string;
  created_at: string;
  updated_at: string;
  item_count: number;
  primary_product: string;
  logistics_status: string | null;
  is_exception: boolean;
  exception_type: OrderExceptionResult["exception_type"];
  risk_level: OrderExceptionResult["risk_level"];
  has_active_reship: boolean;
}

export interface OrderDetail {
  order_no: string;
  customer_id: string;
  customer_name: string;
  channel: string;
  total_amount: string;
  currency: string;
  status: string;
  shipping_region: string;
  created_at: string;
  updated_at: string;
  items: OrderItem[];
  logistics: LogisticsInfo | null;
  exception: OrderExceptionResult;
  reship_requests: ReshipRequestDetail[];
}

export interface AgentStepSummary {
  task_id: string;
  agent_name: string;
  task_type: string;
  tool_name: string | null;
  status: string;
  duration_ms: number;
  summary: string;
  data: Record<string, unknown>;
}

export interface CreatedReshipSummary {
  id: number;
  request_no: string;
  order_no: string;
  status: string;
  risk_level: string;
  reason: string;
  created_at: string;
}

export interface ChatResponse {
  session_id: string;
  root_task_id: string;
  engine_mode: "real_llm" | "mock_fallback";
  model_name: string;
  intent: string;
  applied_skills: string[];
  reply: string;
  steps: AgentStepSummary[];
  created_reship_request: CreatedReshipSummary | null;
  recommendations: string[];
}

export interface StreamStartPayload {
  session_id: string;
  root_task_id: string;
  engine_mode: "real_llm" | "mock_fallback";
  model_name: string;
  intent: string;
  applied_skills: string[];
}

export interface IntegrationStatusItem {
  key: string;
  name: string;
  role: string;
  configured: boolean;
  code_location: string;
  env_vars: string[];
  note: string;
}

export interface AgentTaskItem {
  task_id: string;
  parent_task_id: string | null;
  session_id: string;
  agent_name: string;
  task_type: string;
  input_payload: string;
  output_payload: string | null;
  status: string;
  duration_ms: number | null;
  created_at: string;
  completed_at: string | null;
}

export interface AgentLogItem {
  id: number;
  task_id: string | null;
  agent_name: string;
  tool_name: string;
  status: string;
  duration_ms: number;
  input_summary: string | null;
  output_summary: string | null;
  error_summary: string | null;
  created_at: string;
}

export interface DashboardMetrics {
  total_orders: number;
  exception_orders: number;
  pending_approvals: number;
  approved_reships: number;
  rejected_reships: number;
  channel_breakdown: {
    channel: string;
    total_orders: number;
    exception_orders: number;
  }[];
  exception_breakdown: {
    exception_type: string;
    label: string;
    count: number;
  }[];
  agent_metrics: {
    total_tasks: number;
    total_tool_calls: number;
    success_rate: number;
    avg_duration_ms: number;
    by_agent: {
      agent_name: string;
      calls: number;
      avg_duration_ms: number;
    }[];
  };
}
