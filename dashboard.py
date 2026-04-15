"""
dashboard.py — Panel web FastAPI — 9 secciones + Cloudflare Tunnel para móvil
Agente Autónomo IA v10.0 — http://localhost:8080
"""
import os
import sys
import json
import time
import logging
import threading
import subprocess
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

# ─── Minimal HTTP server (no FastAPI dependency required) ──────────────────
# Falls back to built-in http.server if fastapi not available

TEMPLATE = """<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Agente Autónomo IA v10.0</title>
<style>
:root{--bg:#0a0e1a;--s:#111827;--s2:#1f2937;--b:#2d3748;--p:#6366f1;--pl:#818cf8;
--ok:#10b981;--warn:#f59e0b;--err:#ef4444;--c:#06b6d4;--t:#f1f5f9;--m:#94a3b8;--r:10px}
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:'Segoe UI',system-ui,sans-serif;background:var(--bg);color:var(--t);min-height:100vh}
.header{background:linear-gradient(135deg,#1e1b4b,#0f172a,#134e4a);padding:20px 24px;
border-bottom:1px solid var(--b);display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:12px}
.logo{font-size:24px;font-weight:800;background:linear-gradient(90deg,var(--pl),var(--c));
-webkit-background-clip:text;-webkit-text-fill-color:transparent}
.badge{padding:4px 12px;border-radius:20px;font-size:11px;font-weight:700;
background:rgba(99,102,241,.15);border:1px solid rgba(99,102,241,.3);color:var(--pl)}
.tabs{display:flex;background:var(--s);border-bottom:1px solid var(--b);overflow-x:auto;padding:0 16px}
.tab{padding:12px 16px;font-size:13px;font-weight:500;cursor:pointer;border:none;background:none;
color:var(--m);border-bottom:2px solid transparent;white-space:nowrap;transition:color .15s}
.tab:hover{color:var(--t)}.tab.active{color:var(--pl);border-bottom-color:var(--p)}
.main{max-width:1100px;margin:0 auto;padding:20px}
.panel{display:none}.panel.active{display:block}
.card{background:var(--s);border:1px solid var(--b);border-radius:var(--r);padding:20px;margin-bottom:16px}
.card-title{font-size:14px;font-weight:600;margin-bottom:14px;display:flex;align-items:center;gap:8px}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:16px}
.grid3{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}
.stat{background:var(--s2);border:1px solid var(--b);border-radius:var(--r);padding:16px;text-align:center}
.stat-val{font-size:28px;font-weight:700}.stat-lbl{font-size:11px;color:var(--m);margin-top:4px}
.ok{color:var(--ok)}.warn{color:var(--warn)}.err{color:var(--err)}.info{color:var(--c)}
.badge-ok{background:rgba(16,185,129,.12);border:1px solid rgba(16,185,129,.3);color:#34d399;
padding:3px 9px;border-radius:20px;font-size:11px;font-weight:600}
.badge-err{background:rgba(239,68,68,.1);border:1px solid rgba(239,68,68,.3);color:#f87171;
padding:3px 9px;border-radius:20px;font-size:11px;font-weight:600}
.badge-warn{background:rgba(245,158,11,.1);border:1px solid rgba(245,158,11,.3);color:#fbbf24;
padding:3px 9px;border-radius:20px;font-size:11px;font-weight:600}
table{width:100%;border-collapse:collapse}
th{text-align:left;padding:8px 12px;font-size:11px;color:var(--m);border-bottom:1px solid var(--b);text-transform:uppercase}
td{padding:10px 12px;border-bottom:1px solid var(--b);font-size:13px}tr:last-child td{border-bottom:none}
tr:hover td{background:var(--s2)}
.btn{padding:9px 18px;border-radius:8px;font-size:13px;font-weight:600;cursor:pointer;border:none;
display:inline-flex;align-items:center;gap:7px;transition:opacity .15s}
.btn-p{background:var(--p);color:#fff}.btn-p:hover{opacity:.85}
.btn-s{background:var(--s2);color:var(--t);border:1px solid var(--b)}.btn-s:hover{border-color:var(--p)}
.btn-ok{background:rgba(16,185,129,.15);color:#34d399;border:1px solid rgba(16,185,129,.3)}
textarea,input[type=text]{background:var(--s2);border:1px solid var(--b);border-radius:8px;
color:var(--t);padding:10px 12px;width:100%;font-size:13px;font-family:inherit;resize:vertical}
textarea:focus,input:focus{outline:none;border-color:var(--p)}
.log-box{background:#000;border:1px solid var(--b);border-radius:8px;padding:14px;
font-family:monospace;font-size:12px;max-height:400px;overflow-y:auto;white-space:pre-wrap;line-height:1.6}
.pill{padding:3px 10px;border-radius:20px;font-size:11px;font-weight:600;margin:2px;display:inline-block}
.tunnel-box{background:rgba(6,182,212,.08);border:1px solid rgba(6,182,212,.3);border-radius:var(--r);
padding:16px;margin-top:12px}
.tunnel-url{font-size:16px;font-weight:700;color:var(--c);word-break:break-all}
.progress{background:var(--b);border-radius:4px;height:8px;overflow:hidden}
.progress-fill{height:100%;border-radius:4px;transition:width .3s}
@media(max-width:768px){.grid2,.grid3{grid-template-columns:1fr}.header{flex-direction:column}}
</style>
</head>
<body>
<div class="header">
  <div>
    <div class="logo">🤖 Agente Autónomo IA</div>
    <div style="font-size:12px;color:var(--m);margin-top:4px">v10.0 · Karpathy Paradigm · Ubuntu 24.04</div>
  </div>
  <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap">
    <span class="badge" id="provider-badge">Cargando...</span>
    <button class="btn btn-ok" onclick="startMobileTunnel()">📱 Tunnel Móvil</button>
  </div>
</div>

<div class="tabs">
  <button class="tab active" onclick="show('overview')">📊 Overview</button>
  <button class="tab" onclick="show('keys')">🔑 API Keys</button>
  <button class="tab" onclick="show('credits')">💳 Créditos</button>
  <button class="tab" onclick="show('tasks')">⚡ Tareas</button>
  <button class="tab" onclick="show('logs')">📋 Logs</button>
  <button class="tab" onclick="show('memory')">🧠 Memoria</button>
  <button class="tab" onclick="show('ollama')">🤖 Ollama</button>
  <button class="tab" onclick="show('karpathy')">🔬 Karpathy Loop</button>
  <button class="tab" onclick="show('mobile')">📱 Acceso Móvil</button>
  <button class="tab" onclick="show('apitest')">🔌 Test APIs</button>
  <button class="tab" onclick="show('terminal')">💻 Terminal</button>
  <button class="tab" onclick="show('memdb')">📦 Base Errores</button>
  <button class="tab" onclick="show('control')">🎮 Control</button>
  <button class="tab" onclick="show('sysopt')">⚙️ Sistema</button>
  <button class="tab" onclick="show('security')">🔒 Seguridad</button>
  <button class="tab" onclick="show('advanced')">🛠️ Avanzado</button>
</div>

<div class="main">

<!-- OVERVIEW -->
<div id="panel-overview" class="panel active">
  <div class="grid3" style="margin-bottom:16px">
    <div class="stat"><div class="stat-val ok" id="ov-providers">–</div><div class="stat-lbl">Proveedores activos</div></div>
    <div class="stat"><div class="stat-val info" id="ov-projects">–</div><div class="stat-lbl">Proyectos generados</div></div>
    <div class="stat"><div class="stat-val warn" id="ov-tokens">–</div><div class="stat-lbl">Tokens totales</div></div>
  </div>
  <div class="card">
    <div class="card-title">📁 Proyectos</div>
    <table><thead><tr><th>Proyecto</th><th>Fase</th><th>Score</th><th>Estado</th><th>GitHub</th></tr></thead>
    <tbody id="projects-tbody"><tr><td colspan="5" style="color:var(--m)">Cargando...</td></tr></tbody></table>
  </div>
</div>

<!-- API KEYS -->
<div id="panel-keys" class="panel">
  <div class="card">
    <div class="card-title">🔑 Gestión de API Keys</div>
    <div id="keys-status" style="margin-bottom:16px"></div>
    <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px">
      <div>
        <label style="font-size:12px;color:var(--m)">Proveedor</label>
        <select id="key-provider" style="background:var(--s2);border:1px solid var(--b);border-radius:8px;
          color:var(--t);padding:9px 12px;width:100%;margin-top:6px;font-size:13px">
          <option>anthropic</option><option>groq</option><option>openai</option>
          <option>gemini</option><option>ollama</option>
        </select>
      </div>
      <div>
        <label style="font-size:12px;color:var(--m)">API Key</label>
        <input type="text" id="key-value" placeholder="sk-ant-... / gsk_... / AIza..." style="margin-top:6px">
      </div>
    </div>
    <button class="btn btn-p" onclick="saveKey()" style="margin-top:12px">➕ Agregar key</button>
  </div>
</div>

<!-- CREDITS -->
<div id="panel-credits" class="panel">
  <div class="card">
    <div class="card-title">💳 Estado de créditos por proveedor</div>
    <div id="credits-content">
      <table><thead><tr><th>Proveedor</th><th>Cuentas</th><th>Tokens usados</th><th>Estado</th></tr></thead>
      <tbody id="credits-tbody"></tbody></table>
    </div>
  </div>
</div>

<!-- TASKS -->
<div id="panel-tasks" class="panel">
  <div class="card">
    <div class="card-title">⚡ Lanzar nuevo proyecto</div>
    <textarea id="task-input" rows="3" placeholder="Describe el proyecto: 'tienda de ropa con pagos y panel admin'"></textarea>
    <div style="display:flex;gap:10px;margin-top:10px;flex-wrap:wrap">
      <button class="btn btn-p" onclick="launchTask()">🚀 Generar proyecto</button>
      <button class="btn btn-s" onclick="launchTask(true)">🔄 Reset + generar</button>
    </div>
    <div style="margin-top:16px">
      <div style="font-size:12px;color:var(--m);margin-bottom:8px">Ejemplos rápidos:</div>
      <div id="examples" style="display:flex;flex-wrap:wrap;gap:8px"></div>
    </div>
  </div>
</div>

<!-- LOGS -->
<div id="panel-logs" class="panel">
  <div class="card">
    <div class="card-title">📋 Logs del agente
      <button class="btn btn-s" onclick="copyLogs()" style="margin-left:auto;padding:5px 12px;font-size:12px">📋 Copiar</button>
      <button class="btn btn-s" onclick="loadLogs()" style="padding:5px 12px;font-size:12px">🔄 Actualizar</button>
    </div>
    <div class="log-box" id="log-content">Cargando logs...</div>
  </div>
</div>

<!-- MEMORY -->
<div id="panel-memory" class="panel">
  <div class="card">
    <div class="card-title">🧠 Registrar nuevo error/patrón</div>
    <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-bottom:12px">
      <div>
        <label style="font-size:12px;color:var(--m)">Tipo</label>
        <select id="mem-kind" style="background:var(--s2);border:1px solid var(--b);border-radius:8px;
          color:var(--t);padding:9px 12px;width:100%;margin-top:6px;font-size:13px">
          <option>error</option><option>pattern</option><option>skill_tip</option><option>warning</option>
        </select>
      </div>
      <div>
        <label style="font-size:12px;color:var(--m)">Título</label>
        <input type="text" id="mem-title" placeholder="Descripción breve del problema" style="margin-top:6px">
      </div>
    </div>
    <textarea id="mem-content" rows="3" placeholder="Descripción completa y solución que funcionó"></textarea>
    <input type="text" id="mem-tags" placeholder="tags: fastapi, cors, auth (separados por coma)" style="margin-top:8px">
    <button class="btn btn-p" onclick="saveMemory()" style="margin-top:10px">💾 Guardar en memoria</button>
  </div>
  <div class="card">
    <div class="card-title">📚 Memorias guardadas (<span id="mem-count">0</span>)</div>
    <div id="memories-list"></div>
  </div>
</div>

<!-- OLLAMA -->
<div id="panel-ollama" class="panel">
  <div class="card">
    <div class="card-title">🤖 Ollama Local</div>
    <div id="ollama-status" style="margin-bottom:16px">Verificando...</div>
    <div id="ollama-models"></div>
  </div>
  <div class="card">
    <div class="card-title">💬 Chat con Ollama</div>
    <textarea id="chat-input" rows="3" placeholder="Escribe tu mensaje aquí..."></textarea>
    <button class="btn btn-p" onclick="chatOllama()" style="margin-top:10px">▶ Enviar</button>
    <div id="chat-output" style="margin-top:14px;font-size:13px;line-height:1.7;color:var(--m)"></div>
  </div>
</div>

<!-- KARPATHY LOOP -->
<div id="panel-karpathy" class="panel">
  <div class="card">
    <div class="card-title">🔬 Configurar Karpathy Loop</div>
    <div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:12px;margin-bottom:14px">
      <div>
        <label style="font-size:12px;color:var(--m)">Arena</label>
        <select id="k-arena" style="background:var(--s2);border:1px solid var(--b);border-radius:8px;
          color:var(--t);padding:9px 12px;width:100%;margin-top:6px;font-size:13px">
          <option value="prompt">prompt — system prompt del generador</option>
          <option value="backend">backend — FastAPI template</option>
          <option value="quality">quality — criterios del auditor</option>
        </select>
      </div>
      <div>
        <label style="font-size:12px;color:var(--m)">Modelo</label>
        <select id="k-model" style="background:var(--s2);border:1px solid var(--b);border-radius:8px;
          color:var(--t);padding:9px 12px;width:100%;margin-top:6px;font-size:13px">
          <option value="free">free (groq/gemini $0)</option>
          <option value="ollama">ollama (local)</option>
          <option value="quality">quality (anthropic)</option>
        </select>
      </div>
      <div>
        <label style="font-size:12px;color:var(--m)">Max experimentos</label>
        <input type="text" id="k-max" value="-1" placeholder="-1 = indefinido" style="margin-top:6px">
      </div>
    </div>
    <div style="display:flex;gap:10px">
      <button class="btn btn-p" onclick="startKarpathy()">🚀 Iniciar Loop</button>
      <button class="btn btn-s" onclick="loadKarpathyHistory()">📊 Ver historial</button>
    </div>
  </div>
  <div class="card">
    <div class="card-title">📈 Historial de experimentos</div>
    <div id="karpathy-history">Cargando...</div>
  </div>
</div>

<!-- MOBILE ACCESS -->
<div id="panel-mobile" class="panel">
  <div class="card">
    <div class="card-title">📱 Acceso desde dispositivo móvil</div>
    <p style="font-size:13px;color:var(--m);margin-bottom:16px">
      Accede al dashboard desde tu teléfono sin configuración adicional.
    </p>
    <div style="display:grid;grid-template-columns:1fr 1fr;gap:16px">
      <div style="background:var(--s2);border:1px solid var(--b);border-radius:var(--r);padding:16px">
        <div style="font-weight:600;margin-bottom:8px">🌐 Cloudflare Tunnel</div>
        <div style="font-size:12px;color:var(--m);margin-bottom:12px">URL pública HTTPS gratuita. Sin cuenta requerida.</div>
        <button class="btn btn-p" onclick="startTunnel('cloudflare')">▶ Iniciar tunnel</button>
        <div id="cf-tunnel-status" class="tunnel-box" style="display:none;margin-top:12px">
          <div style="font-size:11px;color:var(--m);margin-bottom:4px">URL pública:</div>
          <div class="tunnel-url" id="cf-tunnel-url">Generando...</div>
        </div>
      </div>
      <div style="background:var(--s2);border:1px solid var(--b);border-radius:var(--r);padding:16px">
        <div style="font-weight:600;margin-bottom:8px">🖥️ SSH + Termux</div>
        <div style="font-size:12px;color:var(--m);margin-bottom:12px">Control total del terminal desde Android/iOS.</div>
        <div style="font-family:monospace;font-size:12px;background:#000;border-radius:6px;padding:10px;color:#4ade80">
          # En Termux:<br>ssh usuario@IP_LAN -p 22<br># IP LAN: <span id="lan-ip">detectando...</span>
        </div>
      </div>
    </div>
    <div style="margin-top:16px;background:var(--s2);border:1px solid var(--b);border-radius:var(--r);padding:16px">
      <div style="font-weight:600;margin-bottom:8px">📡 Red local (LAN)</div>
      <div style="font-size:12px;color:var(--m);margin-bottom:8px">Acceso directo si estás en la misma red WiFi.</div>
      <div style="font-family:monospace;font-size:14px;color:var(--c)" id="lan-url">Detectando IP...</div>
    </div>
  </div>
  <div class="card">
    <div class="card-title">💬 Comandos WhatsApp (via OpenClaw)</div>
    <p style="font-size:13px;color:var(--m);margin-bottom:12px">
      Si OpenClaw está configurado en Docker, puedes enviar comandos por WhatsApp:
    </p>
    <table>
      <thead><tr><th>Comando</th><th>Acción</th></tr></thead>
      <tbody>
        <tr><td><code>estado</code></td><td>Ver estado actual del agente</td></tr>
        <tr><td><code>generar [descripción]</code></td><td>Lanzar generación de proyecto</td></tr>
        <tr><td><code>score</code></td><td>Ver score de auditoría del último proyecto</td></tr>
        <tr><td><code>karpathy start</code></td><td>Iniciar Karpathy Loop overnight</td></tr>
        <tr><td><code>logs</code></td><td>Ver últimas 20 líneas de logs</td></tr>
      </tbody>
    </table>
    <div style="margin-top:12px">
      <a href="https://github.com/OpenClaw/OpenClaw" target="_blank" style="color:var(--pl);font-size:12px">
        → Instalar OpenClaw en Docker (seguro y aislado)
      </a>
    </div>
  </div>
</div>


<!-- API KEY TESTER -->
<div id="panel-apitest" class="panel">
  <div class="card">
    <div class="card-title">🔌 Test de API Keys — Verificación en tiempo real
      <button class="btn btn-p" onclick="runApiTest()" style="margin-left:auto;padding:6px 14px">▶ Ejecutar test</button>
    </div>
    <div id="apitest-results" style="font-size:13px;color:var(--m)">Haz click en "Ejecutar test" para probar todas tus API keys.</div>
  </div>
  <div class="card">
    <div class="card-title">💡 Cómo obtener keys gratuitas</div>
    <table>
      <thead><tr><th>Proveedor</th><th>Variable</th><th>URL</th><th>Límite gratis</th></tr></thead>
      <tbody>
        <tr><td><strong>Groq</strong> ⭐</td><td><code>GROQ_API_KEY</code></td><td><a href="https://console.groq.com" target="_blank" style="color:var(--pl)">console.groq.com</a></td><td>Sin tarjeta · 6,000 req/día</td></tr>
        <tr><td><strong>Gemini</strong> ⭐</td><td><code>GEMINI_API_KEY</code></td><td><a href="https://aistudio.google.com/apikey" target="_blank" style="color:var(--pl)">aistudio.google.com</a></td><td>Sin tarjeta · 1,500 req/día</td></tr>
        <tr><td><strong>Tavily</strong></td><td><code>TAVILY_API_KEY</code></td><td><a href="https://tavily.com" target="_blank" style="color:var(--pl)">tavily.com</a></td><td>1,000 búsquedas/mes</td></tr>
        <tr><td><strong>Anthropic</strong></td><td><code>ANTHROPIC_API_KEY</code></td><td><a href="https://console.anthropic.com" target="_blank" style="color:var(--pl)">console.anthropic.com</a></td><td>$5 crédito inicial con tarjeta</td></tr>
        <tr><td><strong>Ollama</strong></td><td>Sin key</td><td>localhost:11434</td><td>Ilimitado · local</td></tr>
      </tbody>
    </table>
  </div>
</div>

<!-- TERMINAL -->
<div id="panel-terminal" class="panel">
  <div class="card">
    <div class="card-title">💻 Terminal — Comandos del agente</div>
    <div style="display:flex;gap:10px;margin-bottom:14px;flex-wrap:wrap">
      <input type="text" id="terminal-cmd" placeholder="python agent_runner.py 'veterinaria'"
        style="flex:1;font-family:monospace" onkeydown="if(event.key==='Enter')runCmd()">
      <button class="btn btn-p" onclick="runCmd()">▶ Ejecutar</button>
      <button class="btn btn-s" onclick="clearTerminal()">🗑 Limpiar</button>
    </div>
    <div style="margin-bottom:10px">
      <div style="font-size:11px;color:var(--m);margin-bottom:6px">Comandos rápidos:</div>
      <div style="display:flex;flex-wrap:wrap;gap:6px" id="quick-cmds"></div>
    </div>
    <div class="log-box" id="terminal-output" style="min-height:300px;max-height:500px">
      <span style="color:var(--m)">Agente Autónomo IA v10.0 — Terminal
$ </span>
    </div>
  </div>
</div>

<!-- MEMORY DB MANAGER -->
<div id="panel-memdb" class="panel">
  <div class="card">
    <div class="card-title">📦 Base de Errores y Soluciones</div>
    <div style="display:flex;gap:10px;margin-bottom:14px;flex-wrap:wrap">
      <input type="text" id="memdb-search" placeholder="Buscar error, tecnología, patrón..."
        style="flex:1" onkeydown="if(event.key==='Enter')searchMemory()">
      <select id="memdb-kind" style="background:var(--s2);border:1px solid var(--b);border-radius:8px;
        color:var(--t);padding:9px 12px;font-size:13px">
        <option value="">Todos los tipos</option>
        <option value="error">❌ Errores</option>
        <option value="pattern">🔧 Patrones</option>
        <option value="skill_tip">💡 Tips</option>
        <option value="solution">✅ Soluciones</option>
      </select>
      <button class="btn btn-p" onclick="searchMemory()">🔍 Buscar</button>
    </div>
    <div style="display:flex;gap:8px;margin-bottom:14px;flex-wrap:wrap">
      <button class="btn btn-s" onclick="exportMemory('json')" style="font-size:12px;padding:6px 12px">⬇️ Export JSON</button>
      <button class="btn btn-s" onclick="exportMemory('md')" style="font-size:12px;padding:6px 12px">⬇️ Export MD</button>
      <button class="btn btn-s" onclick="exportMemory('csv')" style="font-size:12px;padding:6px 12px">⬇️ Export CSV</button>
      <label class="btn btn-s" style="font-size:12px;padding:6px 12px;cursor:pointer">
        ⬆️ Import JSON <input type="file" id="mem-import-file" accept=".json,.md" onchange="importMemory()" style="display:none">
      </label>
    </div>
    <div id="memdb-results">
      <div style="color:var(--m);font-size:13px">Usa el buscador o haz click en "Todos" para ver todas las entradas.</div>
    </div>
  </div>
  <div class="card">
    <div class="card-title">➕ Agregar error / solución</div>
    <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-bottom:10px">
      <div>
        <label style="font-size:11px;color:var(--m)">Tipo</label>
        <select id="newmem-kind" style="background:var(--s2);border:1px solid var(--b);border-radius:8px;
          color:var(--t);padding:8px 10px;width:100%;margin-top:4px;font-size:13px">
          <option value="error">❌ Error</option>
          <option value="pattern">🔧 Patrón</option>
          <option value="skill_tip">💡 Tip</option>
          <option value="solution">✅ Solución</option>
        </select>
      </div>
      <div>
        <label style="font-size:11px;color:var(--m)">Título</label>
        <input type="text" id="newmem-title" placeholder="Descripción breve" style="margin-top:4px">
      </div>
    </div>
    <textarea id="newmem-content" rows="3" placeholder="Descripción completa del error y su solución" style="margin-bottom:8px"></textarea>
    <input type="text" id="newmem-tags" placeholder="Tags: fastapi, cors, auth (separados por coma)" style="margin-bottom:10px">
    <button class="btn btn-p" onclick="addMemoryEntry()">💾 Guardar en base</button>
  </div>
</div>


<!-- CONTROL PANEL -->
<div id="panel-control" class="panel">
  <div class="card">
    <div class="card-title">🎮 Control del Agente — Pausa / Reanuda</div>
    <div id="agent-status-bar" style="padding:14px;border-radius:10px;margin-bottom:16px;
      background:rgba(99,102,241,.08);border:1px solid rgba(99,102,241,.25)">
      <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:10px">
        <div>
          <div style="font-size:16px;font-weight:700" id="ctrl-status">Cargando...</div>
          <div style="font-size:12px;color:var(--m);margin-top:4px" id="ctrl-resources"></div>
        </div>
        <div style="display:flex;gap:10px">
          <button class="btn" style="background:var(--warn);color:#fff" onclick="pauseAgent()">⏸️ Pausar agente</button>
          <button class="btn btn-ok" onclick="resumeAgent()">▶️ Reanudar agente</button>
        </div>
      </div>
    </div>
    <div class="card-title" style="margin-top:4px">🖥️ IDEs detectados</div>
    <div id="ctrl-ides" style="font-size:13px;color:var(--m)">Verificando...</div>
    <div class="card-title" style="margin-top:16px">⚠️ Reglas de auto-pausa</div>
    <table>
      <thead><tr><th>Condición</th><th>Acción</th></tr></thead>
      <tbody>
        <tr><td>RAM libre &lt; 2.0 GB</td><td><span class="badge-err">Pausa automática</span></td></tr>
        <tr><td>RAM libre &lt; 3.0 GB</td><td><span class="badge-warn">Advertencia</span></td></tr>
        <tr><td>CPU &gt; 65% + IDE activo</td><td><span class="badge-err">Pausa automática</span></td></tr>
        <tr><td>RAM libre ≥ 3 GB + sin IDE</td><td><span class="badge-ok">Auto-reanuda</span></td></tr>
      </tbody>
    </table>
  </div>
  <div class="card">
    <div class="card-title">📡 Monitor en tiempo real</div>
    <canvas id="resourceChart" style="max-height:200px"></canvas>
  </div>
</div>

<!-- SYSTEM OPTIMIZER -->
<div id="panel-sysopt" class="panel">
  <div class="card">
    <div class="card-title">⚙️ Optimizador de Ubuntu 24.04 — Liberación de RAM</div>
    <p style="font-size:13px;color:var(--m);margin-bottom:14px">
      Desactiva servicios innecesarios para liberar RAM y CPU. Todos con rollback completo.
    </p>
    <div style="display:flex;gap:10px;margin-bottom:16px;flex-wrap:wrap">
      <button class="btn btn-p" onclick="loadSysAnalysis()">🔍 Analizar sistema</button>
      <button class="btn btn-s" onclick="applyLowRisk()">⚡ Aplicar bajo riesgo</button>
      <button class="btn" style="background:rgba(239,68,68,.15);color:#f87171;border:1px solid rgba(239,68,68,.3)" onclick="rollbackSys()">↩️ Rollback completo</button>
    </div>
    <div id="sysopt-results" style="font-size:13px;color:var(--m)">Haz click en "Analizar" para ver oportunidades.</div>
  </div>
  <div class="card">
    <div class="card-title">🔌 Continue.dev — Mismo Ollama en VSCode/Windsurf</div>
    <p style="font-size:13px;color:var(--m);margin-bottom:12px">
      Usa el mismo Ollama local + APIs del agente en tu IDE sin costo extra.
    </p>
    <div style="font-family:monospace;font-size:12px;background:#000;border-radius:8px;padding:12px;color:#4ade80;margin-bottom:12px">
      # 1. Instalar en VSCode/Windsurf:<br>
      #    Extensions → buscar "Continue" → instalar<br><br>
      # 2. Configurar automáticamente:<br>
      python continuedev_config.py --install<br><br>
      # 3. Resultado: autocompletado con Ollama, chat con Groq/Gemini
    </div>
    <button class="btn btn-p" onclick="generateContinueDev()">⚙️ Generar config Continue.dev</button>
    <div id="continuedev-result" style="margin-top:10px;font-size:13px;color:var(--m)"></div>
  </div>
</div>

<!-- SECURITY PANEL -->
<div id="panel-security" class="panel">
  <div class="card">
    <div class="card-title">🔒 Auditoría de Seguridad OWASP — Último proyecto</div>
    <div id="security-content" style="font-size:13px;color:var(--m)">
      Selecciona un proyecto en Overview o ejecuta el agente para ver resultados.
    </div>
    <div style="margin-top:14px">
      <button class="btn btn-p" onclick="loadSecurityReport()">🔍 Cargar reporte</button>
    </div>
  </div>
  <div class="card">
    <div class="card-title">📋 Criterios OWASP verificados</div>
    <table>
      <thead><tr><th>Categoría</th><th>Qué detecta</th></tr></thead>
      <tbody>
        <tr><td>A01: Acceso</td><td>Rutas admin sin autenticación</td></tr>
        <tr><td>A02: Criptografía</td><td>MD5, SHA1, secrets cortos</td></tr>
        <tr><td>A03: Injection</td><td>SQL injection con f-strings, XSS con dangerouslySetInnerHTML</td></tr>
        <tr><td>A05: Configuración</td><td>CORS all-origins, DEBUG hardcodeado</td></tr>
        <tr><td>A07: Auth</td><td>JWT sin expiración, sin rate limiting</td></tr>
        <tr><td>A09: Logging</td><td>Passwords/tokens en logs</td></tr>
      </tbody>
    </table>
  </div>
</div>

<!-- ADVANCED TOOLS PANEL -->
<div id="panel-advanced" class="panel">
  <div class="card">
    <div class="card-title">🔄 Multi-tenant SQL — Agregar a proyecto existente</div>
    <p style="font-size:13px;color:var(--m);margin-bottom:12px">
      Agrega soporte multi-empresa/sucursal con tenant_id + Row Level Security a un proyecto existente.
    </p>
    <div style="display:flex;gap:10px;align-items:flex-end;flex-wrap:wrap">
      <div style="flex:1">
        <label style="font-size:11px;color:var(--m)">Nombre del proyecto (slug)</label>
        <input type="text" id="mt-project" placeholder="veterinaria_lopez" style="margin-top:4px">
      </div>
      <button class="btn btn-p" onclick="generateMultitenant()">⚙️ Generar migration SQL</button>
    </div>
    <div id="mt-result" style="margin-top:10px;font-size:13px;color:var(--m)"></div>
  </div>

  <div class="card">
    <div class="card-title">🎭 Tests E2E — Simulación de usuario real</div>
    <p style="font-size:13px;color:var(--m);margin-bottom:12px">
      Prueba registro, login, CRUD y flujos críticos contra el servidor levantado.
    </p>
    <div style="display:flex;gap:10px;flex-wrap:wrap">
      <input type="text" id="e2e-url" placeholder="http://localhost:8000" style="flex:1">
      <button class="btn btn-p" onclick="runE2E()">▶ Ejecutar E2E</button>
    </div>
    <div id="e2e-result" style="margin-top:10px;font-size:13px;color:var(--m)"></div>
  </div>

  <div class="card">
    <div class="card-title">📡 Webhook de encuesta — Recibir feedback del cliente</div>
    <p style="font-size:13px;color:var(--m);margin-bottom:12px">
      Inicia un servidor webhook para recibir la encuesta del cliente automáticamente.
    </p>
    <div style="display:flex;gap:10px;flex-wrap:wrap">
      <input type="text" id="webhook-project" placeholder="nombre del proyecto" style="flex:1">
      <button class="btn btn-p" onclick="startWebhook()">📡 Generar link</button>
    </div>
    <div id="webhook-result" style="margin-top:10px"></div>
  </div>

  <div class="card">
    <div class="card-title">🏗️ Multi-tenant — Estado del sistema</div>
    <div style="font-size:13px;color:var(--m)">
      <p>Comandos de terminal para módulos avanzados:</p>
      <div style="font-family:monospace;font-size:12px;background:#000;border-radius:8px;padding:12px;color:#4ade80;margin-top:8px;line-height:2">
        # Encuesta webhook (cliente llena formulario web)<br>
        python survey_webhook.py --link "mi-proyecto"<br><br>
        # Multi-tenant migration<br>
        python multitenant_generator.py (integrado en proyecto)<br><br>
        # Generar CI/CD para GitHub<br>
        python cicd_generator.py (se genera en Fase 6)<br><br>
        # Code review por LLM<br>
        python reflexion.py (se ejecuta en Fase 4.7)
      </div>
    </div>
  </div>
</div>
</div><!-- /main -->

<script>
const API = '';

function show(name) {
  document.querySelectorAll('.panel').forEach(p => p.classList.remove('active'));
  document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
  const tabs = ['overview','keys','credits','tasks','logs','memory','ollama','karpathy','mobile','apitest','terminal','memdb','control','sysopt','security','advanced'];
  document.getElementById('panel-' + name).classList.add('active');
  document.querySelectorAll('.tab')[tabs.indexOf(name)]?.classList.add('active');
  if (name === 'overview') loadOverview();
  if (name === 'logs') loadLogs();
  if (name === 'memory') loadMemories();
  if (name === 'credits') loadCredits();
  if (name === 'mobile') detectLanIP();
  if (name === 'karpathy') loadKarpathyHistory();
}

async function api(path, method='GET', body=null) {
  const opts = { method, headers: {'Content-Type': 'application/json'} };
  if (body) opts.body = JSON.stringify(body);
  const r = await fetch('/api' + path, opts);
  return r.json();
}

async function loadOverview() {
  const data = await api('/status');
  const providers = Object.entries(data.providers || {}).filter(([k,v]) => v.accounts > 0).length;
  document.getElementById('ov-providers').textContent = providers;
  document.getElementById('provider-badge').textContent = providers > 0 ? '✅ ' + providers + ' proveedores' : '❌ Sin providers';
  document.getElementById('ov-tokens').textContent = Object.values(data.providers || {})
    .reduce((a,v) => a + (v.tokens_used||0), 0).toLocaleString();

  const projects = data.projects || [];
  document.getElementById('ov-projects').textContent = projects.length;
  const tbody = document.getElementById('projects-tbody');
  tbody.innerHTML = projects.length === 0
    ? '<tr><td colspan="5" style="color:var(--m)">Sin proyectos aún. Ve a ⚡ Tareas para generar uno.</td></tr>'
    : projects.map(p => `<tr>
        <td><strong>${p.task || p.slug}</strong></td>
        <td>Fase ${p.current_phase || 0}</td>
        <td><span class="${(p.audit_score||0) >= 80 ? 'ok' : (p.audit_score||0) >= 60 ? 'warn' : 'err'}">${p.audit_score || 0}/100</span></td>
        <td><span class="badge-${(p.current_phase||0) >= 5 ? 'ok' : 'warn'}">${(p.current_phase||0) >= 5 ? 'Listo' : 'En progreso'}</span></td>
        <td>${p.github_url ? '<a href="'+p.github_url+'" target="_blank" style="color:var(--pl)">→ GitHub</a>' : '—'}</td>
      </tr>`).join('');
}

async function loadLogs() {
  const data = await api('/logs');
  const box = document.getElementById('log-content');
  box.textContent = data.logs || '(sin logs)';
  box.scrollTop = box.scrollHeight;
}

function copyLogs() {
  const text = document.getElementById('log-content').textContent;
  navigator.clipboard.writeText(text).then(() => alert('Logs copiados ✅'));
}

async function loadCredits() {
  const data = await api('/status');
  const tbody = document.getElementById('credits-tbody');
  tbody.innerHTML = Object.entries(data.providers || {}).map(([k,v]) => `
    <tr>
      <td><strong>${k}</strong></td>
      <td>${v.accounts}</td>
      <td>${(v.tokens_used||0).toLocaleString()}</td>
      <td>${v.in_cooldown ? '<span class="badge-err">Cooldown</span>' : v.accounts > 0 ? '<span class="badge-ok">OK</span>' : '<span class="badge-warn">Sin key</span>'}</td>
    </tr>`).join('');
}

const EXAMPLES = [
  'tienda de ropa con pagos y admin',
  'sistema de reservas médicas',
  'ciber cafe con pagos y panel',
  'landing para startup de IA',
  'API REST para inventario',
  'app de citas con calendario',
];

function renderExamples() {
  document.getElementById('examples').innerHTML = EXAMPLES.map(e =>
    `<button class="btn btn-s" onclick="document.getElementById('task-input').value='${e}'" style="font-size:12px;padding:6px 12px">${e}</button>`
  ).join('');
}

async function launchTask(reset=false) {
  const task = document.getElementById('task-input').value.trim();
  if (!task) { alert('Escribe una descripción del proyecto'); return; }
  const data = await api('/launch', 'POST', { task, reset });
  alert(data.message || 'Tarea iniciada');
}

async function saveKey() {
  const provider = document.getElementById('key-provider').value;
  const key = document.getElementById('key-value').value.trim();
  if (!key) { alert('Ingresa la API key'); return; }
  const data = await api('/keys', 'POST', { provider, key });
  alert(data.message || 'Key guardada');
  document.getElementById('key-value').value = '';
}

async function loadMemories() {
  const data = await api('/memories');
  const list = data.memories || [];
  document.getElementById('mem-count').textContent = list.length;
  document.getElementById('memories-list').innerHTML = list.length === 0
    ? '<p style="color:var(--m)">Sin memorias guardadas aún</p>'
    : list.slice(0, 20).map(m => `
      <div style="border-bottom:1px solid var(--b);padding:10px 0">
        <div style="display:flex;align-items:center;gap:8px;margin-bottom:4px">
          <span class="pill" style="background:rgba(99,102,241,.1);border:1px solid rgba(99,102,241,.3);color:var(--pl)">${m.kind}</span>
          <strong style="font-size:13px">${m.title}</strong>
        </div>
        <div style="font-size:12px;color:var(--m)">${m.content.substring(0,150)}${m.content.length > 150 ? '...' : ''}</div>
      </div>`).join('');
}

async function saveMemory() {
  const kind = document.getElementById('mem-kind').value;
  const title = document.getElementById('mem-title').value.trim();
  const content = document.getElementById('mem-content').value.trim();
  const tags = document.getElementById('mem-tags').value.split(',').map(t => t.trim()).filter(Boolean);
  if (!title || !content) { alert('Rellena título y contenido'); return; }
  const data = await api('/memories', 'POST', { kind, title, content, tags });
  alert('Memoria guardada ✅');
  document.getElementById('mem-title').value = '';
  document.getElementById('mem-content').value = '';
  document.getElementById('mem-tags').value = '';
  loadMemories();
}

async function chatOllama() {
  const msg = document.getElementById('chat-input').value.trim();
  if (!msg) return;
  document.getElementById('chat-output').textContent = '⏳ Pensando...';
  const data = await api('/ollama/chat', 'POST', { message: msg });
  document.getElementById('chat-output').textContent = data.response || data.error || 'Sin respuesta';
}

async function startKarpathy() {
  const arena = document.getElementById('k-arena').value;
  const model = document.getElementById('k-model').value;
  const max = parseInt(document.getElementById('k-max').value) || -1;
  const data = await api('/karpathy/start', 'POST', { arena, model, max_experiments: max });
  alert(data.message || 'Loop iniciado en background');
}

async function loadKarpathyHistory() {
  const data = await api('/karpathy/history');
  const hist = data.history || [];
  document.getElementById('karpathy-history').innerHTML = hist.length === 0
    ? '<p style="color:var(--m)">Sin historial. Inicia el loop primero.</p>'
    : `<table><thead><tr><th>#</th><th>Arena</th><th>Hipótesis</th><th>Delta</th><th>Estado</th></tr></thead>
    <tbody>${hist.slice(-20).reverse().map(h => `
      <tr>
        <td>${h.n||'?'}</td>
        <td>${h.arena||'?'}</td>
        <td style="max-width:250px;overflow:hidden;text-overflow:ellipsis">${(h.hypothesis||'').substring(0,80)}</td>
        <td class="${(h.delta||0) >= 0 ? 'ok' : 'err'}">${h.delta ? (h.delta >= 0 ? '+' : '') + h.delta.toFixed(1) : '—'}</td>
        <td>${h.improved ? '<span class="badge-ok">✅ Adoptado</span>' : '<span class="badge-err">❌ Revertido</span>'}</td>
      </tr>`).join('')}
    </tbody></table>`;
}

async function startMobileTunnel() {
  show('mobile');
  startTunnel('cloudflare');
}

async function startTunnel(type) {
  const statusEl = document.getElementById('cf-tunnel-status');
  const urlEl = document.getElementById('cf-tunnel-url');
  statusEl.style.display = 'block';
  urlEl.textContent = 'Iniciando tunnel...';
  const data = await api('/tunnel/start', 'POST', { type });
  if (data.url) {
    urlEl.textContent = data.url;
  } else {
    urlEl.textContent = data.error || 'Error iniciando tunnel. Instala cloudflared primero.';
  }
}

async function detectLanIP() {
  const data = await api('/network/info');
  document.getElementById('lan-ip').textContent = data.lan_ip || 'N/A';
  document.getElementById('lan-url').textContent = data.lan_ip ? `http://${data.lan_ip}:8080` : 'IP no detectada';
}

// Auto-load

// ── API KEY TESTER ──────────────────────────────────────────────
async function runApiTest() {
  document.getElementById('apitest-results').innerHTML = '<span style="color:var(--m)">⏳ Probando todas las API keys...</span>';
  const data = await api('/keys/test');
  const results = data.results || [];
  const html = results.map(r => {
    const icon = r.status === 'ok' ? '✅' : r.status === 'quota' ? '⚠️' : r.status === 'not_configured' ? '⬜' : '❌';
    const latency = r.latency_ms ? ` <span style="color:var(--m);font-size:11px">${r.latency_ms}ms</span>` : '';
    const model = r.model ? ` <span style="color:var(--c);font-size:11px">[${r.model}]</span>` : '';
    return `<div style="display:flex;align-items:center;gap:10px;padding:8px 0;border-bottom:1px solid var(--b)">
      <span style="width:28px;text-align:center">${icon}</span>
      <span style="width:140px;font-weight:600">${r.provider}</span>
      <span style="width:160px;font-family:monospace;font-size:12px;color:var(--m)">${r.key_hint}</span>
      <span style="flex:1;font-size:13px">${r.message}${model}${latency}</span>
    </div>`;
  }).join('');
  const ok = results.filter(r => r.status === 'ok').length;
  document.getElementById('apitest-results').innerHTML =
    `<div style="margin-bottom:12px;font-size:13px">
      <span class="${ok > 0 ? 'badge-ok' : 'badge-err'}">${ok}/${results.length} funcionando</span>
    </div>` + html;
}

// ── TERMINAL ────────────────────────────────────────────────────
const QUICK_CMDS = [
  {label: '🚀 Generar proyecto', cmd: "python agent_runner.py 'página web para veterinaria' --no-interactive"},
  {label: '📊 Test APIs', cmd: 'python api_key_tester.py'},
  {label: '🤖 Estado Ollama', cmd: 'python ollama_manager.py --status'},
  {label: '🔬 Karpathy 10x', cmd: 'python karpathy_loop_real.py --arena prompt --max 10'},
  {label: '📋 Stats memoria', cmd: 'python memory_manager.py stats'},
  {label: '⬇️ Export errores', cmd: 'python memory_manager.py export --format md'},
  {label: '🧪 Run tests', cmd: 'python -m unittest tests/test_agent.py -v'},
  {label: '📡 Monitor', cmd: 'python credits_monitor.py --status'},
];

function renderQuickCmds() {
  document.getElementById('quick-cmds').innerHTML = QUICK_CMDS.map(c =>
    `<button class="btn btn-s" onclick="setCmd(&quot;${c.cmd}&quot;)" style="font-size:11px;padding:5px 10px">${c.label}</button>`
  ).join('');
}

function setCmd(cmd) {
  document.getElementById('terminal-cmd').value = cmd;
}

function clearTerminal() {
  document.getElementById('terminal-output').textContent = 'Terminal limpiado.\\n$ ';
}

async function runCmd() {
  const cmd = document.getElementById('terminal-cmd').value.trim();
  if (!cmd) return;
  const out = document.getElementById('terminal-output');
  out.textContent += '\\n$ ' + cmd + '\\n';
  out.scrollTop = out.scrollHeight;
  const data = await api('/terminal/run', 'POST', { cmd });
  out.textContent += (data.output || data.error || '(sin output)') + '\\n$ ';
  out.scrollTop = out.scrollHeight;
}

// ── MEMORY DB MANAGER ───────────────────────────────────────────
async function searchMemory() {
  const q = document.getElementById('memdb-search').value.trim();
  const kind = document.getElementById('memdb-kind').value;
  const data = await api('/memory/search', 'POST', { query: q || '', kind: kind || null, limit: 20 });
  renderMemoryResults(data.results || []);
}

function renderMemoryResults(entries) {
  if (!entries.length) {
    document.getElementById('memdb-results').innerHTML = '<p style="color:var(--m)">Sin resultados.</p>';
    return;
  }
  const kindIcons = {error:'❌', pattern:'🔧', skill_tip:'💡', solution:'✅', warning:'⚠️'};
  document.getElementById('memdb-results').innerHTML = entries.map(e => {
    const icon = kindIcons[e.kind] || '📌';
    const tags = Array.isArray(e.tags) ? e.tags : (JSON.parse(e.tags || '[]'));
    return `<div style="border-bottom:1px solid var(--b);padding:10px 0">
      <div style="display:flex;align-items:center;gap:8px;margin-bottom:4px">
        <span>${icon}</span>
        <strong style="font-size:13px">${e.title}</strong>
        <span style="margin-left:auto;font-size:11px;color:var(--m)">#${e.id} · usado ${e.used||0}x</span>
        <button onclick="deleteMemEntry(${e.id})" style="background:none;border:none;color:var(--err);cursor:pointer;font-size:14px">🗑</button>
      </div>
      <div style="font-size:12px;color:var(--m);line-height:1.5">${(e.content||'').substring(0,200)}${(e.content||'').length>200?'...':''}</div>
      ${tags.length ? '<div style="margin-top:4px">' + tags.map(t => `<span class="evidence-tag">${t}</span>`).join('') + '</div>' : ''}
    </div>`;
  }).join('');
}

async function deleteMemEntry(id) {
  if (!confirm('¿Eliminar esta entrada?')) return;
  const data = await api('/memory/delete', 'POST', { id });
  if (data.success) searchMemory();
}

async function exportMemory(fmt) {
  const data = await api('/memory/export', 'POST', { format: fmt });
  if (data.path) {
    const a = document.createElement('a');
    a.href = '/memory/download?path=' + encodeURIComponent(data.path);
    a.download = data.path.split('/').pop();
    a.click();
  } else if (data.content) {
    const blob = new Blob([data.content], {type: 'text/plain'});
    const a = document.createElement('a'); a.href = URL.createObjectURL(blob);
    a.download = 'memory_export.' + fmt; a.click();
  }
  alert(data.message || 'Export iniciado');
}

async function importMemory() {
  const file = document.getElementById('mem-import-file').files[0];
  if (!file) return;
  const text = await file.text();
  const fmt = file.name.endsWith('.json') ? 'json' : 'md';
  const data = await api('/memory/import', 'POST', { content: text, format: fmt });
  alert(data.message || JSON.stringify(data));
  searchMemory();
}

async function addMemoryEntry() {
  const kind = document.getElementById('newmem-kind').value;
  const title = document.getElementById('newmem-title').value.trim();
  const content = document.getElementById('newmem-content').value.trim();
  const tags = document.getElementById('newmem-tags').value.split(',').map(t=>t.trim()).filter(Boolean);
  if (!title || !content) { alert('Rellena título y contenido'); return; }
  const data = await api('/memories', 'POST', { kind, title, content, tags });
  alert('✅ Guardado: ' + (data.id || ''));
  document.getElementById('newmem-title').value = '';
  document.getElementById('newmem-content').value = '';
  document.getElementById('newmem-tags').value = '';
  searchMemory();
}


// ── AGENT CONTROL ───────────────────────────────────────────────
let resourceHistory = {cpu: [], ram: []};

async function loadControlStatus() {
  const data = await api('/control/status');
  const paused = data.paused;
  const statusEl = document.getElementById('ctrl-status');
  const resEl = document.getElementById('ctrl-resources');
  const idesEl = document.getElementById('ctrl-ides');
  statusEl.textContent = paused ? '⏸️ AGENTE PAUSADO' : '▶️ Agente activo';
  statusEl.style.color = paused ? 'var(--warn)' : 'var(--ok)';
  if (data.cpu_pct !== undefined) {
    resEl.textContent = `CPU: ${data.cpu_pct}% | RAM libre: ${data.ram_free_gb}GB | RAM usada: ${data.ram_used_pct}%`;
    resourceHistory.cpu.push(data.cpu_pct); if (resourceHistory.cpu.length > 20) resourceHistory.cpu.shift();
    resourceHistory.ram.push(100 - data.ram_used_pct); if (resourceHistory.ram.length > 20) resourceHistory.ram.shift();
  }
  if (data.ide_processes && data.ide_processes.length > 0) {
    idesEl.innerHTML = data.ide_processes.map(p => `<span class="badge-warn" style="margin-right:6px">${p.name} (PID ${p.pid})</span>`).join('');
  } else {
    idesEl.innerHTML = '<span style="color:var(--ok)">Sin IDEs pesados detectados</span>';
  }
}

async function pauseAgent() {
  const reason = prompt('Razón para pausar (opcional):', 'Pausado manualmente desde dashboard');
  if (reason === null) return;
  const data = await api('/control/pause', 'POST', { reason });
  alert(data.message || '⏸️ Agente pausado');
  loadControlStatus();
}

async function resumeAgent() {
  const data = await api('/control/resume', 'POST', {});
  alert(data.message || '▶️ Agente reanudado');
  loadControlStatus();
}

// ── SYSTEM OPTIMIZER ────────────────────────────────────────────
async function loadSysAnalysis() {
  document.getElementById('sysopt-results').innerHTML = '<span style="color:var(--m)">⏳ Analizando...</span>';
  const data = await api('/system/analyze');
  const opps = data.opportunities || [];
  if (!opps.length) {
    document.getElementById('sysopt-results').innerHTML = '<span style="color:var(--ok)">✅ Sistema ya optimizado</span>';
    return;
  }
  const riskIcon = {low:'✅', medium:'⚠️', high:'❌'};
  document.getElementById('sysopt-results').innerHTML = `
    <div style="margin-bottom:10px;font-size:12px;color:var(--m)">
      ${opps.length} oportunidades encontradas · RAM potencialmente liberable: 
      ~${opps.reduce((a,o) => a + (o.actual_ram_mb||0), 0)}MB
    </div>` +
    opps.map(o => `
      <div style="display:flex;align-items:center;gap:10px;padding:8px 0;border-bottom:1px solid var(--b)">
        <span>${riskIcon[o.risk]||'?'}</span>
        <div style="flex:1">
          <div style="font-weight:600">${o.display}</div>
          <div style="font-size:11px;color:var(--m)">${o.condition}</div>
        </div>
        <span style="color:var(--warn)">${o.actual_ram_mb}MB</span>
        <span class="badge-${o.risk==='low'?'ok':'warn'}">${o.risk}</span>
        ${o.is_running ? `<button class="btn btn-s" onclick="disableService('${o.name}')" style="font-size:11px;padding:4px 10px">Desactivar</button>` : ''}
      </div>`).join('');
}

async function disableService(name) {
  if (!confirm('¿Desactivar ' + name + '?\\nPuedes reactivar con Rollback completo.')) return;
  const data = await api('/system/disable', 'POST', { service: name });
  alert(data.message || 'Done');
  loadSysAnalysis();
}

async function applyLowRisk() {
  if (!confirm('¿Aplicar todas las optimizaciones de bajo riesgo?\\nPuedes revertir con "Rollback completo".')) return;
  const data = await api('/system/apply-low-risk', 'POST', {});
  alert(data.message || 'Aplicado');
  loadSysAnalysis();
}

async function rollbackSys() {
  if (!confirm('¿Reactivar TODOS los servicios desactivados por el optimizador?')) return;
  const data = await api('/system/rollback', 'POST', {});
  alert(data.message || 'Rollback completo');
  loadSysAnalysis();
}

async function generateContinueDev() {
  const data = await api('/continuedev/generate', 'POST', {});
  document.getElementById('continuedev-result').innerHTML = data.message || data.error || '';
}


// ── SECURITY ────────────────────────────────────────────────
async function loadSecurityReport() {
  const data = await api('/security/report');
  const el = document.getElementById('security-content');
  if (data.error) { el.textContent = data.error; return; }
  const score = data.score || 0;
  const critical = data.critical_count || 0;
  const color = critical > 0 ? 'var(--err)' : score >= 80 ? 'var(--ok)' : 'var(--warn)';
  el.innerHTML = `
    <div style="display:flex;align-items:center;gap:16px;margin-bottom:12px">
      <div style="font-size:32px;font-weight:800;color:${color}">${score}<span style="font-size:16px">/100</span></div>
      <div>
        <div style="font-weight:600">${data.summary || ''}</div>
        <div style="font-size:12px;color:var(--m)">${critical} críticos · ${data.high_count||0} altos · ${(data.findings||[]).length} total</div>
      </div>
    </div>` +
    (data.findings||[]).slice(0,5).map(f => {
      const icons = {critical:'🔴',high:'🟠',medium:'🟡',low:'🟢'};
      return `<div style="padding:8px 0;border-bottom:1px solid var(--b)">
        <span>${icons[f.severity]||'⚪'}</span>
        <strong style="margin-left:6px">${f.category}</strong>
        <span style="color:var(--m);font-size:12px;margin-left:8px">${f.file}</span>
        <div style="font-size:12px;margin-top:4px;color:var(--m)">${f.description}</div>
        <div style="font-size:11px;color:var(--c);margin-top:2px">→ ${f.recommendation}</div>
      </div>`;
    }).join('') || '<div style="color:var(--ok)">✅ Sin hallazgos de seguridad</div>';
}

// ── ADVANCED ────────────────────────────────────────────────
async function generateMultitenant() {
  const project = document.getElementById('mt-project').value.trim();
  if (!project) { alert('Escribe el nombre del proyecto'); return; }
  const data = await api('/advanced/multitenant', 'POST', { project });
  document.getElementById('mt-result').innerHTML =
    data.message ? `<span style="color:var(--ok)">${data.message}</span>` :
    `<span style="color:var(--err)">${data.error||'Error'}</span>`;
}

async function runE2E() {
  const url = document.getElementById('e2e-url').value.trim() || 'http://localhost:8000';
  document.getElementById('e2e-result').textContent = '⏳ Ejecutando tests E2E...';
  const data = await api('/advanced/e2e', 'POST', { url });
  const passed = data.passed || 0;
  const total = data.total || 0;
  const ok = data.overall_pass;
  document.getElementById('e2e-result').innerHTML =
    `<div style="color:${ok?'var(--ok)':'var(--warn)'}">
      ${ok?'✅':'⚠️'} ${passed}/${total} tests pasaron
    </div>` +
    (data.tests||[]).map(t =>
      `<div style="font-size:12px;padding:3px 0">
        ${t.passed?'✅':'❌'} ${t.name} [${t.duration_ms}ms]
        ${t.error?`<span style="color:var(--m)"> — ${t.error.substring(0,60)}</span>`:''}
      </div>`).join('');
}

async function startWebhook() {
  const project = document.getElementById('webhook-project').value.trim();
  if (!project) { alert('Escribe el nombre del proyecto'); return; }
  const data = await api('/advanced/webhook/start', 'POST', { project });
  const el = document.getElementById('webhook-result');
  if (data.link) {
    el.innerHTML = `
      <div style="background:rgba(6,182,212,.08);border:1px solid rgba(6,182,212,.3);border-radius:8px;padding:12px;margin-top:8px">
        <div style="font-size:11px;color:var(--m)">Link para enviar al cliente:</div>
        <div style="font-size:15px;font-weight:700;color:var(--c);word-break:break-all;margin-top:4px">${data.link}</div>
        <div style="font-size:11px;color:var(--m);margin-top:6px">Cuando el cliente envíe el formulario, el agente mejora el proyecto automáticamente.</div>
      </div>`;
  } else {
    el.textContent = data.error || 'Error generando link';
  }
}

window.addEventListener('DOMContentLoaded', () => {
  renderExamples();
  renderQuickCmds();
  loadOverview();
  setInterval(loadOverview, 30000);
  setInterval(loadControlStatus, 10000);
});
</script>
</body>
</html>"""


class DashboardServer:
    def __init__(self, port: int = 8080):
        self.port = port
        self._tunnel_url = None
        self._tunnel_proc = None

    def _get_status(self) -> dict:
        from platform_manager import PlatformManager
        from state_manager import StateManager

        pm = PlatformManager()
        projects = StateManager.list_all()

        return {
            "providers": pm.status(),
            "projects": projects,
            "timestamp": int(time.time()),
        }

    def _get_logs(self) -> dict:
        log_file = Path(__file__).parent / "logs" / "agent.log"
        if log_file.exists():
            lines = log_file.read_text().splitlines()
            return {"logs": "\n".join(lines[-200:])}
        return {"logs": "(sin logs aún)"}

    def _get_memories(self) -> dict:
        from memory import AgentMemory
        mem = AgentMemory()
        return {"memories": mem.all(limit=50), "stats": mem.stats()}

    def _save_memory(self, data: dict) -> dict:
        from memory import AgentMemory
        mem = AgentMemory()
        mem_id = mem.remember(
            kind=data.get("kind", "error"),
            title=data["title"],
            content=data["content"],
            tags=data.get("tags", []),
        )
        return {"id": mem_id, "message": "Memoria guardada ✅"}

    def _save_key(self, data: dict) -> dict:
        env_path = Path(__file__).parent / ".env"
        provider = data.get("provider", "groq").upper()
        key = data.get("key", "")

        if not key:
            return {"error": "Key vacía"}

        key_map = {
            "ANTHROPIC": "ANTHROPIC_API_KEY",
            "OPENAI": "OPENAI_API_KEY",
            "GROQ": "GROQ_API_KEY",
            "GEMINI": "GEMINI_API_KEY",
        }
        env_key = key_map.get(provider.upper(), f"{provider}_API_KEY")

        # Append to .env
        with open(env_path, "a") as f:
            f.write(f"\n{env_key}={key}\n")

        # Set in current process
        os.environ[env_key] = key
        return {"message": f"✅ {env_key} guardada. Reinicia el agente para aplicar."}

    def _launch_task(self, data: dict) -> dict:
        task = data.get("task", "")
        reset = data.get("reset", False)

        if not task:
            return {"error": "Task vacía"}

        def run():
            cmd = [sys.executable, str(Path(__file__).parent / "agent_runner.py"),
                   "--no-interactive"]
            if reset:
                cmd.append("--reset")
            cmd.append(task)
            subprocess.Popen(cmd, cwd=str(Path(__file__).parent))

        threading.Thread(target=run, daemon=True).start()
        return {"message": f"✅ Tarea iniciada en background: {task}"}

    def _chat_ollama(self, data: dict) -> dict:
        from platform_manager import PlatformManager
        pm = PlatformManager()

        try:
            result = pm.call(
                messages=[{"role": "user", "content": data.get("message", "")}],
                model_hint="free",
                max_tokens=1024,
            )
            return {"response": result["content"]}
        except Exception as e:
            return {"error": str(e)}

    def _start_karpathy(self, data: dict) -> dict:
        arena = data.get("arena", "prompt")
        model = data.get("model", "free")
        max_exp = data.get("max_experiments", 10)

        def run():
            cmd = [sys.executable,
                   str(Path(__file__).parent / "karpathy_loop_real.py"),
                   "--arena", arena, "--model", model, "--max", str(max_exp)]
            subprocess.Popen(cmd, cwd=str(Path(__file__).parent))

        threading.Thread(target=run, daemon=True).start()
        return {"message": f"✅ Karpathy Loop iniciado — Arena: {arena}, Modelo: {model}"}

    def _karpathy_history(self) -> dict:
        history_file = Path(__file__).parent / "states" / "karpathy_history.json"
        if history_file.exists():
            try:
                return {"history": json.loads(history_file.read_text())}
            except Exception:
                pass
        return {"history": []}

    def _start_tunnel(self, data: dict) -> dict:
        tunnel_type = data.get("type", "cloudflare")

        if self._tunnel_proc and self._tunnel_proc.poll() is None:
            return {"url": self._tunnel_url or "Tunnel already running"}

        try:
            if tunnel_type == "cloudflare":
                # Try cloudflared
                self._tunnel_proc = subprocess.Popen(
                    ["cloudflared", "tunnel", "--url", f"http://localhost:{self.port}"],
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True
                )
                # Wait for URL
                import re
                for _ in range(30):
                    time.sleep(1)
                    if self._tunnel_proc.stdout:
                        line = self._tunnel_proc.stdout.readline()
                        match = re.search(r'https://[a-z0-9\-]+\.trycloudflare\.com', line)
                        if match:
                            self._tunnel_url = match.group()
                            return {"url": self._tunnel_url}

                return {"error": "Cloudflared no encontrado. Instalar: curl -fsSL https://pkg.cloudflare.com/cloudflare-main.gpg | sudo tee /usr/share/keyrings/cloudflare-main.gpg > /dev/null && echo 'deb [signed-by=/usr/share/keyrings/cloudflare-main.gpg] https://pkg.cloudflare.com/cloudflared any main' | sudo tee /etc/apt/sources.list.d/cloudflared.list && sudo apt-get update && sudo apt-get install cloudflared"}
        except FileNotFoundError:
            return {"error": "cloudflared no instalado. Ejecuta: sudo apt install cloudflared"}
        except Exception as e:
            return {"error": str(e)}

    def _network_info(self) -> dict:
        import socket
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("8.8.8.8", 80))
            lan_ip = s.getsockname()[0]
            s.close()
        except Exception:
            lan_ip = "127.0.0.1"
        return {"lan_ip": lan_ip}

    def _test_api_keys(self) -> dict:
        try:
            from api_key_tester import test_all, results_to_dict
            results = test_all(verbose=False)
            return {"results": results_to_dict(results)}
        except Exception as e:
            return {"error": str(e), "results": []}

    def _run_terminal_cmd(self, data: dict) -> dict:
        import subprocess, shlex
        cmd_str = data.get("cmd", "").strip()
        if not cmd_str:
            return {"output": ""}
        # Security: only allow python agent commands
        ALLOWED_PREFIXES = [
            "python", "python3", "ollama", "cloudflared tunnel",
            "cat ", "ls ", "pwd", "echo "
        ]
        if not any(cmd_str.startswith(p) for p in ALLOWED_PREFIXES):
            return {"error": f"Comando no permitido: {cmd_str[:60]}"}
        try:
            result = subprocess.run(
                cmd_str, shell=True, capture_output=True, text=True,
                timeout=30, cwd=str(Path(__file__).parent)
            )
            return {"output": (result.stdout + result.stderr)[-3000:]}
        except subprocess.TimeoutExpired:
            return {"output": "Timeout (30s). Para comandos largos usar terminal del sistema."}
        except Exception as e:
            return {"error": str(e)}

    def _search_memory(self, data: dict) -> dict:
        from memory_manager import MemoryManager
        mm = MemoryManager()
        q = data.get("query", "")
        kind = data.get("kind") or None
        limit = data.get("limit", 20)
        if q:
            results = mm.search(q, kind=kind, limit=limit)
        else:
            results = mm.get_all(kind=kind, limit=limit)
        return {"results": results}

    def _delete_memory(self, data: dict) -> dict:
        from memory_manager import MemoryManager
        mm = MemoryManager()
        success = mm.delete(data.get("id", -1))
        return {"success": success}

    def _export_memory(self, data: dict) -> dict:
        from memory_manager import MemoryManager
        import time
        mm = MemoryManager()
        fmt = data.get("format", "md")
        out_path = str(Path(__file__).parent / "exports" / f"memory_{int(time.time())}.{fmt}")
        Path(out_path).parent.mkdir(exist_ok=True)
        if fmt == "json":
            path = mm.export_json(out_path)
        elif fmt == "csv":
            path = mm.export_csv(out_path)
        else:
            path = mm.export_markdown(out_path)
        content = Path(path).read_text(encoding="utf-8") if Path(path).exists() else ""
        return {"message": f"Exportado: {path}", "path": path, "content": content}

    def _control_status(self) -> dict:
        try:
            from ide_detector import get_system_snapshot, is_paused, get_monitor
            snap = get_system_snapshot()
            monitor = get_monitor()
            return {**monitor.status_dict(), "paused": is_paused()}
        except Exception as e:
            return {"error": str(e), "paused": False}

    def _pause_agent(self, data: dict) -> dict:
        try:
            from ide_detector import pause_agent
            reason = data.get("reason", "Pausado desde dashboard")
            pause_agent(reason=reason, notify=True)
            return {"message": f"⏸️ Agente pausado: {reason}"}
        except Exception as e:
            return {"error": str(e)}

    def _resume_agent(self, data: dict) -> dict:
        try:
            from ide_detector import resume_agent
            resume_agent(notify=True)
            return {"message": "▶️ Agente reanudado"}
        except Exception as e:
            return {"error": str(e)}

    def _system_analyze(self) -> dict:
        try:
            from system_optimizer import SystemOptimizer
            opt = SystemOptimizer()
            opps = opt.analyze(verbose=False)
            return {"opportunities": opps}
        except Exception as e:
            return {"error": str(e), "opportunities": []}

    def _system_disable(self, data: dict) -> dict:
        try:
            from system_optimizer import SystemOptimizer
            opt = SystemOptimizer()
            results = opt.apply_optimizations(
                service_names=[data.get("service", "")],
                interactive=False
            )
            saved = sum(r.ram_saved_mb for r in results)
            return {"message": f"✅ Servicio desactivado. ~{saved}MB liberados."}
        except Exception as e:
            return {"error": str(e)}

    def _system_apply_low_risk(self, data: dict) -> dict:
        try:
            from system_optimizer import SystemOptimizer, SAFE_TO_DISABLE
            opt = SystemOptimizer()
            low_risk = [s["name"] for s in SAFE_TO_DISABLE if s["risk"] == "low"]
            results = opt.apply_optimizations(service_names=low_risk, interactive=False)
            saved = sum(r.ram_saved_mb for r in results)
            applied = [r.service for r in results if r.action == "disabled"]
            return {"message": f"✅ {len(applied)} servicios desactivados · ~{saved}MB liberados"}
        except Exception as e:
            return {"error": str(e)}

    def _system_rollback(self, data: dict) -> dict:
        try:
            from system_optimizer import SystemOptimizer
            opt = SystemOptimizer()
            results = opt.rollback(interactive=False)
            reactivated = [r["service"] for r in results if r.get("success")]
            return {"message": f"✅ Rollback: {len(reactivated)} servicios reactivados"}
        except Exception as e:
            return {"error": str(e)}

    def _security_report(self) -> dict:
        try:
            from state_manager import StateManager
            all_states = StateManager.list_all()
            if not all_states:
                return {"error": "No hay proyectos. Ejecuta el agente primero."}
            latest = sorted(all_states, key=lambda s: s.get("updated_at", 0), reverse=True)[0]
            slug = latest.get("slug", "")
            project_dir = Path(__file__).parent / "outputs" / slug
            if not project_dir.exists():
                return {"error": f"Directorio del proyecto no encontrado: {slug}"}
            from security_auditor import SecurityAuditor
            sec = SecurityAuditor(project_dir)
            rep = sec.audit()
            return {
                "score": rep.score,
                "summary": rep.summary,
                "critical_count": rep.critical_count,
                "high_count": rep.high_count,
                "production_ready": rep.production_ready,
                "findings": [f.__dict__ for f in rep.findings[:10]],
            }
        except Exception as e:
            return {"error": str(e)}

    def _generate_multitenant(self, data: dict) -> dict:
        try:
            project = data.get("project", "")
            from state_manager import _slugify
            slug = _slugify(project) if project else ""
            project_dir = Path(__file__).parent / "outputs" / slug
            if not project_dir.exists():
                return {"error": f"Proyecto '{project}' no encontrado en outputs/"}
            from multitenant_generator import MultitenantGenerator
            gen = MultitenantGenerator(project_dir)
            created = gen.apply()
            return {"message": f"✅ Multi-tenant generado: {', '.join(created)}", "files": created}
        except Exception as e:
            return {"error": str(e)}

    def _run_e2e(self, data: dict) -> dict:
        try:
            url = data.get("url", "http://localhost:8000")
            from state_manager import StateManager
            all_states = StateManager.list_all()
            if not all_states:
                return {"error": "No hay proyectos"}
            latest = sorted(all_states, key=lambda s: s.get("updated_at", 0), reverse=True)[0]
            project_dir = Path(__file__).parent / "outputs" / latest.get("slug", "")
            from e2e_runner import E2ERunner
            runner = E2ERunner(project_dir, url)
            report = runner.run()
            return {
                "passed": report.passed,
                "failed": report.failed,
                "total": len(report.tests),
                "overall_pass": report.overall_pass,
                "summary": report.summary,
                "tests": [t.__dict__ for t in report.tests],
            }
        except Exception as e:
            return {"error": str(e)}

    def _start_survey_webhook(self, data: dict) -> dict:
        try:
            project = data.get("project", "mi-proyecto")
            from survey_webhook import generate_survey_link, WEBHOOK_PORT
            link = generate_survey_link(project)
            return {"link": link, "port": WEBHOOK_PORT,
                    "message": f"Webhook disponible en puerto {WEBHOOK_PORT}"}
        except Exception as e:
            return {"error": str(e)}

    def _continuedev_generate(self, data: dict) -> dict:
        try:
            from continuedev_config import generate_config, install_config
            config = generate_config()
            path = install_config(config, dry_run=False)
            return {"message": f"✅ Config instalada: {path} — {len(config.get('models',[]))} modelos"}
        except Exception as e:
            return {"error": str(e)}

    def _import_memory(self, data: dict) -> dict:
        from memory_manager import MemoryManager
        import tempfile, time
        mm = MemoryManager()
        content = data.get("content", "")
        fmt = data.get("format", "json")
        # Write to temp file
        tmp = Path(tempfile.gettempdir()) / f"mem_import_{int(time.time())}.{fmt}"
        tmp.write_text(content, encoding="utf-8")
        if fmt == "json":
            result = mm.import_json(str(tmp))
        else:
            result = mm.import_markdown(str(tmp))
        return {"message": f"Importados: {result.get('imported', 0)}", **result}

    def run(self):
        try:
            from fastapi import FastAPI, Request
            from fastapi.responses import HTMLResponse, JSONResponse
            from fastapi.middleware.cors import CORSMiddleware
            import uvicorn
            import time as _time
            from collections import defaultdict

            app = FastAPI(title="Agente Autónomo IA v10.0")

            # ── S1: Rate limiting (30 req/min por IP) ─────────────────────
            _rate_store: dict = defaultdict(list)
            RATE_LIMIT = 30
            RATE_WINDOW = 60  # segundos

            @app.middleware("http")
            async def rate_limit_middleware(request: Request, call_next):
                ip = request.client.host if request.client else "unknown"
                now = _time.time()
                window_start = now - RATE_WINDOW
                # Limpiar requests fuera de ventana
                _rate_store[ip] = [t for t in _rate_store[ip] if t > window_start]
                if len(_rate_store[ip]) >= RATE_LIMIT:
                    from fastapi.responses import JSONResponse as JR
                    return JR(
                        {"error": "Rate limit excedido", "limit": RATE_LIMIT,
                         "window_sec": RATE_WINDOW, "retry_after": int(RATE_WINDOW)},
                        status_code=429,
                        headers={"Retry-After": str(RATE_WINDOW)},
                    )
                _rate_store[ip].append(now)
                return await call_next(request)

            # ── S3: Health check + Métricas Prometheus ────────────────
            import time as _t

            @app.get("/health")
            async def health():
                from platform_manager import PlatformManager
                pm = PlatformManager()
                deps = {}
                for provider in ["groq", "gemini", "anthropic", "ollama"]:
                    avail = pm.available_providers()
                    deps[provider] = "ok" if provider in avail else "unavailable"
                # SearXNG
                try:
                    import urllib.request
                    searxng_url = __import__("os").getenv("SEARXNG_URL", "http://localhost:7777")
                    urllib.request.urlopen(searxng_url + "/search?q=test&format=json", timeout=2)
                    deps["searxng"] = "ok"
                except Exception:
                    deps["searxng"] = "unavailable"
                all_ok = any(v == "ok" for k, v in deps.items() if k != "searxng")
                return JSONResponse({
                    "status": "healthy" if all_ok else "degraded",
                    "timestamp": int(_t.time()),
                    "dependencies": deps,
                    "version": "v10.0",
                })

            @app.get("/metrics")
            async def metrics():
                """Endpoint compatible con Prometheus (formato text/plain)."""
                import psutil, os
                from memory import AgentMemory
                mem = AgentMemory()
                stats = mem.stats()
                cpu = psutil.cpu_percent(interval=0.1)
                ram = psutil.virtual_memory()
                lines = [
                    "# HELP agent_memories_total Total memorias en la base de datos",
                    "# TYPE agent_memories_total gauge",
                    f"agent_memories_total {stats.get('total', 0)}",
                    "# HELP agent_cpu_percent Uso de CPU del proceso",
                    "# TYPE agent_cpu_percent gauge",
                    f"agent_cpu_percent {cpu}",
                    "# HELP agent_ram_used_mb RAM usada en MB",
                    "# TYPE agent_ram_used_mb gauge",
                    f"agent_ram_used_mb {ram.used // 1024 // 1024}",
                    "# HELP agent_ram_percent Porcentaje de RAM usada",
                    "# TYPE agent_ram_percent gauge",
                    f"agent_ram_percent {ram.percent}",
                ]
                from fastapi.responses import PlainTextResponse
                return PlainTextResponse("\n".join(lines) + "\n", media_type="text/plain")

            @app.get("/", response_class=HTMLResponse)
            async def root():
                return TEMPLATE

            @app.get("/api/status")
            async def status():
                return JSONResponse(self._get_status())

            @app.get("/api/logs")
            async def logs():
                return JSONResponse(self._get_logs())

            @app.get("/api/memories")
            async def memories():
                return JSONResponse(self._get_memories())

            @app.post("/api/memories")
            async def save_memory(data: dict):
                return JSONResponse(self._save_memory(data))

            @app.post("/api/keys")
            async def save_key(data: dict):
                return JSONResponse(self._save_key(data))

            @app.post("/api/launch")
            async def launch(data: dict):
                return JSONResponse(self._launch_task(data))

            @app.post("/api/ollama/chat")
            async def chat(data: dict):
                return JSONResponse(self._chat_ollama(data))

            @app.post("/api/karpathy/start")
            async def karpathy_start(data: dict):
                return JSONResponse(self._start_karpathy(data))

            @app.get("/api/karpathy/history")
            async def karpathy_history():
                return JSONResponse(self._karpathy_history())

            @app.post("/api/tunnel/start")
            async def tunnel_start(data: dict):
                return JSONResponse(self._start_tunnel(data))

            @app.get("/api/network/info")
            async def network_info():
                return JSONResponse(self._network_info())

            @app.get("/api/keys/test")
            async def test_keys():
                return JSONResponse(self._test_api_keys())

            @app.post("/api/terminal/run")
            async def terminal_run(data: dict):
                return JSONResponse(self._run_terminal_cmd(data))

            @app.post("/api/memory/search")
            async def memory_search(data: dict):
                return JSONResponse(self._search_memory(data))

            @app.post("/api/memory/delete")
            async def memory_delete(data: dict):
                return JSONResponse(self._delete_memory(data))

            @app.post("/api/memory/export")
            async def memory_export(data: dict):
                return JSONResponse(self._export_memory(data))

            @app.post("/api/memory/import")
            async def memory_import(data: dict):
                return JSONResponse(self._import_memory(data))

            @app.get("/api/control/status")
            async def control_status():
                return JSONResponse(self._control_status())

            @app.post("/api/control/pause")
            async def control_pause(data: dict):
                return JSONResponse(self._pause_agent(data))

            @app.post("/api/control/resume")
            async def control_resume(data: dict):
                return JSONResponse(self._resume_agent(data))

            @app.get("/api/system/analyze")
            async def system_analyze():
                return JSONResponse(self._system_analyze())

            @app.post("/api/system/disable")
            async def system_disable(data: dict):
                return JSONResponse(self._system_disable(data))

            @app.post("/api/system/apply-low-risk")
            async def system_apply(data: dict):
                return JSONResponse(self._system_apply_low_risk(data))

            @app.post("/api/system/rollback")
            async def system_rollback(data: dict):
                return JSONResponse(self._system_rollback(data))

            @app.post("/api/continuedev/generate")
            async def continuedev_gen(data: dict):
                return JSONResponse(self._continuedev_generate(data))

            @app.get("/api/security/report")
            async def security_report():
                return JSONResponse(self._security_report())

            @app.post("/api/advanced/multitenant")
            async def multitenant(data: dict):
                return JSONResponse(self._generate_multitenant(data))

            @app.post("/api/advanced/e2e")
            async def run_e2e(data: dict):
                return JSONResponse(self._run_e2e(data))

            @app.post("/api/advanced/webhook/start")
            async def webhook_start(data: dict):
                return JSONResponse(self._start_survey_webhook(data))

            print(f"\n🌐 Dashboard: http://localhost:{self.port}")
            print(f"📱 Para acceso móvil: click en 'Tunnel Móvil' en el dashboard\n")
            uvicorn.run(app, host="0.0.0.0", port=self.port, log_level="warning")

        except ImportError:
            self._run_simple()

    def _run_simple(self):
        """Fallback HTTP server without FastAPI."""
        import http.server
        import urllib.parse

        port = self.port
        dashboard = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path == "/":
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.end_headers()
                    self.wfile.write(TEMPLATE.encode())
                elif self.path.startswith("/api/"):
                    self._handle_api()
                else:
                    self.send_response(404)
                    self.end_headers()

            def do_POST(self):
                self._handle_api()

            def _handle_api(self):
                length = int(self.headers.get('Content-Length', 0))
                body = json.loads(self.rfile.read(length)) if length else {}

                try:
                    if self.path == "/api/status":
                        resp = dashboard._get_status()
                    elif self.path == "/api/logs":
                        resp = dashboard._get_logs()
                    elif self.path == "/api/memories" and self.command == "GET":
                        resp = dashboard._get_memories()
                    elif self.path == "/api/memories" and self.command == "POST":
                        resp = dashboard._save_memory(body)
                    elif self.path == "/api/keys":
                        resp = dashboard._save_key(body)
                    elif self.path == "/api/launch":
                        resp = dashboard._launch_task(body)
                    elif self.path == "/api/ollama/chat":
                        resp = dashboard._chat_ollama(body)
                    elif self.path == "/api/karpathy/start":
                        resp = dashboard._start_karpathy(body)
                    elif self.path == "/api/karpathy/history":
                        resp = dashboard._karpathy_history()
                    elif self.path == "/api/tunnel/start":
                        resp = dashboard._start_tunnel(body)
                    elif self.path == "/api/network/info":
                        resp = dashboard._network_info()
                    elif self.path == "/api/keys/test":
                        resp = dashboard._test_api_keys()
                    elif self.path == "/api/terminal/run":
                        resp = dashboard._run_terminal_cmd(body)
                    elif self.path == "/api/memory/search":
                        resp = dashboard._search_memory(body)
                    elif self.path == "/api/memory/delete":
                        resp = dashboard._delete_memory(body)
                    elif self.path == "/api/memory/export":
                        resp = dashboard._export_memory(body)
                    elif self.path == "/api/memory/import":
                        resp = dashboard._import_memory(body)
                    elif self.path == "/api/control/status":
                        resp = dashboard._control_status()
                    elif self.path == "/api/control/pause":
                        resp = dashboard._pause_agent(body)
                    elif self.path == "/api/control/resume":
                        resp = dashboard._resume_agent(body)
                    elif self.path == "/api/system/analyze":
                        resp = dashboard._system_analyze()
                    elif self.path == "/api/system/disable":
                        resp = dashboard._system_disable(body)
                    elif self.path == "/api/system/apply-low-risk":
                        resp = dashboard._system_apply_low_risk(body)
                    elif self.path == "/api/system/rollback":
                        resp = dashboard._system_rollback(body)
                    elif self.path == "/api/continuedev/generate":
                        resp = dashboard._continuedev_generate(body)
                    elif self.path == "/api/security/report":
                        resp = dashboard._security_report()
                    elif self.path == "/api/advanced/multitenant":
                        resp = dashboard._generate_multitenant(body)
                    elif self.path == "/api/advanced/e2e":
                        resp = dashboard._run_e2e(body)
                    elif self.path == "/api/advanced/webhook/start":
                        resp = dashboard._start_survey_webhook(body)
                    else:
                        resp = {"error": "Not found"}

                    data = json.dumps(resp).encode()
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                except Exception as e:
                    err = json.dumps({"error": str(e)}).encode()
                    self.send_response(500)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(err)

            def log_message(self, *args):
                pass  # Silent

        server = http.server.HTTPServer(("0.0.0.0", port), Handler)
        print(f"\n🌐 Dashboard (modo simple): http://localhost:{port}")
        print(f"📱 IP LAN: {self._network_info()['lan_ip']}:{port}\n")
        server.serve_forever()


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()

    server = DashboardServer(port=args.port)
    server.run()


if __name__ == "__main__":
    main()
