import json
import re
from typing import Dict, Any, List, Optional
from .tools import ToolRegistry, DocumentSearchTool, CalculatorTool, WebSearchTool, DateTimeTool, SummarizeTool
from .memory import ConversationMemory
from .orchestrator import ToolOrchestrator
from providers import generate_text

class AIAgent:
    def __init__(self, provider: str = "ollama", vector_db_path: str = "vector_data"):
        self.provider = provider
        self.memory = ConversationMemory(max_history=20)
        self.tool_registry = ToolRegistry()
        # Register tools with the chosen provider
        self.tool_registry.register(DocumentSearchTool(vector_db_path, provider=provider))
        self.tool_registry.register(CalculatorTool())
        self.tool_registry.register(WebSearchTool())
        self.tool_registry.register(DateTimeTool())
        self.tool_registry.register(SummarizeTool(provider=provider))  # SummarizeTool will need modification too
        self.orchestrator = ToolOrchestrator(self.tool_registry, self.memory)
        self.system_prompt = self._build_system_prompt()

    def _build_system_prompt(self) -> str:
        return f"""You are an intelligent AI agent with access to tools.
AVAILABLE TOOLS:
{self.tool_registry.get_tools_description()}
INSTRUCTIONS:
1. Analyze the user's question.
2. If you need to use a tool, respond EXACTLY in this format:
<tool_call>
<name>tool_name</name>
<arguments>
{{"param1": "value1"}}
</arguments>
</tool_call>
3. After receiving tool results, provide a complete answer.
"""

    def _call_llm(self, messages: List[Dict]) -> str:
        # Convert messages to a single prompt (for compatibility with generate_text)
        prompt = self.system_prompt + "\n\n"
        for msg in messages:
            role = msg.get("role", "user")
            content = msg.get("content", "")
            if role == "user":
                prompt += f"Human: {content}\n\n"
            elif role == "assistant":
                prompt += f"Assistant: {content}\n\n"
            elif role == "tool":
                prompt += f"Tool Result: {content}\n\n"
        prompt += "Assistant: "
        return generate_text(prompt, provider=self.provider)

    def _parse_tool_call(self, response: str) -> Optional[tuple]:
        pattern = r'<tool_call>\s*<name>(.*?)</name>\s*<arguments>\s*({.*?})\s*</arguments>\s*</tool_call>'
        match = re.search(pattern, response, re.DOTALL)
        if match:
            tool_name = match.group(1).strip()
            try:
                arguments = json.loads(match.group(2))
                return tool_name, arguments
            except json.JSONDecodeError:
                pass
        return None

    def run(self, user_query: str) -> Dict[str, Any]:
        self.memory.add_user_message(user_query)
        iteration = 0
        final_answer = None
        tools_used = []
        while iteration < 5:
            iteration += 1
            messages = self.memory.get_history()
            response = self._call_llm(messages)
            tool_call = self._parse_tool_call(response)
            if tool_call:
                tool_name, args = tool_call
                result = self.orchestrator.execute_tool(tool_name, args)
                tools_used.append({"tool": tool_name, "args": args, "result": result})
                self.memory.add_system_message(f"Tool '{tool_name}' returned: {json.dumps(result)}")
            else:
                final_answer = response
                self.memory.add_assistant_message(final_answer)
                break
        if not final_answer:
            final_answer = "Unable to complete the task."
        return {
            "answer": final_answer,
            "tools_used": tools_used,
            "iterations": iteration,
            "tool_summary": self.orchestrator.get_execution_summary()
        }

    def reset(self):
        self.memory.clear()
        self.orchestrator.call_history.clear()
