# 🚀 Hayula AI IDE — Architecture Blueprint
## Custom AI Coding IDE بنماذجنا المحلية + السحابية
### Version 1.0 | June 28, 2026

---

## 1. لمحة عامة

**Hayula IDE** هو محرر برمجة ذكي مثل Cursor/Windsurf لكن:
- **قلبه** موديلاتنا المحلية على M2 (Averroes, Rushd, SAIF, Devil)
- **يقدر** يستخدم سحابي (Claude, GPT) للمهام المعقدة
- **مفتوح المصدر** بالكامل — بنينا على VS Code + Continue.dev + Twinny

---

## 2. الـ Stack

```
┌─────────────────────────────────────────────────────────────┐
│                     HAYULA IDE                              │
│                                                             │
│  ┌────────────────────┐  ┌──────────────────────────────┐  │
│  │   VS Code Fork     │  │    Continue.dev Extension    │  │
│  │   (Electron + TS)  │  │    (Chat + Edit + Custom)    │  │
│  │                    │  │                              │  │
│  │  • Monaco Editor   │  │  • AI Chat Panel            │  │
│  │  • File Explorer   │  │  • Inline Editing           │  │
│  │  • Terminal        │  │  • Code Review              │  │
│  │  • Git Integration │  │  • Context Management       │  │
│  └────────┬───────────┘  └──────────┬───────────────────┘  │
│           │                         │                       │
│           └──────────┬──────────────┘                       │
│                      │                                      │
│           ┌──────────▼──────────────┐                       │
│           │   Twinny Extension      │                       │
│           │   (Code Completion)     │                       │
│           │   • Tab autocomplete    │                       │
│           │   • Inline suggestions  │                       │
│           └──────────┬──────────────┘                       │
└──────────────────────┼──────────────────────────────────────┘
                       │
                       ▼
┌──────────────────────────────────────────────────────────────┐
│                HAYULA AI GATEWAY (Core)                      │
│                                                              │
│  ┌──────────────────────────────────────────────────────┐   │
│  │                    Router                             │   │
│  │  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌────────┐  │   │
│  │  │ Code     │ │ Code     │ │ Security │ │ Chat   │  │   │
│  │  │ Complete │ │ Review   │ │ Audit   │ │ Help   │  │   │
│  │  └────┬─────┘ └────┬─────┘ └────┬─────┘ └───┬────┘  │   │
│  └───────┼────────────┼────────────┼────────────┼───────┘   │
│          │            │            │            │           │
│          ▼            ▼            ▼            ▼           │
│  ┌──────────────────────────────────────────────────────┐   │
│  │                 Providers Layer                       │   │
│  │  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌────────┐  │   │
│  │  │ MLX      │ │ Ollama   │ │ SAIF API │ │ Cloud  │  │   │
│  │  │ (مباشر)  │ │ (نماذج)  │ │ (10 متخصص)│ │ API    │  │   │
│  │  └──────────┘ └──────────┘ └──────────┘ └────────┘  │   │
│  └──────────────────────────────────────────────────────┘   │
│                                                              │
│  ┌──────────────────────────────────────────────────────┐   │
│  │                 Context Engine                        │   │
│  │  • Project files → embeddings                        │   │
│  │  • Git history → vector search                       │   │
│  │  • Recent edits → cache                              │   │
│  │  • Terminal output → analysis                        │   │
│  └──────────────────────────────────────────────────────┘   │
└──────────────────────────────────────────────────────────────┘
```

---

## 3. المكونات المفتوحة المصدر

| المكون | المشروع | الترخيص | نجوم | ماذا يعطينا |
|--------|---------|---------|------|-------------|
| **المحرر** | [VS Code](https://github.com/microsoft/vscode) | MIT | 160K+ | أساس المحرر كامل |
| **AI Chat** | [Continue.dev](https://github.com/continuedev/continue) | Apache 2.0 | 34.5K | Chat, edit, inline, custom models |
| **Code Completion** | [Twinny](https://github.com/twinnydotdev/twinny) | MIT | 3.6K | Copilot-style FIM completion |
| **Custom Skills** | OpenClaw skills (نحن) | خاص | - | ياكل skills اللي عندنا |

**لماذا هذه بالذات؟**

| المشروع | لماذا نختاره |
|---------|-------------|
| **Continue.dev** | • يدعم أي model provider (نضيف ours) • عنده context engine قوي • مجتمع نشط |
| **Twinny** | • يشتغل 100% local • يدعم FIM (Fill-in-Middle) • خفيف وسريع |
| **VS Code** | • أوسع ecosystem إضافات • مألوف للمستخدمين • MIT |

---

## 4. تكامل موديلاتنا

```
                  HAYULA AI GATEWAY
                        │
          ┌─────────────┼─────────────┐
          │             │             │
          ▼             ▼             ▼
┌─────────────────┐ ┌─────────┐ ┌──────────┐
│   MLX Direct    │ │ Ollama  │ │ SAIF API │
│   (M2 Ultra)    │ │ (نماذج)  │ │ (10 تخصص)│
└────────┬────────┘ └────┬────┘ └────┬─────┘
         │               │           │
         ▼               ▼           ▼
┌──────────────────────────────────────────┐
│         Hayula Model Registry            │
│                                          │
│  Code Tasks:                             │
│  ├── Completion  → Qwen3-8B (Ollama)    │
│  ├── Review      → Rushd-Logic-8B        │
│  └── Debug       → Rushd-Decision-8B     │
│                                          │
│  Security Tasks:                         │
│  ├── Vuln Scan   → SAIF (reveng+browser) │
│  ├── Exploit PoC → Devil LoRA            │
│  └── Code Audit  → SAIF (webapp+vulndisc)│
│                                          │
│  Writing Tasks:                          │
│  ├── Chat/Help   → Averroes-Q-Instruct   │
│  ├── Docs Gen    → Averroes-Writer-8B    │
│  └── Commit Msg  → Rushd-Plan-8B         │
│                                          │
│  Fallback (معقد):                        │
│  └── Complex     → Claude / GPT (سحابي)  │
└──────────────────────────────────────────┘
```

---

## 5. Plan التنفيذ — 4 مراحل

### 🟢 المرحلة 1: الأساس (1-2 يوم)
**الهدف: IDE أساسي مع AI chat محلي**

| الخطوة | التفاصيل |
|--------|---------|
| 1.1 | **تثبيت Continue.dev** على VS Code |
| 1.2 | **إعداد config** يربطه بـ Ollama + SAIF API |
| 1.3 | **اختبار** الـ chat مع Averroes-Q |
| 1.4 | **تعديل** system prompts عشان تستخدم skillsنا |

**مخرجات:**
- VS Code + Continue.dev يشتغل مع Averroes-Q
- نقدر نسأله عن الكود ويرد

---

### 🔵 المرحلة 2: التوسع (3-5 أيام)
**الهدف: كل الموديلات + الـ Router الذكي**

| الخطوة | التفاصيل |
|--------|---------|
| 2.1 | **بناء Hayula Gateway** — Express/FastAPI يوزع الطلبات |
| 2.2 | **إضافة Router** — يقرر أي model يناسب الـ task |
| 2.3 | **ربط SAIF API** — للأمن السيبراني |
| 2.4 | **ربط Devil LoRA** — للـ PoC generation |
| 2.5 | **Twinny** للـ code completion المحلي |

**مخرجات:**
- API Gateway واحد يتكلم مع كل موديلاتنا
- التوجيه التلقائي: كود → Rushd, أمن → SAIF, كتابة → Averroes

---

### 🟣 المرحلة 3: التخصيص (1 أسبوع)
**الهدف: IDE كامل باسم Hayula**

| الخطوة | التفاصيل |
|--------|---------|
| 3.1 | **Fork VS Code** مع branding Hayula |
| 3.2 | **تعديل UI** — ألوان، شعار، اسم |
| 3.3 | **تثبيت** Continue.dev + Twinny مسبقاً |
| 3.4 | **إضافة** Hayula Skills كإضافات مدمجة |
| 3.5 | **Context Engine** — فهم المشروع كامل |

**مخرجات:**
- Hayula IDE (نسخة معدلة من VS Code)
- جاهز للـ daily use

---

### ⚫ المرحلة 4: الإصدار (أسبوعين)
**الهدف: منتج كامل — مفتوح المصدر أو تجاري**

| الخطوة | التفاصيل |
|--------|---------|
| 4.1 | **Packaging** — DMG, AppImage, Windows |
| 4.2 | **مدخل للنماذج السحابية** — BYOK (مفاتيحك) |
| 4.3 | **تسعير** — مجاني للمحلي، مدفوع للـ cloud |
| 4.4 | **إطلاق** — GitHub + موقع |
| 4.5 | **توثيق** — README + فيديوهات |

---

## 6. الـ Hayula AI Gateway Code (نموذج)

```python
# gateway/router.py — النواة
class HayulaRouter:
    MODELS = {
        "code_complete":  {"provider": "ollama",  "model": "qwen3-8b"},
        "code_review":    {"provider": "saif",    "specialist": "router"},
        "security_audit": {"provider": "saif",    "specialist": "bugbounty"},
        "exploit_poc":    {"provider": "saif",    "specialist": "exploit"},
        "chat":           {"provider": "ollama",  "model": "averroes-q"},
        "writing":        {"provider": "saif",    "specialist": "webapp"},
        "fallback":       {"provider": "openai",  "model": "gpt-4o"},
    }
    
    def route(self, task: str, context: dict):
        # 1. تصنيف المهمة
        task_type = self.classify(task)
        # 2. اختيار الموديل
        model_config = self.MODELS[task_type]
        # 3. تنفيذ عبر المزود المناسب
        return self.providers[model_config["provider"]].query(
            model=model_config.get("model"),
            specialist=model_config.get("specialist"),
            prompt=task,
            context=context
        )
```

---

## 7. لماذا هذا مشروعنا؟

| ميزتنا | كيرو/كرسر | **نحن** |
|--------|-----------|---------|
| النماذج | فقط سحابية أو Ollama | 🖥️ **5+ نماذج محلية + موديلات أمنية** |
| الأمن السيبراني | لا يوجد | 🔐 **SAIF 10 متخصص + Devil** |
| الخصوصية | بياناتك عندهم | 🏠 **كل شي محلي — لا سحابة** |
| التكلفة | اشتراك شهري | 💰 **مجاني —只用硬件ك** |
| التخصيص | صندوق أسود | 🔧 **مفتوح — نعدله زي ما نبي** |
| مهارات | مهارات عامة | 🎯 **Skills مخصصة لنا** |

---

## 8. الخلاصة

**الفكرة:** IDE ذكي بنماذجنا — يتفوق على Cursor في:
- **الأمن**: لا أحد عنده SAIF + Devil
- **السرعة**: نماذجنا على M2 (192GB) — أسرع من أي سحابة
- **الخصوصية**: الكود عندك — ما يطلع برا
- **التكلفة**: مجاني — M2 Ultra يشغل كل شي

**الخطوة الأولى:** تشغيل M2 → نشغل Continue.dev مع موديلاتنا → نختبر

جاهزين؟
