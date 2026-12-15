from decimal import InvalidOperation
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field

from app.prompts import PromptUnavailable, run_prompt
from app.security import Actor, require

router = APIRouter(prefix="/api/v1")
PromptReader = Annotated[Actor, Depends(require("analytics:read"))]


class PromptRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    prompt: str = Field(min_length=5, max_length=1000)


@router.post("/prompts/dashboard")
def dashboard_prompt(request: PromptRequest, actor: PromptReader, response: Response):
    response.headers["Cache-Control"] = "no-store"
    try:
        return run_prompt(actor, request.prompt)
    except PromptUnavailable as error:
        raise HTTPException(503, str(error)) from None
    except (ValueError, InvalidOperation):
        raise HTTPException(
            422, "The request did not map to a supported dashboard query."
        ) from None
