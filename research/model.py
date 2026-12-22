import os

BASE_URL = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
MODEL = os.environ.get("CHAT_MODEL", "llama3.2:3b")
