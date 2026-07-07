"""
🚀 Hayula AI Gateway — Smart Router for All Models
Routes: Ollama / SAIF / Devil / Averroes / Cloud
Port: 3456
"""

import os, json, time, re
from typing import Optional
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
import uvicorn
import httpx

app = FastAPI(title="🚀 Hayula AI Gateway", version="1.0.0")
PORT = int(os.getenv("HAYULA_GATEWAY_PORT", "3456"))

# ─── Backends ───────────────────────────────────────────────
M2_HOST = os.getenv("M2_HOST", "192.168.8.126")

BACKENDS = {
    "ollama": {
        "base": f"http://{M2_HOST}:11434",
        "endpoint": "/api/generate",
        "models": ["qwen3:32b", "deepseek-coder-v2:236b", "deepseek-r1:8b",
                   "llama3.3:70b", "qwen2.5:7b", "llama3.2:3b"]
    },
    "saif": {
        "base": f"http://{M2_HOST}:8452",
        "endpoint": "/v1/completions",
        "models": ["router", "webapp", "bugbounty", "exploit", "exploiter",
                   "network", "reveng", "kernel", "browser", "vulndisc"]
    },
    "devil": {
        "base": f"http://{M2_HOST}:8444",
        "endpoint": "/v1/completions",
        "models": ["devil", "devil-lora"]
    },
    "averroes": {
        "base": f"http://{M2_HOST}:8083",
        "endpoint": "/v1/completions",
        "models": ["averroes", "averroes-q", "default_model"]
    },
}

# ─── Router Logic ───────────────────────────────────────────
TASK_PATTERNS = {
    "code": ["code", "programming", "python", "javascript", "function", "bug", "error", "debug", "syntax"],
    "security": ["exploit", "vulnerability", "cve", "ssrf", "sqli", "xss", "hack", "attack", "malware", "payload"],
    "arabic": ["arabic", "عربي", "عربية", "السلام", "بالعربية"],
    "reasoning": ["reason", "logic", "think", "analyze", "explain", "why", "how"],
}

def classify_task(prompt: str) -> str:
    """تصنيف المهمة لاختيار أفضل موديل"""
    prompt_lower = prompt.lower()
    scores = {}
    for task, keywords in TASK_PATTERNS.items():
        scores[task] = sum(1 for kw in keywords if kw in prompt_lower)
    
    best = max(scores, key=scores.get)
    return best if scores[best] > 0 else "general"

def route(prompt: str, model: Optional[str] = None, specialist: Optional[str] = None) -> tuple:
    """تحديد أي backend سيستخدم"""
    
    # 1. إذا حدد المستخدم موديل معين
    if model:
        for backend, config in BACKENDS.items():
            if model in config["models"]:
                return backend, model
        
        # Maybe it's a model on Ollama
        return "ollama", model
    
    # 2. إذا حدد specialist (SAIF)
    if specialist:
        return "saif", specialist
    
    # 3. تصنيف تلقائي
    task = classify_task(prompt)
    
    routing = {
        "security":   ("devil", None),
        "code":       ("ollama", "qwen3:32b"),
        "arabic":     ("averroes", None),
        "reasoning":  ("ollama", "deepseek-r1:8b"),
        "general":    ("ollama", "qwen2.5:7b"),
    }
    
    backend, mdl = routing.get(task, ("ollama", "qwen2.5:7b"))
    
    # Security: use Devil for exploitation, SAIF for analysis
    if task == "security":
        if any(kw in prompt.lower() for kw in ["analyze", "classify", "cwe", "report"]):
            return "saif", "bugbounty"
        return "devil", None
    
    return backend, mdl


# ─── Request Models ─────────────────────────────────────────
class GatewayRequest(BaseModel):
    prompt: str
    model: Optional[str] = None
    specialist: Optional[str] = None
    max_tokens: int = 2048
    temperature: float = 0.3
    system: Optional[str] = None

class GatewayResponse(BaseModel):
    output: str
    model_used: str
    backend_used: str
    task_classification: str
    tokens_used: int = 0
    latency_ms: float = 0.0


# ─── API Endpoints ──────────────────────────────────────────
@app.post("/v1/completions")
async def query(req: GatewayRequest):
    start = time.time()
    
    # 1. Route
    backend, model_name = route(req.prompt, req.model, req.specialist)
    task = classify_task(req.prompt)
    
    # 2. Forward to appropriate backend
    try:
        async with httpx.AsyncClient(timeout=120.0) as client:
            
            if backend == "ollama":
                resp = await client.post(
                    f"{BACKENDS['ollama']['base']}/api/generate",
                    json={
                        "model": model_name or "qwen2.5:7b",
                        "prompt": req.prompt,
                        "stream": False,
                        "options": {
                            "num_predict": req.max_tokens,
                            "temperature": req.temperature,
                        }
                    }
                )
                data = resp.json()
                output = data.get("response", data.get("output", ""))
                tokens = data.get("eval_count", 0)
            
            elif backend == "saif":
                resp = await client.post(
                    f"{BACKENDS['saif']['base']}/v1/completions",
                    json={
                        "prompt": req.prompt,
                        "max_tokens": req.max_tokens,
                        "temperature": req.temperature,
                    }
                )
                data = resp.json()
                if "output" in data:
                    output = data.get("output", "")
                    tokens = data.get("tokens_used", 0)
                elif "choices" in data:
                    output = data["choices"][0].get("text", "")
                    tokens = data.get("usage", {}).get("total_tokens", 0)
                else:
                    output = str(data)
                    tokens = 0
            
            elif backend == "devil":
                resp = await client.post(
                    f"{BACKENDS['devil']['base']}/v1/completions",
                    json={
                        "prompt": req.prompt,
                        "max_tokens": req.max_tokens,
                        "temperature": req.temperature,
                        "system": req.system or "You are an offensive security expert. Generate working exploit code."
                    }
                )
                data = resp.json()
                output = data.get("output", "")
                tokens = data.get("tokens_used", 0)
            
            elif backend == "averroes":
                resp = await client.post(
                    f"{BACKENDS['averroes']['base']}/v1/completions",
                    json={
                        "prompt": req.prompt,
                        "max_tokens": req.max_tokens,
                        "temperature": req.temperature,
                    }
                )
                data = resp.json()
                output = data.get("choices", [{}])[0].get("text", "")
                tokens = data.get("usage", {}).get("total_tokens", 0)
            
            else:
                raise HTTPException(400, f"Unknown backend: {backend}")
    
    except Exception as e:
        # Fallback chain
        raise HTTPException(502, f"Backend {backend} failed: {str(e)}")
    
    latency = (time.time() - start) * 1000
    
    return GatewayResponse(
        output=str(output),
        model_used=model_name or "auto",
        backend_used=backend,
        task_classification=task,
        tokens_used=tokens,
        latency_ms=round(latency, 2)
    )

@app.get("/v1/models")
async def list_models():
    """عرض جميع الموديلات المتاحة"""
    all_models = []
    for backend, config in BACKENDS.items():
        for m in config["models"]:
            all_models.append({
                "id": f"{backend}/{m}",
                "backend": backend,
                "model": m,
            })
    return {"models": all_models}

@app.get("/health")
async def health():
    """فحص جميع الخدمات"""
    statuses = {}
    async with httpx.AsyncClient(timeout=3.0) as client:
        for name, config in BACKENDS.items():
            try:
                if name == "ollama":
                    r = await client.get(f"{config['base']}/api/tags")
                else:
                    r = await client.get(f"{config['base']}/health")
                statuses[name] = "✅" if r.status_code == 200 else f"⚠️ {r.status_code}"
            except:
                statuses[name] = "❌ DOWN"
    
    return {
        "status": "🚀 Hayula Gateway",
        "backends": statuses,
        "port": PORT,
    }

if __name__ == "__main__":
    print(f"🚀 Hayula Gateway starting on port {PORT}...")
    uvicorn.run(app, host="0.0.0.0", port=PORT, log_level="info")
