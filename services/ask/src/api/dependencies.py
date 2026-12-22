from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import get_db

# Re-export pour simplifier les imports dans les routes
__all__ = ["get_db", "Depends", "AsyncSession"]
