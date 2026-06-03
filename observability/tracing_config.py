import os
from dotenv import load_dotenv
from config.settings import settings

load_dotenv()

def init_tracing():
    os.environ["LANGCHAIN_PROJECT"] = settings.langchain_project
    langchain_api_key = os.getenv("LANGCHAIN_API_KEY")
    if langchain_api_key:
        os.environ["LANGCHAIN_TRACING_V2"] = "true"
        os.environ["LANGCHAIN_API_KEY"] = langchain_api_key
    else:
        os.environ["LANGCHAIN_TRACING_V2"] = "false"
