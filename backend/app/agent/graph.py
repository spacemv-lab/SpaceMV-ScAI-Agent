"""
LangGraph 工作流定义

构建 Planner → Executor → Reflector 循环的工作流
"""
import logging
from typing import Callable, Optional, Literal
from functools import partial

from langgraph.graph import StateGraph, END

logger = logging.getLogger(__name__)


def router(state: dict) -> Literal["executor", "reflector", "summarizer", "planner", "__end__"]:
    """
    路由逻辑
    
    决定下一步执行哪个节点
    """
    step = state.get("step_count", 0)
    status = state.get("status", "")
    
    # 防止死循环
    if step > 15:
        logger.warning("Router exceeded max step count, force summarizer")
        return "summarizer"
    
    # 根据状态路由
    if status == "completed":
        return END
    
    if status == "error":
        return END
    
    if status == "planning":
        return "planner"
    
    if status == "summarizing":
        return "summarizer"
    
    if status == "reflecting":
        return "reflector"
    
    # 检查任务状态
    plan = state.get("plan")
    if not plan or not plan.tasks:
        logger.debug("Router no plan or empty tasks, return planner")
        return "planner"
    
    # 检查是否有失败的任务
    failed_tasks = [t for t in plan.tasks if t.status == "failed"]
    if failed_tasks:
        return "reflector"
    
    # 检查是否有待执行的任务
    pending_tasks = [t for t in plan.tasks if t.status == "pending"]
    if pending_tasks:
        return "executor"
    
    # 所有任务完成
    return "summarizer"


def build_agent_graph(
    on_status_change: Optional[Callable] = None,
    on_plan_generated: Optional[Callable] = None,
    on_task_update: Optional[Callable] = None,
    on_stream_chunk: Optional[Callable] = None,
):
    """
    构建 Agent 工作流图
    
    Args:
        on_status_change: 状态变化回调
        on_plan_generated: 计划生成回调
        on_task_update: 任务更新回调
        on_stream_chunk: 流式输出回调
    
    Returns:
        编译后的工作流图
    """
    from app.agent.nodes.planner import planner_node
    from app.agent.nodes.executor import executor_node
    from app.agent.nodes.reflector import reflector_node
    from app.agent.nodes.summarizer import summarizer_node
    
    # 创建带回调的节点函数
    async def planner_with_callback(state):
        if on_status_change:
            await on_status_change("planning")
        return await planner_node(state, on_plan_generated=on_plan_generated)
    
    async def executor_with_callback(state):
        if on_status_change:
            await on_status_change("executing")
        return await executor_node(
            state,
            on_task_update=on_task_update,
        )
    
    async def reflector_with_callback(state):
        return await reflector_node(state, on_status_change=on_status_change)
    
    async def summarizer_with_callback(state):
        return await summarizer_node(state, on_status_change=on_status_change, on_stream_chunk=on_stream_chunk)
    
    # 构建工作流图
    workflow = StateGraph(dict)
    
    # 添加节点
    workflow.add_node("planner", planner_with_callback)
    workflow.add_node("executor", executor_with_callback)
    workflow.add_node("reflector", reflector_with_callback)
    workflow.add_node("summarizer", summarizer_with_callback)
    
    # 设置入口点
    workflow.set_entry_point("planner")
    
    # 添加边
    # planner -> executor
    workflow.add_edge("planner", "executor")
    
    # executor -> router 决定下一步
    workflow.add_conditional_edges(
        "executor",
        router,
        {
            "executor": "executor",
            "reflector": "reflector",
            "summarizer": "summarizer",
            "planner": "planner",
            END: END,
        },
    )
    
    # reflector -> router 决定是重规划还是重试
    workflow.add_conditional_edges(
        "reflector",
        router,
        {
            "executor": "executor",
            "planner": "planner",
            "summarizer": "summarizer",
            END: END,
        },
    )
    
    # summarizer -> END
    workflow.add_edge("summarizer", END)
    
    return workflow.compile()
