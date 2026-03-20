"""
Agent 状态定义

定义 LangGraph 工作流中流转的状态结构
"""
import operator
from typing import Annotated, Literal, Optional
from pydantic import BaseModel, Field


class Task(BaseModel):
    """任务定义"""
    id: str = Field(..., description="任务唯一标识，如 step_1")
    description: str = Field(..., description="任务的具体描述")
    tool_name: Optional[str] = Field(None, description="需要使用的工具名称")
    tool_args: Optional[dict] = Field(default_factory=dict, description="工具参数")
    status: Literal["pending", "running", "success", "failed"] = "pending"
    result: Optional[str] = None
    reasoning: Optional[str] = None
    error: Optional[str] = None
    duration_ms: int = 0


class AgentPlan(BaseModel):
    """任务计划"""
    tasks: list[Task] = Field(default_factory=list, description="规划生成的任务列表")
    original_requirement: str = Field(default="", description="原始需求")
    summary: str = Field(default="", description="计划概述")


class ToolCallRecord(BaseModel):
    """工具调用记录"""
    id: str = Field(..., description="工具调用唯一标识")
    tool_name: str
    arguments: dict
    result: Optional[str] = None
    error: Optional[str] = None
    duration_ms: int = 0
    timestamp: str = ""


class AgentState(dict):
    """
    Agent 状态
    
    在 LangGraph 节点之间流转的状态对象
    使用 dict 作为基类以兼容 LangGraph
    """
    
    # 会话信息
    session_id: str
    input: str  # 用户的原始需求
    conversation_history: list[dict]  # 对话历史记录
    
    # 规划信息
    plan: Optional[AgentPlan]
    current_task_index: int
    
    # 执行历史
    past_steps: Annotated[list[tuple], operator.add]  # (task_description, result) 列表
    tool_calls: list[ToolCallRecord]  # 工具调用详情
    artifacts: dict  # 结构化步骤产物，供后续任务引用
    
    # 结果
    final_response: str
    
    # 控制信息
    step_count: int  # 防止死循环
    status: Literal["planning", "executing", "reflecting", "summarizing", "completed", "error"]
    
    # 可用工具列表
    available_tools: list[str]


def create_initial_state(
    session_id: str,
    user_input: str,
    available_tools: Optional[list[str]] = None,
    conversation_history: Optional[list[dict]] = None,
) -> dict:
    """创建初始状态"""
    return {
        "session_id": session_id,
        "input": user_input,
        "conversation_history": conversation_history or [],
        "plan": None,
        "current_task_index": 0,
        "past_steps": [],
        "tool_calls": [],
        "artifacts": {},
        "final_response": "",
        "step_count": 0,
        "status": "planning",
        "available_tools": available_tools or [],
    }
