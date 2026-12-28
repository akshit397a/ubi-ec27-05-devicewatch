from fastapi import APIRouter

api_router = APIRouter()


@api_router.get("/status", tags=["System"])
def api_status() -> dict[str, str]:
    return {"api_version": "v1", "status": "scaffolded"}
