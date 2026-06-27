# app/api/v1/__init__.py
"""API v1 endpoints."""

from fastapi import APIRouter

from app.api.v1 import conflicts, reviewers

api_router = APIRouter()

api_router.include_router(reviewers.router, prefix="/match-reviewers", tags=["reviewers"])
api_router.include_router(conflicts.router, prefix="/conflicts", tags=["conflicts"])
