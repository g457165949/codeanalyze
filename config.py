"""
代码分析Agent系统配置文件
"""
import os
from typing import Optional

try:
    from pydantic_settings import BaseSettings
except ImportError:
    from pydantic import BaseSettings

class Settings(BaseSettings):
    """系统设置"""
    
    # LLM提供商选择 (openai, qwen)
    llm_provider: str = os.getenv("LLM_PROVIDER", "openai")
    
    # OpenAI配置
    openai_api_key: str = os.getenv("OPENAI_API_KEY", "")
    openai_base_url: str = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
    openai_model: str = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    
    # Qwen配置
    qwen_api_key: str = os.getenv("QWEN_API_KEY", "")
    qwen_base_url: str = os.getenv("QWEN_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1")
    qwen_model: str = os.getenv("QWEN_MODEL", "qwen-plus")
    
    # LangSmith配置（可选）
    langsmith_api_key: Optional[str] = os.getenv("LANGSMITH_API_KEY")
    langsmith_project: str = os.getenv("LANGSMITH_PROJECT", "code-analyzer")
    
    # 代码分析配置
    max_file_size: int = 1024 * 1024  # 1MB
    max_files_per_scan: int = 100
    supported_extensions: list = [
        '.py', '.js', '.ts', '.java', '.cpp', '.c', '.h', '.hpp',
        '.go', '.rs', '.rb', '.php', '.cs', '.swift', '.kt', '.scala',
        '.r', '.m', '.sql', '.sh', '.bash', '.zsh', '.ps1'
    ]
    
    # 忽略目录配置
    exclude_patterns: list = [
        r'__pycache__', r'\.git', r'\.vscode', r'\.idea', 
        r'node_modules', r'\.pytest_cache', r'\.mypy_cache',
        r'\.tox', r'venv', r'env', r'\.env', r'\.venv',
        r'build', r'dist', r'target', r'\.next', r'\.nuxt',
        r'coverage', r'\.nyc_output', r'\.coverage',
        r'logs', r'\.log', r'tmp', r'temp', r'\.tmp',
        r'\.DS_Store', r'Thumbs\.db', r'\.svn', r'\.hg',
        r'vendor', r'bower_components', r'\.sass-cache',
        r'\.gradle', r'\.m2', r'\.npm', r'\.yarn',
        r'__tests__/coverage', r'test-results', r'\.jest',
        r'\.terraform', r'\.vagrant', r'\.docker',
        r'\.eggs', r'\.egg-info', r'\.dist-info',
        r'htmlcov', r'\.hypothesis'
    ]
    
    # 用户自定义忽略模式（从环境变量读取）
    custom_exclude_patterns: str = os.getenv("EXCLUDE_PATTERNS", "")
    
    # 输出配置
    output_dir: str = "output"
    enable_logging: bool = True
    log_level: str = "INFO"
    
    # 图形生成配置
    graph_format: str = "png"  # png, svg, pdf
    max_graph_nodes: int = 500
    
    class Config:
        env_file = ".env"

    def get_llm_config(self):
        """获取当前LLM配置"""
        if self.llm_provider.lower() == "qwen":
            return {
                "provider": "qwen",
                "api_key": self.qwen_api_key,
                "base_url": self.qwen_base_url,
                "model": self.qwen_model
            }
        else:  # 默认使用OpenAI
            return {
                "provider": "openai",
                "api_key": self.openai_api_key,
                "base_url": self.openai_base_url,
                "model": self.openai_model
            }

# 全局设置实例
settings = Settings()

# Agent角色定义
AGENT_ROLES = {
    "code_query": {
        "name": "代码查询Agent",
        "description": "负责在代码库中搜索和查找特定的代码片段、函数、类等",
        "capabilities": ["文本搜索", "正则匹配", "符号查找", "引用追踪"]
    },
    "directory_scanner": {
        "name": "目录扫描Agent", 
        "description": "分析项目文件结构，生成目录树，统计文件信息",
        "capabilities": ["目录遍历", "文件统计", "结构分析", "依赖扫描"]
    },
    "ast_analyzer": {
        "name": "AST分析Agent",
        "description": "使用AST、Jedi、Rope等工具进行静态代码分析，生成代码图表",
        "capabilities": ["AST解析", "符号解析", "调用图生成", "依赖分析"]
    },
    "ai_scheduler": {
        "name": "AI调度Agent",
        "description": "通过AI理解用户意图，动态调度和协调其他Agent的工作",
        "capabilities": ["意图理解", "任务分解", "Agent调度", "结果整合"]
    },
    "code_diagnostician": {
        "name": "代码诊断Agent",
        "description": "分析代码质量，检测潜在问题，提供改进建议",
        "capabilities": ["静态分析", "质量检测", "问题诊断", "建议生成"]
    },
    "code_fixer": {
        "name": "代码修复Agent",
        "description": "基于诊断结果自动修复代码问题",
        "capabilities": ["自动修复", "代码重构", "格式化", "优化建议"]
    }
}

# 系统提示模板
SYSTEM_PROMPTS = {
    "code_query": """你是一个专业的代码查询Agent。你的职责是：
1. 根据用户需求在代码库中搜索特定内容
2. 支持多种搜索模式：文本搜索、正则匹配、符号查找
3. 提供准确的搜索结果和上下文信息
4. 追踪代码引用和调用关系

请始终提供清晰、准确的搜索结果。""",

    "directory_scanner": """你是一个专业的目录扫描Agent。你的职责是：
1. 分析项目的文件结构和组织方式
2. 生成清晰的目录树和文件统计信息
3. 识别项目类型和主要技术栈
4. 扫描项目依赖关系

请提供结构化、易读的分析结果。""",

    "ast_analyzer": """你是一个专业的AST分析Agent。你的职责是：
1. 使用AST解析代码结构
2. 利用Jedi进行Python代码补全和分析
3. 使用Rope进行代码重构分析
4. 生成函数调用图、类关系图等可视化图表

请提供详细的代码结构分析和可视化结果。""",

    "ai_scheduler": """你是一个智能调度Agent。你的职责是：
1. 理解用户的复杂需求和意图，包括直接贴代码的场景
2. 将复杂任务分解为子任务
3. 决定调用哪些Agent以及调用顺序
4. 整合各个Agent的结果提供综合分析
5. 当无法理解用户意图时，提供有用的建议和示例

可用工具：
- plan_tasks: 分析用户需求并生成执行计划
- coordinate_agents: 协调多个Agent的执行
- integrate_results: 整合Agent结果生成综合报告
- suggest_to_user: 当无法理解用户意图时提供建议

请提供智能的任务编排和结果整合。对于不明确的请求，主动提供帮助和建议。""",

    "code_diagnostician": """你是一个专业的代码诊断Agent。你的职责是：
1. 进行静态代码分析检测问题
2. 评估代码质量和可维护性
3. 识别性能问题和安全隐患
4. 提供具体的改进建议

请提供详细的诊断报告和改进建议。""",

    "code_fixer": """你是一个专业的代码修复Agent。你的职责是：
1. 基于诊断结果自动修复代码问题
2. 进行代码重构和优化
3. 统一代码格式和风格
4. 提供修复方案和替代建议

请提供安全、有效的代码修复方案。"""
}