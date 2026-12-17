"""🚀 Hayula AI Gateway v2 — Auth + API Keys + Smart Router
Routes: Ollama / SAIF / Devil / Averroes / Cloud
Port: 3456 | Auth: API Keys + Web Login
"""

import os, json, time, re, secrets, hashlib, sqlite3, asyncio, logging

logger = logging.getLogger(__name__)


# ─── Rate Limiter (token bucket, per-IP) ───────────────────────
class RateLimiter:
    """Simple async token-bucket limiter for login/register endpoints."""
    def __init__(self, capacity: float = 10, refill_rate: float = 1.0):
        self.capacity = capacity
        self.refill_rate = refill_rate
        self._buckets: dict = {}
        self._lock = asyncio.Lock()

    async def allow(self, key: str) -> bool:
        now = time.time()
        async with self._lock:
            b = self._buckets.setdefault(key, {"tokens": self.capacity, "ts": now})
            b["tokens"] = min(self.capacity, b["tokens"] + (now - b["ts"]) * self.refill_rate)
            b["ts"] = now
            if b["tokens"] >= 1:
                b["tokens"] -= 1
                return True
            return False

login_limiter = RateLimiter(capacity=5, refill_rate=0.5)  # 5 burst, 0.5/s refill


from typing import Optional
from pathlib import Path
from datetime import datetime

from fastapi import FastAPI, HTTPException, Request, Depends, Form, Cookie
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import uvicorn
import httpx

# ─── App Setup ────────────────────────────────────────────────
app = FastAPI(title="🚀 Hayula AI Gateway v2", version="2.0.0")
PORT = int(os.getenv("HAYULA_GATEWAY_PORT", "3456"))
DB_PATH = Path(__file__).parent / "gateway.db"

# ─── Database ─────────────────────────────────────────────────
def get_db():
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT UNIQUE NOT NULL,
                    email TEXT UNIQUE NOT NULL,
                    password_hash TEXT NOT NULL,
                    salt TEXT NOT NULL,
                    api_key TEXT UNIQUE NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    last_used TIMESTAMP,
                    is_active INTEGER DEFAULT 0,
                    is_admin INTEGER DEFAULT 0,
                    total_requests INTEGER DEFAULT 0,
                    purpose TEXT DEFAULT '',
                    company TEXT DEFAULT '',
                    company_size TEXT DEFAULT '',
                    country TEXT DEFAULT '',
                    budget TEXT DEFAULT ''
                );
        CREATE TABLE IF NOT EXISTS sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            token TEXT UNIQUE NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(user_id) REFERENCES users(id)
        );
    """)
    conn.commit()
    # Migrate existing DB — add marketing columns if missing
    for col in ['company', 'company_size', 'country', 'budget']:
        try:
            conn.execute(f"ALTER TABLE users ADD COLUMN {col} TEXT DEFAULT ''")
            conn.commit()
        except sqlite3.OperationalError:
            pass
    
    # Create artifacts table (Research World Model)
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS artifacts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            type TEXT NOT NULL DEFAULT 'experiment',
            title TEXT NOT NULL,
            content TEXT NOT NULL,
            tags TEXT DEFAULT '',
            target TEXT DEFAULT '',
            source TEXT DEFAULT 'api',
            user_id INTEGER DEFAULT 0,
            outcome TEXT DEFAULT 'unknown',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        CREATE INDEX IF NOT EXISTS idx_artifacts_tags ON artifacts(tags);
        CREATE INDEX IF NOT EXISTS idx_artifacts_target ON artifacts(target);
        CREATE INDEX IF NOT EXISTS idx_artifacts_type ON artifacts(type);
    """)
    conn.commit()
    conn.close()

def hash_password(password: str, salt: Optional[str] = None) -> tuple:
    if salt is None:
        salt = secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac('sha256', password.encode(), salt.encode(), 100000)
    return h.hex(), salt

def generate_api_key() -> str:
    return "hayula_" + secrets.token_hex(24)

def generate_session_token() -> str:
    return secrets.token_hex(32)

# ─── Auth Dependencies ─────────────────────────────────────────
async def get_current_user(
    request: Request,
    authorization: Optional[str] = Cookie(default=None)
):
    """Verify API key from header or session cookie."""
    conn = get_db()
    
    # 1. Check header API key first
    api_key = request.headers.get("X-API-Key") or ""
    if not api_key and request.headers.get("Authorization", "").startswith("Bearer "):
        api_key = request.headers["Authorization"].replace("Bearer ", "", 1)
    
    if api_key:
        user = conn.execute(
            "SELECT * FROM users WHERE api_key = ? AND is_active = 1", (api_key,)
        ).fetchone()
        if user:
            # Update last_used and increment counter
            conn.execute(
                "UPDATE users SET last_used = ?, total_requests = total_requests + 1 WHERE id = ?",
                (datetime.now().isoformat(), user["id"])
            )
            conn.commit()
            conn.close()
            return user
    
    # 2. Check session cookie
    if authorization:
        session = conn.execute(
            "SELECT user_id FROM sessions WHERE token = ?", (authorization,)
        ).fetchone()
        if session:
            user = conn.execute(
                "SELECT * FROM users WHERE id = ?", (session["user_id"],)
            ).fetchone()
            conn.close()
            return user
    
    conn.close()
    return None

async def require_auth(user: Optional[dict] = Depends(get_current_user)):
    if not user:
        raise HTTPException(
            401, 
            "Unauthorized. Apply at https://saif.hayula.xyz/apply for API access.\n"
            "Then pass it via: X-API-Key: <your_key> or Authorization: Bearer <your_key>"
        )
    return user

# ─── Backends (unchanged) ─────────────────────────────────────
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

# ─── Router Logic (unchanged) ─────────────────────────────────
TASK_PATTERNS = {
    "code": ["code", "programming", "python", "javascript", "function", "bug", "error", "debug", "syntax"],
    "security": ["exploit", "vulnerability", "cve", "ssrf", "sqli", "xss", "hack", "attack", "malware", "payload"],
    "arabic": ["arabic", "عربي", "عربية", "السلام", "بالعربية"],
    "reasoning": ["reason", "logic", "think", "analyze", "explain", "why", "how"],
}

def classify_task(prompt: str) -> str:
    prompt_lower = prompt.lower()
    scores = {}
    for task, keywords in TASK_PATTERNS.items():
        scores[task] = sum(1 for kw in keywords if kw in prompt_lower)
    best = max(scores, key=scores.get)
    return best if scores[best] > 0 else "general"

def route(prompt: str, model: Optional[str] = None, specialist: Optional[str] = None) -> tuple:
    if model:
        for backend, config in BACKENDS.items():
            if model in config["models"]:
                return backend, model
        return "ollama", model
    if specialist:
        return "saif", specialist
    task = classify_task(prompt)
    routing = {
        "security":   ("devil", None),
        "code":       ("ollama", "qwen3:32b"),
        "arabic":     ("averroes", None),
        "reasoning":  ("ollama", "deepseek-r1:8b"),
        "general":    ("ollama", "qwen2.5:7b"),
    }
    backend, mdl = routing.get(task, ("ollama", "qwen2.5:7b"))
    if task == "security":
        if any(kw in prompt.lower() for kw in ["analyze", "classify", "cwe", "report"]):
            return "saif", "bugbounty"
        return "devil", None
    return backend, mdl

# ─── Request Models ───────────────────────────────────────────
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

# ─── Core Completions Logic ───────────────────────────────────
async def _handle_completion(req: GatewayRequest):
    """Shared logic for /v1 and /v2 completions."""
    start = time.time()
    backend, model_name = route(req.prompt, req.model, req.specialist)
    task = classify_task(req.prompt)
    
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
        logger.error(f"Backend {backend} failed: {e}", exc_info=True)
        raise HTTPException(502, f"Upstream service '{backend}' is unavailable")
    
    latency = (time.time() - start) * 1000
    return GatewayResponse(
        output=str(output),
        model_used=model_name or "auto",
        backend_used=backend,
        task_classification=task,
        tokens_used=tokens,
        latency_ms=round(latency, 2)
    )

# ─── API Endpoints ────────────────────────────────────────────

# POST /v1/completions — Legacy endpoint (requires auth)
@app.post("/v1/completions")
async def v1_completions(req: GatewayRequest, user: dict = Depends(require_auth)):
    return await _handle_completion(req)

# POST /v2/completions — New endpoint (requires auth)
@app.post("/v2/completions")
async def v2_completions(req: GatewayRequest, user: dict = Depends(require_auth)):
    return await _handle_completion(req)

# GET /v1/models — Open (for tool discovery)
@app.get("/v1/models")
async def list_models():
    all_models = []
    for backend, config in BACKENDS.items():
        for m in config["models"]:
            all_models.append({
                "id": f"{backend}/{m}",
                "backend": backend,
                "model": m,
            })
    return {"models": all_models}

# GET /health — Open (for monitoring)
@app.get("/health")
async def health():
    async def _check(name, config):
        try:
            if name == "ollama":
                r = await client.get(f"{config['base']}/api/tags")
            else:
                r = await client.get(f"{config['base']}/health")
            return name, "✅" if r.status_code == 200 else f"⚠️ {r.status_code}"
        except Exception:
            return name, "❌ DOWN"
    async with httpx.AsyncClient(timeout=3.0) as client:
        results = await asyncio.gather(*(_check(n, c) for n, c in BACKENDS.items()))
    statuses = dict(results)
    return {
        "status": "🚀 Hayula Gateway v2",
        "backends": statuses,
        "port": PORT,
    }

# ─── Web Pages ─────────────────────────────────────────────────
LANDING_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>🚀 Hayula AI Gateway</title>
<style>
* {{ margin:0; padding:0; box-sizing:border-box; }}
body {{ font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif; background:#0d1117; color:#c9d1d9; min-height:100vh; display:flex; flex-direction:column; align-items:center; justify-content:center; }}
.container {{ max-width:800px; width:90%; text-align:center; padding:3rem 2rem; }}
h1 {{ font-size:3rem; margin-bottom:0.5rem; }}
.gradient {{ background:linear-gradient(135deg,#58a6ff,#bc8cff); -webkit-background-clip:text; -webkit-text-fill-color:transparent; }}
.subtitle {{ font-size:1.2rem; color:#8b949e; margin-bottom:2rem; }}
.features {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(200px,1fr)); gap:1rem; margin:2rem 0; text-align:left; }}
.feature {{ background:#161b22; border:1px solid #30363d; border-radius:12px; padding:1.2rem; }}
.feature h3 {{ color:#58a6ff; margin-bottom:0.5rem; }}
.feature p {{ color:#8b949e; font-size:0.9rem; }}
.buttons {{ display:flex; gap:1rem; justify-content:center; flex-wrap:wrap; margin:2rem 0; }}
.btn {{ padding:0.8rem 2rem; border-radius:8px; text-decoration:none; font-weight:600; font-size:1rem; transition:all 0.2s; }}
.btn-primary {{ background:#238636; color:#fff; }}
.btn-primary:hover {{ background:#2ea043; }}
.btn-secondary {{ background:#21262d; color:#c9d1d9; border:1px solid #30363d; }}
.btn-secondary:hover {{ background:#30363d; }}
.code {{ background:#161b22; border:1px solid #30363d; border-radius:8px; padding:1rem; margin:1rem 0; text-align:left; font-family:'SF Mono','Fira Code',monospace; font-size:0.85rem; color:#8b949e; }}
.code span {{ color:#58a6ff; }}
.footer {{ color:#484f58; font-size:0.85rem; margin-top:2rem; }}
</style>
</head>
<body>
<div class="container">
    <h1 class="gradient">🚀 Hayula AI Gateway</h1>
    <p class="subtitle">Multi-Model AI Router — SAIF · Averroes · Devil · Ollama</p>
    <div class="features">
        <div class="feature">
            <h3>🛡️ SAIF v2 Pro</h3>
            <p>Security AI with Anthropic Transformer Circuits</p>
        </div>
        <div class="feature">
            <h3>⚔️ Devil</h3>
            <p>Offensive security & exploit generation</p>
        </div>
        <div class="feature">
            <h3>🌍 Averroes</h3>
            <p>Arabic/English bilingual model</p>
        </div>
        <div class="feature">
            <h3>🔗 7B-236B</h3>
            <p>Models from Qwen to DeepSeek</p>
        </div>
    </div>
    <div class="buttons">
        <a href="/login" class="btn btn-primary">🔑 Login</a>
        <a href="/apply" class="btn btn-secondary">📝 Apply for Access</a>
    </div>
    <div class="code">
        <span>$</span> curl -X POST https://saif.hayula.xyz/v2/completions \<br>
        &nbsp;&nbsp;-H "X-API-Key: your_key" \<br>
        &nbsp;&nbsp;-d '{{"prompt":"Analyze this CVE","max_tokens":1024}}'
    </div>
    <div class="footer">Hayula Labs — الحولة · Local-First AI</div>
</div>
</body>
</html>"""


APPLY_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>📝 Apply — SAIF v2 Pro Access</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800&display=swap" rel="stylesheet">
<style>
:root { --bg: #0a0a0f; --surface: #12121a; --surface2: #1a1a28; --border: #2a2a3e; --text: #e4e4ed; --text2: #8888aa; --accent: #ff4444; --accent2: #ff6644; --green: #44ff88; }
* { margin:0; padding:0; box-sizing:border-box; }
body { font-family:'Inter',sans-serif; background:var(--bg); color:var(--text); min-height:100vh; display:flex; align-items:center; justify-content:center; padding:20px; }
.card { background:var(--surface); border:1px solid var(--border); border-radius:16px; padding:2.5rem; width:480px; max-width:100%; }
h1 { text-align:center; margin-bottom:0.3rem; font-size:1.8em; font-weight:800; }
h1 span { background:linear-gradient(135deg,var(--accent),var(--accent2)); -webkit-background-clip:text; -webkit-text-fill-color:transparent; }
.sub { text-align:center; color:var(--text2); margin-bottom:1.5rem; font-size:0.9em; }
label { display:block; margin:0.8rem 0 0.3rem; color:var(--text2); font-size:0.85rem; font-weight:500; }
input, select, textarea { width:100%; padding:0.65rem; background:#0d0d15; border:1px solid var(--border); border-radius:8px; color:var(--text); font-size:0.95rem; font-family:inherit; }
input:focus, select:focus, textarea:focus { outline:none; border-color:var(--accent); }
textarea { resize:vertical; min-height:70px; }
.btn { width:100%; padding:0.8rem; margin:1.2rem 0; background:linear-gradient(135deg,var(--accent),var(--accent2)); color:#fff; border:none; border-radius:8px; font-size:1rem; font-weight:700; cursor:pointer; font-family:inherit; transition:all 0.2s; }
.btn:hover { opacity:0.9; transform:translateY(-1px); }
.error { background:#3d1414; border:1px solid #a33636; border-radius:8px; padding:0.7rem; margin-bottom:1rem; color:#ff7b72; text-align:center; font-size:0.9em; }
.success { background:#143d1c; border:1px solid var(--green); border-radius:8px; padding:1rem; margin-bottom:1rem; color:var(--green); text-align:center; font-size:0.9em; line-height:1.6; }
.link { text-align:center; color:var(--text2); font-size:0.85rem; margin-top:0.5rem; }
.link a { color:var(--accent); text-decoration:none; }
.link a:hover { text-decoration:underline; }
.badge { display:inline-block; background:rgba(255,170,68,0.15); border:1px solid #ffaa44; color:#ffaa44; padding:2px 10px; border-radius:99px; font-size:0.75em; font-weight:600; margin-bottom:0.5rem; }
small { color:var(--text2); font-size:0.75em; }
</style>
</head>
<body>
<div class="card">
    <h1>🗡️ <span>SAIF v2 Pro</span></h1>
    <p class="sub">Apply for API access — fill in your details</p>
    {{error_html}}
    {{success_html}}
    <form method="POST" action="/apply">
        <label>Username</label>
        <input type="text" name="username" required placeholder="Choose a username">
        
        <label>Email</label>
        <input type="email" name="email" required placeholder="your@email.com">
        
        <label>Password</label>
        <input type="password" name="password" required minlength="6" placeholder="At least 6 characters">
        
        <label>Purpose of Use <span style="color:var(--accent)">*</span></label>
        <select name="purpose" required>
            <option value="">Select your purpose...</option>
            <option value="bug-bounty">🐛 Bug Bounty Hunting</option>
            <option value="pentest">🔍 Penetration Testing</option>
            <option value="research">📚 Security Research</option>
            <option value="defense">🛡️ Defense / Blue Team</option>
            <option value="education">🎓 Education / Learning</option>
            <option value="development">💻 Tool Development</option>
            <option value="other">Other</option>
        </select>
        
        <label>Your Field / Specialty</label>
        <input type="text" name="field" placeholder="e.g. Web Security, Reverse Engineering, Malware Analysis">
        
        <label>How did you hear about SAIF?</label>
        <select name="how_found">
            <option value="">Select...</option>
            <option value="twitter">𝕏 / Twitter</option>
            <option value="github">🐙 GitHub</option>
            <option value="huggingface">🤗 HuggingFace</option>
            <option value="discord">💬 Discord</option>
            <option value="friend">👥 From a friend</option>
            <option value="hackerone">🏆 HackerOne / Bugcrowd</option>
            <option value="other">Other</option>
        </select>
        
        <label>🏢 Company / Organization</label>
        <input type="text" name="company" placeholder="e.g. Acme Security, or N/A">
        
        <label>👥 Company Size</label>
        <select name="company_size">
            <option value="">Select...</option>
            <option value="individual">👤 Individual / Freelancer</option>
            <option value="startup">🚀 Startup (1-10)</option>
            <option value="sme">🏢 SME (10-100)</option>
            <option value="enterprise">🏛️ Enterprise (100+)</option>
        </select>
        
        <label>🌍 Country</label>
        <input type="text" name="country" placeholder="e.g. Kuwait, USA, Germany">
        
        <label>💰 Budget</label>
        <select name="budget">
            <option value="">Select...</option>
            <option value="free">🆓 Free tier enough</option>
            <option value="willing">💵 Willing to pay</option>
            <option value="enterprise">🏛️ Enterprise licensing</option>
        </select>
        
        <label>Additional Notes</label>
        <textarea name="notes" placeholder="Anything else you'd like us to know?"></textarea>
        
        <button type="submit" class="btn">Submit Application 🚀</button>
    </form>
    <div class="link">
        Already applied? <a href="/status">Check your status</a>
    </div>
</div>
</body>
</html>"""

REGISTER_HTML = APPLY_HTML

DASHBOARD_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>📊 Dashboard — SAIF v2 Pro</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800&display=swap" rel="stylesheet">
<style>
:root { --bg: #0a0a0f; --surface: #12121a; --surface2: #1a1a28; --border: #2a2a3e; --text: #e4e4ed; --text2: #8888aa; --accent: #ff4444; --accent2: #ff6644; --green: #44ff88; }
* { margin:0; padding:0; box-sizing:border-box; }
body { font-family:\'Inter\',sans-serif; background:var(--bg); color:var(--text); min-height:100vh; }
.nav { background:var(--surface); border-bottom:1px solid var(--border); padding:1rem 2rem; display:flex; justify-content:space-between; align-items:center; }
.nav h2 { background:linear-gradient(135deg,var(--accent),var(--accent2)); -webkit-background-clip:text; -webkit-text-fill-color:transparent; font-size:1.3em; }
.nav a { color:var(--text2); text-decoration:none; padding:0.5rem 1rem; border-radius:6px; font-size:0.9em; transition:all 0.2s; }
.nav a:hover { color:var(--accent); background:var(--surface2); }
.container { max-width:800px; margin:2rem auto; padding:0 1rem; }
.card { background:var(--surface); border:1px solid var(--border); border-radius:12px; padding:1.5rem; margin-bottom:1rem; }
.card h3 { color:var(--accent); margin-bottom:0.5rem; font-size:1.1em; }
.info-row { display:flex; justify-content:space-between; padding:0.5rem 0; border-bottom:1px solid var(--border); }
.info-row:last-child { border-bottom:none; }
.label { color:var(--text2); font-size:0.9em; }
.value { color:var(--text); font-weight:500; }
.key-box { background:#0d0d15; border:1px solid var(--accent); border-radius:8px; padding:1rem; margin:0.5rem 0; word-break:break-all; font-family:\'SF Mono\',monospace; font-size:0.85rem; color:var(--accent); }
.copy-btn { background:var(--surface2); border:1px solid var(--border); color:var(--text); padding:0.4rem 1rem; border-radius:6px; cursor:pointer; font-size:0.85rem; margin-top:0.5rem; transition:all 0.2s; font-family:inherit; }
.copy-btn:hover { border-color:var(--accent); color:var(--accent); }
.code { background:#0d0d15; border:1px solid var(--border); border-radius:8px; padding:1rem; margin:1rem 0; font-family:\'SF Mono\',monospace; font-size:0.8rem; color:var(--text2); overflow-x:auto; }
.code span { color:var(--accent); }
.logout { color:#ff7b72 !important; }
.logout:hover { background:#3d1414 !important; color:#ff7b72 !important; }
</style>
</head>
<body>
<div class="nav">
    <h2>🗡️ SAIF v2 Pro</h2>
    <div>
        <a href="/">🏠 Home</a>
        <a href="/logout" class="logout">🚪 Logout</a>
    </div>
</div>
<div class="container">
    <div class="card">
        <h3>👤 Account</h3>
        <div class="info-row"><span class="label">Username</span><span class="value">{{username}}</span></div>
        <div class="info-row"><span class="label">Email</span><span class="value">{{email}}</span></div>
        <div class="info-row"><span class="label">Total Requests</span><span class="value">{{total_requests}}</span></div>
        <div class="info-row"><span class="label">Last Used</span><span class="value">{{last_used}}</span></div>
    </div>
    
    <div class="card">
        <h3>🔑 Your API Key</h3>
        <div class="key-box">{{api_key}}</div>
        <button class="copy-btn" onclick="navigator.clipboard.writeText('{{api_key}}')">📋 Copy</button>
    </div>
    
    <div class="card">
        <h3>📖 Usage Examples</h3>
        <div class="code">
<span>$</span> curl -X POST https://saif.hayula.xyz/v2/completions \<br>
&nbsp;&nbsp;-H "X-API-Key: {{api_key}}" \<br>
&nbsp;&nbsp;-d '{"prompt":"Analyze this XSS payload","max_tokens":500}'<br><br>
<span>$</span> curl -X POST https://saif.hayula.xyz/v1/completions \<br>
&nbsp;&nbsp;-H "Authorization: Bearer *** \<br>
&nbsp;&nbsp;-d '{"prompt":"Analyze this CVE","model":"bugbounty"}'
        </div>
    </div>
</div>
</body>
</html>"""

# ─── Static Files ───────────────────────────────────────────────
WWW_DIR = Path(__file__).parent / "www"

@app.get("/", response_class=HTMLResponse)
async def landing(request: Request):
    """Serve the SAIF v2 Pro landing page."""
    lang = request.query_params.get("lang", "")
    if lang == "ar":
        index_file = WWW_DIR / "index.ar.html"
    else:
        index_file = WWW_DIR / "index.html"
    if index_file.exists():
        return HTMLResponse(index_file.read_text(encoding="utf-8"))
    return LANDING_HTML

# ─── Serve static files from www/ ──────────────────────────────
STATIC_FILES_MAP = {
    "saif-banner.png": WWW_DIR / "saif-banner.png",
    "saif-beginners-guide.md": WWW_DIR / "saif-beginners-guide.md",
    "saif-guide-en.md": WWW_DIR / "saif-guide-en.md",
    "saif-guide-ar.md": WWW_DIR / "saif-guide-ar.md",
    "saif-models-reference.md": WWW_DIR / "saif-models-reference.md",
}

for route, file_path in STATIC_FILES_MAP.items():
    if file_path.exists():
        app.get(f"/{route}")(lambda r=file_path: FileResponse(str(r)))

# ─── Apply / Register Routes ────────────────────────────────────
@app.get("/apply", response_class=HTMLResponse)
@app.get("/register", response_class=HTMLResponse)
async def apply_page(error: str = "", success: str = ""):
    error_html = f'<div class="error">{error}</div>' if error else ""
    success_html = f'<div class="success">{success}</div>' if success else ""
    html = APPLY_HTML.replace("{{error_html}}", error_html)
    html = html.replace("{{success_html}}", success_html)
    return html

@app.post("/apply")
@app.post("/register")
async def apply_post(
    username: str = Form(...), 
    email: str = Form(...), 
    password: str = Form(...),
    purpose: str = Form(""),
    field: str = Form(""),
    how_found: str = Form(""),
    notes: str = Form(""),
    company: str = Form(""),
    company_size: str = Form(""),
    country: str = Form(""),
    budget: str = Form("")
):
    conn = get_db()
    
    # Validate
    if len(password) < 6:
        conn.close()
        return RedirectResponse("/apply?error=Password+must+be+at+least+6+characters", status_code=303)
    
    existing = conn.execute(
        "SELECT id FROM users WHERE username = ? OR email = ?", (username, email)
    ).fetchone()
    if existing:
        conn.close()
        return RedirectResponse("/apply?error=Username+or+email+already+exists", status_code=303)
    
    # Combine all extra info into purpose field
    extra_info = f"Purpose: {purpose} | Field: {field} | Found via: {how_found}"
    if notes:
        extra_info += f" | Notes: {notes}"
    
    # Create user (pending approval)
    pw_hash, salt = hash_password(password)
    api_key = generate_api_key()
    
    conn.execute(
        "INSERT INTO users (username, email, password_hash, salt, api_key, is_active, is_admin, purpose, company, company_size, country, budget) VALUES (?, ?, ?, ?, ?, 0, 0, ?, ?, ?, ?, ?)",
        (username, email, pw_hash, salt, api_key, extra_info[:500], company, company_size, country, budget)
    )
    conn.commit()
    conn.close()
    
    # Show pending approval message
    success_msg = f"""✅ <strong>Application submitted!</strong><br><br>
    Your request is <strong>pending review</strong> by an admin.<br>
    You'll be notified once approved.<br><br>
    <small>Check your status anytime:<br>
    <a href="/status?email={email}" style="color:#ff4444">saif.hayula.xyz/status</a></small>"""
    return await apply_page(success=success_msg)

# ─── Status Check ──────────────────────────────────────────────
STATUS_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>📋 Application Status — SAIF v2 Pro</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800&display=swap" rel="stylesheet">
<style>
:root { --bg: #0a0a0f; --surface: #12121a; --surface2: #1a1a28; --border: #2a2a3e; --text: #e4e4ed; --text2: #8888aa; --accent: #ff4444; --accent2: #ff6644; --green: #44ff88; --gold: #ffaa44; }
* { margin:0; padding:0; box-sizing:border-box; }
body { font-family:'Inter',sans-serif; background:var(--bg); color:var(--text); min-height:100vh; display:flex; align-items:center; justify-content:center; padding:20px; }
.card { background:var(--surface); border:1px solid var(--border); border-radius:16px; padding:2.5rem; width:450px; max-width:100%; text-align:center; }
h1 { font-size:1.8em; font-weight:800; margin-bottom:0.5rem; }
h1 span { background:linear-gradient(135deg,var(--accent),var(--accent2)); -webkit-background-clip:text; -webkit-text-fill-color:transparent; }
.sub { color:var(--text2); margin-bottom:1.5rem; font-size:0.9em; }
input { width:100%; padding:0.7rem; background:#0d0d15; border:1px solid var(--border); border-radius:8px; color:var(--text); font-size:1rem; }
input:focus { outline:none; border-color:var(--accent); }
.btn { width:100%; padding:0.8rem; margin:1rem 0; background:linear-gradient(135deg,var(--accent),var(--accent2)); color:#fff; border:none; border-radius:8px; font-size:1rem; font-weight:700; cursor:pointer; font-family:inherit; }
.btn:hover { opacity:0.9; }
.status-box { padding:1rem; border-radius:8px; margin:1rem 0; }
.status-box.pending { background:rgba(255,170,68,0.1); border:1px solid var(--gold); color:var(--gold); }
.status-box.approved { background:rgba(68,255,136,0.1); border:1px solid var(--green); color:var(--green); }
.status-box.rejected { background:rgba(255,68,68,0.1); border:1px solid var(--accent); color:#ff7b72; }
.link { color:var(--text2); font-size:0.85rem; margin-top:1rem; }
.link a { color:var(--accent); text-decoration:none; }
.link a:hover { text-decoration:underline; }
</style>
</head>
<body>
<div class="card">
    <h1>🗡️ <span>Status</span></h1>
    <p class="sub">Check your SAIF v2 Pro application</p>
    {result}
    <form method="GET" action="/status">
        <input type="email" name="email" required placeholder="Enter your email">
        <button type="submit" class="btn">Check Status</button>
    </form>
    <div class="link">
        Haven't applied yet? <a href="/apply">Apply here</a>
    </div>
</div>
</body>
</html>"""

@app.get("/status", response_class=HTMLResponse)
async def status_page(email: str = ""):
    result = ""
    if email:
        conn = get_db()
        user = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        conn.close()
        
        if user:
            if user["is_active"]:
                result = f"""
                <div class="status-box approved">
                    ✅ <strong>Approved!</strong><br><br>
                    Welcome, <strong>{user['username']}</strong>!<br>
                    Your API key is ready.<br><br>
                    <a href="/login" style="color:var(--green)">🔐 Login to view your API key</a>
                </div>"""
            else:
                result = f"""
                <div class="status-box pending">
                    ⏳ <strong>Pending Review</strong><br><br>
                    Your application (username: {user['username']})<br>
                    is awaiting admin approval.<br><br>
                    <small>Applied: {user['created_at'][:10]}</small>
                </div>"""
        else:
            result = """
            <div class="status-box rejected">
                ❌ <strong>Not Found</strong><br><br>
                No application found with this email.<br>
                <a href="/apply" style="color:#ff7b72">Apply here →</a>
            </div>"""
    
    return STATUS_HTML.replace("{result}", result)

# ─── Login ──────────────────────────────────────────────────────
LOGIN_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>🔑 Login — SAIF v2 Pro</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800&display=swap" rel="stylesheet">
<style>
:root { --bg: #0a0a0f; --surface: #12121a; --surface2: #1a1a28; --border: #2a2a3e; --text: #e4e4ed; --text2: #8888aa; --accent: #ff4444; --accent2: #ff6644; --green: #44ff88; }
* { margin:0; padding:0; box-sizing:border-box; }
body { font-family:'Inter',sans-serif; background:var(--bg); color:var(--text); min-height:100vh; display:flex; align-items:center; justify-content:center; }
.card { background:var(--surface); border:1px solid var(--border); border-radius:16px; padding:2.5rem; width:400px; max-width:90%; }
h1 { text-align:center; margin-bottom:0.5rem; font-size:2em; font-weight:800; }
h1 span { background:linear-gradient(135deg,var(--accent),var(--accent2)); -webkit-background-clip:text; -webkit-text-fill-color:transparent; }
.sub { text-align:center; color:var(--text2); margin-bottom:1.5rem; font-size:0.95em; }
label { display:block; margin:1rem 0 0.3rem; color:var(--text2); font-size:0.9rem; }
input[type=text], input[type=password] { width:100%; padding:0.7rem; background:#0d0d15; border:1px solid var(--border); border-radius:8px; color:var(--text); font-size:1rem; }
input:focus { outline:none; border-color:var(--accent); }
.btn { width:100%; padding:0.8rem; margin:1.5rem 0; background:linear-gradient(135deg,var(--accent),var(--accent2)); color:#fff; border:none; border-radius:8px; font-size:1rem; font-weight:700; cursor:pointer; font-family:inherit; transition:all 0.2s; }
.btn:hover { opacity:0.9; transform:translateY(-1px); }
.error { background:#3d1414; border:1px solid #a33636; border-radius:8px; padding:0.7rem; margin-bottom:1rem; color:#ff7b72; text-align:center; }
.link { text-align:center; color:var(--text2); font-size:0.9rem; }
.link a { color:var(--accent); text-decoration:none; }
.link a:hover { text-decoration:underline; }
</style>
</head>
<body>
<div class="card">
    <h1>🔑 <span>Login</span></h1>
    <p class="sub">Sign in to access your SAIF v2 Pro dashboard</p>
    {{error_html}}
    <form method="POST">
        <label>Username</label>
        <input type="text" name="username" required placeholder="Enter your username">
        <label>Password</label>
        <input type="password" name="password" required placeholder="Enter your password">
        <button type="submit" class="btn">Sign In</button>
    </form>
    <div class="link">
        Don't have an account? <a href="/apply">Apply here</a>
    </div>
</div>
</body>
</html>"""

@app.get("/login", response_class=HTMLResponse)
async def login_page(error: str = ""):
    error_html = f'<div class="error">{error}</div>' if error else ""
    return LOGIN_HTML.replace("{{error_html}}", error_html)

@app.post("/login")
async def login_post(username: str = Form(...), password: str = Form(...)):
    conn = get_db()
    user = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
    if not user:
        conn.close()
        return RedirectResponse("/login?error=Invalid+username+or+password", status_code=303)
    
    pw_hash, _ = hash_password(password, user["salt"])
    if pw_hash != user["password_hash"]:
        conn.close()
        return RedirectResponse("/login?error=Invalid+username+or+password", status_code=303)
    
    # Create session
    token = generate_session_token()
    conn.execute("INSERT INTO sessions (user_id, token) VALUES (?, ?)", (user["id"], token))
    conn.commit()
    conn.close()
    
    resp = RedirectResponse("/dashboard", status_code=303)
    resp.set_cookie(key="authorization", value=token, max_age=86400*30, httponly=True, samesite="lax")
    return resp

# ─── Dashboard ──────────────────────────────────────────────────

@app.get("/dashboard", response_class=HTMLResponse)
async def dashboard(request: Request, authorization: Optional[str] = Cookie(default=None)):
    if not authorization:
        return RedirectResponse("/login")
    
    conn = get_db()
    session = conn.execute(
        "SELECT user_id FROM sessions WHERE token = ?", (authorization,)
    ).fetchone()
    
    if not session:
        conn.close()
        return RedirectResponse("/login")
    
    user = conn.execute("SELECT * FROM users WHERE id = ?", (session["user_id"],)).fetchone()
    conn.close()
    
    if not user:
        return RedirectResponse("/login")
    
    html = DASHBOARD_HTML
    html = html.replace("{{username}}", user["username"])
    html = html.replace("{{email}}", user["email"])
    html = html.replace("{{api_key}}", user["api_key"])
    html = html.replace("{{total_requests}}", str(user["total_requests"]))
    html = html.replace("{{last_used}}", user["last_used"] or "Never")
    return html

@app.get("/logout")
async def logout():
    resp = RedirectResponse("/")
    resp.delete_cookie("authorization")
    return resp

# ─── Admin Panel ───────────────────────────────────────────────
async def require_admin(user: dict = Depends(require_auth)):
    if not user or not user["is_admin"]:
        raise HTTPException(403, "Admin access required")
    return user

ADMIN_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>🛡️ Admin — SAIF v2 Pro</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800&display=swap" rel="stylesheet">
<style>
:root { --bg: #0a0a0f; --surface: #12121a; --surface2: #1a1a28; --border: #2a2a3e; --text: #e4e4ed; --text2: #8888aa; --accent: #ff4444; --accent2: #ff6644; --green: #44ff88; }
* { margin:0; padding:0; box-sizing:border-box; }
body { font-family:'Inter',sans-serif; background:var(--bg); color:var(--text); }
.nav { background:var(--surface); border-bottom:1px solid var(--border); padding:1rem 2rem; display:flex; justify-content:space-between; align-items:center; }
.nav h2 { background:linear-gradient(135deg,var(--accent),var(--accent2)); -webkit-background-clip:text; -webkit-text-fill-color:transparent; }
.nav a { color:var(--text2); text-decoration:none; padding:0.5rem 1rem; border-radius:6px; transition:all 0.2s; }
.nav a:hover { color:var(--accent); background:var(--surface2); }
.container { max-width:960px; margin:2rem auto; padding:0 1rem; }
.card { background:var(--surface); border:1px solid var(--border); border-radius:12px; padding:1.5rem; margin-bottom:1rem; }
.card h3 { color:var(--accent); margin-bottom:0.5rem; font-size:1.1em; }
.info-row { display:flex; justify-content:space-between; padding:0.4rem 0; border-bottom:1px solid var(--border); }
.info-row:last-child { border-bottom:none; }
.label { color:var(--text2); font-size:0.85em; }
.value { color:var(--text); font-weight:500; }
table { width:100%; border-collapse:collapse; }
th { text-align:left; color:var(--text2); font-size:0.8em; padding:0.5rem; border-bottom:2px solid var(--border); }
td { padding:0.5rem; border-bottom:1px solid var(--border); color:var(--text); font-size:0.85em; }
.badge { display:inline-block; padding:2px 8px; border-radius:99px; font-size:0.75em; font-weight:600; }
.badge.pending { background:rgba(255,170,68,0.15); border:1px solid var(--gold, #ffaa44); color:var(--gold, #ffaa44); }
.badge.active { background:rgba(68,255,136,0.15); border:1px solid var(--green); color:var(--green); }
.badge.admin { background:rgba(68,136,255,0.15); border:1px solid #4488ff; color:#4488ff; }
.btn-small { background:var(--surface2); border:1px solid var(--border); color:var(--text); padding:0.3rem 0.8rem; border-radius:6px; cursor:pointer; font-size:0.8em; text-decoration:none; transition:all 0.2s; }
.btn-small:hover { border-color:var(--green); color:var(--green); }
.btn-small.reject { background:#3d1414; border-color:#a33636; color:#ff7b72; }
.btn-small.reject:hover { background:#5a1a1a; }
.empty { text-align:center; color:var(--text2); padding:2rem; }
.stats { display:flex; gap:12px; margin-bottom:1rem; flex-wrap:wrap; }
.stat-box { background:var(--surface2); border:1px solid var(--border); border-radius:8px; padding:0.8rem 1.2rem; text-align:center; }
.stat-box .num { font-size:1.2em; font-weight:700; background:linear-gradient(135deg,var(--accent),var(--accent2)); -webkit-background-clip:text; -webkit-text-fill-color:transparent; }
.stat-box .lbl { font-size:0.7em; color:var(--text2); margin-top:2px; }
.msg { background:#143d1c; border:1px solid var(--green); border-radius:8px; padding:0.7rem; margin-bottom:1rem; color:var(--green); text-align:center; }
</style>
</head>
<body>
<div class="nav">
    <h2>🛡️ SAIF Admin</h2>
    <div>
        <a href="/dashboard">📊 Dashboard</a>
        <a href="/">🏠 Home</a>
        <a href="/logout" style="color:#ff7b72">🚪 Logout</a>
    </div>
</div>
<div class="container">
    {msg}
    <div class="stats">
        <div class="stat-box"><div class="num">{total}</div><div class="lbl">Total Users</div></div>
        <div class="stat-box"><div class="num">{active}</div><div class="lbl">Active</div></div>
        <div class="stat-box"><div class="num">{pending}</div><div class="lbl">Pending</div></div>
    </div>
    {mkt}
    {table}
</div>
</body>
</html>"""

@app.get("/admin", response_class=HTMLResponse)
async def admin_panel(msg: str = "", admin: dict = Depends(require_admin)):
    conn = get_db()
    
    total = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    active_count = conn.execute("SELECT COUNT(*) FROM users WHERE is_active = 1").fetchone()[0]
    pending_count = conn.execute("SELECT COUNT(*) FROM users WHERE is_active = 0").fetchone()[0]
    pending_users = conn.execute(
        "SELECT id, username, email, created_at, purpose, company, company_size, country, budget FROM users WHERE is_active = 0 ORDER BY created_at DESC"
    ).fetchall()
    active_users = conn.execute(
        "SELECT id, username, email, created_at, is_admin, total_requests FROM users WHERE is_active = 1 ORDER BY total_requests DESC"
    ).fetchall()
    
    # Marketing stats
    company_sizes = conn.execute(
        "SELECT company_size, COUNT(*) as cnt FROM users WHERE company_size != '' GROUP BY company_size ORDER BY cnt DESC"
    ).fetchall()
    countries = conn.execute(
        "SELECT country, COUNT(*) as cnt FROM users WHERE country != '' GROUP BY country ORDER BY cnt DESC"
    ).fetchall()
    budgets = conn.execute(
        "SELECT budget, COUNT(*) as cnt FROM users WHERE budget != '' GROUP BY budget ORDER BY cnt DESC"
    ).fetchall()
    
    conn.close()
    
    msg_html = f'<div class="msg">{msg}</div>' if msg else ""
    
    # Marketing stats
    def icon_for_size(s):
        return {'individual':'👤','startup':'🚀','sme':'🏢','enterprise':'🏛️'}.get(s, '')
    def icon_for_budget(b):
        return {'free':'🆓','willing':'💵','enterprise':'🏛️'}.get(b, '')
    
    mkt_rows = '<div style="display:flex;gap:1rem;flex-wrap:wrap;margin-bottom:1rem">'
    
    # Company Size breakdown
    if company_sizes:
        mkt_rows += '<div class="card" style="flex:1;min-width:180px"><h3>👥 By Size</h3>'
        for s in company_sizes:
            sz = s['company_size']
            cnt = s['cnt']
            mkt_rows += f'<div class="info-row"><span class="label">{icon_for_size(sz)} {sz}</span><span class="value">{cnt}</span></div>'
        mkt_rows += '</div>'
    
    # Country breakdown
    if countries:
        mkt_rows += '<div class="card" style="flex:1;min-width:180px"><h3>🌍 By Country</h3>'
        for c in countries:
            mkt_rows += f'<div class="info-row"><span class="label">{c["country"]}</span><span class="value">{c["cnt"]}</span></div>'
        mkt_rows += '</div>'
    
    # Budget breakdown
    if budgets:
        mkt_rows += '<div class="card" style="flex:1;min-width:180px"><h3>💰 By Budget</h3>'
        for b in budgets:
            bd = b['budget']
            cnt = b['cnt']
            mkt_rows += f'<div class="info-row"><span class="label">{icon_for_budget(bd)} {bd}</span><span class="value">{cnt}</span></div>'
        mkt_rows += '</div>'
    
    mkt_rows += '</div>'
    
    # Also build full export CSV link
    total_pending = sum(s['cnt'] for s in company_sizes) if company_sizes else 0
    total_willing = sum(b['cnt'] for b in budgets if b['budget'] in ('willing','enterprise')) if budgets else 0
    
    # Pending table
    rows = ""
    if pending_users:
        rows += '<h3>⏳ Pending Approval</h3><table><tr><th>ID</th><th>Username</th><th>Email</th><th>Purpose</th><th>Company</th><th>Size</th><th>Country</th><th>Budget</th><th>Date</th><th>Action</th></tr>'
        for u in pending_users:
            purpose_short = (u["purpose"] or "-")
            if len(purpose_short) > 40:
                purpose_short = purpose_short[:40] + "..."
            company = u["company"] or "-"
            company_size = u["company_size"] or "-"
            country = u["country"] or "-"
            budget = u["budget"] or "-"
            # Emoji helpers
            size_disp = {'individual':'👤 Individual','startup':'🚀 Startup','sme':'🏢 SME','enterprise':'🏛️ Enterprise'}.get(company_size, company_size)
            budget_disp = {'free':'🆓 Free','willing':'💵 Willing','enterprise':'🏛️ Enterprise'}.get(budget, budget)
            rows += f'<tr><td>#{u["id"]}</td><td>{u["username"]}</td><td style="font-size:0.8em">{u["email"]}</td><td style="font-size:0.75em;color:var(--text2)">{purpose_short}</td>'
            rows += f'<td style="font-size:0.8em">{company}</td><td style="font-size:0.75em">{size_disp}</td><td>{country}</td><td style="font-size:0.75em">{budget_disp}</td>'
            rows += f'<td style="font-size:0.75em">{u["created_at"][:10]}</td>'
            rows += f'<td><a href="/admin/approve/{u["id"]}" class="btn-small">✅ Approve</a></td></tr>'
        rows += '</table>'
    else:
        rows += '<h3>⏳ Pending Approval</h3><div class="empty">No pending users 🎉</div>'
    
    # Active table  
    rows += '<h3 style="margin-top:1.5rem">✅ Active Users</h3><table><tr><th>ID</th><th>Username</th><th>Email</th><th>Role</th><th>Requests</th></tr>'
    for u in active_users:
        role = '<span class="badge admin">Admin</span>' if u["is_admin"] else '<span class="badge active">Active</span>'
        rows += f'<tr><td>#{u["id"]}</td><td>{u["username"]}</td><td>{u["email"]}</td><td>{role}</td><td>{u["total_requests"]}</td></tr>'
    rows += '</table>'
    
    html = ADMIN_HTML.replace("{msg}", msg_html)
    html = html.replace("{total}", str(total))
    html = html.replace("{active}", str(active_count))
    html = html.replace("{pending}", str(pending_count))
    html = html.replace("{mkt}", mkt_rows)
    html = html.replace("{table}", rows)
    return html

@app.get("/admin/approve/{user_id}")
async def approve_user(user_id: int, admin: dict = Depends(require_admin)):
    conn = get_db()
    user = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    if not user:
        conn.close()
        raise HTTPException(404, "User not found")
    
    conn.execute("UPDATE users SET is_active = 1 WHERE id = ?", (user_id,))
    conn.commit()
    conn.close()
    
    return RedirectResponse(f"/admin?msg=✅ Approved {user['username']}", status_code=303)

WORLD_MODEL_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>🧠 World Model — SAIF v2 Pro</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800&display=swap" rel="stylesheet">
<style>
:root { --bg: #0a0a0f; --surface: #12121a; --surface2: #1a1a28; --border: #2a2a3e; --text: #e4e4ed; --text2: #8888aa; --accent: #ff4444; --accent2: #ff6644; --green: #44ff88; --blue: #4488ff; --gold: #ffaa44; }
* { margin:0; padding:0; box-sizing:border-box; }
body { font-family:'Inter',sans-serif; background:var(--bg); color:var(--text); }
.nav { background:var(--surface); border-bottom:1px solid var(--border); padding:1rem 2rem; display:flex; justify-content:space-between; align-items:center; }
.nav h2 { background:linear-gradient(135deg,var(--accent),var(--accent2)); -webkit-background-clip:text; -webkit-text-fill-color:transparent; }
.nav a { color:var(--text2); text-decoration:none; padding:0.5rem 1rem; border-radius:6px; transition:all 0.2s; }
.nav a:hover { color:var(--accent); background:var(--surface2); }
.container { max-width:960px; margin:2rem auto; padding:0 1rem; }
.card { background:var(--surface); border:1px solid var(--border); border-radius:12px; padding:1.5rem; margin-bottom:1rem; }
.card h3 { color:var(--accent); margin-bottom:0.5rem; font-size:1.1em; }
.stats { display:flex; gap:12px; margin-bottom:1rem; flex-wrap:wrap; }
.stat-box { background:var(--surface2); border:1px solid var(--border); border-radius:8px; padding:0.8rem 1.2rem; text-align:center; flex:1; min-width:100px; }
.stat-box .num { font-size:1.5em; font-weight:700; background:linear-gradient(135deg,var(--accent),var(--accent2)); -webkit-background-clip:text; -webkit-text-fill-color:transparent; }
.stat-box .lbl { font-size:0.75em; color:var(--text2); margin-top:2px; }
.info-row { display:flex; justify-content:space-between; padding:0.4rem 0; border-bottom:1px solid var(--border); }
.info-row:last-child { border-bottom:none; }
.label { color:var(--text2); font-size:0.85em; }
.value { color:var(--text); font-weight:500; }
table { width:100%; border-collapse:collapse; margin-top:1rem; }
th { text-align:left; color:var(--text2); font-size:0.8em; padding:0.5rem; border-bottom:2px solid var(--border); }
td { padding:0.5rem; border-bottom:1px solid var(--border); color:var(--text); font-size:0.85em; }
.empty { text-align:center; color:var(--text2); padding:2rem; }
.legend { display:flex; gap:1rem; flex-wrap:wrap; margin:1rem 0; font-size:0.85em; }
.legend span { color:var(--text2); }
.legend .dot { display:inline-block; width:10px; height:10px; border-radius:50%; margin-right:4px; }
.dot.exp { background:var(--blue); }
.dot.law { background:var(--gold); }
.dot.pat { background:var(--green); }
.dot.fail { background:var(--accent); }
</style>
</head>
<body>
<div class="nav">
    <h2>🧠 Research World Model</h2>
    <div>
        <a href="/dashboard">📊 Dashboard</a>
        <a href="/admin">🛡️ Admin</a>
        <a href="/">🏠 Home</a>
    </div>
</div>
<div class="container">
    <div class="stats">
        <div class="stat-box"><div class="num">{total}</div><div class="lbl">Total Artifacts</div></div>
        <div class="stat-box"><div class="num">{experiments}</div><div class="lbl">Experiments</div></div>
        <div class="stat-box"><div class="num">{laws}</div><div class="lbl">Laws &amp; Patterns</div></div>
        <div class="stat-box"><div class="num">{failures}</div><div class="lbl">Failures</div></div>
    </div>
    <div class="legend">
        <span><span class="dot exp"></span> Experiment</span>
        <span><span class="dot law"></span> Law / Pattern</span>
        <span><span class="dot pat"></span> Recipe / Insight</span>
        <span><span class="dot fail"></span> Failure</span>
    </div>
    <h3>📜 Recent Laws &amp; Patterns</h3>
    {laws_table}
    <h3 style="margin-top:1.5rem">🧪 Recent Experiments</h3>
    {experiments_table}
</div>
</body>
</html>"""

@app.get("/world-model", response_class=HTMLResponse)
async def world_model_page(user: dict = Depends(require_auth)):
    conn = get_db()
    total = conn.execute("SELECT COUNT(*) FROM artifacts").fetchone()[0]
    experiments = conn.execute("SELECT COUNT(*) FROM artifacts WHERE type='experiment'").fetchone()[0]
    laws = conn.execute("SELECT COUNT(*) FROM artifacts WHERE type IN ('law','pattern','recipe')").fetchone()[0]
    failures = conn.execute("SELECT COUNT(*) FROM artifacts WHERE outcome='failure'").fetchone()[0]
    
    # Recent laws & patterns
    laws_rows = conn.execute("SELECT * FROM artifacts WHERE type IN ('law','pattern','recipe') ORDER BY created_at DESC LIMIT 5").fetchall()
    laws_table = ""
    if laws_rows:
        laws_table = '<table><tr><th>Type</th><th>Title</th><th>Target</th><th>Tags</th><th>Date</th></tr>'
        for a in laws_rows:
            emoji = {'law':'📜','pattern':'🔍','recipe':'📖'}.get(a['type'], '📄')
            laws_table += f'<tr><td>{emoji} {a["type"]}</td><td>{a["title"][:50]}</td><td style="font-size:0.8em">{a["target"] or "-"}</td><td style="font-size:0.75em;color:var(--text2)">{a["tags"][:30] or "-"}</td><td style="font-size:0.75em">{a["created_at"][:10]}</td></tr>'
        laws_table += '</table>'
    else:
        laws_table = '<div class="empty">No laws discovered yet. Start exploring! 🧠</div>'
    
    # Recent experiments
    exp_rows = conn.execute("SELECT * FROM artifacts WHERE type='experiment' ORDER BY created_at DESC LIMIT 10").fetchall()
    exp_table = ""
    if exp_rows:
        exp_table = '<table><tr><th>Outcome</th><th>Title</th><th>Target</th><th>Tags</th><th>Date</th></tr>'
        for a in exp_rows:
            outcome_emoji = {'success':'✅','failure':'❌','partial':'⚠️','inconclusive':'❓','unknown':'❓'}.get(a['outcome'], '❓')
            exp_table += f'<tr><td>{outcome_emoji}</td><td>{a["title"][:50]}</td><td style="font-size:0.8em">{a["target"] or "-"}</td><td style="font-size:0.75em;color:var(--text2)">{a["tags"][:30] or "-"}</td><td style="font-size:0.75em">{a["created_at"][:10]}</td></tr>'
        exp_table += '</table>'
    else:
        exp_table = '<div class="empty">No experiments recorded yet. Start hunting! 🎯</div>'
    
    conn.close()
    
    html = WORLD_MODEL_HTML
    html = html.replace("{total}", str(total))
    html = html.replace("{experiments}", str(experiments))
    html = html.replace("{laws}", str(laws))
    html = html.replace("{failures}", str(failures))
    html = html.replace("{laws_table}", laws_table)
    html = html.replace("{experiments_table}", exp_table)
    return html

# ─── Research World Model — Artifact Store ─────────────────
ARTIFACT_TYPES = ['experiment', 'law', 'pattern', 'recipe', 'insight', 'failure', 'observation']
ARTIFACT_OUTCOMES = ['success', 'failure', 'partial', 'unknown', 'inconclusive']

class ArtifactIn(BaseModel):
    type: str = 'experiment'
    title: str
    content: str
    tags: str = ''
    target: str = ''
    outcome: str = 'unknown'

@app.post("/artifacts")
async def create_artifact(art: ArtifactIn, user: dict = Depends(require_auth)):
    """Record a research artifact (experiment, law, pattern, etc.)"""
    if art.type not in ARTIFACT_TYPES:
        art.type = 'experiment'
    if art.outcome not in ARTIFACT_OUTCOMES:
        art.outcome = 'unknown'
    conn = get_db()
    conn.execute(
        "INSERT INTO artifacts (type, title, content, tags, target, outcome, user_id) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (art.type, art.title, art.content, art.tags, art.target, art.outcome, user['id'])
    )
    conn.commit()
    art_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
    conn.close()
    return {"status": "ok", "id": art_id, "message": f"Artifact #{art_id} recorded"}

@app.get("/artifacts")
async def list_artifacts(
    type: str = '',
    target: str = '',
    tags: str = '',
    outcome: str = '',
    limit: int = 20,
    user: dict = Depends(require_auth)
):
    """Query artifacts with filters"""
    conn = get_db()
    query = "SELECT * FROM artifacts WHERE 1=1"
    params = []
    if type:
        query += " AND type = ?"
        params.append(type)
    if target:
        query += " AND target LIKE ?"
        params.append(f"%{target}%")
    if tags:
        for tag in tags.split(','):
            query += " AND tags LIKE ?"
            params.append(f"%{tag.strip()}%")
    if outcome:
        query += " AND outcome = ?"
        params.append(outcome)
    query += " ORDER BY created_at DESC LIMIT ?"
    params.append(limit)
    rows = conn.execute(query, params).fetchall()
    conn.close()
    return [dict(r) for r in rows]

@app.get("/world-model/query")
async def query_world_model(
    q: str = '',
    target: str = '',
    limit: int = 10,
    user: dict = Depends(require_auth)
):
    """Get relevant past artifacts for context — the 'world model' query.
    Returns experiments, laws, and patterns matching the query context."""
    conn = get_db()
    results = []
    
    # 1. Find artifacts matching tags or target
    if q:
        for term in q.split():
            rows = conn.execute(
                "SELECT * FROM artifacts WHERE tags LIKE ? OR title LIKE ? OR content LIKE ? ORDER BY created_at DESC LIMIT ?",
                (f"%{term}%", f"%{term}%", f"%{term}%", limit)
            ).fetchall()
            results.extend([dict(r) for r in rows])
    
    if target:
        rows = conn.execute(
            "SELECT * FROM artifacts WHERE target LIKE ? ORDER BY created_at DESC LIMIT ?",
            (f"%{target}%", limit)
        ).fetchall()
        results.extend([dict(r) for r in rows])
    
    # 2. Also fetch laws and patterns (most relevant types)
    laws = conn.execute(
        "SELECT * FROM artifacts WHERE type IN ('law', 'pattern', 'recipe') ORDER BY created_at DESC LIMIT ?",
        (limit,)
    ).fetchall()
    results.extend([dict(r) for r in laws])
    
    conn.close()
    
    # Deduplicate by id
    seen = set()
    unique = []
    for r in results:
        if r['id'] not in seen:
            seen.add(r['id'])
            unique.append(r)
    
    return {
        "artifacts": unique[:limit],
        "total": len(unique[:limit]),
        "note": "Research World Model — the more we explore, the smarter we get."
    }


@app.get("/world-model/coverage")
async def world_model_coverage(user: dict = Depends(require_auth)):
    """Get coverage stats: what we know vs what we don't"""
    conn = get_db()
    
    known = conn.execute('''
        SELECT target, COUNT(*) as cnt, 
               SUM(CASE WHEN outcome='success' THEN 1 ELSE 0 END) as successes,
               SUM(CASE WHEN outcome='failure' THEN 1 ELSE 0 END) as failures
        FROM artifacts 
        WHERE target != '' 
        GROUP BY target 
        ORDER BY cnt DESC
    ''').fetchall()
    
    laws = conn.execute('''
        SELECT title, tags, created_at FROM artifacts 
        WHERE type IN ('law', 'pattern', 'recipe')
        ORDER BY created_at DESC LIMIT 20
    ''').fetchall()
    
    total = conn.execute('SELECT COUNT(*) FROM artifacts').fetchone()[0]
    by_type = conn.execute('SELECT type, COUNT(*) as cnt FROM artifacts GROUP BY type ORDER BY cnt DESC').fetchall()
    by_outcome = conn.execute('SELECT outcome, COUNT(*) as cnt FROM artifacts GROUP BY outcome ORDER BY cnt DESC').fetchall()
    
    conn.close()
    
    return {
        'stats': {
            'total_artifacts': total,
            'known_targets': len(known),
            'laws_and_patterns': len(laws)
        },
        'target_coverage': [
            {'target': r['target'], 'artifacts': r['cnt'], 
             'successes': r['successes'], 'failures': r['failures']}
            for r in known
        ],
        'active_laws': [
            {'title': r['title'][:100], 'tags': r['tags'], 'created': r['created_at'][:10]}
            for r in laws
        ],
        'breakdown': {r['type']: r['cnt'] for r in by_type},
        'outcomes': {r['outcome']: r['cnt'] for r in by_outcome}
    }

# ─── Startup ──────────────────────────────────────────────────
@app.on_event("startup")
async def startup():
    init_db()
    print(f"🚀 Hayula Gateway v2 starting on port {PORT}...")
    print(f"📁 Database: {DB_PATH}")
    print(f"🔑 Auth enabled for /v1/completions and /v2/completions")
    print(f"🌐 Web: /login | /apply | /dashboard | /admin | /world-model")
    print(f"🧠 World Model API: POST /artifacts | GET /artifacts | GET /world-model/query | GET /world-model/coverage")

if __name__ == "__main__":
    init_db()
    print(f"🚀 Hayula Gateway v2 starting on port {PORT}...")
    uvicorn.run(app, host="0.0.0.0", port=PORT, log_level="info")
