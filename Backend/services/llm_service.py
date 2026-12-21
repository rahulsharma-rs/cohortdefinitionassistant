"""
LLM service abstraction supporting Google Gemini and OpenAI.
Uses LangChain ChatModels for uniform interface.
"""
import json
from config import Config
from langchain_core.messages import HumanMessage, SystemMessage
from tenacity import retry, stop_after_attempt, wait_exponential
from flask import has_request_context, g


OPENAI_REASONING_EFFORT = {"gpt-6-luna": "high", "gpt-6-sol": "low"}


def get_llm():
    """Return a LangChain ChatModel based on configured or requested provider."""
    model_name = Config.LLM_MODEL
    
    # Override with frontend selection if available in current request context
    if has_request_context() and getattr(g, "llm_model", None):
        model_name = g.llm_model

    # Auto-detect provider based on model name prefix
    provider = Config.LLM_PROVIDER
    model_lower = model_name.lower()
    
    if "gpt" in model_lower or "o1" in model_lower or "o3" in model_lower:
        provider = "openai"
        # Map user typos like "gpt-5-nano" to actual OpenAI endpoints
        if "nano" in model_lower or "mini" in model_lower or "gpt-5" in model_lower:
            model_name = "gpt-4o-mini"
            
    elif "gemini" in model_lower:
        provider = "google"
        # Map user typos to actual Google endpoints
        if "2.5" in model_lower:
            model_name = "gemini-2.5-flash-lite"
        else:
            # Default or preferred
            model_name = "gemini-3.1-flash-lite-preview"

    if provider == "google":
        from langchain_google_genai import ChatGoogleGenerativeAI
        return ChatGoogleGenerativeAI(
            model=model_name,
            google_api_key=Config.GOOGLE_API_KEY,
            temperature=0.2,
            cache=False,
        )
    else:
        from langchain_openai import ChatOpenAI

        reasoning_effort = OPENAI_REASONING_EFFORT.get(model_name)
        if reasoning_effort:
            return ChatOpenAI(
                model=model_name,
                api_key=Config.OPENAI_API_KEY,
                reasoning_effort=reasoning_effort,
                cache=False,
            )

        return ChatOpenAI(
            model=model_name,
            api_key=Config.OPENAI_API_KEY,
            temperature=0.2,
            cache=False,
        )


@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=2, max=10),
    reraise=True
)
def call_llm(prompt: str, system_prompt: str = "", expect_json: bool = False) -> str:
    """
    Call the configured LLM with a prompt with automatic retries for transient SSL/network issues.
    
    Args:
        prompt: The user/task prompt.
        system_prompt: Optional system-level instruction.
        expect_json: If True, attempt to parse and return valid JSON from response.
    
    Returns:
        The LLM's response as a string.
    """
    llm = get_llm()
    messages = []
    if system_prompt:
        messages.append(SystemMessage(content=system_prompt))
    messages.append(HumanMessage(content=prompt))

    print("--- Calling LLM ---")
    print(f"System Prompt: {system_prompt[:100]}...")
    print(f"User Prompt: {prompt[:100]}...")
    response = llm.invoke(messages)
    reported_model = response.response_metadata.get("model_name", "unknown model")
    print(f"--- LLM Response Received ({reported_model}) ---")
    
    content = response.content
    if isinstance(content, list):
        # Handle multi-part responses occasionally returned by newer Google models
        text_parts = []
        for block in content:
            if isinstance(block, dict):
                text_parts.append(block.get("text", ""))
            else:
                text_parts.append(str(block))
        text = "".join(text_parts).strip()
    else:
        text = str(content).strip()

    if expect_json:
        # Try to extract JSON from the response
        text = _extract_json(text)

    return text


def _extract_json(text: str) -> str:
    """Extract JSON from LLM response, handling markdown code fences."""
    # Remove markdown code fences if present
    if "```json" in text:
        text = text.split("```json", 1)[1]
        text = text.rsplit("```", 1)[0]
    elif "```" in text:
        text = text.split("```", 1)[1]
        text = text.rsplit("```", 1)[0]

    text = text.strip()

    # Validate it's parseable JSON
    try:
        json.loads(text)
    except json.JSONDecodeError:
        pass  # Return as-is if not valid JSON

    return text
