"""
Conversation Memory for the Agent
Stores conversation history and context
"""

from typing import List, Dict, Any
from collections import deque

class ConversationMemory:
    """Manages conversation history with sliding window"""
    
    def __init__(self, max_history: int = 10):
        self.messages: deque = deque(maxlen=max_history)
        self.context: Dict[str, Any] = {}
    
    def add_user_message(self, content: str):
        self.messages.append({"role": "user", "content": content})
    
    def add_assistant_message(self, content: str):
        self.messages.append({"role": "assistant", "content": content})
    
    def add_system_message(self, content: str):
        self.messages.append({"role": "system", "content": content})
    
    def add_tool_result(self, tool_name: str, result: Any):
        self.messages.append({
            "role": "tool",
            "tool_name": tool_name,
            "content": str(result)
        })
    
    def get_history(self, n: int = None) -> List[Dict]:
        if n:
            return list(self.messages)[-n:]
        return list(self.messages)
    
    def get_history_as_string(self) -> str:
        history = []
        for msg in self.messages:
            role = msg.get("role", "unknown")
            content = msg.get("content", "")
            if role == "tool":
                history.append(f"[Tool Result - {msg.get('tool_name', 'unknown')}]: {content}")
            else:
                history.append(f"{role.upper()}: {content}")
        return "\n".join(history)
    
    def set_context(self, key: str, value: Any):
        self.context[key] = value
    
    def get_context(self, key: str) -> Any:
        return self.context.get(key)
    
    def clear(self):
        self.messages.clear()
        self.context.clear()
    
    def to_prompt(self) -> str:
        """Convert history to a prompt string"""
        return self.get_history_as_string()
