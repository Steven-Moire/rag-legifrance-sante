from pydantic import BaseModel

# ── Exemple de contrats request/response ─────────────────────────────────────
# Copier/adapter dans src/schemas/mon_domaine.py


class SuccessResponse(BaseModel):
    success: bool = True
    message: str = ""


class ErrorDetail(BaseModel):
    field: str
    message: str


class ErrorResponse(BaseModel):
    success: bool = False
    errors: list[ErrorDetail] = []
