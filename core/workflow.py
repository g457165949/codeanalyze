"""
LangGraph工作流编排 - 使用LangGraph编排多Agent协作
"""
import asyncio
import json
from typing import Any, Dict, List, Optional, TypedDict, Annotated
from langgraph.graph import StateGraph, END
from langgraph.graph.message import add_messages
from langchain_core.messages import BaseMessage, HumanMessage, AIMessage

from agents import (
    CodeQueryAgent,
    DirectoryScannerAgent,
    ASTAnalyzerAgent, 
    CodeDiagnosticianAgent,
    CodeFixerAgent,
    AISchedulerAgent
)
from core.base_agent import AgentResult
from config import settings

class CodeAnalysisState(TypedDict):
    """代码分析工作流状态"""
    messages: Annotated[List[BaseMessage], add_messages]
    user_request: str
    target_directory: str
    current_phase: str
    agent_results: Dict[str, Any]
    execution_plan: List[Dict[str, Any]]
    final_report: Optional[Dict[str, Any]]
    error_count: int
    completed_tasks: List[str]

class CodeAnalysisWorkflow:
    """代码分析工作流"""
    
    def __init__(self):
        self.agents = {}
        self.graph = None
        self._setup_agents()
        self._build_graph()
    
    def _setup_agents(self):
        """设置所有Agent"""
        self.agents = {
            'scheduler': AISchedulerAgent(),
            'code_query': CodeQueryAgent(),
            'directory_scanner': DirectoryScannerAgent(),
            'ast_analyzer': ASTAnalyzerAgent(),
            'diagnostician': CodeDiagnosticianAgent(),
            'fixer': CodeFixerAgent()
        }
        
        # 注册所有Agent到调度器
        for name, agent in self.agents.items():
            if name != 'scheduler':
                self.agents['scheduler'].register_agent(agent.__class__.__name__, agent)
    
    def _build_graph(self):
        """构建LangGraph工作流图"""
        workflow = StateGraph(CodeAnalysisState)
        
        # 添加节点
        workflow.add_node("plan_analysis", self._plan_analysis)
        workflow.add_node("scan_directory", self._scan_directory)
        workflow.add_node("search_code", self._search_code)
        workflow.add_node("analyze_ast", self._analyze_ast)
        workflow.add_node("diagnose_code", self._diagnose_code)
        workflow.add_node("fix_code", self._fix_code)
        workflow.add_node("generate_report", self._generate_report)
        
        # 定义边和条件
        workflow.set_entry_point("plan_analysis")
        
        # 从规划阶段根据计划决定下一步
        workflow.add_conditional_edges(
            "plan_analysis",
            self._route_after_planning,
            {
                "scan_directory": "scan_directory",
                "search_code": "search_code", 
                "analyze_ast": "analyze_ast",
                "diagnose_code": "diagnose_code",
                "generate_report": "generate_report"
            }
        )
        
        # 目录扫描后的路由
        workflow.add_conditional_edges(
            "scan_directory",
            self._route_after_scan,
            {
                "search_code": "search_code",
                "analyze_ast": "analyze_ast", 
                "diagnose_code": "diagnose_code",
                "generate_report": "generate_report"
            }
        )
        
        # 代码搜索后的路由
        workflow.add_conditional_edges(
            "search_code",
            self._route_after_search,
            {
                "analyze_ast": "analyze_ast",
                "diagnose_code": "diagnose_code",
                "generate_report": "generate_report"
            }
        )
        
        # AST分析后的路由
        workflow.add_conditional_edges(
            "analyze_ast", 
            self._route_after_ast,
            {
                "diagnose_code": "diagnose_code",
                "generate_report": "generate_report"
            }
        )
        
        # 代码诊断后的路由
        workflow.add_conditional_edges(
            "diagnose_code",
            self._route_after_diagnosis,
            {
                "fix_code": "fix_code",
                "generate_report": "generate_report"
            }
        )
        
        # 代码修复后直接生成报告
        workflow.add_edge("fix_code", "generate_report")
        workflow.add_edge("generate_report", END)
        
        self.graph = workflow.compile()
    
    async def _plan_analysis(self, state: CodeAnalysisState) -> CodeAnalysisState:
        """规划分析任务"""
        try:
            scheduler = self.agents['scheduler']
            plan_result = scheduler.plan_tasks(state['user_request'])
            
            if plan_result.get('success'):
                state['execution_plan'] = plan_result.get('execution_plan', [])
                state['current_phase'] = 'planned'
                state['messages'].append(AIMessage(content="已生成分析计划"))
            else:
                state['error_count'] += 1
                state['messages'].append(AIMessage(content=f"规划失败: {plan_result.get('error')}"))
                
        except Exception as e:
            state['error_count'] += 1
            state['messages'].append(AIMessage(content=f"规划阶段出错: {str(e)}"))
        
        return state
    
    async def _scan_directory(self, state: CodeAnalysisState) -> CodeAnalysisState:
        """扫描目录结构"""
        try:
            agent = self.agents['directory_scanner']
            task = f"分析目录 {state['target_directory']} 的结构"
            
            result = await agent.execute(task, {'target_directory': state['target_directory']})
            state['agent_results']['directory_scan'] = result
            
            if result.get('success'):
                state['completed_tasks'].append('scan_directory')
                state['messages'].append(AIMessage(content="目录扫描完成"))
            else:
                state['error_count'] += 1
                state['messages'].append(AIMessage(content=f"目录扫描失败: {result.get('error')}"))
                
        except Exception as e:
            state['error_count'] += 1
            state['messages'].append(AIMessage(content=f"目录扫描出错: {str(e)}"))
        
        return state
    
    async def _search_code(self, state: CodeAnalysisState) -> CodeAnalysisState:
        """搜索代码"""
        try:
            agent = self.agents['code_query']
            task = f"在目录 {state['target_directory']} 中搜索相关代码"
            
            result = await agent.execute(task, {'target_directory': state['target_directory']})
            state['agent_results']['code_search'] = result
            
            if result.get('success'):
                state['completed_tasks'].append('search_code')
                state['messages'].append(AIMessage(content="代码搜索完成"))
            else:
                state['error_count'] += 1
                state['messages'].append(AIMessage(content=f"代码搜索失败: {result.get('error')}"))
                
        except Exception as e:
            state['error_count'] += 1
            state['messages'].append(AIMessage(content=f"代码搜索出错: {str(e)}"))
        
        return state
    
    async def _analyze_ast(self, state: CodeAnalysisState) -> CodeAnalysisState:
        """AST分析"""
        try:
            agent = self.agents['ast_analyzer']
            task = f"对目录 {state['target_directory']} 进行AST分析，生成调用图"
            
            result = await agent.execute(task, {'target_directory': state['target_directory']})
            state['agent_results']['ast_analysis'] = result
            
            if result.get('success'):
                state['completed_tasks'].append('analyze_ast')
                state['messages'].append(AIMessage(content="AST分析完成"))
            else:
                state['error_count'] += 1
                state['messages'].append(AIMessage(content=f"AST分析失败: {result.get('error')}"))
                
        except Exception as e:
            state['error_count'] += 1
            state['messages'].append(AIMessage(content=f"AST分析出错: {str(e)}"))
        
        return state
    
    async def _diagnose_code(self, state: CodeAnalysisState) -> CodeAnalysisState:
        """诊断代码质量"""
        try:
            agent = self.agents['diagnostician']
            task = f"诊断目录 {state['target_directory']} 中的代码质量问题"
            
            result = await agent.execute(task, {'target_directory': state['target_directory']})
            state['agent_results']['diagnosis'] = result
            
            if result.get('success'):
                state['completed_tasks'].append('diagnose_code')
                state['messages'].append(AIMessage(content="代码诊断完成"))
            else:
                state['error_count'] += 1
                state['messages'].append(AIMessage(content=f"代码诊断失败: {result.get('error')}"))
                
        except Exception as e:
            state['error_count'] += 1
            state['messages'].append(AIMessage(content=f"代码诊断出错: {str(e)}"))
        
        return state
    
    async def _fix_code(self, state: CodeAnalysisState) -> CodeAnalysisState:
        """修复代码问题"""
        try:
            agent = self.agents['fixer']
            task = f"修复目录 {state['target_directory']} 中发现的代码问题"
            
            # 传递诊断结果作为上下文
            context = {'target_directory': state['target_directory']}
            if 'diagnosis' in state['agent_results']:
                context['diagnosis_result'] = state['agent_results']['diagnosis']
            
            result = await agent.execute(task, context)
            state['agent_results']['fixes'] = result
            
            if result.get('success'):
                state['completed_tasks'].append('fix_code')
                state['messages'].append(AIMessage(content="代码修复完成"))
            else:
                state['error_count'] += 1
                state['messages'].append(AIMessage(content=f"代码修复失败: {result.get('error')}"))
                
        except Exception as e:
            state['error_count'] += 1
            state['messages'].append(AIMessage(content=f"代码修复出错: {str(e)}"))
        
        return state
    
    async def _generate_report(self, state: CodeAnalysisState) -> CodeAnalysisState:
        """生成最终报告"""
        try:
            scheduler = self.agents['scheduler']
            
            # 整合所有Agent的结果
            agent_results = list(state['agent_results'].values())
            final_result = scheduler.integrate_results(agent_results, state['user_request'])
            
            state['final_report'] = final_result
            state['current_phase'] = 'completed'
            state['messages'].append(AIMessage(content="分析报告生成完成"))
            
        except Exception as e:
            state['error_count'] += 1
            state['messages'].append(AIMessage(content=f"报告生成出错: {str(e)}"))
        
        return state
    
    def _route_after_planning(self, state: CodeAnalysisState) -> str:
        """规划后的路由决策"""
        plan = state.get('execution_plan', [])
        
        if not plan:
            return "generate_report"
        
        # 找到第一个未完成的任务
        for task in plan:
            task_id = task.get('task_id', '')
            if task_id not in state['completed_tasks']:
                if 'scan' in task_id or 'directory' in task_id:
                    return "scan_directory"
                elif 'search' in task_id:
                    return "search_code"
                elif 'ast' in task_id:
                    return "analyze_ast"
                elif 'diagnose' in task_id:
                    return "diagnose_code"
        
        return "scan_directory"  # 默认从目录扫描开始
    
    def _route_after_scan(self, state: CodeAnalysisState) -> str:
        """目录扫描后的路由决策"""
        return self._get_next_task(state, ['search_code', 'analyze_ast', 'diagnose_code'])
    
    def _route_after_search(self, state: CodeAnalysisState) -> str:
        """代码搜索后的路由决策"""
        return self._get_next_task(state, ['analyze_ast', 'diagnose_code'])
    
    def _route_after_ast(self, state: CodeAnalysisState) -> str:
        """AST分析后的路由决策"""
        return self._get_next_task(state, ['diagnose_code'])
    
    def _route_after_diagnosis(self, state: CodeAnalysisState) -> str:
        """代码诊断后的路由决策"""
        # 检查是否需要修复
        diagnosis_result = state['agent_results'].get('diagnosis', {})
        if diagnosis_result.get('success') and 'fix' in state['user_request'].lower():
            return "fix_code"
        return "generate_report"
    
    def _get_next_task(self, state: CodeAnalysisState, possible_tasks: List[str]) -> str:
        """根据执行计划获取下一个任务"""
        plan = state.get('execution_plan', [])
        completed = state.get('completed_tasks', [])
        
        # 查找计划中下一个未完成的任务
        for task in plan:
            task_id = task.get('task_id', '')
            if task_id not in completed:
                for possible in possible_tasks:
                    if task_id.replace('_', '').replace('-', '') in possible.replace('_', ''):
                        return possible
        
        # 如果计划中没有找到，按默认顺序
        for task in possible_tasks:
            task_key = task.replace('_', '')
            if task_key not in [t.replace('_', '') for t in completed]:
                return task
        
        return "generate_report"
    
    async def run_analysis(self, user_request: str, target_directory: str) -> Dict[str, Any]:
        """运行完整的代码分析工作流"""
        # 初始化状态
        initial_state = CodeAnalysisState(
            messages=[HumanMessage(content=user_request)],
            user_request=user_request,
            target_directory=target_directory,
            current_phase="starting",
            agent_results={},
            execution_plan=[],
            final_report=None,
            error_count=0,
            completed_tasks=[]
        )
        
        # 运行工作流
        final_state = await self.graph.ainvoke(initial_state)
        
        return {
            'success': final_state['error_count'] == 0,
            'final_report': final_state['final_report'],
            'completed_tasks': final_state['completed_tasks'],
            'error_count': final_state['error_count'],
            'messages': [msg.content for msg in final_state['messages']],
            'agent_results': final_state['agent_results']
        }
    
    def get_workflow_graph(self) -> StateGraph:
        """获取工作流图（用于可视化）"""
        return self.graph