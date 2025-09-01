"""
代码查询Agent - 负责搜索和查找代码片段
"""
import re
import os
import time
from typing import Any, Dict, List, Optional
from langchain_core.tools import BaseTool, tool
from langchain.agents import create_openai_tools_agent, AgentExecutor
from langchain_core.prompts import ChatPromptTemplate

from core.base_agent import BaseAgent, AgentResult
from utils.file_utils import FileUtils
from utils.llm_factory import create_llm
from config import settings, SYSTEM_PROMPTS

class CodeSearchTool(BaseTool):
    """代码搜索工具"""
    name: str = "code_search"
    description: str = "在指定目录中搜索代码内容，支持文本搜索和正则表达式搜索"
    
    def _run(self, directory: str, pattern: str, use_regex: bool = False, 
             case_sensitive: bool = False, file_extensions: str = None) -> Dict[str, Any]:
        """执行代码搜索"""
        try:
            # 解析文件扩展名
            extensions = None
            if file_extensions:
                extensions = [ext.strip() for ext in file_extensions.split(',')]
            
            # 扫描文件
            files = FileUtils.scan_directory(directory, extensions)[:settings.max_files_per_scan]
            
            all_results = []
            for file_path in files:
                results = FileUtils.search_in_file(file_path, pattern, use_regex, case_sensitive)
                all_results.extend(results)
            
            # 按文件分组结果
            grouped_results = {}
            for result in all_results:
                file_path = result['file_path']
                if file_path not in grouped_results:
                    grouped_results[file_path] = []
                grouped_results[file_path].append(result)
            
            return {
                'success': True,
                'total_files_scanned': len(files),
                'total_matches': len(all_results),
                'matches_by_file': grouped_results,
                'pattern': pattern,
                'use_regex': use_regex,
                'case_sensitive': case_sensitive
            }
        except Exception as e:
            return {'success': False, 'error': str(e)}

class FileListTool(BaseTool):
    """文件列表工具"""
    name: str = "list_files"
    description: str = "列出指定目录中的代码文件"
    
    def _run(self, directory: str, file_extensions: str = None) -> Dict[str, Any]:
        """获取文件列表"""
        try:
            extensions = None
            if file_extensions:
                extensions = [ext.strip() for ext in file_extensions.split(',')]
            
            files = FileUtils.scan_directory(directory, extensions)
            file_info_list = []
            
            for file_path in files[:settings.max_files_per_scan]:
                info = FileUtils.get_file_info(file_path)
                file_info_list.append(info)
            
            return {
                'success': True,
                'total_files': len(file_info_list),
                'files': file_info_list
            }
        except Exception as e:
            return {'success': False, 'error': str(e)}

class ReadFileTool(BaseTool):
    """读取文件工具"""
    name: str = "read_file"
    description: str = "读取指定文件的内容"
    
    def _run(self, file_path: str, start_line: int = None, end_line: int = None) -> Dict[str, Any]:
        """读取文件内容"""
        try:
            content = FileUtils.read_file_safe(file_path)
            if content is None:
                return {'success': False, 'error': f'无法读取文件: {file_path}'}
            
            lines = content.splitlines()
            
            if start_line is not None or end_line is not None:
                start = (start_line - 1) if start_line else 0
                end = end_line if end_line else len(lines)
                lines = lines[start:end]
                content = '\n'.join(lines)
            
            return {
                'success': True,
                'file_path': file_path,
                'content': content,
                'total_lines': len(content.splitlines()),
                'file_info': FileUtils.get_file_info(file_path)
            }
        except Exception as e:
            return {'success': False, 'error': str(e)}

class CodeQueryAgent(BaseAgent):
    """代码查询Agent"""
    
    def __init__(self):
        tools = [
            CodeSearchTool(),
            FileListTool(), 
            ReadFileTool()
        ]
        super().__init__(
            name="CodeQueryAgent",
            description="负责在代码库中搜索和查找代码片段、函数、类等",
            tools=tools
        )
        
        # 创建LLM
        self.llm = create_llm(temperature=0)
        
        # 创建提示模板
        self.prompt = ChatPromptTemplate.from_messages([
            ("system", SYSTEM_PROMPTS["code_query"]),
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
        """执行代码查询任务"""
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
                    'model': settings.openai_model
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
    
    def search_code(self, directory: str, pattern: str, **kwargs) -> Dict[str, Any]:
        """直接搜索代码的便捷方法"""
        tool = CodeSearchTool()
        return tool._run(directory, pattern, **kwargs)
    
    def list_files(self, directory: str, **kwargs) -> Dict[str, Any]:
        """直接列出文件的便捷方法"""
        tool = FileListTool()
        return tool._run(directory, **kwargs)
    
    def read_file(self, file_path: str, **kwargs) -> Dict[str, Any]:
        """直接读取文件的便捷方法"""
        tool = ReadFileTool()
        return tool._run(file_path, **kwargs)