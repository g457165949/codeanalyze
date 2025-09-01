"""
代码诊断Agent - 分析代码质量，检测潜在问题
"""
import os
import time
import subprocess
import tempfile
from typing import Any, Dict, List, Optional, Tuple
from langchain_core.tools import BaseTool
from langchain.agents import create_openai_tools_agent, AgentExecutor
from langchain_core.prompts import ChatPromptTemplate

try:
    import pylint.lint
    import pylint.reporters.json_reporter
    PYLINT_AVAILABLE = True
except ImportError:
    PYLINT_AVAILABLE = False

try:
    import mypy.api
    MYPY_AVAILABLE = True
except ImportError:
    MYPY_AVAILABLE = False

try:
    import flake8.api.legacy as flake8
    FLAKE8_AVAILABLE = True
except ImportError:
    FLAKE8_AVAILABLE = False

from core.base_agent import BaseAgent, AgentResult
from utils.file_utils import FileUtils
from utils.llm_factory import create_llm
from config import settings, SYSTEM_PROMPTS

class CodeQualityAnalyzer:
    """代码质量分析器"""
    
    def __init__(self):
        self.issues = []
        self.metrics = {}
    
    def analyze_file(self, file_path: str) -> Dict[str, Any]:
        """分析单个文件的代码质量"""
        content = FileUtils.read_file_safe(file_path)
        if not content:
            return {'error': f'无法读取文件: {file_path}'}
        
        results = {
            'file_path': file_path,
            'issues': [],
            'metrics': self._calculate_metrics(content),
            'suggestions': []
        }
        
        # 基础代码质量检查
        results['issues'].extend(self._check_basic_quality(content, file_path))
        
        # 安全检查
        results['issues'].extend(self._security_check(content, file_path))
        
        # 性能检查
        results['issues'].extend(self._performance_check(content, file_path))
        
        # 可维护性检查
        results['issues'].extend(self._maintainability_check(content, file_path))
        
        return results
    
    def _calculate_metrics(self, content: str) -> Dict[str, Any]:
        """计算代码度量"""
        lines = content.splitlines()
        
        # 基础统计
        total_lines = len(lines)
        code_lines = len([line for line in lines if line.strip() and not line.strip().startswith('#')])
        comment_lines = len([line for line in lines if line.strip().startswith('#')])
        blank_lines = total_lines - code_lines - comment_lines
        
        # 计算复杂度指标
        cyclomatic_complexity = self._calculate_cyclomatic_complexity(content)
        
        return {
            'total_lines': total_lines,
            'code_lines': code_lines,
            'comment_lines': comment_lines,
            'blank_lines': blank_lines,
            'comment_ratio': comment_lines / max(code_lines, 1),
            'cyclomatic_complexity': cyclomatic_complexity,
            'avg_line_length': sum(len(line) for line in lines) / max(total_lines, 1),
            'long_lines': len([line for line in lines if len(line) > 120])
        }
    
    def _calculate_cyclomatic_complexity(self, content: str) -> int:
        """计算圈复杂度"""
        complexity = 1  # 基础复杂度
        
        # 简单的复杂度计算（基于关键字）
        keywords = ['if', 'elif', 'else', 'for', 'while', 'try', 'except', 'and', 'or']
        
        for line in content.splitlines():
            line = line.strip()
            for keyword in keywords:
                if f' {keyword} ' in f' {line} ' or line.startswith(f'{keyword} '):
                    complexity += 1
        
        return complexity
    
    def _check_basic_quality(self, content: str, file_path: str) -> List[Dict[str, Any]]:
        """基础代码质量检查"""
        issues = []
        lines = content.splitlines()
        
        for line_num, line in enumerate(lines, 1):
            # 检查行长度
            if len(line) > 120:
                issues.append({
                    'type': 'style',
                    'severity': 'warning',
                    'line': line_num,
                    'message': f'行长度超过120字符 ({len(line)}字符)',
                    'rule': 'line-too-long'
                })
            
            # 检查尾随空白
            if line.rstrip() != line:
                issues.append({
                    'type': 'style',
                    'severity': 'info',
                    'line': line_num,
                    'message': '行尾有多余空白字符',
                    'rule': 'trailing-whitespace'
                })
            
            # 检查制表符
            if '\t' in line:
                issues.append({
                    'type': 'style',
                    'severity': 'info',
                    'line': line_num,
                    'message': '使用制表符而不是空格',
                    'rule': 'mixed-indentation'
                })
            
            # 检查TODO注释
            if 'TODO' in line.upper() or 'FIXME' in line.upper():
                issues.append({
                    'type': 'maintainability',
                    'severity': 'info',
                    'line': line_num,
                    'message': '发现待办事项注释',
                    'rule': 'todo-comment'
                })
        
        return issues
    
    def _security_check(self, content: str, file_path: str) -> List[Dict[str, Any]]:
        """安全检查"""
        issues = []
        lines = content.splitlines()
        
        # 危险函数检查
        dangerous_functions = [
            'eval', 'exec', 'input', '__import__', 'compile',
            'open', 'subprocess.call', 'subprocess.run', 'os.system'
        ]
        
        for line_num, line in enumerate(lines, 1):
            line_lower = line.lower()
            
            # 检查危险函数
            for func in dangerous_functions:
                if func in line and not line.strip().startswith('#'):
                    issues.append({
                        'type': 'security',
                        'severity': 'warning',
                        'line': line_num,
                        'message': f'使用了潜在危险的函数: {func}',
                        'rule': 'dangerous-function'
                    })
            
            # 检查硬编码密码
            if any(keyword in line_lower for keyword in ['password', 'passwd', 'pwd']) and '=' in line:
                if not line.strip().startswith('#'):
                    issues.append({
                        'type': 'security',
                        'severity': 'error',
                        'line': line_num,
                        'message': '可能存在硬编码密码',
                        'rule': 'hardcoded-password'
                    })
            
            # 检查SQL注入风险
            if 'sql' in line_lower and ('format' in line_lower or '%' in line):
                issues.append({
                    'type': 'security',
                    'severity': 'warning',
                    'line': line_num,
                    'message': 'SQL查询可能存在注入风险',
                    'rule': 'sql-injection-risk'
                })
        
        return issues
    
    def _performance_check(self, content: str, file_path: str) -> List[Dict[str, Any]]:
        """性能检查"""
        issues = []
        lines = content.splitlines()
        
        for line_num, line in enumerate(lines, 1):
            line_stripped = line.strip()
            
            # 检查循环中的字符串拼接
            if ('for ' in line or 'while ' in line) and line_num < len(lines) - 1:
                next_lines = lines[line_num:line_num+5]  # 检查接下来5行
                for next_line in next_lines:
                    if '+=' in next_line and ('str' in next_line or '"' in next_line or "'" in next_line):
                        issues.append({
                            'type': 'performance',
                            'severity': 'warning',
                            'line': line_num,
                            'message': '循环中进行字符串拼接，考虑使用join()',
                            'rule': 'string-concatenation-in-loop'
                        })
                        break
            
            # 检查全局变量使用
            if line_stripped.startswith('global '):
                issues.append({
                    'type': 'performance',
                    'severity': 'info',
                    'line': line_num,
                    'message': '使用全局变量可能影响性能和可维护性',
                    'rule': 'global-variable'
                })
            
            # 检查重复计算
            if line_stripped.count('len(') > 1:
                issues.append({
                    'type': 'performance',
                    'severity': 'info',
                    'line': line_num,
                    'message': '同一行多次调用len()，考虑缓存结果',
                    'rule': 'repeated-calculation'
                })
        
        return issues
    
    def _maintainability_check(self, content: str, file_path: str) -> List[Dict[str, Any]]:
        """可维护性检查"""
        issues = []
        lines = content.splitlines()
        
        # 检查函数长度
        in_function = False
        function_start = 0
        indent_level = 0
        
        for line_num, line in enumerate(lines, 1):
            if line.strip().startswith('def '):
                in_function = True
                function_start = line_num
                indent_level = len(line) - len(line.lstrip())
            elif in_function:
                current_indent = len(line) - len(line.lstrip())
                if line.strip() and current_indent <= indent_level:
                    # 函数结束
                    function_length = line_num - function_start
                    if function_length > 50:
                        issues.append({
                            'type': 'maintainability',
                            'severity': 'warning',
                            'line': function_start,
                            'message': f'函数过长 ({function_length}行)，考虑拆分',
                            'rule': 'function-too-long'
                        })
                    in_function = False
        
        # 检查复杂的表达式
        for line_num, line in enumerate(lines, 1):
            if line.count('and') + line.count('or') > 3:
                issues.append({
                    'type': 'maintainability',
                    'severity': 'info',
                    'line': line_num,
                    'message': '复杂的布尔表达式，考虑简化',
                    'rule': 'complex-boolean-expression'
                })
        
        return issues

class PylintTool(BaseTool):
    """Pylint代码检查工具"""
    name: str = "run_pylint"
    description: str = "使用Pylint进行Python代码静态分析"
    
    def _run(self, file_path: str, config_file: str = None) -> Dict[str, Any]:
        """运行Pylint检查"""
        if not PYLINT_AVAILABLE:
            return {'success': False, 'error': 'Pylint未安装'}
        
        try:
            # 创建临时输出文件
            with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
                output_file = f.name
            
            # 构建pylint命令
            cmd = ['pylint', '--output-format=json', f'--reports=no', file_path]
            if config_file and os.path.exists(config_file):
                cmd.extend(['--rcfile', config_file])
            
            # 运行pylint
            result = subprocess.run(cmd, capture_output=True, text=True)
            
            issues = []
            if result.stdout:
                import json
                try:
                    pylint_output = json.loads(result.stdout)
                    for issue in pylint_output:
                        issues.append({
                            'type': issue.get('type', 'unknown'),
                            'severity': self._map_pylint_severity(issue.get('type', '')),
                            'line': issue.get('line', 0),
                            'column': issue.get('column', 0),
                            'message': issue.get('message', ''),
                            'rule': issue.get('message-id', ''),
                            'symbol': issue.get('symbol', '')
                        })
                except json.JSONDecodeError:
                    pass
            
            # 清理临时文件
            try:
                os.unlink(output_file)
            except:
                pass
            
            return {
                'success': True,
                'issues': issues,
                'return_code': result.returncode,
                'stderr': result.stderr if result.stderr else None
            }
            
        except Exception as e:
            return {'success': False, 'error': str(e)}
    
    def _map_pylint_severity(self, pylint_type: str) -> str:
        """映射Pylint类型到严重程度"""
        mapping = {
            'convention': 'info',
            'refactor': 'info',
            'warning': 'warning',
            'error': 'error',
            'fatal': 'error'
        }
        return mapping.get(pylint_type, 'info')

class Flake8Tool(BaseTool):
    """Flake8代码检查工具"""
    name: str = "run_flake8"
    description: str = "使用Flake8进行Python代码风格检查"
    
    def _run(self, file_path: str, max_line_length: int = 120) -> Dict[str, Any]:
        """运行Flake8检查"""
        if not FLAKE8_AVAILABLE:
            return {'success': False, 'error': 'Flake8未安装'}
        
        try:
            # 运行flake8
            cmd = ['flake8', '--format=json', f'--max-line-length={max_line_length}', file_path]
            result = subprocess.run(cmd, capture_output=True, text=True)
            
            issues = []
            if result.stdout:
                for line in result.stdout.strip().split('\n'):
                    if line:
                        try:
                            parts = line.split(':')
                            if len(parts) >= 4:
                                issues.append({
                                    'type': 'style',
                                    'severity': 'warning',
                                    'line': int(parts[1]),
                                    'column': int(parts[2]),
                                    'message': parts[3].strip(),
                                    'rule': parts[3].split()[0] if parts[3].strip() else 'unknown'
                                })
                        except (ValueError, IndexError):
                            continue
            
            return {
                'success': True,
                'issues': issues,
                'return_code': result.returncode
            }
            
        except Exception as e:
            return {'success': False, 'error': str(e)}

class CodeQualityTool(BaseTool):
    """代码质量分析工具"""
    name: str = "analyze_code_quality"
    description: str = "分析代码质量，检测潜在问题和改进建议"
    
    def _run(self, file_path: str, check_security: bool = True, 
             check_performance: bool = True, check_maintainability: bool = True) -> Dict[str, Any]:
        """分析代码质量"""
        try:
            # 检查是否为目录
            if os.path.isdir(file_path):
                # 如果是目录，扫描目录中的Python文件
                python_files = FileUtils.scan_directory(
                    file_path, 
                    include_extensions=['.py']
                )
                
                if not python_files:
                    return {
                        'success': True,
                        'error': '目录中没有找到Python文件',
                        'summary': {
                            'total_issues': 0,
                            'by_type': {},
                            'by_severity': {},
                            'quality_score': 100,
                            'code_lines': 0,
                            'comment_ratio': 0,
                            'complexity': 0
                        }
                    }
                
                # 分析所有文件并汇总结果
                all_issues = []
                total_metrics = {
                    'total_lines': 0,
                    'code_lines': 0,
                    'comment_lines': 0,
                    'cyclomatic_complexity': 0
                }
                
                analyzer = CodeQualityAnalyzer()
                
                for py_file in python_files:
                    file_result = analyzer.analyze_file(py_file)
                    if 'issues' in file_result:
                        all_issues.extend(file_result['issues'])
                    
                    if 'metrics' in file_result:
                        metrics = file_result['metrics']
                        total_metrics['total_lines'] += metrics.get('total_lines', 0)
                        total_metrics['code_lines'] += metrics.get('code_lines', 0)
                        total_metrics['comment_lines'] += metrics.get('comment_lines', 0)
                        total_metrics['cyclomatic_complexity'] += metrics.get('cyclomatic_complexity', 0)
                
                # 创建汇总结果
                result = {
                    'file_path': file_path,
                    'issues': all_issues,
                    'metrics': total_metrics,
                    'suggestions': []
                }
                
            else:
                # 如果是文件，按原来的逻辑处理
                analyzer = CodeQualityAnalyzer()
                result = analyzer.analyze_file(file_path)
                
                # 处理错误情况
                if 'error' in result:
                    return {'success': False, **result}
            
            # 根据参数过滤检查类型
            if not check_security:
                result['issues'] = [issue for issue in result['issues'] if issue['type'] != 'security']
            if not check_performance:
                result['issues'] = [issue for issue in result['issues'] if issue['type'] != 'performance']
            if not check_maintainability:
                result['issues'] = [issue for issue in result['issues'] if issue['type'] != 'maintainability']
            
            # 生成摘要
            result['summary'] = self._generate_summary(result)
            
            return {'success': True, **result}
            
        except Exception as e:
            return {'success': False, 'error': str(e)}
    
    def _generate_summary(self, result: Dict) -> Dict[str, Any]:
        """生成分析摘要"""
        issues = result.get('issues', [])
        metrics = result.get('metrics', {})
        
        # 按类型和严重程度统计问题
        by_type = {}
        by_severity = {}
        
        for issue in issues:
            issue_type = issue['type']
            severity = issue['severity']
            
            by_type[issue_type] = by_type.get(issue_type, 0) + 1
            by_severity[severity] = by_severity.get(severity, 0) + 1
        
        # 计算质量评分
        total_issues = len(issues)
        error_count = by_severity.get('error', 0)
        warning_count = by_severity.get('warning', 0)
        
        # 简单的评分算法
        score = 100
        score -= error_count * 10
        score -= warning_count * 5
        score -= by_severity.get('info', 0) * 1
        score = max(0, min(100, score))
        
        return {
            'total_issues': total_issues,
            'by_type': by_type,
            'by_severity': by_severity,
            'quality_score': score,
            'code_lines': metrics.get('code_lines', 0),
            'comment_ratio': round(metrics.get('comment_ratio', 0), 2),
            'complexity': metrics.get('cyclomatic_complexity', 0)
        }

class CodeDiagnosticianAgent(BaseAgent):
    """代码诊断Agent"""
    
    def __init__(self):
        tools = [
            CodeQualityTool(),
            PylintTool(),
            Flake8Tool()
        ]
        super().__init__(
            name="CodeDiagnosticianAgent",
            description="分析代码质量，检测潜在问题，提供改进建议",
            tools=tools
        )
        
        # 创建LLM
        self.llm = create_llm(temperature=0)
        
        # 创建提示模板
        self.prompt = ChatPromptTemplate.from_messages([
            ("system", SYSTEM_PROMPTS["code_diagnostician"]),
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
        """执行代码诊断任务"""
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
                    'pylint_available': PYLINT_AVAILABLE,
                    'flake8_available': FLAKE8_AVAILABLE,
                    'mypy_available': MYPY_AVAILABLE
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
    
    def analyze_quality(self, file_path: str, **kwargs) -> Dict[str, Any]:
        """直接分析代码质量的便捷方法"""
        tool = CodeQualityTool()
        return tool._run(file_path, **kwargs)
    
    def run_pylint(self, file_path: str, **kwargs) -> Dict[str, Any]:
        """直接运行Pylint的便捷方法"""
        tool = PylintTool()
        return tool._run(file_path, **kwargs)
    
    def run_flake8(self, file_path: str, **kwargs) -> Dict[str, Any]:
        """直接运行Flake8的便捷方法"""
        tool = Flake8Tool()
        return tool._run(file_path, **kwargs)