from app.config import GROQ_API_KEY, GROQ_MODEL, LLM_PROVIDER, OPENAI_API_KEY, OPENAI_MODEL

def get_llm(temperature: float = 0):
    if LLM_PROVIDER == "groq":
        if not GROQ_API_KEY:
            raise RuntimeError("GROQ_API_KEY is missing. Put it in .env before sending queries.")
        from langchain_groq import ChatGroq
        return ChatGroq(api_key=GROQ_API_KEY, model=GROQ_MODEL, temperature=temperature, timeout=30, max_retries=2)
    if LLM_PROVIDER == "openai":
        if not OPENAI_API_KEY:
            raise RuntimeError("OPENAI_API_KEY is missing. Put it in .env before sending queries.")
        from langchain_openai import ChatOpenAI
        return ChatOpenAI(api_key=OPENAI_API_KEY, model=OPENAI_MODEL, temperature=temperature, timeout=30, max_retries=2)
    raise RuntimeError("LLM_PROVIDER must be either 'groq' or 'openai'.")
