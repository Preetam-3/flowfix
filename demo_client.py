from dotenv import load_dotenv
from pydantic import BaseModel, ConfigDict

from app.llm.client import GroqClient


class DemoDiagnosis(BaseModel):
    model_config = ConfigDict(extra="forbid")
    category: str
    cause: str


load_dotenv()
client = GroqClient()

result = client.generate_json(
    system="Classify the CI failure and explain its cause in one sentence.",
    user="Line 135: ModuleNotFoundError: No module named 'fastapi'",
    schema=DemoDiagnosis,
)

print(result.category)
print(result.cause)
