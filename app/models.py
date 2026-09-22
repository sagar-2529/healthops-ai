from typing import Literal, Optional
from pydantic import BaseModel, Field

class RouteDecision(BaseModel):
    intent: Literal["document", "data", "general"] = Field(
        description="Best tool for the user's request."
    )
    reason: str = Field(description="Short reason for the routing decision.")

class Answer(BaseModel):
    answer: str
    citations: list[str] = []
    tool_used: str = "general"
    confidence: str = "medium"
