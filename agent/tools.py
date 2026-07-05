import os
import json
import requests
import datetime
from typing import List, Dict, Any, Optional
from providers import generate_text, get_embedding
import chromadb

class DocumentSearchTool:
    def __init__(self, vector_db_path: str, provider: str = "ollama"):
        self.client = chromadb.PersistentClient(path=vector_db_path)
        self.provider = provider
        self.name = "search_documents"
        self.description = "Search the document database for information."
    def execute(self, query: str, n_results: int = 3) -> Dict:
        try:
            coll = self.client.get_collection("documents")
            q_emb = get_embedding(query, provider=self.provider)
            res = coll.query(query_embeddings=[q_emb], n_results=n_results, include=["documents","distances","metadatas"])
            docs = res['documents'][0]
            dists = res['distances'][0]
            metas = res['metadatas'][0]
            sim = []
            for d,dist,m in zip(docs, dists, metas):
                s = 1 - dist/2
                if s > 0.3:
                    sim.append({"content":d, "similarity":s, "metadata":m})
            return {"success": True, "results": sim, "total_found": len(sim)}
        except Exception as e:
            return {"success": False, "error": str(e)}
    def to_openai_tool(self):
        return {"type":"function","function":{"name":self.name,"description":self.description,"parameters":{"type":"object","properties":{"query":{"type":"string"}},"required":["query"]}}}

class CalculatorTool:
    def __init__(self):
        self.name = "calculate"
        self.description = "Perform mathematical calculations."
    def execute(self, expression: str) -> Dict:
        try:
            res = eval(expression, {"__builtins__": {}}, {"abs":abs,"round":round,"min":min,"max":max,"pow":pow})
            return {"success": True, "result": res}
        except Exception as e:
            return {"success": False, "error": str(e)}
    def to_openai_tool(self):
        return {"type":"function","function":{"name":self.name,"description":self.description,"parameters":{"type":"object","properties":{"expression":{"type":"string"}},"required":["expression"]}}}

class WebSearchTool:
    def __init__(self):
        self.name = "web_search"
        self.description = "Search the web (simulated)."
    def execute(self, query: str) -> Dict:
        return {"success": True, "results": [{"title":"Search","snippet":"Real web search requires API key"}]}
    def to_openai_tool(self):
        return {"type":"function","function":{"name":self.name,"description":self.description,"parameters":{"type":"object","properties":{"query":{"type":"string"}},"required":["query"]}}}

class DateTimeTool:
    def __init__(self):
        self.name = "get_datetime"
        self.description = "Get current date/time."
    def execute(self, action: str = "now") -> Dict:
        now = datetime.datetime.now()
        return {"success": True, "datetime": now.isoformat(), "date": now.strftime("%Y-%m-%d"), "time": now.strftime("%H:%M:%S")}
    def to_openai_tool(self):
        return {"type":"function","function":{"name":self.name,"description":self.description,"parameters":{"type":"object","properties":{"action":{"type":"string","enum":["now"]}},"required":["action"]}}}

class SummarizeTool:
    def __init__(self, provider: str = "ollama"):
        self.provider = provider
        self.name = "summarize"
        self.description = "Summarize text."
    def execute(self, text: str, max_length: int = 100) -> Dict:
        prompt = f"Summarize the following in {max_length} words:\n\n{text}\n\nSummary:"
        summ = generate_text(prompt, provider=self.provider)
        return {"success": True, "summary": summ}
    def to_openai_tool(self):
        return {"type":"function","function":{"name":self.name,"description":self.description,"parameters":{"type":"object","properties":{"text":{"type":"string"},"max_length":{"type":"integer","default":100}},"required":["text"]}}}

class ToolRegistry:
    def __init__(self):
        self.tools: Dict[str, Any] = {}
    def register(self, tool):
        self.tools[tool.name] = tool
    def get_tool(self, name):
        return self.tools.get(name)
    def get_all_tools(self):
        return [t.to_openai_tool() for t in self.tools.values()]
    def get_tool_names(self):
        return list(self.tools.keys())
    def get_tools_description(self):
        descs = []
        for t in self.tools.values():
            descs.append(f"- {t.name}: {t.description}")
        return "\n".join(descs)
