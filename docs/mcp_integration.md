# OrderPilot MCP 集成说明（MCP Integration）

## 1. 设计原则
- 基于官方 Python MCP SDK（兼容 v2 `mcp.server.mcpserver.MCPServer` 与 v1 `FastMCP`）构建，优先采用本地 `stdio` 传输。
- 直接复用 `backend/app/services/` 的订单、物流、补发与日志服务，确保 REST API、内部多 Agent 与外部 MCP 客户端共享完全一致的业务规则与风控防重逻辑。
- **安全边界**：MCP Server 仅暴露只读查询工具与「创建待审批补发申请」工具（仅生成 `pending` 状态，不提供审批或修改订单核心状态的工具），且所有调用均自动写入 `agent_logs` 审计表（`agent_name="mcp_server"`）。

## 2. 暴露工具清单（6 个）

| 工具名 | 参数 | 说明 |
| :--- | :--- | :--- |
| `list_orders` | `status?`, `channel?`, `exception_only=False`, `search?`, `limit=20` | 检索多渠道订单列表与异常概览 |
| `query_order` | `order_no` | 查询订单详情、商品明细、物流与历史补发单 |
| `query_logistics` | `order_no` | 查询物流轨迹与异常分析 |
| `check_order_exception` | `order_no` | 按可配置阈值规则诊断 5 类履约异常 |
| `create_reship_request` | `order_no`, `reason`, `requested_by="mcp_client"` | 创建 `pending` 待审批补发单（防重复、不绕过审批） |
| `query_agent_logs` | `limit=20`, `agent_name?`, `tool_name?`, `status?`, `task_id?` | 查询 Agent 与 MCP 执行日志 |

## 3. 外部客户端配置示例（Claude Desktop / Cursor / Antigravity 等）

```json
{
  "mcpServers": {
    "orderpilot": {
      "command": "C:/Users/wuhaoming/.gemini/antigravity/scratch/OrderPilot/.venv/Scripts/python.exe",
      "args": [
        "C:/Users/wuhaoming/.gemini/antigravity/scratch/OrderPilot/mcp_server/server.py"
      ],
      "env": {
        "DATABASE_URL": "sqlite:///./data/orderpilot.db"
      }
    }
  }
}
```

## 4. 自动化验证命令

```powershell
.\.venv\Scripts\pytest.exe -v tests/test_mcp_server.py
```
