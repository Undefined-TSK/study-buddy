"""大模型接入层：自研薄客户端 + 服务端视觉解析，不引入 LangChain / LangGraph。

工具注册表见 PRD D-21：注册表已恢复导出，但当前仍无生产调用方，
等 05「按需对话」落地时再按契约接入。
"""

from app.llm.client import LlmClient
from app.llm.tools import ToolRegistry, ToolSpec, build_space_tools

__all__ = ["LlmClient", "ToolRegistry", "ToolSpec", "build_space_tools"]
