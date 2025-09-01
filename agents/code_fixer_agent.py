"""
代码修复Agent - 自动修复发现的问题
"""
import os
import re
import time
import subprocess
from typing import Any, Dict, List, Optional, Tuple
from langchain_core.tools import BaseTool
from langchain.agents import create_openai_tools_agent, AgentExecutor
from langchain_core.prompts import ChatPromptTemplate

try:
    import black
    BLACK_AVAILABLE = True
except ImportError:
    BLACK_AVAILABLE = False

try:
    import isort
    ISORT_AVAILABLE = True
except ImportError:
    ISORT_AVAILABLE = False

from core.base_agent import BaseAgent, AgentResult
from utils.file_utils import FileUtils
from utils.llm_factory import create_llm
from config import settings, SYSTEM_PROMPTS

class CodeFixer:
    """代码修复器"""
    
    def __init__(self):
        self.fixes_applied = []
        
    def fix_file(self, file_path: str, issues: List[Dict], 
                 backup: bool = True, dry_run: bool = False) -> Dict[str, Any]:
        """修复文件中的问题"""
        content = FileUtils.read_file_safe(file_path)
        if not content:
            return {'success': False, 'error': f'无法读取文件: {file_path}'}
        
        original_content = content
        lines = content.splitlines()
        
        # 按行号倒序排序，避免修改时行号变化
        sorted_issues = sorted(issues, key=lambda x: x.get('line', 0), reverse=True)
        
        fixes_applied = []
        
        for issue in sorted_issues:
            fix_result = self._apply_fix(lines, issue)
            if fix_result['success']:
                fixes_applied.append({
                    'issue': issue,
                    'fix_applied': fix_result['description']
                })
        
        # 重新组合内容
        fixed_content = '\n'.join(lines)
        
        # 如果不是试运行，写回文件
        if not dry_run and fixed_content != original_content:
            if backup:
                self._create_backup(file_path, original_content)
            
            try:
                with open(file_path, 'w', encoding='utf-8') as f:
                    f.write(fixed_content)
            except Exception as e:
                return {'success': False, 'error': f'写入文件失败: {e}'}
        
        return {
            'success': True,
            'file_path': file_path,
            'fixes_applied': len(fixes_applied),
            'fixes_details': fixes_applied,
            'original_lines': len(original_content.splitlines()),
            'fixed_lines': len(fixed_content.splitlines()),
            'dry_run': dry_run,
            'content_changed': fixed_content != original_content
        }
    
    def _apply_fix(self, lines: List[str], issue: Dict) -> Dict[str, Any]:
        """应用单个修复"""
        line_num = issue.get('line', 0) - 1  # 转换为0基索引
        rule = issue.get('rule', '')
        
        if line_num < 0 or line_num >= len(lines):
            return {'success': False, 'error': '行号超出范围'}
        
        original_line = lines[line_num]
        
        # 根据规则类型应用相应的修复
        if rule == 'trailing-whitespace':
            lines[line_num] = original_line.rstrip()
            return {'success': True, 'description': '移除行尾空白'}
        
        elif rule == 'line-too-long':
            # 简单的行拆分（在逗号或运算符处）
            if len(original_line) > 120:
                # 尝试在合适的位置拆分
                for split_char in [', ', ' and ', ' or ', ' + ', ' - ']:
                    if split_char in original_line:
                        indent = len(original_line) - len(original_line.lstrip())
                        parts = original_line.split(split_char)
                        if len(parts) > 1:
                            new_lines = []
                            current_line = parts[0]
                            for part in parts[1:]:
                                if len(current_line + split_char + part) <= 120:
                                    current_line += split_char + part
                                else:
                                    new_lines.append(current_line + split_char)
                                    current_line = ' ' * (indent + 4) + part
                            new_lines.append(current_line)
                            
                            # 替换原行并插入新行
                            lines[line_num] = new_lines[0]
                            for i, new_line in enumerate(new_lines[1:], 1):
                                lines.insert(line_num + i, new_line)
                            
                            return {'success': True, 'description': '拆分长行'}
            
        elif rule == 'mixed-indentation':
            # 将制表符转换为空格
            tab_size = 4
            lines[line_num] = original_line.expandtabs(tab_size)
            return {'success': True, 'description': '将制表符转换为空格'}
        
        elif rule == 'hardcoded-password':
            # 建议使用环境变量
            if '=' in original_line:
                var_name = original_line.split('=')[0].strip()
                comment = f"  # TODO: 使用环境变量或配置文件"
                lines[line_num] = f"{var_name} = os.getenv('{var_name.upper()}'){comment}"
                return {'success': True, 'description': '建议使用环境变量'}
        
        elif rule == 'unused-import':
            # 注释掉未使用的导入
            if original_line.strip().startswith(('import ', 'from ')):
                lines[line_num] = '# ' + original_line
                return {'success': True, 'description': '注释未使用的导入'}
        
        elif 'undefined-name' in rule or 'undefined-variable' in rule:
            # 对于未定义的变量，添加注释提醒
            lines[line_num] = original_line + '  # TODO: 检查变量定义'
            return {'success': True, 'description': '添加变量检查提醒'}
        
        return {'success': False, 'error': f'不支持的修复规则: {rule}'}
    
    def _create_backup(self, file_path: str, content: str):
        """创建备份文件"""
        backup_path = f"{file_path}.backup"
        try:
            with open(backup_path, 'w', encoding='utf-8') as f:
                f.write(content)
        except Exception:
            pass  # 备份失败不影响主要功能

class BlackFormatterTool(BaseTool):
    """Black代码格式化工具"""
    name: str = "format_with_black"
    description: str = "使用Black格式化Python代码"
    
    def _run(self, file_path: str, line_length: int = 88, dry_run: bool = False) -> Dict[str, Any]:
        """使用Black格式化代码"""
        if not BLACK_AVAILABLE:
            return {'success': False, 'error': 'Black未安装'}
        
        try:
            # 读取原始内容
            content = FileUtils.read_file_safe(file_path)
            if not content:
                return {'success': False, 'error': f'无法读取文件: {file_path}'}
            
            # 使用Black格式化
            try:
                formatted_content = black.format_str(
                    content, 
                    mode=black.FileMode(line_length=line_length)
                )
            except black.InvalidInput as e:
                return {'success': False, 'error': f'Black格式化失败: {e}'}
            
            # 检查是否有变化
            content_changed = formatted_content != content
            
            # 如果不是试运行且内容有变化，写回文件
            if not dry_run and content_changed:
                try:
                    with open(file_path, 'w', encoding='utf-8') as f:
                        f.write(formatted_content)
                except Exception as e:
                    return {'success': False, 'error': f'写入文件失败: {e}'}
            
            return {
                'success': True,
                'file_path': file_path,
                'content_changed': content_changed,
                'original_lines': len(content.splitlines()),
                'formatted_lines': len(formatted_content.splitlines()),
                'dry_run': dry_run
            }
            
        except Exception as e:
            return {'success': False, 'error': str(e)}

class IsortTool(BaseTool):
    """isort导入排序工具"""
    name: str = "sort_imports"
    description: str = "使用isort对导入语句进行排序"
    
    def _run(self, file_path: str, dry_run: bool = False) -> Dict[str, Any]:
        """排序导入语句"""
        if not ISORT_AVAILABLE:
            return {'success': False, 'error': 'isort未安装'}
        
        try:
            # 读取原始内容
            content = FileUtils.read_file_safe(file_path)
            if not content:
                return {'success': False, 'error': f'无法读取文件: {file_path}'}
            
            # 使用isort排序
            try:
                sorted_content = isort.code(content)
            except Exception as e:
                return {'success': False, 'error': f'isort排序失败: {e}'}
            
            # 检查是否有变化
            content_changed = sorted_content != content
            
            # 如果不是试运行且内容有变化，写回文件
            if not dry_run and content_changed:
                try:
                    with open(file_path, 'w', encoding='utf-8') as f:
                        f.write(sorted_content)
                except Exception as e:
                    return {'success': False, 'error': f'写入文件失败: {e}'}
            
            return {
                'success': True,
                'file_path': file_path,
                'content_changed': content_changed,
                'dry_run': dry_run
            }
            
        except Exception as e:
            return {'success': False, 'error': str(e)}

class AutoFixTool(BaseTool):
    """自动修复工具"""
    name: str = "auto_fix_issues"
    description: str = "根据代码问题列表自动修复常见问题"
    
    def _run(self, file_path: str, issues: str, backup: bool = True, 
             dry_run: bool = False) -> Dict[str, Any]:
        """自动修复代码问题"""
        try:
            # 解析问题列表
            import json
            try:
                issues_list = json.loads(issues) if isinstance(issues, str) else issues
            except json.JSONDecodeError:
                return {'success': False, 'error': '无法解析问题列表'}
            
            fixer = CodeFixer()
            result = fixer.fix_file(file_path, issues_list, backup, dry_run)
            
            return result
            
        except Exception as e:
            return {'success': False, 'error': str(e)}

class RefactorTool(BaseTool):
    """重构工具"""
    name: str = "refactor_code"
    description: str = "进行代码重构，如提取方法、重命名变量等"
    
    def _run(self, file_path: str, refactor_type: str, 
             target_name: str = None, new_name: str = None,
             line_start: int = None, line_end: int = None) -> Dict[str, Any]:
        """进行代码重构"""
        try:
            content = FileUtils.read_file_safe(file_path)
            if not content:
                return {'success': False, 'error': f'无法读取文件: {file_path}'}
            
            lines = content.splitlines()
            refactored = False
            
            if refactor_type == "extract_method":
                # 提取方法重构
                if line_start is not None and line_end is not None and target_name:
                    extracted_lines = lines[line_start-1:line_end]
                    method_def = f"\n    def {target_name}(self):\n"
                    method_body = '\n'.join(f"        {line}" for line in extracted_lines)
                    
                    # 插入新方法
                    lines.insert(line_start-1, method_def + method_body + "\n")
                    
                    # 替换原来的代码
                    for i in range(line_end - line_start + 1):
                        lines.pop(line_start)
                    lines.insert(line_start, f"        self.{target_name}()")
                    
                    refactored = True
            
            elif refactor_type == "rename_variable":
                # 重命名变量
                if target_name and new_name:
                    for i, line in enumerate(lines):
                        # 简单的变量重命名（需要更复杂的AST分析）
                        lines[i] = re.sub(rf'\b{re.escape(target_name)}\b', new_name, line)
                    refactored = True
            
            if refactored:
                # 写回文件
                try:
                    with open(file_path, 'w', encoding='utf-8') as f:
                        f.write('\n'.join(lines))
                except Exception as e:
                    return {'success': False, 'error': f'写入文件失败: {e}'}
            
            return {
                'success': True,
                'refactored': refactored,
                'refactor_type': refactor_type,
                'file_path': file_path
            }
            
        except Exception as e:
            return {'success': False, 'error': str(e)}

class CodeFixerAgent(BaseAgent):
    """代码修复Agent"""
    
    def __init__(self):
        tools = [
            AutoFixTool(),
            BlackFormatterTool(),
            IsortTool(),
            RefactorTool()
        ]
        super().__init__(
            name="CodeFixerAgent",
            description="基于诊断结果自动修复代码问题",
            tools=tools
        )
        
        # 创建LLM
        self.llm = create_llm(temperature=0)
        
        # 创建提示模板
        self.prompt = ChatPromptTemplate.from_messages([
            ("system", SYSTEM_PROMPTS["code_fixer"]),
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
        """执行代码修复任务"""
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
                    'black_available': BLACK_AVAILABLE,
                    'isort_available': ISORT_AVAILABLE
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
    
    def auto_fix(self, file_path: str, issues: List[Dict], **kwargs) -> Dict[str, Any]:
        """直接自动修复的便捷方法"""
        tool = AutoFixTool()
        import json
        return tool._run(file_path, json.dumps(issues), **kwargs)
    
    def format_with_black(self, file_path: str, **kwargs) -> Dict[str, Any]:
        """直接使用Black格式化的便捷方法"""
        tool = BlackFormatterTool()
        return tool._run(file_path, **kwargs)
    
    def sort_imports(self, file_path: str, **kwargs) -> Dict[str, Any]:
        """直接排序导入的便捷方法"""
        tool = IsortTool()
        return tool._run(file_path, **kwargs)
    
    def refactor_code(self, file_path: str, **kwargs) -> Dict[str, Any]:
        """直接重构代码的便捷方法"""
        tool = RefactorTool()
        return tool._run(file_path, **kwargs)