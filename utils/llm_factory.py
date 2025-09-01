"""
LLM工厂函数 - 根据配置创建不同的LLM实例
"""
from typing import Any
from langchain_openai import ChatOpenAI
from config import settings

def create_llm(temperature: float = 0) -> Any:
    """
    根据配置创建LLM实例
    
    Args:
        temperature: 温度参数，控制输出的随机性
        
    Returns:
        LLM实例
    """
    llm_config = settings.get_llm_config()
    provider = llm_config["provider"]
    
    if provider == "qwen":
        return create_qwen_llm(llm_config, temperature)
    else:  # 默认使用OpenAI
        return create_openai_llm(llm_config, temperature)

def create_openai_llm(config: dict, temperature: float = 0) -> ChatOpenAI:
    """创建OpenAI LLM实例"""
    return ChatOpenAI(
        model=config["model"],
        api_key=config["api_key"],
        base_url=config["base_url"],
        temperature=temperature
    )

def create_qwen_llm(config: dict, temperature: float = 0) -> ChatOpenAI:
    """
    创建Qwen LLM实例
    由于Qwen兼容OpenAI格式，所以使用ChatOpenAI类
    """
    return ChatOpenAI(
        model=config["model"],
        api_key=config["api_key"],
        base_url=config["base_url"],
        temperature=temperature
    )

def get_current_model_info() -> dict:
    """获取当前使用的模型信息"""
    llm_config = settings.get_llm_config()
    return {
        "provider": llm_config["provider"],
        "model": llm_config["model"],
        "base_url": llm_config["base_url"],
        "has_api_key": bool(llm_config["api_key"])
    }

def validate_llm_config() -> tuple[bool, str]:
    """
    验证LLM配置是否有效
    
    Returns:
        (is_valid, error_message)
    """
    llm_config = settings.get_llm_config()
    provider = llm_config["provider"]
    
    if not llm_config["api_key"]:
        return False, f"未设置{provider.upper()}_API_KEY"
    
    if not llm_config["model"]:
        return False, f"未设置{provider.upper()}_MODEL"
    
    return True, "配置有效"