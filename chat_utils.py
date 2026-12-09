"""
chat_utils.py – Chatbot using Mistral API directly (no SDK)
"""

from ai_utils import request_completion

SYSTEM_PROMPT = """
You are a helpful career assistant for DocForge. Your expertise includes:
- Resume and CV writing best practices
- Cover letter tips
- Job search strategies
- Interview preparation
- Professional communication

Keep responses concise, friendly, and actionable. Use bullet points when helpful.
"""

def chat_with_ai(user_message, history=None):
    messages = [{"role": "system", "content": SYSTEM_PROMPT}, *(history or [])]
    messages.append({"role": "user", "content": user_message})
    return request_completion(messages)
