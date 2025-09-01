"""
Agent基础类定义
"""
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional, Union
from pydantic import BaseModel, Field
from langchain_core.tools import BaseTool
from langchain.agents import AgentExecutor
from config import settings

class AgentState(BaseModel):
    """Agent状态类"""
    messages: List[Dict[str, Any]] = Field(default_factory=list)
    current_task: Optional[str] = None
    context: Dict[str, Any] = Field(default_factory=dict)
    results: Dict[str, Any] = Field(default_factory=dict)
    error: Optional[str] = None

class BaseAgent(ABC):
    """Agent基础类"""
    
    def __init__(self, name: str, description: str, tools: List[BaseTool] = None):
        self.name = name
        self.description = description
        self.tools = tools or []
        self.state = AgentState()
        
    @abstractmethod
    async def execute(self, task: str, context: Dict[str, Any] = None) -> Dict[str, Any]:
        """执行任务的抽象方法"""
        pass
        
    def add_tool(self, tool: BaseTool):
        """添加工具"""
        self.tools.append(tool)
        
    def update_state(self, key: str, value: Any):
        """更新状态"""
        self.state.context[key] = value
        
    def get_state(self, key: str, default: Any = None):
        """获取状态"""
        return self.state.context.get(key, default)

class AgentTask(BaseModel):
    """Agent任务类"""
    task_id: str
    task_type: str
    description: str
    parameters: Dict[str, Any] = Field(default_factory=dict)
    priority: int = 1
    dependencies: List[str] = Field(default_factory=list)
    status: str = "pending"  # pending, running, completed, failed
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None

class AgentResult(BaseModel):
    """Agent执行结果类"""
    agent_name: str
    task_id: str
    success: bool
    result: Dict[str, Any]
    error: Optional[str] = None
    execution_time: float
    metadata: Dict[str, Any] = Field(default_factory=dict)