from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from backend.routes import catalog, directory, inference, keys, providers, reporting

app = FastAPI()


@app.exception_handler(RequestValidationError)
async def invalid_request(request, exc):
    # Do not echo prompts, tool payloads or credentials in validation errors.
    issues = []
    for item in exc.errors():
        field = ".".join(str(part) for part in item["loc"] if part != "body")
        message = (
            "Unsupported field" if item["type"] == "extra_forbidden" else item["msg"]
        )
        issues.append({"field": field or "request", "message": message})
    message = "; ".join(f"{issue['field']}: {issue['message']}" for issue in issues[:5])
    return JSONResponse(
        {
            "error": {
                "type": "invalid_request_error",
                "message": message,
                "param": issues[0]["field"],
            }
        },
        status_code=422,
    )


@app.exception_handler(HTTPException)
async def error(request, exc):
    return JSONResponse(
        {"error": {"message": exc.detail, "type": "gateway_error"}},
        status_code=exc.status_code,
    )


for module in (catalog, directory, keys, reporting, providers, inference):
    app.include_router(module.router)
app.mount("/", StaticFiles(directory="frontend/dist", html=True))
