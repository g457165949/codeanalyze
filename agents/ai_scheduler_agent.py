"""
AI调度Agent - 通过AI理解语义并动态调度其他Agent
"""
import time
import json
import re
from typing import Any, Dict, List, Optional, Union
from langchain_core.tools import BaseTool
from langchain.agents import create_openai_tools_agent, AgentExecutor
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.messages import HumanMessage, AIMessage

from core.base_agent import BaseAgent, AgentResult, AgentTask
from utils.llm_factory import create_llm
from config import settings, SYSTEM_PROMPTS

class UserSuggestionTool(BaseTool):
    """用户建议工具"""
    name: str = "suggest_to_user"
    description: str = "当无法理解用户意图时，提供使用建议和示例"
    
    def _run(self, user_request: str, available_agents: str, suggestions: str) -> Dict[str, Any]:
        """生成用户建议响应"""
        try:
            # 解析输入
            agents = available_agents.split(',') if isinstance(available_agents, str) else available_agents
            suggestions_data = json.loads(suggestions) if isinstance(suggestions, str) else suggestions
            
            # 生成友好的建议响应
            response = self._format_suggestions_response(user_request, agents, suggestions_data)
            
            return {
                'success': True,
                'response_type': 'user_suggestions',
                'user_request': user_request,
                'suggestions': suggestions_data,
                'formatted_response': response,
                'next_steps': self._get_next_steps(suggestions_data)
            }
            
        except Exception as e:
            return {'success': False, 'error': str(e)}
    
    def _format_suggestions_response(self, request: str, agents: List[str], suggestions: List[Dict]) -> str:
        """格式化建议响应"""
        response = f"我理解您的请求：\"{request}\"\n\n"
        response += "不过，我需要更具体的信息来为您提供最佳的帮助。以下是一些建议：\n\n"
        
        # 按类型分组建议
        suggestions_by_type = {}
        for suggestion in suggestions:
            suggestion_type = suggestion.get('type', 'general')
            if suggestion_type not in suggestions_by_type:
                suggestions_by_type[suggestion_type] = []
            suggestions_by_type[suggestion_type].append(suggestion)
        
        # 生成分类建议
        type_names = {
            'project_analysis': '📁 项目分析',
            'code_search': '🔍 代码搜索', 
            'dependency_analysis': '🌐 依赖分析',
            'quality_check': '🔬 代码质量',
            'code_fix': '🔧 代码修复',
            'general_help': '💡 使用帮助',
            'code_snippet_analysis': '📝 代码片段分析',
            'code_structure': '🏗️ 代码结构',
            'code_review': '👀 代码审查',
            'code_format': '✨ 代码格式化',
            'specific_question': '❓ 具体问题'
        }
        
        for suggestion_type, type_suggestions in suggestions_by_type.items():
            type_name = type_names.get(suggestion_type, suggestion_type)
            response += f"## {type_name}\n"
            
            for suggestion in type_suggestions[:2]:  # 每类最多显示2个建议
                response += f"**{suggestion['title']}**\n"
                response += f"{suggestion['description']}\n"
                response += f"示例：{suggestion['example']}\n\n"
        
        response += "\n您也可以：\n"
        response += "• 直接粘贴代码并询问具体问题\n"
        response += "• 使用更具体的关键词，如'分析'、'搜索'、'检查'等\n"
        response += "• 描述您想要实现的具体目标\n"
        
        return response
    
    def _get_next_steps(self, suggestions: List[Dict]) -> List[str]:
        """获取建议的下一步操作"""
        next_steps = []
        
        # 从建议中提取可执行的步骤
        for suggestion in suggestions[:5]:  # 最多5个步骤
            if 'example' in suggestion:
                next_steps.append(suggestion['example'])
        
        return next_steps

class TaskPlannerTool(BaseTool):
    """任务规划工具"""
    name: str = "plan_tasks"
    description: str = "分析用户需求并生成任务执行计划"
    
    def _run(self, user_request: str, available_agents: str) -> Dict[str, Any]:
        """规划任务执行计划"""
        try:
            # 解析可用的Agent
            agents = available_agents.split(',') if isinstance(available_agents, str) else available_agents
            
            # 基于用户请求生成任务计划
            plan = self._generate_execution_plan(user_request, agents)
            
            return {
                'success': True,
                'user_request': user_request,
                'execution_plan': plan,
                'estimated_duration': self._estimate_duration(plan),
                'parallel_tasks': self._identify_parallel_tasks(plan)
            }
            
        except Exception as e:
            return {'success': False, 'error': str(e)}
    
    def _generate_execution_plan(self, request: str, agents: List[str]) -> List[Dict[str, Any]]:
        """生成执行计划 - 使用智能意图理解"""
        plan = []
        
        # 1. 首先检测用户是否贴了代码
        code_snippets = self._extract_code_snippets(request)
        has_code = bool(code_snippets)
        
        # 2. 使用LLM理解用户意图
        intent_analysis = self._analyze_user_intent(request, has_code, code_snippets)
        
        # 3. 根据意图分析结果生成执行计划
        plan = self._build_plan_from_intent(intent_analysis, agents)
        
        # 4. 如果没有生成任何计划，提供用户建议
        if not plan:
            suggestions = self._generate_user_suggestions(request, agents)
            plan = self._create_default_plan_with_suggestions(request, agents, suggestions)
        
        return plan
    
    def _extract_code_snippets(self, request: str) -> List[Dict[str, str]]:
        """提取代码片段"""
        import re
        code_snippets = []
        
        # 匹配代码块 (```lang 或 ```)
        code_block_pattern = r'```(\w+)?\n?(.*?)\n?```'
        code_blocks = re.findall(code_block_pattern, request, re.DOTALL)
        
        for lang, code in code_blocks:
            if code.strip():
                code_snippets.append({
                    'language': lang or 'unknown',
                    'code': code.strip(),
                    'type': 'code_block'
                })
        
        # 匹配单行代码 (`code`)
        inline_code_pattern = r'`([^`]+)`'
        inline_codes = re.findall(inline_code_pattern, request)
        
        for code in inline_codes:
            if len(code) > 10 and any(char in code for char in ['.', '(', ')', '=', '{', '}']):
                code_snippets.append({
                    'language': 'unknown',
                    'code': code.strip(),
                    'type': 'inline_code'
                })
        
        # 检测可能的代码特征（没有markdown标记的代码）
        lines = request.split('\n')
        potential_code_lines = []
        
        for line in lines:
            line = line.strip()
            # 检测代码特征：函数定义、类定义、导入语句等
            if (line.startswith(('def ', 'class ', 'import ', 'from ')) or
                '=' in line and '(' in line or
                line.startswith(('@', 'async def', 'if __name__')) or
                any(keyword in line for keyword in ['function', 'const', 'let', 'var', 'public', 'private'])):
                potential_code_lines.append(line)
        
        if potential_code_lines and len(potential_code_lines) >= 2:
            code_snippets.append({
                'language': 'unknown',
                'code': '\n'.join(potential_code_lines),
                'type': 'detected_code'
            })
        
        return code_snippets
    
    def _analyze_user_intent(self, request: str, has_code: bool, code_snippets: List[Dict]) -> Dict[str, Any]:
        """使用LLM分析用户意图"""
        try:
            from utils.llm_factory import create_llm
            from langchain_core.messages import HumanMessage
            
            # 创建轻量级LLM进行意图分析
            llm = create_llm(temperature=0)
            
            # 构建提示
            prompt_template = """
你是一个代码分析系统的任务规划器。请分析用户的请求，理解其意图并返回JSON格式的分析结果。

用户请求: {request}

{code_context}

请返回以下格式的JSON：
{{
    "primary_intent": "主要意图(analyze/search/fix/explain/review/optimize/understand)",
    "secondary_intents": ["次要意图列表"],
    "targets": ["分析目标：project/code/function/class/file等"],
    "scope": "分析范围：full_project/directory/specific_files/code_snippet",
    "code_languages": ["检测到的编程语言"],
    "specific_requests": ["具体要求"],
    "complexity": "复杂度：simple/medium/complex",
    "confidence": "置信度：high/medium/low",
    "estimated_agents": ["建议使用的Agent"]
}}
"""
            
            code_context = ""
            if has_code:
                code_context = f"用户提供了代码片段：\n"
                for i, snippet in enumerate(code_snippets[:3]):  # 最多分析3个代码片段
                    code_context += f"代码片段{i+1} ({snippet['language']})：\n{snippet['code'][:200]}...\n\n"
            else:
                code_context = "用户没有提供具体的代码片段。"
            
            formatted_prompt = prompt_template.format(
                request=request[:1000],  # 限制长度
                code_context=code_context
            )
            
            response = llm.invoke([HumanMessage(content=formatted_prompt)])
            
            # 尝试解析JSON响应
            import json
            try:
                # 提取JSON部分
                content = response.content
                json_start = content.find('{')
                json_end = content.rfind('}') + 1
                if json_start >= 0 and json_end > json_start:
                    json_str = content[json_start:json_end]
                    intent_data = json.loads(json_str)
                else:
                    raise ValueError("No JSON found in response")
            except (json.JSONDecodeError, ValueError):
                # 如果解析失败，使用关键词分析作为后备
                intent_data = self._fallback_keyword_analysis(request, has_code, code_snippets)
            
            return intent_data
            
        except Exception as e:
            print(f"意图分析失败，使用关键词分析: {e}")
            # 发生错误时使用关键词分析作为后备
            return self._fallback_keyword_analysis(request, has_code, code_snippets)
    
    def _fallback_keyword_analysis(self, request: str, has_code: bool, code_snippets: List[Dict]) -> Dict[str, Any]:
        """关键词分析作为后备方案"""
        request_lower = request.lower()
        
        # 基础意图识别
        if any(kw in request_lower for kw in ['分析', 'analyze', '了解', '理解', '介绍']):
            primary_intent = 'analyze'
        elif any(kw in request_lower for kw in ['搜索', 'search', '查找', 'find', '寻找']):
            primary_intent = 'search'  
        elif any(kw in request_lower for kw in ['修复', 'fix', '修改', 'repair']):
            primary_intent = 'fix'
        elif any(kw in request_lower for kw in ['优化', 'optimize', '改进', 'improve']):
            primary_intent = 'optimize'
        elif any(kw in request_lower for kw in ['检查', 'check', '审查', 'review', '质量']):
            primary_intent = 'review'
        elif any(kw in request_lower for kw in ['解释', 'explain', '说明', '讲解']):
            primary_intent = 'explain'
        else:
            primary_intent = 'unknown'  # 无法识别的意图
        
        # 检测编程语言
        languages = []
        for snippet in code_snippets:
            if snippet['language'] != 'unknown':
                languages.append(snippet['language'])
        
        # 从代码内容推断语言
        all_code = ' '.join([s['code'] for s in code_snippets])
        if 'def ' in all_code or 'import ' in all_code:
            languages.append('python')
        if 'function' in all_code or 'const' in all_code or 'let' in all_code:
            languages.append('javascript')
        if 'public class' in all_code or 'private' in all_code:
            languages.append('java')
        
        return {
            'primary_intent': primary_intent,
            'secondary_intents': [],
            'targets': ['code' if has_code else 'project'],
            'scope': 'code_snippet' if has_code else 'full_project',
            'code_languages': list(set(languages)),
            'specific_requests': [request[:100]],
            'complexity': 'complex' if has_code else 'medium',
            'confidence': 'low' if primary_intent == 'unknown' else 'medium',
            'estimated_agents': self._estimate_agents_from_intent(primary_intent, has_code)
        }
    
    def _estimate_agents_from_intent(self, intent: str, has_code: bool) -> List[str]:
        """根据意图估算需要的Agent"""
        agent_mapping = {
            'analyze': ['DirectoryScannerAgent', 'ASTAnalyzerAgent', 'CodeDiagnosticianAgent'],
            'search': ['CodeQueryAgent', 'DirectoryScannerAgent'],
            'fix': ['CodeDiagnosticianAgent', 'CodeFixerAgent'],
            'optimize': ['CodeDiagnosticianAgent', 'CodeFixerAgent', 'ASTAnalyzerAgent'],
            'review': ['CodeDiagnosticianAgent', 'ASTAnalyzerAgent'],
            'explain': ['CodeQueryAgent', 'ASTAnalyzerAgent'],
            'understand': ['DirectoryScannerAgent', 'ASTAnalyzerAgent']
        }
        
        base_agents = agent_mapping.get(intent, [])
        
        # 如果有代码，优先使用代码分析Agent
        if has_code:
            if 'CodeQueryAgent' not in base_agents:
                base_agents.insert(0, 'CodeQueryAgent')
            if intent in ['analyze', 'explain', 'review']:
                if 'ASTAnalyzerAgent' not in base_agents:
                    base_agents.append('ASTAnalyzerAgent')
        
        return base_agents
    
    def _build_plan_from_intent(self, intent_analysis: Dict[str, Any], agents: List[str]) -> List[Dict[str, Any]]:
        """根据意图分析结果构建执行计划"""
        plan = []
        primary_intent = intent_analysis.get('primary_intent', 'analyze')
        scope = intent_analysis.get('scope', 'full_project')
        confidence = intent_analysis.get('confidence', 'medium')
        has_code = scope == 'code_snippet'
        estimated_agents = intent_analysis.get('estimated_agents', [])
        
        # 如果意图不明确，不生成计划，交给建议系统处理
        if primary_intent == 'unknown' or confidence == 'low':
            return []
        
        # 根据意图和范围生成任务
        task_id_counter = 1
        
        # 1. 如果是代码片段分析，优先分析代码
        if has_code and any('CodeQuery' in agent or 'code_query' in agent for agent in agents):
            plan.append({
                'task_id': f'analyze_code_{task_id_counter}',
                'agent': 'CodeQueryAgent',
                'description': '分析用户提供的代码片段',
                'priority': 1,
                'estimated_time': 30,
                'parameters': {
                    'analysis_type': 'code_snippet',
                    'intent': primary_intent
                }
            })
            task_id_counter += 1
        
        # 2. 根据主要意图添加相应的Agent
        if primary_intent in ['analyze', 'explain', 'understand'] and scope != 'code_snippet':
            if any('DirectoryScanner' in agent or 'directory' in agent for agent in agents):
                plan.append({
                    'task_id': f'scan_directory_{task_id_counter}',
                    'agent': 'DirectoryScannerAgent',
                    'description': '扫描项目目录结构',
                    'priority': 1 if not has_code else 2,
                    'estimated_time': 30
                })
                task_id_counter += 1
        
        if primary_intent in ['analyze', 'review', 'explain']:
            if any('ASTAnalyzer' in agent or 'ast_analyzer' in agent for agent in agents):
                dependencies = [f'scan_directory_{task_id_counter-1}'] if scope != 'code_snippet' else []
                plan.append({
                    'task_id': f'analyze_ast_{task_id_counter}',
                    'agent': 'ASTAnalyzerAgent', 
                    'description': 'AST分析和依赖关系分析',
                    'priority': 3,
                    'estimated_time': 120,
                    'dependencies': dependencies
                })
                task_id_counter += 1
        
        if primary_intent in ['analyze', 'review', 'fix', 'optimize']:
            if any('CodeDiagnostician' in agent or 'diagnostician' in agent for agent in agents):
                dependencies = []
                if scope != 'code_snippet' and task_id_counter > 1:
                    dependencies.append(f'scan_directory_1')
                    
                plan.append({
                    'task_id': f'diagnose_code_{task_id_counter}',
                    'agent': 'CodeDiagnosticianAgent',
                    'description': '代码质量诊断和问题检测',
                    'priority': 4,
                    'estimated_time': 90,
                    'dependencies': dependencies
                })
                task_id_counter += 1
        
        if primary_intent in ['fix', 'optimize']:
            if any('CodeFixer' in agent or 'fixer' in agent for agent in agents):
                plan.append({
                    'task_id': f'fix_code_{task_id_counter}',
                    'agent': 'CodeFixerAgent',
                    'description': '自动修复或优化代码',
                    'priority': 5,
                    'estimated_time': 60,
                    'dependencies': [f'diagnose_code_{task_id_counter-1}']
                })
        
        return plan
    
    def _generate_user_suggestions(self, request: str, agents: List[str]) -> List[Dict[str, str]]:
        """生成用户建议"""
        suggestions = []
        available_capabilities = self._get_available_capabilities(agents)
        
        # 基于可用Agent生成建议
        if 'DirectoryScannerAgent' in agents or 'directory' in agents:
            suggestions.extend([
                {
                    'type': 'project_analysis',
                    'title': '项目结构分析',
                    'description': '分析项目的目录结构、文件组织和技术栈',
                    'example': '"分析一下这个项目的结构" 或 "介绍一下这个项目"'
                },
                {
                    'type': 'project_overview',
                    'title': '项目概览',
                    'description': '获取项目的整体信息和统计数据',
                    'example': '"这个项目有多少文件？" 或 "项目用了哪些技术？"'
                }
            ])
        
        if 'CodeQueryAgent' in agents or 'code_query' in agents:
            suggestions.extend([
                {
                    'type': 'code_search',
                    'title': '代码搜索',
                    'description': '在项目中搜索特定的函数、类或代码模式',
                    'example': '"搜索所有的API接口" 或 "查找错误处理相关的代码"'
                },
                {
                    'type': 'code_snippet_analysis',
                    'title': '代码片段分析',
                    'description': '分析您提供的具体代码片段',
                    'example': '直接粘贴代码并问："这段代码有什么问题？"'
                }
            ])
        
        if 'ASTAnalyzerAgent' in agents or 'ast_analyzer' in agents:
            suggestions.extend([
                {
                    'type': 'dependency_analysis',
                    'title': '依赖关系分析',
                    'description': '生成函数调用图和模块依赖关系',
                    'example': '"生成函数调用图" 或 "分析模块之间的依赖关系"'
                },
                {
                    'type': 'code_structure',
                    'title': '代码结构分析',
                    'description': '分析代码的AST结构和架构设计',
                    'example': '"分析代码的架构设计" 或 "这个项目的代码是怎么组织的？"'
                }
            ])
        
        if 'CodeDiagnosticianAgent' in agents or 'diagnostician' in agents:
            suggestions.extend([
                {
                    'type': 'quality_check',
                    'title': '代码质量检查',
                    'description': '检查代码质量、安全性和性能问题',
                    'example': '"检查代码质量" 或 "有哪些潜在的安全问题？"'
                },
                {
                    'type': 'code_review',
                    'title': '代码审查',
                    'description': '对代码进行全面的审查和评估',
                    'example': '"帮我审查一下这段代码" 或 "代码有什么改进建议？"'
                }
            ])
        
        if 'CodeFixerAgent' in agents or 'fixer' in agents:
            suggestions.extend([
                {
                    'type': 'code_fix',
                    'title': '代码修复',
                    'description': '自动修复代码中的问题和格式',
                    'example': '"修复代码格式" 或 "自动优化这段代码"'
                },
                {
                    'type': 'code_format',
                    'title': '代码格式化',
                    'description': '使用Black等工具格式化代码',
                    'example': '"格式化Python代码" 或 "统一代码风格"'
                }
            ])
        
        # 添加通用建议
        suggestions.extend([
            {
                'type': 'general_help',
                'title': '使用帮助',
                'description': '了解如何更好地使用代码分析系统',
                'example': '"你能做什么？" 或 "有哪些功能？"'
            },
            {
                'type': 'specific_question',
                'title': '具体问题',
                'description': '询问关于代码的具体问题',
                'example': '"这个函数是做什么的？" 或 "为什么会报这个错误？"'
            }
        ])
        
        return suggestions
    
    def _get_available_capabilities(self, agents: List[str]) -> List[str]:
        """获取可用的功能"""
        capabilities = []
        
        agent_capabilities_map = {
            'DirectoryScannerAgent': ['项目分析', '目录扫描', '技术栈识别'],
            'CodeQueryAgent': ['代码搜索', '内容查找', '文件读取'],
            'ASTAnalyzerAgent': ['AST分析', '依赖关系', '调用图生成'],
            'CodeDiagnosticianAgent': ['质量检查', '问题诊断', '安全扫描'],
            'CodeFixerAgent': ['代码修复', '格式化', '自动优化']
        }
        
        for agent in agents:
            if agent in agent_capabilities_map:
                capabilities.extend(agent_capabilities_map[agent])
        
        return list(set(capabilities))
    
    def _create_default_plan_with_suggestions(self, request: str, agents: List[str], suggestions: List[Dict]) -> List[Dict[str, Any]]:
        """创建包含用户建议的默认计划"""
        # 如果有DirectoryScannerAgent，使用它作为默认
        if any('DirectoryScanner' in agent or 'directory' in agent for agent in agents):
            return [{
                'task_id': 'default_with_suggestions',
                'agent': 'DirectoryScannerAgent',
                'description': '提供项目概览和使用建议',
                'priority': 1,
                'estimated_time': 60,
                'parameters': {
                    'include_suggestions': True,
                    'user_suggestions': suggestions,
                    'original_request': request
                }
            }]
        
        # 否则使用第一个可用的Agent
        if agents:
            agent_name = agents[0]
            return [{
                'task_id': 'general_help_with_suggestions',
                'agent': agent_name,
                'description': f'提供帮助信息和使用建议',
                'priority': 1,
                'estimated_time': 30,
                'parameters': {
                    'include_suggestions': True,
                    'user_suggestions': suggestions,
                    'original_request': request
                }
            }]
        
        return []
    
    def _estimate_duration(self, plan: List[Dict]) -> int:
        """估算执行时间"""
        return sum(task.get('estimated_time', 30) for task in plan)
    
    def _identify_parallel_tasks(self, plan: List[Dict]) -> List[List[str]]:
        """识别可以并行执行的任务"""
        parallel_groups = []
        
        # 简单的并行任务识别：没有依赖关系的任务可以并行
        independent_tasks = []
        dependent_tasks = []
        
        for task in plan:
            if task.get('dependencies'):
                dependent_tasks.append(task['task_id'])
            else:
                independent_tasks.append(task['task_id'])
        
        if len(independent_tasks) > 1:
            parallel_groups.append(independent_tasks)
        
        return parallel_groups

class AgentCoordinatorTool(BaseTool):
    """Agent协调工具"""
    name: str = "coordinate_agents"
    description: str = "协调多个Agent的执行，管理任务依赖和结果传递"
    
    def _run(self, execution_plan: str, context: str = None) -> Dict[str, Any]:
        """协调Agent执行"""
        try:
            # 解析执行计划
            if isinstance(execution_plan, str):
                plan = json.loads(execution_plan)
            else:
                plan = execution_plan
            
            # 解析上下文
            ctx = json.loads(context) if context else {}
            
            coordination_result = {
                'success': True,
                'plan_received': plan,
                'context': ctx,
                'coordination_strategy': self._determine_coordination_strategy(plan),
                'next_actions': self._determine_next_actions(plan, ctx)
            }
            
            return coordination_result
            
        except Exception as e:
            return {'success': False, 'error': str(e)}
    
    def _determine_coordination_strategy(self, plan: List[Dict]) -> Dict[str, Any]:
        """确定协调策略"""
        has_dependencies = any(task.get('dependencies') for task in plan)
        parallel_tasks = len([task for task in plan if not task.get('dependencies')])
        
        return {
            'execution_mode': 'sequential' if has_dependencies else 'parallel',
            'parallel_task_count': parallel_tasks,
            'requires_result_passing': has_dependencies,
            'estimated_phases': self._calculate_execution_phases(plan)
        }
    
    def _calculate_execution_phases(self, plan: List[Dict]) -> List[List[str]]:
        """计算执行阶段"""
        phases = []
        remaining_tasks = plan.copy()
        completed_tasks = set()
        
        while remaining_tasks:
            current_phase = []
            
            # 找到当前可以执行的任务（所有依赖都已完成）
            for task in remaining_tasks[:]:
                dependencies = task.get('dependencies', [])
                if all(dep in completed_tasks for dep in dependencies):
                    current_phase.append(task['task_id'])
                    remaining_tasks.remove(task)
            
            if current_phase:
                phases.append(current_phase)
                completed_tasks.update(current_phase)
            else:
                # 如果没有任务可以执行，说明有循环依赖
                break
        
        return phases
    
    def _determine_next_actions(self, plan: List[Dict], context: Dict) -> List[Dict[str, Any]]:
        """确定下一步行动"""
        actions = []
        
        # 找到优先级最高且可以执行的任务
        executable_tasks = []
        completed_tasks = set(context.get('completed_tasks', []))
        
        for task in plan:
            dependencies = task.get('dependencies', [])
            if all(dep in completed_tasks for dep in dependencies):
                executable_tasks.append(task)
        
        # 按优先级排序
        executable_tasks.sort(key=lambda x: x.get('priority', 999))
        
        for task in executable_tasks[:3]:  # 最多返回3个下一步行动
            actions.append({
                'action_type': 'execute_agent',
                'agent': task['agent'],
                'task_id': task['task_id'],
                'description': task['description'],
                'parameters': task.get('parameters', {})
            })
        
        return actions

class ResultIntegratorTool(BaseTool):
    """结果整合工具"""
    name: str = "integrate_results"
    description: str = "整合多个Agent的执行结果，生成综合报告"
    
    def _run(self, agent_results: str, user_request: str) -> Dict[str, Any]:
        """整合Agent执行结果"""
        try:
            # 解析Agent结果
            if isinstance(agent_results, str):
                results = json.loads(agent_results)
            else:
                results = agent_results
            
            integrated_report = {
                'success': True,
                'user_request': user_request,
                'total_agents_executed': len(results),
                'execution_summary': self._generate_execution_summary(results),
                'consolidated_findings': self._consolidate_findings(results),
                'recommendations': self._generate_recommendations(results),
                'artifacts_generated': self._list_artifacts(results)
            }
            
            return integrated_report
            
        except Exception as e:
            return {'success': False, 'error': str(e)}
    
    def _generate_execution_summary(self, results: List[Dict]) -> Dict[str, Any]:
        """生成执行摘要"""
        successful_agents = [r for r in results if r.get('success', False)]
        failed_agents = [r for r in results if not r.get('success', False)]
        
        total_time = sum(r.get('execution_time', 0) for r in results)
        
        return {
            'total_agents': len(results),
            'successful_agents': len(successful_agents),
            'failed_agents': len(failed_agents),
            'success_rate': len(successful_agents) / len(results) if results else 0,
            'total_execution_time': total_time,
            'agent_performance': [
                {
                    'agent': r.get('agent_name', 'unknown'),
                    'success': r.get('success', False),
                    'execution_time': r.get('execution_time', 0),
                    'error': r.get('error')
                }
                for r in results
            ]
        }
    
    def _consolidate_findings(self, results: List[Dict]) -> Dict[str, Any]:
        """整合发现的问题和信息"""
        findings = {
            'code_issues': [],
            'project_structure': {},
            'code_metrics': {},
            'security_concerns': [],
            'performance_issues': []
        }
        
        for result in results:
            agent_name = result.get('agent_name', '')
            result_data = result.get('result', {})
            
            if 'DirectoryScanner' in agent_name:
                findings['project_structure'] = result_data
            elif 'CodeDiagnostician' in agent_name:
                if 'issues' in result_data:
                    findings['code_issues'].extend(result_data['issues'])
            elif 'ASTAnalyzer' in agent_name:
                if 'metrics' in result_data:
                    findings['code_metrics'] = result_data['metrics']
        
        return findings
    
    def _generate_recommendations(self, results: List[Dict]) -> List[Dict[str, str]]:
        """生成建议"""
        recommendations = []
        
        # 基于结果生成通用建议
        for result in results:
            if not result.get('success', False):
                recommendations.append({
                    'type': 'error',
                    'priority': 'high',
                    'description': f"Agent {result.get('agent_name', 'unknown')} 执行失败: {result.get('error', 'unknown error')}"
                })
        
        # 添加一些通用的最佳实践建议
        recommendations.extend([
            {
                'type': 'best_practice',
                'priority': 'medium', 
                'description': '定期运行代码质量检查以保持代码健康'
            },
            {
                'type': 'maintenance',
                'priority': 'low',
                'description': '考虑建立自动化的代码分析流水线'
            }
        ])
        
        return recommendations
    
    def _list_artifacts(self, results: List[Dict]) -> List[Dict[str, str]]:
        """列出生成的产物"""
        artifacts = []
        
        for result in results:
            result_data = result.get('result', {})
            if 'graphs_generated' in result_data:
                artifacts.append({
                    'type': 'visualization',
                    'name': 'Code Analysis Graphs',
                    'description': '生成的代码分析图表'
                })
            
            if 'fixes_applied' in result_data:
                artifacts.append({
                    'type': 'code_fix',
                    'name': 'Code Fixes',
                    'description': f"应用了 {result_data['fixes_applied']} 个代码修复"
                })
        
        return artifacts

class AISchedulerAgent(BaseAgent):
    """AI调度Agent - 增强版本，支持智能意图理解和用户建议"""
    
    def __init__(self):
        tools = [
            TaskPlannerTool(),
            AgentCoordinatorTool(),
            ResultIntegratorTool(),
            UserSuggestionTool()  # 添加用户建议工具
        ]
        super().__init__(
            name="AISchedulerAgent",
            description="通过AI理解用户意图，动态调度和协调其他Agent的工作，并提供智能建议",
            tools=tools
        )
        
        # 创建LLM
        self.llm = create_llm(temperature=0.1)  # 稍微提高创造性，但保持准确性
        
        # 创建提示模板
        self.prompt = ChatPromptTemplate.from_messages([
            ("system", SYSTEM_PROMPTS["ai_scheduler"]),
            ("human", "{input}"),
            ("placeholder", "{agent_scratchpad}")
        ])
        
        # 创建Agent
        self.agent = create_openai_tools_agent(self.llm, tools, self.prompt)
        self.agent_executor = AgentExecutor(
            agent=self.agent,
            tools=tools,
            verbose=True,
            handle_parsing_errors=True,
            max_iterations=10
        )
        
        # 存储可用的Agent实例
        self.available_agents = {}
        self.execution_history = []
        
    def register_agent(self, agent_name: str, agent_instance: BaseAgent):
        """注册可用的Agent"""
        self.available_agents[agent_name] = agent_instance
        
    def get_available_agents(self) -> List[str]:
        """获取可用Agent列表"""
        return list(self.available_agents.keys())
    
    def plan_tasks(self, user_request: str) -> Dict[str, Any]:
        """直接规划任务的便捷方法"""
        planner = TaskPlannerTool()
        return planner._run(user_request, ','.join(self.get_available_agents()))
    
    def provide_suggestions(self, user_request: str) -> Dict[str, Any]:
        """直接提供用户建议的便捷方法"""
        planner = TaskPlannerTool()
        suggestions = planner._generate_user_suggestions(user_request, self.get_available_agents())
        
        suggestion_tool = UserSuggestionTool()
        return suggestion_tool._run(
            user_request=user_request,
            available_agents=','.join(self.get_available_agents()),
            suggestions=json.dumps(suggestions)
        )
    
    async def execute(self, task: str, context: Dict[str, Any] = None) -> Dict[str, Any]:
        """执行AI调度任务"""
        start_time = time.time()
        
        try:
            # 准备输入，包含可用Agent信息
            input_data = {
                'input': task,
                'context': context or {},
                'available_agents': self.get_available_agents()
            }
            
            # 执行Agent
            result = await self.agent_executor.ainvoke(input_data)
            
            execution_time = time.time() - start_time
            
            return AgentResult(
                agent_name=self.name,
                task_id=context.get('task_id', 'unknown') if context else 'unknown',
                success=True,
                result=result,
                execution_time=execution_time,
                metadata={
                    'available_agents': self.get_available_agents(),
                    'tools_used': [tool.name for tool in self.tools]
                }
            ).dict()
            
        except Exception as e:
            execution_time = time.time() - start_time
            
            return AgentResult(
                agent_name=self.name,
                task_id=context.get('task_id', 'unknown') if context else 'unknown',
                success=False,
                result={},
                error=str(e),
                execution_time=execution_time
            ).dict()
    
    async def orchestrate_analysis(self, user_request: str, target_directory: str) -> Dict[str, Any]:
        """编排完整的代码分析流程"""
        try:
            # 1. 生成任务计划
            planner = TaskPlannerTool()
            plan_result = planner._run(user_request, ','.join(self.get_available_agents()))
            
            if not plan_result['success']:
                return {'success': False, 'error': '任务规划失败'}
            
            execution_plan = plan_result['execution_plan']
            
            # 2. 按计划执行Agent
            agent_results = []
            context = {'target_directory': target_directory, 'completed_tasks': []}
            
            for task in execution_plan:
                agent_name = task['agent']
                if agent_name in self.available_agents:
                    agent = self.available_agents[agent_name]
                    
                    # 构造任务描述
                    task_description = f"在目录 {target_directory} 中{task['description']}"
                    
                    # 执行Agent
                    result = await agent.execute(task_description, context)
                    agent_results.append(result)
                    
                    # 更新上下文
                    if result.get('success'):
                        context['completed_tasks'].append(task['task_id'])
                        context[f"{task['task_id']}_result"] = result
            
            # 3. 整合结果
            integrator = ResultIntegratorTool()
            final_result = integrator._run(json.dumps(agent_results), user_request)
            
            return final_result
            
        except Exception as e:
            return {'success': False, 'error': str(e)}
    
    def plan_tasks(self, user_request: str) -> Dict[str, Any]:
        """规划任务的便捷方法"""
        tool = TaskPlannerTool()
        return tool._run(user_request, ','.join(self.get_available_agents()))
    
    def coordinate_agents(self, execution_plan: List[Dict], context: Dict = None) -> Dict[str, Any]:
        """协调Agent执行的便捷方法"""
        tool = AgentCoordinatorTool()
        return tool._run(json.dumps(execution_plan), json.dumps(context or {}))
    
    def integrate_results(self, agent_results: List[Dict], user_request: str) -> Dict[str, Any]:
        """整合结果的便捷方法"""
        tool = ResultIntegratorTool()
        return tool._run(json.dumps(agent_results), user_request)