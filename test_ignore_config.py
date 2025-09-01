#!/usr/bin/env python3
"""
忽略目录配置测试工具
"""
import os
import sys
import re

# 添加当前目录到Python路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from utils.file_utils import FileUtils
from config import settings

def test_exclude_patterns():
    """测试忽略模式配置"""
    print("🔧 忽略目录配置测试")
    print("=" * 50)
    
    # 显示默认忽略模式
    print("📋 默认忽略的目录模式:")
    for pattern in settings.exclude_patterns:
        # 转换正则为可读格式
        readable = pattern.replace('\\', '').replace(r'\.', '.')
        print(f"  • {readable}")
    
    # 显示自定义忽略模式
    if settings.custom_exclude_patterns:
        print(f"\n🎯 自定义忽略模式: {settings.custom_exclude_patterns}")
        custom_list = [p.strip() for p in settings.custom_exclude_patterns.split(',') if p.strip()]
        print("📋 解析后的自定义模式:")
        for pattern in custom_list:
            print(f"  • {pattern}")
    else:
        print("\n💡 未设置自定义忽略模式 (EXCLUDE_PATTERNS)")
    
    # 测试目录扫描
    current_dir = os.path.dirname(os.path.abspath(__file__))
    print(f"\n🔍 测试扫描当前目录: {current_dir}")
    
    files = FileUtils.scan_directory(current_dir)
    print(f"✅ 扫描到 {len(files)} 个文件")
    
    # 检查是否正确忽略了venv等目录
    venv_files = [f for f in files if 'venv' in f.lower()]
    if venv_files:
        print("⚠️  警告: 发现venv相关文件，可能忽略配置有问题:")
        for f in venv_files[:5]:  # 只显示前5个
            print(f"  • {f}")
    else:
        print("✅ venv目录已正确忽略")
    
    if len(files) > 0:
        print("\n📁 扫描到的文件示例:")
        for file in files[:10]:  # 只显示前10个
            rel_path = os.path.relpath(file, current_dir)
            print(f"  • {rel_path}")
        if len(files) > 10:
            print(f"  ... 还有 {len(files) - 10} 个文件")

def show_common_ignore_examples():
    """显示常见的忽略配置示例"""
    print("\n" + "=" * 50)
    print("💡 常见项目类型的忽略配置建议:")
    print("=" * 50)
    
    examples = {
        "Python项目": "__pycache__,\\.venv,venv,env,\\.pytest_cache,\\.mypy_cache,\\.tox,build,dist,\\.eggs,\\.egg-info",
        "Node.js项目": "node_modules,\\.npm,\\.yarn,coverage,\\.nyc_output,build,dist,\\.next,\\.nuxt",
        "Java项目": "target,\\.m2,\\.gradle,build,out,bin,\\.class",
        "Go项目": "vendor,bin,pkg,\\.mod,\\.sum",
        "前端项目": "node_modules,dist,build,\\.cache,\\.parcel-cache,\\.vite,coverage",
        "Docker项目": "\\.docker,\\.dockerignore,docker-compose\\.override\\.yml"
    }
    
    for project_type, patterns in examples.items():
        print(f"\n🔸 {project_type}:")
        print(f"   EXCLUDE_PATTERNS={patterns}")

def test_directory_walking():
    """测试目录遍历，查看哪些目录被忽略"""
    print("\n" + "=" * 50)
    print("🚶 目录遍历测试 - 查看忽略效果")
    print("=" * 50)
    
    current_dir = os.path.dirname(os.path.abspath(__file__))
    print(f"📁 扫描目录: {current_dir}")
    
    all_dirs = set()
    ignored_dirs = set()
    
    # 收集所有目录
    for root, dirs, files in os.walk(current_dir):
        for d in dirs:
            full_path = os.path.join(root, d)
            rel_path = os.path.relpath(full_path, current_dir)
            all_dirs.add(rel_path)
    
    # 使用FileUtils扫描，看哪些文件被包含
    scanned_files = FileUtils.scan_directory(current_dir)
    included_dirs = set()
    for f in scanned_files:
        dir_parts = os.path.dirname(os.path.relpath(f, current_dir)).split(os.sep)
        for i in range(1, len(dir_parts) + 1):
            path_part = os.sep.join(dir_parts[:i])
            if path_part and path_part != '.':
                included_dirs.add(path_part)
    
    # 计算被忽略的目录
    ignored_dirs = all_dirs - included_dirs - {'.'}
    
    if ignored_dirs:
        print("🚫 被忽略的目录:")
        for d in sorted(ignored_dirs):
            print(f"  • {d}")
    else:
        print("ℹ️  未发现被忽略的目录")
    
    if included_dirs:
        print("\n✅ 包含的目录:")
        for d in sorted(list(included_dirs)[:10]):  # 只显示前10个
            print(f"  • {d}")
        if len(included_dirs) > 10:
            print(f"  ... 还有 {len(included_dirs) - 10} 个目录")

def main():
    """主函数"""
    if len(sys.argv) > 1:
        if sys.argv[1] == '--examples':
            show_common_ignore_examples()
            return
        elif sys.argv[1] == '--walk':
            test_directory_walking()
            return
    
    test_exclude_patterns()
    test_directory_walking()
    show_common_ignore_examples()

if __name__ == "__main__":
    main()