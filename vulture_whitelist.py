"""Vulture whitelist for intentionally unused code."""

# FastAPI/Starlette lifecycle
startup  # used by FastAPI lifespan
shutdown  # used by FastAPI lifespan

# Pytest fixtures (used via injection)
client  # unused variable
db_session  # unused variable
test_user  # unused variable

# Pydantic model fields (accessed dynamically)
model_config  # unused variable
