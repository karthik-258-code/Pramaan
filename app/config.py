import os

DATABASE_URL = os.environ.get("DATABASE_URL", "")
WORKER_DATABASE_URL = os.environ.get("WORKER_DATABASE_URL", "")
ADMIN_DATABASE_URL = os.environ.get("ADMIN_DATABASE_URL", "")
REDIS_URL = os.environ.get("REDIS_URL", "redis://localhost:6379/0")
NEBIUS_API_KEY = os.environ.get("NEBIUS_API_KEY", "")
SESSION_SECRET = os.environ.get("SESSION_SECRET", "demo-only-change-me")
AI_MODE = os.environ.get("AI_MODE", "live")  # "live", or "standin" for load tests
AI_BUDGET_USD = float(os.environ.get("AI_BUDGET_USD", "18"))
AI_REQUESTS_PER_MINUTE = int(os.environ.get("AI_REQUESTS_PER_MINUTE", "900"))
DEMO_MODE = os.environ.get("DEMO_MODE", "1") == "1"
PROMPT_VERSION = "4"
ANSWER_DEADLINE_S = 8.0
DATA_DIR = os.environ.get("DATA_DIR", "/srv/data")

# model id: (US$ per 1M input tokens, US$ per 1M output tokens, extra request settings)
PRIMARY_MODEL = "deepseek-ai/DeepSeek-V4.1-Flash-1017"
BACKUP_MODEL = "zai-org/GLM-5.3-Flash"
MODELS = {
    PRIMARY_MODEL: (0.30, 1.20, {"chat_template_kwargs": {"thinking": False}}),
    BACKUP_MODEL: (0.15, 0.50, {}),
}
TOPICS = ["fees", "registration", "courses", "grades", "attendance", "scholarships", "certificates", "hostel", "mess", "transport", "general"]
