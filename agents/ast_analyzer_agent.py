"""
AST分析Agent - 使用ast、jedi、rope生成代码图表和静态分析
"""
import ast
import os
import time
import json
import inspect
import networkx as nx
import matplotlib.pyplot as plt
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple
from langchain_core.tools import BaseTool
from langchain.agents import create_openai_tools_agent, AgentExecutor
from langchain_core.prompts import ChatPromptTemplate

try:
    import jedi
    JEDI_AVAILABLE = True
except ImportError:
    JEDI_AVAILABLE = False

try:
    import rope.base.project
    import rope.contrib.autoimport
    from rope.base.libutils import path_to_resource
    ROPE_AVAILABLE = True
except ImportError:
    ROPE_AVAILABLE = False

from core.base_agent import BaseAgent, AgentResult
from utils.file_utils import FileUtils
from utils.llm_factory import create_llm
from config import settings, SYSTEM_PROMPTS

class PythonASTAnalyzer:
    """Python AST分析器"""
    
    def __init__(self):
        self.call_graph = nx.DiGraph()
        self.class_hierarchy = nx.DiGraph()
        self.imports = {}
        self.functions = {}
        self.classes = {}
        self.variables = {}
        
    def analyze_file(self, file_path: str) -> Dict[str, Any]:
        """分析单个Python文件"""
        content = FileUtils.read_file_safe(file_path)
        if not content:
            return {'error': f'无法读取文件: {file_path}'}
        
        try:
            tree = ast.parse(content, filename=file_path)
            visitor = ASTVisitor(file_path)
            visitor.visit(tree)
            
            return {
                'file_path': file_path,
                'functions': visitor.functions,
                'classes': visitor.classes,
                'imports': visitor.imports,
                'variables': visitor.variables,
                'function_calls': visitor.function_calls,
                'complexity': visitor.complexity,
                'lines_of_code': len(content.splitlines()),
                'ast_nodes': visitor.node_count
            }
        except SyntaxError as e:
            return {
                'file_path': file_path,
                'error': f'语法错误: {e}',
                'line': e.lineno,
                'offset': e.offset
            }
        except Exception as e:
            return {
                'file_path': file_path,
                'error': f'分析错误: {str(e)}'
            }
    
    def build_call_graph(self, analysis_results: List[Dict]) -> nx.DiGraph:
        """构建函数调用图"""
        graph = nx.DiGraph()
        
        # 添加所有函数作为节点
        for result in analysis_results:
            if 'functions' in result:
                file_path = result['file_path']
                for func_name, func_info in result['functions'].items():
                    node_id = f"{file_path}::{func_name}"
                    graph.add_node(node_id, **func_info, file_path=file_path)
        
        # 添加调用关系作为边
        for result in analysis_results:
            if 'function_calls' in result:
                file_path = result['file_path']
                for caller, callees in result['function_calls'].items():
                    caller_id = f"{file_path}::{caller}"
                    for callee in callees:
                        # 尝试解析被调用函数的完整路径
                        callee_id = f"{file_path}::{callee}"
                        if graph.has_node(callee_id):
                            graph.add_edge(caller_id, callee_id)
        
        return graph
    
    def build_class_hierarchy(self, analysis_results: List[Dict]) -> nx.DiGraph:
        """构建类继承图"""
        graph = nx.DiGraph()
        
        for result in analysis_results:
            if 'classes' in result:
                file_path = result['file_path']
                for class_name, class_info in result['classes'].items():
                    node_id = f"{file_path}::{class_name}"
                    graph.add_node(node_id, **class_info, file_path=file_path)
                    
                    # 添加继承关系
                    for base in class_info.get('bases', []):
                        base_id = f"{file_path}::{base}"
                        if graph.has_node(base_id):
                            graph.add_edge(base_id, node_id)
        
        return graph

class ASTVisitor(ast.NodeVisitor):
    """AST访问器"""
    
    def __init__(self, file_path: str):
        self.file_path = file_path
        self.functions = {}
        self.classes = {}
        self.imports = []
        self.variables = {}
        self.function_calls = {}
        self.complexity = 0
        self.node_count = 0
        self.current_function = None
        self.current_class = None
    
    def visit(self, node):
        self.node_count += 1
        super().visit(node)
    
    def visit_FunctionDef(self, node):
        func_info = {
            'name': node.name,
            'line_start': node.lineno,
            'line_end': node.end_lineno or node.lineno,
            'args': [arg.arg for arg in node.args.args],
            'decorators': [self._get_decorator_name(d) for d in node.decorator_list],
            'docstring': ast.get_docstring(node),
            'is_async': False,
            'returns': self._get_annotation_name(node.returns) if node.returns else None
        }
        
        self.functions[node.name] = func_info
        
        # 计算复杂度
        old_function = self.current_function
        self.current_function = node.name
        self.function_calls[node.name] = []
        
        # 访问函数体
        for stmt in node.body:
            self.visit(stmt)
        
        self.current_function = old_function
    
    def visit_AsyncFunctionDef(self, node):
        # 异步函数处理
        self.visit_FunctionDef(node)
        if node.name in self.functions:
            self.functions[node.name]['is_async'] = True
    
    def visit_ClassDef(self, node):
        class_info = {
            'name': node.name,
            'line_start': node.lineno,
            'line_end': node.end_lineno or node.lineno,
            'bases': [self._get_name(base) for base in node.bases],
            'decorators': [self._get_decorator_name(d) for d in node.decorator_list],
            'docstring': ast.get_docstring(node),
            'methods': [],
            'attributes': []
        }
        
        self.classes[node.name] = class_info
        
        old_class = self.current_class
        self.current_class = node.name
        
        # 访问类体
        for stmt in node.body:
            if isinstance(stmt, ast.FunctionDef):
                class_info['methods'].append(stmt.name)
            self.visit(stmt)
        
        self.current_class = old_class
    
    def visit_Import(self, node):
        for alias in node.names:
            self.imports.append({
                'type': 'import',
                'module': alias.name,
                'alias': alias.asname,
                'line': node.lineno
            })
    
    def visit_ImportFrom(self, node):
        for alias in node.names:
            self.imports.append({
                'type': 'from_import',
                'module': node.module,
                'name': alias.name,
                'alias': alias.asname,
                'line': node.lineno,
                'level': node.level
            })
    
    def visit_Call(self, node):
        if self.current_function:
            func_name = self._get_name(node.func)
            if func_name and func_name not in self.function_calls[self.current_function]:
                self.function_calls[self.current_function].append(func_name)
        
        # 计算圈复杂度
        if isinstance(node.func, ast.Name) and node.func.id in ['if', 'while', 'for']:
            self.complexity += 1
        
        self.generic_visit(node)
    
    def visit_If(self, node):
        self.complexity += 1
        self.generic_visit(node)
    
    def visit_For(self, node):
        self.complexity += 1
        self.generic_visit(node)
    
    def visit_While(self, node):
        self.complexity += 1
        self.generic_visit(node)
    
    def visit_Try(self, node):
        self.complexity += len(node.handlers)
        self.generic_visit(node)
    
    def _get_name(self, node):
        """获取节点名称"""
        if isinstance(node, ast.Name):
            return node.id
        elif isinstance(node, ast.Attribute):
            return f"{self._get_name(node.value)}.{node.attr}"
        return str(node)
    
    def _get_decorator_name(self, node):
        """获取装饰器名称"""
        return self._get_name(node)
    
    def _get_annotation_name(self, node):
        """获取类型注解名称"""
        return self._get_name(node)

class ASTAnalysisTool(BaseTool):
    """AST分析工具"""
    name: str = "analyze_ast"
    description: str = "分析Python代码的AST结构，生成调用图和类图"
    
    def _run(self, directory: str, include_files: str = None, 
             generate_graphs: bool = True, output_dir: str = None) -> Dict[str, Any]:
        """执行AST分析"""
        try:
            analyzer = PythonASTAnalyzer()
            
            # 获取Python文件列表
            if include_files:
                files = [f.strip() for f in include_files.split(',')]
                files = [f for f in files if f.endswith('.py') and os.path.exists(f)]
            else:
                files = FileUtils.scan_directory(directory, ['.py'])
            
            if not files:
                return {'success': False, 'error': '未找到Python文件'}
            
            # 分析所有文件
            analysis_results = []
            for file_path in files[:50]:  # 限制文件数量
                result = analyzer.analyze_file(file_path)
                analysis_results.append(result)
            
            # 构建图
            call_graph = analyzer.build_call_graph(analysis_results)
            class_graph = analyzer.build_class_hierarchy(analysis_results)
            
            result = {
                'success': True,
                'total_files': len(analysis_results),
                'analysis_results': analysis_results,
                'call_graph_stats': {
                    'nodes': call_graph.number_of_nodes(),
                    'edges': call_graph.number_of_edges()
                },
                'class_graph_stats': {
                    'nodes': class_graph.number_of_nodes(),
                    'edges': class_graph.number_of_edges()
                }
            }
            
            # 生成图形文件
            if generate_graphs and output_dir:
                self._generate_graph_images(call_graph, class_graph, output_dir)
                result['graphs_generated'] = True
            
            return result
            
        except Exception as e:
            return {'success': False, 'error': str(e)}
    
    def _generate_graph_images(self, call_graph: nx.DiGraph, class_graph: nx.DiGraph, output_dir: str):
        """生成图形图像文件"""
        os.makedirs(output_dir, exist_ok=True)
        
        plt.figure(figsize=(12, 8))
        
        # 生成调用图
        if call_graph.number_of_nodes() > 0 and call_graph.number_of_nodes() < 100:
            plt.subplot(1, 2, 1)
            pos = nx.spring_layout(call_graph, k=1, iterations=50)
            nx.draw(call_graph, pos, with_labels=True, node_color='lightblue',
                   node_size=500, font_size=8, font_weight='bold')
            plt.title('Function Call Graph')
            
            call_graph_path = os.path.join(output_dir, 'call_graph.png')
            plt.savefig(call_graph_path, dpi=300, bbox_inches='tight')
        
        # 生成类图
        if class_graph.number_of_nodes() > 0 and class_graph.number_of_nodes() < 50:
            plt.subplot(1, 2, 2)
            pos = nx.spring_layout(class_graph, k=1, iterations=50)
            nx.draw(class_graph, pos, with_labels=True, node_color='lightgreen',
                   node_size=800, font_size=10, font_weight='bold')
            plt.title('Class Hierarchy')
            
            class_graph_path = os.path.join(output_dir, 'class_graph.png')
            plt.savefig(class_graph_path, dpi=300, bbox_inches='tight')
        
        plt.tight_layout()
        plt.close()

class JediAnalysisTool(BaseTool):
    """Jedi代码补全和分析工具"""
    name: str = "jedi_analysis"
    description: str = "使用Jedi进行Python代码智能分析和补全"
    
    def _run(self, file_path: str, line: int = None, column: int = None, 
             analysis_type: str = "definitions") -> Dict[str, Any]:
        """使用Jedi分析代码"""
        if not JEDI_AVAILABLE:
            return {'success': False, 'error': 'Jedi未安装'}
        
        try:
            content = FileUtils.read_file_safe(file_path)
            if not content:
                return {'success': False, 'error': f'无法读取文件: {file_path}'}
            
            # 创建Jedi脚本
            script = jedi.Script(code=content, path=file_path)
            
            if analysis_type == "definitions":
                # 获取所有定义
                names = script.get_names(all_scopes=True, definitions=True)
                definitions = []
                for name in names:
                    definitions.append({
                        'name': name.name,
                        'type': name.type,
                        'line': name.line,
                        'column': name.column,
                        'description': name.description,
                        'full_name': name.full_name
                    })
                return {'success': True, 'definitions': definitions}
            
            elif analysis_type == "completions" and line and column:
                # 获取补全建议
                completions = script.complete(line=line, column=column)
                suggestions = []
                for completion in completions:
                    suggestions.append({
                        'name': completion.name,
                        'complete': completion.complete,
                        'type': completion.type,
                        'description': completion.description
                    })
                return {'success': True, 'completions': suggestions}
            
            elif analysis_type == "goto" and line and column:
                # 跳转到定义
                definitions = script.goto(line=line, column=column, follow_imports=True)
                goto_results = []
                for definition in definitions:
                    goto_results.append({
                        'name': definition.name,
                        'line': definition.line,
                        'column': definition.column,
                        'module_path': definition.module_path,
                        'description': definition.description
                    })
                return {'success': True, 'goto_results': goto_results}
            
            return {'success': False, 'error': f'不支持的分析类型: {analysis_type}'}
            
        except Exception as e:
            return {'success': False, 'error': str(e)}

class ASTAnalyzerAgent(BaseAgent):
    """AST分析Agent"""
    
    def __init__(self):
        tools = [
            ASTAnalysisTool(),
            JediAnalysisTool()
        ]
        super().__init__(
            name="ASTAnalyzerAgent",
            description="使用AST、Jedi等工具进行代码静态分析，生成调用图和类图",
            tools=tools
        )
        
        # 创建LLM
        self.llm = create_llm(temperature=0)
        
        # 创建提示模板
        self.prompt = ChatPromptTemplate.from_messages([
            ("system", SYSTEM_PROMPTS["ast_analyzer"]),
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
            max_iterations=5
        )
    
    async def execute(self, task: str, context: Dict[str, Any] = None) -> Dict[str, Any]:
        """执行AST分析任务"""
        start_time = time.time()
        
        try:
            # 准备输入
            input_data = {
                'input': task,
                'context': context or {}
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
                    'tools_used': [tool.name for tool in self.tools],
                    'jedi_available': JEDI_AVAILABLE,
                    'rope_available': ROPE_AVAILABLE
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
    
    def analyze_ast(self, directory: str, **kwargs) -> Dict[str, Any]:
        """直接进行AST分析的便捷方法"""
        tool = ASTAnalysisTool()
        return tool._run(directory, **kwargs)
    
    def jedi_analysis(self, file_path: str, **kwargs) -> Dict[str, Any]:
        """直接进行Jedi分析的便捷方法"""
        tool = JediAnalysisTool()
        return tool._run(file_path, **kwargs)