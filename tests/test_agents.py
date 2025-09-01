"""
代码分析系统测试
"""
import asyncio
import os
import sys
import pytest
import tempfile
from pathlib import Path

# 添加项目根目录到Python路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agents import (
    CodeQueryAgent, DirectoryScannerAgent, ASTAnalyzerAgent,
    CodeDiagnosticianAgent, CodeFixerAgent, AISchedulerAgent
)
from core.workflow import CodeAnalysisWorkflow
from main import CodeAnalyzer

class TestCodeAnalysisAgents:
    """测试所有代码分析Agent"""
    
    @pytest.fixture
    def sample_python_code(self):
        """创建示例Python代码"""
        code = '''
def calculate_sum(a, b):
    """计算两个数的和"""
    return a + b

def calculate_product(a, b):
    """计算两个数的积"""
    return a * b

class Calculator:
    """简单计算器类"""
    
    def __init__(self):
        self.history = []
    
    def add(self, a, b):
        result = calculate_sum(a, b)
        self.history.append(f"{a} + {b} = {result}")
        return result
    
    def multiply(self, a, b):
        result = calculate_product(a, b)
        self.history.append(f"{a} * {b} = {result}")
        return result
    
    def get_history(self):
        return self.history

# 一些代码质量问题的示例
def problematic_function():
    x=1+2+3+4+5+6+7+8+9+10+11+12+13+14+15+16+17+18+19+20+21+22+23+24+25  # 长行
    password = "hardcoded123"  # 硬编码密码
    eval("x + 1")  # 危险函数
    
    # TODO: 修复这个函数
    return x
'''
        return code
    
    @pytest.fixture
    def temp_project_dir(self, sample_python_code):
        """创建临时项目目录"""
        with tempfile.TemporaryDirectory() as temp_dir:
            # 创建Python文件
            python_file = os.path.join(temp_dir, "calculator.py")
            with open(python_file, 'w', encoding='utf-8') as f:
                f.write(sample_python_code)
            
            # 创建子目录和更多文件
            sub_dir = os.path.join(temp_dir, "utils")
            os.makedirs(sub_dir)
            
            utils_code = '''
def helper_function():
    return "helper"

class UtilityClass:
    pass
'''
            utils_file = os.path.join(sub_dir, "helpers.py")
            with open(utils_file, 'w', encoding='utf-8') as f:
                f.write(utils_code)
            
            # 创建配置文件
            config_content = '''
[tool.pytest]
testpaths = ["tests"]
'''
            with open(os.path.join(temp_dir, "pyproject.toml"), 'w') as f:
                f.write(config_content)
            
            yield temp_dir
    
    @pytest.mark.asyncio
    async def test_code_query_agent(self, temp_project_dir):
        """测试代码查询Agent"""
        agent = CodeQueryAgent()
        
        # 测试代码搜索
        result = agent.search_code(temp_project_dir, "calculate_sum")
        assert result['success'] == True
        assert result['total_matches'] > 0
        
        # 测试文件列表
        result = agent.list_files(temp_project_dir)
        assert result['success'] == True
        assert len(result['files']) >= 2  # 至少有2个Python文件
        
        # 测试读取文件
        python_files = [f['path'] for f in result['files'] if f['name'].endswith('.py')]
        if python_files:
            result = agent.read_file(python_files[0])
            assert result['success'] == True
            assert 'content' in result
    
    @pytest.mark.asyncio
    async def test_directory_scanner_agent(self, temp_project_dir):
        """测试目录扫描Agent"""
        agent = DirectoryScannerAgent()
        
        result = agent.analyze_directory(temp_project_dir)
        assert result['success'] == True
        assert 'structure' in result
        assert 'statistics' in result
        assert 'project_info' in result
        
        # 检查统计信息
        stats = result['statistics']
        assert stats['total_files'] >= 2
        assert 'Python' in stats.get('language_stats', {})
    
    @pytest.mark.asyncio
    async def test_ast_analyzer_agent(self, temp_project_dir):
        """测试AST分析Agent"""
        agent = ASTAnalyzerAgent()
        
        result = agent.analyze_ast(temp_project_dir)
        assert result['success'] == True
        assert 'analysis_results' in result
        assert len(result['analysis_results']) > 0
        
        # 检查第一个分析结果
        first_result = result['analysis_results'][0]
        if 'functions' in first_result:
            assert len(first_result['functions']) > 0
    
    @pytest.mark.asyncio
    async def test_code_diagnostician_agent(self, temp_project_dir):
        """测试代码诊断Agent"""
        agent = CodeDiagnosticianAgent()
        
        # 找到一个Python文件进行诊断
        python_files = []
        for root, dirs, files in os.walk(temp_project_dir):
            for file in files:
                if file.endswith('.py'):
                    python_files.append(os.path.join(root, file))
        
        assert len(python_files) > 0
        
        result = agent.analyze_quality(python_files[0])
        assert result['success'] == True
        assert 'issues' in result
        assert 'summary' in result
        
        # 应该检测到一些问题（长行、硬编码密码等）
        issues = result['issues']
        assert len(issues) > 0
    
    @pytest.mark.asyncio
    async def test_code_fixer_agent(self, temp_project_dir):
        """测试代码修复Agent"""
        agent = CodeFixerAgent()
        
        # 找到一个Python文件
        python_files = []
        for root, dirs, files in os.walk(temp_project_dir):
            for file in files:
                if file.endswith('.py'):
                    python_files.append(os.path.join(root, file))
        
        assert len(python_files) > 0
        
        # 测试Black格式化
        result = agent.format_with_black(python_files[0], dry_run=True)
        assert result['success'] == True
        
        # 测试导入排序
        result = agent.sort_imports(python_files[0], dry_run=True)
        assert result['success'] == True
    
    @pytest.mark.asyncio 
    async def test_ai_scheduler_agent(self, temp_project_dir):
        """测试AI调度Agent"""
        agent = AISchedulerAgent()
        
        # 注册其他Agent
        agent.register_agent('CodeQueryAgent', CodeQueryAgent())
        agent.register_agent('DirectoryScannerAgent', DirectoryScannerAgent())
        
        # 测试任务规划
        result = agent.plan_tasks("分析项目代码质量")
        assert result['success'] == True
        assert 'execution_plan' in result
        assert len(result['execution_plan']) > 0

class TestWorkflow:
    """测试工作流集成"""
    
    @pytest.fixture
    def temp_project_dir(self):
        """创建临时项目目录"""
        with tempfile.TemporaryDirectory() as temp_dir:
            # 创建简单的Python项目
            code = '''
def hello_world():
    """Hello world function"""
    print("Hello, World!")
    return "success"

if __name__ == "__main__":
    result = hello_world()
'''
            python_file = os.path.join(temp_dir, "main.py")
            with open(python_file, 'w', encoding='utf-8') as f:
                f.write(code)
            
            yield temp_dir
    
    @pytest.mark.asyncio
    async def test_workflow_integration(self, temp_project_dir):
        """测试完整工作流集成"""
        workflow = CodeAnalysisWorkflow()
        
        result = await workflow.run_analysis(
            user_request="分析这个项目的代码结构",
            target_directory=temp_project_dir
        )
        
        assert result['success'] == True
        assert len(result['completed_tasks']) > 0
        assert result['error_count'] == 0

class TestMainInterface:
    """测试主界面"""
    
    @pytest.fixture
    def temp_project_dir(self):
        """创建临时项目目录"""
        with tempfile.TemporaryDirectory() as temp_dir:
            code = '''
def simple_function():
    return 42
'''
            python_file = os.path.join(temp_dir, "simple.py")
            with open(python_file, 'w', encoding='utf-8') as f:
                f.write(code)
            
            yield temp_dir
    
    @pytest.mark.asyncio
    async def test_code_analyzer(self, temp_project_dir):
        """测试主分析器接口"""
        analyzer = CodeAnalyzer()
        
        result = await analyzer.analyze_code(
            user_request="分析代码结构",
            target_directory=temp_project_dir,
            output_format="json"
        )
        
        assert result['success'] == True
        assert 'execution_time' in result
        assert result['error_count'] == 0

# 运行测试的便捷函数
def run_tests():
    """运行所有测试"""
    import subprocess
    
    # 检查是否安装了pytest
    try:
        import pytest
    except ImportError:
        print("请先安装pytest: pip install pytest pytest-asyncio")
        return
    
    # 运行测试
    test_file = __file__
    result = subprocess.run(['python', '-m', 'pytest', test_file, '-v'], 
                          capture_output=True, text=True)
    
    print(result.stdout)
    if result.stderr:
        print("错误输出:")
        print(result.stderr)
    
    return result.returncode == 0

if __name__ == "__main__":
    # 如果直接运行此文件，执行测试
    success = run_tests()
    sys.exit(0 if success else 1)