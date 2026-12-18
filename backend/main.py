from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from backend.routes import directory, inference, keys, reporting

app = FastAPI(title="AI Gateway")
for module in (directory, keys, inference, reporting):
    app.include_router(module.router)


@app.exception_handler(HTTPException)
async def error(request, exc):
    return JSONResponse(
        {"error": {"message": exc.detail, "type": "gateway_error"}},
        status_code=exc.status_code,
    )


app.mount("/", StaticFiles(directory="frontend/dist", html=True))
