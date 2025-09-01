"""
文件处理工具类
"""
import os
import re
import chardet
from pathlib import Path
from typing import List, Dict, Optional, Tuple, Generator
from config import settings

class FileUtils:
    """文件处理工具类"""
    
    @staticmethod
    def is_supported_file(file_path: str) -> bool:
        """检查文件是否为支持的代码文件"""
        extension = Path(file_path).suffix.lower()
        return extension in settings.supported_extensions
    
    @staticmethod
    def get_file_encoding(file_path: str) -> str:
        """检测文件编码"""
        try:
            with open(file_path, 'rb') as f:
                raw_data = f.read(10000)  # 读取前10KB来检测编码
                result = chardet.detect(raw_data)
                return result.get('encoding', 'utf-8')
        except Exception:
            return 'utf-8'
    
    @staticmethod
    def read_file_safe(file_path: str, max_size: Optional[int] = None) -> Optional[str]:
        """安全读取文件内容"""
        try:
            file_size = os.path.getsize(file_path)
            max_allowed = max_size or settings.max_file_size
            
            if file_size > max_allowed:
                print(f"文件 {file_path} 过大 ({file_size} bytes), 跳过")
                return None
                
            encoding = FileUtils.get_file_encoding(file_path)
            with open(file_path, 'r', encoding=encoding, errors='ignore') as f:
                return f.read()
        except Exception as e:
            print(f"读取文件 {file_path} 失败: {e}")
            return None
    
    @staticmethod
    def scan_directory(directory: str, 
                      include_extensions: List[str] = None,
                      exclude_patterns: List[str] = None) -> List[str]:
        """扫描目录获取文件列表"""
        files = []
        include_ext = include_extensions or settings.supported_extensions
        
        # 使用配置中的忽略模式
        if exclude_patterns is None:
            exclude_patterns = settings.exclude_patterns.copy()
            
            # 添加环境变量中的自定义忽略模式
            if settings.custom_exclude_patterns:
                custom_list = [pattern.strip() for pattern in settings.custom_exclude_patterns.split(',') if pattern.strip()]
                exclude_patterns.extend(custom_list)
        
        exclude_regex = [re.compile(pattern) for pattern in exclude_patterns]
        
        for root, dirs, filenames in os.walk(directory):
            # 排除特定目录 - 使用更精确的匹配
            dirs_to_remove = []
            for d in dirs:
                # 检查目录名是否匹配任何忽略模式
                for regex in exclude_regex:
                    if regex.search(d) or d in ['venv', 'env', '.venv', '.env', '__pycache__', 'node_modules', '.git', '.idea', '.vscode', 'build', 'dist', 'target']:
                        dirs_to_remove.append(d)
                        break
            
            # 从dirs列表中移除要忽略的目录
            for d in dirs_to_remove:
                dirs.remove(d)
            
            for filename in filenames:
                file_path = os.path.join(root, filename)
                
                # 检查文件扩展名
                if Path(filename).suffix.lower() in include_ext:
                    # 检查是否匹配排除模式
                    if not any(regex.search(file_path) for regex in exclude_regex):
                        files.append(file_path)
        
        return files
    
    @staticmethod
    def search_in_file(file_path: str, 
                      pattern: str, 
                      use_regex: bool = False,
                      case_sensitive: bool = False) -> List[Dict[str, any]]:
        """在文件中搜索模式"""
        results = []
        content = FileUtils.read_file_safe(file_path)
        if not content:
            return results
        
        lines = content.splitlines()
        flags = 0 if case_sensitive else re.IGNORECASE
        
        if use_regex:
            try:
                regex = re.compile(pattern, flags)
            except re.error:
                return results
        
        for line_num, line in enumerate(lines, 1):
            if use_regex:
                matches = regex.finditer(line)
                for match in matches:
                    results.append({
                        'file_path': file_path,
                        'line_number': line_num,
                        'line_content': line.strip(),
                        'match_start': match.start(),
                        'match_end': match.end(),
                        'matched_text': match.group()
                    })
            else:
                search_line = line if case_sensitive else line.lower()
                search_pattern = pattern if case_sensitive else pattern.lower()
                
                start_pos = 0
                while True:
                    pos = search_line.find(search_pattern, start_pos)
                    if pos == -1:
                        break
                    
                    results.append({
                        'file_path': file_path,
                        'line_number': line_num,
                        'line_content': line.strip(),
                        'match_start': pos,
                        'match_end': pos + len(pattern),
                        'matched_text': line[pos:pos + len(pattern)]
                    })
                    start_pos = pos + 1
        
        return results
    
    @staticmethod
    def get_file_info(file_path: str) -> Dict[str, any]:
        """获取文件信息"""
        try:
            stat = os.stat(file_path)
            content = FileUtils.read_file_safe(file_path)
            
            return {
                'path': file_path,
                'name': os.path.basename(file_path),
                'extension': Path(file_path).suffix,
                'size': stat.st_size,
                'lines': len(content.splitlines()) if content else 0,
                'chars': len(content) if content else 0,
                'modified_time': stat.st_mtime,
                'is_readable': content is not None
            }
        except Exception as e:
            return {
                'path': file_path,
                'error': str(e)
            }