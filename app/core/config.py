from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[2]

@lru_cache
class Settings(BaseSettings):
    app_name:str = "Enterprise IT support rag copilot"
    app_env: str = "development"
    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-120b"
    tavily_api_key:str = ""
    pinecone_api_key: str = ""
    pinecone_index_name:str = ""
    pinecone_namespace:str = ""
    embedding_model:str = "sentence-transformers/all-MiniLM-L6-v2"
    top_k: int = 4
    max_retries: int = 1
    admin_api_key: str = "admin-secret-key"
    audit_db_path: str = str(BASE_DIR/"data" / "audit.db")
    upload_directory: str = str(BASE_DIR/ "data" / "uploads")
    sample_kb_dir: str = str(BASE_DIR/ "data" / "sample_kb")

    model_config = SettingsConfigDict(env_file=str(BASE_DIR/ ".env"), extra="ignore")

@lru_cache
def get_settings() -> Settings:
    return Settings()