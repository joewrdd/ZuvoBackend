from openai import OpenAI
from typing import List, Dict, Any, Optional
from app.core.config import settings


class OpenRouterClient:
    """OpenRouter AI client using OpenAI SDK"""
    
    def __init__(self):
        self.client = OpenAI(
            base_url="https://openrouter.ai/api/v1",
            api_key=settings.OPENROUTER_API_KEY,
        )
        self.default_model = getattr(settings, 'OPENROUTER_DEFAULT_MODEL', "deepseek/deepseek-chat-v3-0324")
        self.site_url = getattr(settings, 'OPENROUTER_SITE_URL', "https://zuvo.app")
        self.site_name = getattr(settings, 'OPENROUTER_SITE_NAME', "Zuvo Bot")
    
    def chat_completion(
        self, 
        messages: List[Dict[str, str]], 
        model: Optional[str] = None,
        **kwargs
    ) -> str:
        """
        Send a chat completion request to OpenRouter
        
        Args:
            messages: List of message dictionaries with 'role' and 'content'
            model: Model to use (defaults to configured default model)
            **kwargs: Additional parameters for the API call
        
        Returns:
            The AI response content as a string
        """
        try:
            completion = self.client.chat.completions.create(
                extra_headers={
                    "HTTP-Referer": self.site_url,
                    "X-Title": self.site_name,
                },
                extra_body={},
                model=model or self.default_model,
                messages=messages,
                **kwargs
            )
            return completion.choices[0].message.content
        except Exception as e:
            raise Exception(f"OpenRouter API error: {str(e)}")
    
    def simple_chat(self, prompt: str, model: Optional[str] = None) -> str:
        """
        Simple chat interface for single prompts
        
        Args:
            prompt: The user's message/question
            model: Model to use (defaults to configured default model)
        
        Returns:
            The AI response content as a string
        """
        messages = [{"role": "user", "content": prompt}]
        return self.chat_completion(messages, model)
    
    def chat_with_context(self, messages: List[Dict[str, str]], model: Optional[str] = None) -> str:
        """
        Chat with conversation context/history
        
        Args:
            messages: List of message dictionaries including conversation history
            model: Model to use (defaults to configured default model)
        
        Returns:
            The AI response content as a string
        """
        return self.chat_completion(messages, model)


# Create a global instance for easy importing
openrouter_client = OpenRouterClient() 