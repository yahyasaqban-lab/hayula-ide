const vscode = require('vscode');
const https = require('https');
const http = require('http');

/**
 * 🚀 Hayula Skills — VS Code Extension
 * Calls SAIF API (port 8443) and Averroes (port 8083) for security & code analysis.
 */
function activate(context) {
    console.log('🚀 Hayula Skills activated');

    // ─── Register Commands ─────────────────────────────────
    context.subscriptions.push(
        vscode.commands.registerCommand('hayula.securityAudit', () =>
            runHayulaCommand('security', '🔐 Security Audit', 'bugbounty',
                'Describe what to audit (or leave blank for current selection):',
                'Hayula: Security Audit — فحص أمني')
        )
    );

    context.subscriptions.push(
        vscode.commands.registerCommand('hayula.exploitPoC', () =>
            runHayulaCommand('exploit', '💥 Exploit PoC', 'exploit',
                'Describe the vulnerability to exploit (or leave blank for current selection):',
                'Hayula: Exploit PoC — إنشاء ثغرة')
        )
    );

    context.subscriptions.push(
        vscode.commands.registerCommand('hayula.codeReview', () =>
            runHayulaCommand('review', '👁️ Code Review', 'webapp',
                'What to review? (or leave blank for current selection):',
                'Hayula: Code Review — مراجعة كود')
        )
    );

    context.subscriptions.push(
        vscode.commands.registerCommand('hayula.arabicAssistant', () =>
            runArabicCommand()
        )
    );
}

exports.activate = activate;

// ─── Core Command Runner ─────────────────────────────────
async function runHayulaCommand(type, title, model, promptText, panelTitle) {
    const editor = vscode.window.activeTextEditor;
    let selectedText = editor ? editor.document.getText(editor.selection) : '';

    // Build prompt with context
    let userPrompt = '';
    if (selectedText) {
        userPrompt = await vscode.window.showInputBox({
            prompt: promptText,
            placeHolder: 'Optional: add extra context...',
            value: ''
        });
        if (userPrompt === undefined) return; // cancelled
        userPrompt = userPrompt
            ? `${userPrompt}\n\n\`\`\`\n${selectedText}\n\`\`\``
            : `\`\`\`\n${selectedText}\n\`\`\``;
    } else {
        userPrompt = await vscode.window.showInputBox({
            prompt: promptText,
            placeHolder: 'Paste your code or describe what you need...',
            value: '',
            ignoreFocusOut: true
        });
        if (!userPrompt) return;
    }

    // Show progress
    vscode.window.withProgress({
        location: vscode.ProgressLocation.Notification,
        title: `${title}...`,
        cancellable: false
    }, async () => {
        try {
            const result = await callSAIF(model, userPrompt);
            showResultPanel(panelTitle, result, type, model);
        } catch (err) {
            vscode.window.showErrorMessage(`❌ ${title} failed: ${err.message}`);
        }
    });
}

// ─── Arabic Assistant (Averroes) ──────────────────────────
async function runArabicCommand() {
    const text = await vscode.window.showInputBox({
        prompt: '🅰️ اكتب سؤالك بالعربية:',
        placeHolder: 'مثال: اشرح هذا الكود بالعربية...',
        ignoreFocusOut: true
    });
    if (!text) return;

    vscode.window.withProgress({
        location: vscode.ProgressLocation.Notification,
        title: '🅰️ Averroes-Q...',
        cancellable: false
    }, async () => {
        try {
            const result = await callAverroes(text);
            showResultPanel('Hayula: Arabic Assistant', result, 'arabic', 'averroes');
        } catch (err) {
            vscode.window.showErrorMessage(`❌ Arabic Assistant failed: ${err.message}`);
        }
    });
}

// ─── API Calls ────────────────────────────────────────────
function callSAIF(model, prompt) {
    return new Promise((resolve, reject) => {
        const body = JSON.stringify({
            prompt: prompt,
            model: model,
            max_tokens: 4000,
            temperature: 0.3
        });
        const req = http.request({
            hostname: 'localhost',
            port: 8443,
            path: '/v1/completions',
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'Content-Length': Buffer.byteLength(body)
            },
            timeout: 120000
        }, (res) => {
            let data = '';
            res.on('data', chunk => data += chunk);
            res.on('end', () => {
                try {
                    const json = JSON.parse(data);
                    resolve(json.output || json.choices?.[0]?.text || data);
                } catch {
                    resolve(data);
                }
            });
        });
        req.on('error', reject);
        req.on('timeout', () => { req.destroy(); reject(new Error('SAIF timeout (2 min)')); });
        req.write(body);
        req.end();
    });
}

function callAverroes(prompt) {
    return new Promise((resolve, reject) => {
        const body = JSON.stringify({
            prompt: prompt,
            max_tokens: 2048,
            temperature: 0.7
        });
        const req = http.request({
            hostname: 'localhost',
            port: 8083,
            path: '/v1/completions',
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'Content-Length': Buffer.byteLength(body)
            },
            timeout: 60000
        }, (res) => {
            let data = '';
            res.on('data', chunk => data += chunk);
            res.on('end', () => {
                try {
                    const json = JSON.parse(data);
                    resolve(json.choices?.[0]?.text || json.output || data);
                } catch {
                    resolve(data);
                }
            });
        });
        req.on('error', reject);
        req.on('timeout', () => { req.destroy(); reject(new Error('Averroes timeout')); });
        req.write(body);
        req.end();
    });
}

// ─── Result Panel ─────────────────────────────────────────
function showResultPanel(title, content, type, model) {
    const panel = vscode.window.createWebviewPanel(
        'hayulaResult', title,
        vscode.ViewColumn.Beside,
        { enableScripts: true }
    );

    const iconMap = {
        security: '🔐', exploit: '💥', review: '👁️', arabic: '🅰️'
    };
    const icon = iconMap[type] || '🤖';
    const modelLabel = model === 'averroes' ? 'Averroes-Q-Instruct' : `SAIF-${model}`;

    panel.webview.html = `<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<style>
    :root {
        --bg: #0c0c18;
        --surface: #14142a;
        --border: #2a2a50;
        --text: #e0e0f0;
        --text-dim: #5a5a80;
        --accent: #6366f1;
        --accent-hover: #818cf8;
        --green: #22c55e;
        --orange: #f59e0b;
    }
    * { margin: 0; padding: 0; box-sizing: border-box; }
    body {
        font-family: 'JetBrains Mono', 'Cascadia Code', 'Fira Code', monospace;
        background: var(--bg);
        color: var(--text);
        padding: 20px;
        line-height: 1.6;
    }
    .header {
        display: flex;
        align-items: center;
        gap: 12px;
        padding-bottom: 16px;
        border-bottom: 1px solid var(--border);
        margin-bottom: 20px;
    }
    .header h1 { font-size: 18px; font-weight: 600; }
    .header .model-badge {
        background: var(--accent);
        color: #fff;
        padding: 2px 10px;
        border-radius: 4px;
        font-size: 11px;
        text-transform: uppercase;
        letter-spacing: 0.5px;
    }
    .content {
        white-space: pre-wrap;
        font-size: 13px;
        background: var(--surface);
        border: 1px solid var(--border);
        border-radius: 8px;
        padding: 16px;
        overflow-x: auto;
    }
    .footer {
        margin-top: 16px;
        padding-top: 12px;
        border-top: 1px solid var(--border);
        font-size: 11px;
        color: var(--text-dim);
        display: flex;
        justify-content: space-between;
    }
    .copy-btn {
        background: var(--accent);
        color: #fff;
        border: none;
        padding: 6px 14px;
        border-radius: 4px;
        cursor: pointer;
        font-size: 12px;
        font-family: inherit;
    }
    .copy-btn:hover { background: var(--accent-hover); }
    /* Code blocks in output */
    .content code {
        background: #1a1a30;
        padding: 1px 4px;
        border-radius: 3px;
        font-size: 12px;
    }
    .content pre {
        background: #1a1a30;
        border: 1px solid var(--border);
        border-radius: 6px;
        padding: 12px;
        margin: 8px 0;
        overflow-x: auto;
    }
</style>
</head>
<body>
<div class="header">
    <span style="font-size:24px">${icon}</span>
    <h1>${title}</h1>
    <span class="model-badge">${modelLabel}</span>
</div>
<div class="content" id="result">${escapeHtml(content)}</div>
<div class="footer">
    <span>Hayula Skills v1.0.0</span>
    <button class="copy-btn" onclick="copyResult()">📋 Copy</button>
</div>
<script>
function copyResult() {
    const text = document.getElementById('result').textContent;
    navigator.clipboard.writeText(text).then(() => {
        document.querySelector('.copy-btn').textContent = '✅ Copied!';
        setTimeout(() => { document.querySelector('.copy-btn').textContent = '📋 Copy'; }, 2000);
    });
}
</script>
</body>
</html>`;
}

function escapeHtml(text) {
    return String(text)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/\n/g, '<br>');
}

function deactivate() {}
exports.deactivate = deactivate;
