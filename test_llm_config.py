#!/usr/bin/env python3
"""
测试LLM配置的脚本
"""
import os
import sys

# 添加当前目录到Python路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config import settings
from utils.llm_factory import create_llm, get_current_model_info, validate_llm_config

def test_config():
    """测试当前配置"""
    print("🔧 LLM配置测试")
    print("=" * 40)
    
    # 获取模型信息
    model_info = get_current_model_info()
    print(f"🤖 当前提供商: {model_info['provider'].upper()}")
    print(f"📊 模型名称: {model_info['model']}")
    print(f"🔗 API地址: {model_info['base_url']}")
    print(f"🔑 API密钥: {'✅ 已配置' if model_info['has_api_key'] else '❌ 未配置'}")
    
    # 验证配置
    is_valid, error_msg = validate_llm_config()
    print(f"✅ 配置验证: {'通过' if is_valid else '失败'}")
    if not is_valid:
        print(f"❌ 错误: {error_msg}")
        return False
    
    # 测试创建LLM实例
    try:
        llm = create_llm()
        print("✅ LLM实例创建成功")
        print(f"📝 LLM类型: {type(llm).__name__}")
        return True
    except Exception as e:
        print(f"❌ LLM实例创建失败: {e}")
        return False

def show_env_template():
    """显示环境变量模板"""
    print("\n📋 环境变量配置模板")
    print("=" * 40)
    
    print("\n🔸 OpenAI配置:")
    print("export LLM_PROVIDER=openai")
    print("export OPENAI_API_KEY=your_openai_api_key_here")
    print("export OPENAI_MODEL=gpt-4o-mini")
    
    print("\n🔸 Qwen配置:")
    print("export LLM_PROVIDER=qwen")
    print("export QWEN_API_KEY=your_qwen_api_key_here")
    print("export QWEN_MODEL=qwen-plus")
    
    print("\n或者编辑.env文件:")
    print("cp .env.example .env")
    print("# 然后编辑.env文件设置相应的值")

def main():
    """主函数"""
    print("🧪 代码分析系统 - LLM配置测试工具")
    print("=" * 50)
    
    if len(sys.argv) > 1 and sys.argv[1] == '--template':
        show_env_template()
        return
    
    success = test_config()
    
    if not success:
        print("\n" + "=" * 50)
        print("💡 配置帮助:")
        show_env_template()
        sys.exit(1)
    else:
        print("\n🎉 配置测试通过！系统可以正常使用。")

if __name__ == "__main__":
    main()