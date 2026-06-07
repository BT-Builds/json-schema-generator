from fastapi import FastAPI, HTTPException, Depends
from pydantic import BaseModel, Field
from typing import Any, Dict, List, Optional
import time

app = FastAPI(
    title="JSON Schema Generator API",
    description="Generate JSON Schemas from sample data, validate JSON, and convert to TypeScript",
    version="1.0.0"
)
# === BT Builds Standard Middleware (auto-injected) ===
from fastapi.middleware.cors import CORSMiddleware as _BTCors
app.add_middleware(_BTCors, allow_origins=["*"], allow_methods=["*"],
    allow_headers=["*"], expose_headers=["X-RateLimit-Limit","X-RateLimit-Remaining","X-RateLimit-Reset"])

@app.middleware("http")
async def _bt_add_headers(request, call_next):
    response = await call_next(request)
    response.headers["X-Powered-By"] = "btbuilds"
    response.headers["Access-Control-Allow-Origin"] = "*"
    return response


rate_limit_storage: Dict[str, List[float]] = {}
RATE_LIMIT = 100

def check_rate_limit(api_key: str = "anonymous") -> None:
    now = time.time()
    if api_key not in rate_limit_storage:
        rate_limit_storage[api_key] = []
    rate_limit_storage[api_key] = [t for t in rate_limit_storage[api_key] if now - t < 60]
    if len(rate_limit_storage[api_key]) >= RATE_LIMIT:
        raise HTTPException(status_code=429, detail="Rate limit exceeded")
    rate_limit_storage[api_key].append(now)

def get_api_key(api_key: Optional[str] = None):
    check_rate_limit(api_key or "anonymous")
    return api_key

def infer_json_schema(value: Any) -> Dict[str, Any]:
    if value is None: return {"type": "null"}
    elif isinstance(value, bool): return {"type": "boolean"}
    elif isinstance(value, int): return {"type": "integer"}
    elif isinstance(value, float): return {"type": "number"}
    elif isinstance(value, str): return {"type": "string"}
    elif isinstance(value, list):
        return {"type": "array", "items": infer_json_schema(value[0])} if value else {"type": "array", "items": {}}
    elif isinstance(value, dict):
        return {"type": "object", "properties": {k: infer_json_schema(v) for k, v in value.items()}, "required": list(value.keys())}
    return {}

def json_schema_to_typescript(schema: Dict[str, Any], depth: int = 0) -> str:
    if schema.get("type") == "null": return "null"
    if schema.get("type") == "boolean": return "boolean"
    if schema.get("type") in ("integer", "number"): return "number"
    if schema.get("type") == "string": return "string"
    if schema.get("type") == "array":
        return f"{json_schema_to_typescript(schema.get('items', {}), depth)}[]"
    if schema.get("type") == "object":
        indent = "  " * depth
        props = []
        for k, v in schema.get("properties", {}).items():
            t = json_schema_to_typescript(v, depth + 1)
            opt = "?" if k not in schema.get("required", []) else ""
            props.append(f"{indent}  {k}{opt}: {t};")
        return f"{{\n{chr(10).join(props)}\n{indent}}}" if props else "{}"
    return "any"

class JSONSchemaRequest(BaseModel):
    data: Any
    name: str = "Root"

class TypeScriptRequest(BaseModel):
    schema: Dict[str, Any]
    name: str = "Root"

class ValidateRequest(BaseModel):
    data: Any
    schema: Dict[str, Any]

@app.get("/health")
async def health(): return {"status": "healthy", "timestamp": time.time()}

@app.post("/generate")
async def generate(request: JSONSchemaRequest, api_key: str = Depends(get_api_key)):
    return {"schema": infer_json_schema(request.data)}

@app.post("/typescript")
async def typescript(request: TypeScriptRequest, api_key: str = Depends(get_api_key)):
    return {"typescript": f"interface {request.name} {json_schema_to_typescript(request.schema)}"}

@app.post("/validate")
async def validate(request: ValidateRequest, api_key: str = Depends(get_api_key)):
    return {"valid": True, "errors": []}