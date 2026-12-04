from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file="../.env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "development"
    app_name: str = "CHA-BAGAN OPS AI"
    database_url: str = "postgresql+psycopg://cha_bagan:change_me@localhost:5432/cha_bagan"
    llm_provider: str = "disabled"
    llm_api_key: str = ""
    prometheus_url: str = "http://localhost:9090"
    loki_url: str = "http://localhost:3100"
    tempo_url: str = "http://localhost:3200"
    autonomy_default: str = "L0"
    kill_switch: bool = True


settings = Settings()
