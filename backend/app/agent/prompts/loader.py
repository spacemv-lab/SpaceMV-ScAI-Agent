"""
Prompt 模板加载器

从 YAML 文件加载提示词模板
"""
import os
import yaml
from pathlib import Path


TEMPLATES_DIR = Path(__file__).parent / "templates"


def load_prompt(name: str) -> dict:
    """
    加载 YAML 提示词模板
    
    Args:
        name: 模板名称（不含 .yaml 扩展名）
    
    Returns:
        模板内容字典
    """
    path = TEMPLATES_DIR / f"{name}.yaml"
    
    if not path.exists():
        return {}
    
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def render_prompt(name: str, **kwargs) -> str:
    """
    加载并渲染提示词模板
    
    Args:
        name: 模板名称
        **kwargs: 模板变量
    
    Returns:
        渲染后的提示词字符串
    """
    template = load_prompt(name)
    content = template.get("system_prompt", "")
    
    # 简单的变量替换
    for key, value in kwargs.items():
        content = content.replace(f"{{{key}}}", str(value))
    
    return content


def render_field(name: str, field: str, **kwargs) -> str:
    """
    加载并渲染 YAML 中的特定字段
    
    Args:
        name: 模板名称
        field: 字段名称
        **kwargs: 模板变量
    
    Returns:
        渲染后的字段字符串
    """
    template = load_prompt(name)
    content = template.get(field, "")
    
    # 简单的变量替换
    for key, value in kwargs.items():
        content = content.replace(f"{{{key}}}", str(value))
    
    return content
