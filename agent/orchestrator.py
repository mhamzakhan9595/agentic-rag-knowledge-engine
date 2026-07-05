"""
Tool Execution Orchestrator
Manages tool calls, retries, and error handling
"""

import json
import time
from typing import Dict, Any, List, Optional
from .tools import ToolRegistry, DocumentSearchTool, CalculatorTool, WebSearchTool, DateTimeTool, SummarizeTool
from .memory import ConversationMemory

class ToolOrchestrator:
    """Orchestrates tool execution with retry logic and error handling"""
    
    def __init__(self, tool_registry: ToolRegistry, memory: ConversationMemory):
        self.registry = tool_registry
        self.memory = memory
        self.max_retries = 2
        self.call_history: List[Dict] = []
    
    def execute_tool(self, tool_name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
        """Execute a tool with retry logic"""
        tool = self.registry.get_tool(tool_name)
        
        if not tool:
            return {
                "success": False,
                "error": f"Tool '{tool_name}' not found. Available tools: {self.registry.get_tool_names()}"
            }
        
        for attempt in range(self.max_retries + 1):
            try:
                print("Jani wait tool execute horaha hai")
                print(f"🔧 Executing tool: {tool_name}")
                print(f"   Arguments: {json.dumps(arguments, indent=2)}")
                
                start_time = time.time()
                result = tool.execute(**arguments)
                execution_time = time.time() - start_time
                
                # Record in history
                self.call_history.append({
                    "tool": tool_name,
                    "arguments": arguments,
                    "result": result,
                    "time": execution_time,
                    "attempt": attempt + 1
                })
                
                # Add to memory
                self.memory.add_tool_result(tool_name, result)
                
                print(f"   Result: {result.get('success', 'N/A')}")
                print(f"   Time: {execution_time:.3f}s")
                
                return result
                
            except Exception as e:
                print(f"   ❌ Attempt {attempt + 1} failed: {e}")
                if attempt == self.max_retries:
                    return {
                        "success": False,
                        "error": f"Tool execution failed after {self.max_retries + 1} attempts: {str(e)}"
                    }
                time.sleep(0.5)  # Brief delay before retry
    
    def get_execution_summary(self) -> str:
        """Get summary of tool executions"""
        if not self.call_history:
            return "No tools executed yet."
        
        summary = []
        for i, call in enumerate(self.call_history, 1):
            status = "✅" if call["result"].get("success") else "❌"
            summary.append(f"{i}. {call['tool']} - {status} ({call['time']:.2f}s)")
        
        return "\n".join(summary)
