"""
目录扫描Agent - 负责分析项目文件结构
"""
import os
import time
import json
from pathlib import Path
from collections import defaultdict, Counter
from typing import Any, Dict, List, Optional, Set
from langchain_core.tools import BaseTool
from langchain.agents import create_openai_tools_agent, AgentExecutor
from langchain_core.prompts import ChatPromptTemplate

from core.base_agent import BaseAgent, AgentResult
from utils.file_utils import FileUtils
from utils.llm_factory import create_llm
from config import settings, SYSTEM_PROMPTS

class DirectoryAnalysisTool(BaseTool):
    """目录分析工具"""
    name: str = "analyze_directory"
    description: str = "分析目录结构，生成项目文件统计和结构信息"
    
    def _run(self, directory: str, max_depth: int = 10, include_hidden: bool = False) -> Dict[str, Any]:
        """分析目录结构"""
        try:
            if not os.path.exists(directory):
                return {'success': False, 'error': f'目录不存在: {directory}'}
            
            result = {
                'success': True,
                'root_directory': directory,
                'structure': self._build_tree_structure(directory, max_depth, include_hidden),
                'statistics': self._generate_statistics(directory, include_hidden),
                'project_info': self._analyze_project_type(directory)
            }
            
            return result
        except Exception as e:
            return {'success': False, 'error': str(e)}
    
    def _build_tree_structure(self, root_path: str, max_depth: int, include_hidden: bool) -> Dict[str, Any]:
        """构建目录树结构"""
        def should_ignore(name: str, path: str) -> bool:
            # 忽略隐藏文件/目录
            if not include_hidden and name.startswith('.'):
                return True
            
            # 使用配置中的忽略模式
            ignore_patterns = {
                '__pycache__', '.git', '.svn', '.hg', 'node_modules',
                '.pytest_cache', '.mypy_cache', '.tox', 'venv', 'env',
                '.venv', '.env', 'target', 'build', 'dist', '.idea',
                '.vscode', '.DS_Store', 'Thumbs.db', '.next', '.nuxt',
                'coverage', '.nyc_output', '.coverage', 'logs', 'tmp', 
                'temp', 'vendor', 'bower_components', '.sass-cache',
                '.gradle', '.m2', '.npm', '.yarn', '.terraform',
                '.vagrant', '.docker', '.eggs', '.egg-info', 
                '.dist-info', 'htmlcov', '.hypothesis'
            }
            
            # 检查环境变量中的自定义忽略模式
            if settings.custom_exclude_patterns:
                custom_list = [pattern.strip().replace('\\.', '.').replace('\\', '') 
                             for pattern in settings.custom_exclude_patterns.split(',') if pattern.strip()]
                ignore_patterns.update(custom_list)
            
            return name in ignore_patterns
        
        def build_tree(path: str, current_depth: int = 0) -> Dict[str, Any]:
            if current_depth >= max_depth:
                return {'type': 'directory', 'truncated': True}
            
            name = os.path.basename(path)
            if os.path.isfile(path):
                stat = os.stat(path)
                return {
                    'type': 'file',
                    'size': stat.st_size,
                    'extension': Path(path).suffix,
                    'modified': stat.st_mtime
                }
            
            children = {}
            try:
                for item in sorted(os.listdir(path)):
                    item_path = os.path.join(path, item)
                    if not should_ignore(item, item_path):
                        children[item] = build_tree(item_path, current_depth + 1)
            except PermissionError:
                return {'type': 'directory', 'error': 'Permission denied'}
            
            return {'type': 'directory', 'children': children}
        
        return build_tree(root_path)
    
    def _generate_statistics(self, directory: str, include_hidden: bool) -> Dict[str, Any]:
        """生成目录统计信息"""
        stats = {
            'total_files': 0,
            'total_directories': 0,
            'total_size': 0,
            'file_types': Counter(),
            'language_stats': Counter(),
            'largest_files': [],
            'file_size_distribution': {'small': 0, 'medium': 0, 'large': 0, 'xlarge': 0}
        }
        
        # 编程语言映射
        lang_mapping = {
            '.py': 'Python', '.js': 'JavaScript', '.ts': 'TypeScript',
            '.java': 'Java', '.cpp': 'C++', '.c': 'C', '.h': 'C/C++',
            '.hpp': 'C++', '.go': 'Go', '.rs': 'Rust', '.rb': 'Ruby',
            '.php': 'PHP', '.cs': 'C#', '.swift': 'Swift', '.kt': 'Kotlin',
            '.scala': 'Scala', '.r': 'R', '.m': 'Objective-C',
            '.sql': 'SQL', '.sh': 'Shell', '.bash': 'Bash',
            '.ps1': 'PowerShell', '.html': 'HTML', '.css': 'CSS',
            '.scss': 'SCSS', '.less': 'LESS', '.vue': 'Vue',
            '.jsx': 'React', '.tsx': 'React/TypeScript'
        }
        
        file_info_list = []
        
        for root, dirs, files in os.walk(directory):
            # 过滤隐藏目录和常见的忽略目录
            if not include_hidden:
                ignore_dirs = {
                    '__pycache__', 'node_modules', '.git', '.svn', '.hg',
                    '.pytest_cache', '.mypy_cache', '.tox', 'venv', 'env',
                    '.venv', 'target', 'build', 'dist', '.idea', '.vscode',
                    '.next', '.nuxt', 'coverage', '.nyc_output', '.coverage',
                    'logs', 'tmp', 'temp', 'vendor', 'bower_components',
                    '.sass-cache', '.gradle', '.m2', '.npm', '.yarn',
                    '.terraform', '.vagrant', '.docker', '.eggs',
                    '.egg-info', '.dist-info', 'htmlcov', '.hypothesis'
                }
                
                # 添加环境变量中的自定义忽略目录
                if settings.custom_exclude_patterns:
                    custom_list = [pattern.strip().replace(r'\.', '.').replace('\\', '') 
                                 for pattern in settings.custom_exclude_patterns.split(',') if pattern.strip()]
                    ignore_dirs.update(custom_list)
                
                # 从dirs列表中移除要忽略的目录，防止os.walk进入这些目录
                dirs_to_remove = []
                for d in dirs:
                    if d.startswith('.') or d in ignore_dirs:
                        dirs_to_remove.append(d)
                
                for d in dirs_to_remove:
                    dirs.remove(d)
            
            stats['total_directories'] += len(dirs)
            
            for file in files:
                if not include_hidden and file.startswith('.'):
                    continue
                
                file_path = os.path.join(root, file)
                try:
                    file_stat = os.stat(file_path)
                    file_size = file_stat.st_size
                    
                    stats['total_files'] += 1
                    stats['total_size'] += file_size
                    
                    # 文件扩展名统计
                    ext = Path(file).suffix.lower()
                    stats['file_types'][ext] += 1
                    
                    # 编程语言统计
                    if ext in lang_mapping:
                        stats['language_stats'][lang_mapping[ext]] += 1
                    
                    # 文件大小分布
                    if file_size < 1024:  # < 1KB
                        stats['file_size_distribution']['small'] += 1
                    elif file_size < 100 * 1024:  # < 100KB
                        stats['file_size_distribution']['medium'] += 1
                    elif file_size < 1024 * 1024:  # < 1MB
                        stats['file_size_distribution']['large'] += 1
                    else:  # >= 1MB
                        stats['file_size_distribution']['xlarge'] += 1
                    
                    # 记录文件信息用于找出最大文件
                    file_info_list.append({
                        'path': file_path,
                        'size': file_size,
                        'name': file
                    })
                    
                except (OSError, PermissionError):
                    continue
        
        # 找出最大的10个文件
        stats['largest_files'] = sorted(
            file_info_list, 
            key=lambda x: x['size'], 
            reverse=True
        )[:10]
        
        return stats
    
    def _analyze_project_type(self, directory: str) -> Dict[str, Any]:
        """分析项目类型和技术栈"""
        indicators = {
            'Python': ['requirements.txt', 'setup.py', 'pyproject.toml', 'Pipfile', 'conda.yml'],
            'Node.js': ['package.json', 'package-lock.json', 'yarn.lock', 'node_modules/'],
            'Java': ['pom.xml', 'build.gradle', 'gradle.properties', 'src/main/java/'],
            'C/C++': ['Makefile', 'CMakeLists.txt', 'configure', 'src/*.cpp', 'src/*.c'],
            'Go': ['go.mod', 'go.sum', 'Gopkg.toml', 'vendor/'],
            'Rust': ['Cargo.toml', 'Cargo.lock', 'src/lib.rs', 'src/main.rs'],
            'Ruby': ['Gemfile', 'Gemfile.lock', 'Rakefile', '.ruby-version'],
            'PHP': ['composer.json', 'composer.lock', 'index.php'],
            'C#': ['*.csproj', '*.sln', 'packages.config'],
            'Docker': ['Dockerfile', 'docker-compose.yml', '.dockerignore'],
            'Kubernetes': ['*.yaml', '*.yml', 'helm/', 'k8s/']
        }
        
        detected_types = []
        frameworks = []
        
        # 检查文件和目录
        for root, dirs, files in os.walk(directory):
            # 忽略常见的目录
            ignore_dirs = {
                '__pycache__', 'node_modules', '.git', '.svn', '.hg',
                '.pytest_cache', '.mypy_cache', '.tox', 'venv', 'env',
                '.venv', 'target', 'build', 'dist', '.idea', '.vscode',
                '.next', '.nuxt', 'coverage', '.nyc_output', '.coverage',
                'logs', 'tmp', 'temp', 'vendor', 'bower_components',
                '.sass-cache', '.gradle', '.m2', '.npm', '.yarn',
                '.terraform', '.vagrant', '.docker', '.eggs',
                '.egg-info', '.dist-info', 'htmlcov', '.hypothesis'
            }
            
            # 从dirs列表中移除要忽略的目录
            dirs_to_remove = []
            for d in dirs:
                if d.startswith('.') or d in ignore_dirs:
                    dirs_to_remove.append(d)
            
            for d in dirs_to_remove:
                dirs.remove(d)
                
            for tech, patterns in indicators.items():
                for pattern in patterns:
                    if pattern.endswith('/'):
                        # 目录模式
                        if pattern[:-1] in dirs:
                            detected_types.append(tech)
                    elif '*' in pattern:
                        # 通配符模式
                        import glob
                        if glob.glob(os.path.join(root, pattern)):
                            detected_types.append(tech)
                    else:
                        # 直接文件模式
                        if pattern in files:
                            detected_types.append(tech)
        
        # 检测框架
        framework_indicators = {
            'Django': ['manage.py', 'django/', 'requirements.txt'],
            'Flask': ['app.py', 'flask/', 'requirements.txt'],
            'FastAPI': ['main.py', 'fastapi/', 'requirements.txt'],
            'React': ['package.json', 'src/', 'public/', 'react'],
            'Vue': ['package.json', 'vue.config.js', 'src/'],
            'Angular': ['angular.json', 'package.json', 'src/app/'],
            'Spring': ['pom.xml', 'src/main/java/', 'spring'],
            'Express': ['package.json', 'express', 'node_modules/express/']
        }
        
        for framework, patterns in framework_indicators.items():
            score = 0
            for pattern in patterns:
                if pattern.endswith('/'):
                    for root, dirs, files in os.walk(directory):
                        # 忽略常见的目录
                        ignore_dirs = {
                            '__pycache__', 'node_modules', '.git', '.svn', '.hg',
                            '.pytest_cache', '.mypy_cache', '.tox', 'venv', 'env',
                            '.venv', 'target', 'build', 'dist', '.idea', '.vscode'
                        }
                        dirs[:] = [d for d in dirs if d not in ignore_dirs and not d.startswith('.')]
                        
                        if pattern[:-1] in dirs:
                            score += 1
                            break
                else:
                    for root, dirs, files in os.walk(directory):
                        # 忽略常见的目录
                        ignore_dirs = {
                            '__pycache__', 'node_modules', '.git', '.svn', '.hg',
                            '.pytest_cache', '.mypy_cache', '.tox', 'venv', 'env',
                            '.venv', 'target', 'build', 'dist', '.idea', '.vscode'
                        }
                        dirs[:] = [d for d in dirs if d not in ignore_dirs and not d.startswith('.')]
                        
                        if pattern in files:
                            score += 1
                            break
                        # 检查文件内容中是否包含关键词
                        for file in files:
                            if file.endswith(('.json', '.txt', '.py', '.js')):
                                content = FileUtils.read_file_safe(os.path.join(root, file))
                                if content and pattern.lower() in content.lower():
                                    score += 0.5
                                    break
            
            if score >= len(patterns) * 0.6:  # 60%的指标匹配
                frameworks.append(framework)
        
        return {
            'detected_types': list(set(detected_types)),
            'frameworks': list(set(frameworks)),
            'confidence': 'high' if detected_types else 'low'
        }

class DirectoryScannerAgent(BaseAgent):
    """目录扫描Agent"""
    
    def __init__(self):
        tools = [DirectoryAnalysisTool()]
        super().__init__(
            name="DirectoryScannerAgent",
            description="负责分析项目文件结构，生成目录树和统计信息",
            tools=tools
        )
        
        # 创建LLM
        self.llm = create_llm(temperature=0)
        
        # 创建提示模板
        self.prompt = ChatPromptTemplate.from_messages([
            ("system", SYSTEM_PROMPTS["directory_scanner"]),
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
            max_iterations=3
        )
    
    async def execute(self, task: str, context: Dict[str, Any] = None) -> Dict[str, Any]:
        """执行目录扫描任务"""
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
    
    def analyze_directory(self, directory: str, **kwargs) -> Dict[str, Any]:
        """直接分析目录的便捷方法"""
        tool = DirectoryAnalysisTool()
        return tool._run(directory, **kwargs)
    
    def generate_tree_text(self, directory: str, max_depth: int = 5) -> str:
        """生成文本格式的目录树"""
        result = self.analyze_directory(directory, max_depth=max_depth)
        if not result['success']:
            return f"分析失败: {result['error']}"
        
        def format_tree(node: Dict, prefix: str = "", is_last: bool = True, name: str = "") -> str:
            if node['type'] == 'file':
                size_str = f" ({self._format_size(node['size'])})" if 'size' in node else ""
                return f"{prefix}{'└── ' if is_last else '├── '}{name}{size_str}\n"
            
            tree_str = f"{prefix}{'└── ' if is_last else '├── '}{name}/\n" if name else ""
            
            if 'children' in node:
                children = list(node['children'].items())
                for i, (child_name, child_node) in enumerate(children):
                    is_last_child = i == len(children) - 1
                    next_prefix = prefix + ("    " if is_last else "│   ")
                    tree_str += format_tree(child_node, next_prefix, is_last_child, child_name)
            elif node.get('truncated'):
                next_prefix = prefix + ("    " if is_last else "│   ")
                tree_str += f"{next_prefix}└── ... (truncated)\n"
            
            return tree_str
        
        return format_tree(result['structure'], name=os.path.basename(directory))
    
    def _format_size(self, size_bytes: int) -> str:
        """格式化文件大小"""
        for unit in ['B', 'KB', 'MB', 'GB']:
            if size_bytes < 1024:
                return f"{size_bytes:.1f}{unit}"
            size_bytes /= 1024
        return f"{size_bytes:.1f}TB"