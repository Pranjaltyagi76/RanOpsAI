from pydantic import BaseModel


class CleanupResponse(BaseModel):
    runs_deleted: int
    ai_usage_rows_deleted: int
