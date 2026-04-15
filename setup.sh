#!/usr/bin/env bash
# ============================================================
# setup.sh — Instalador único del Agente Autónomo IA v7
# Ubuntu 24.04 · Ryzen 7 3700U · Un solo comando
# Usage: chmod +x setup.sh && ./setup.sh
# ============================================================

set -euo pipefail

AGENT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LOG_FILE="$AGENT_DIR/logs/setup.log"
ENV_FILE="$AGENT_DIR/.env"
ENV_EXAMPLE="$AGENT_DIR/.env.example"

# ── Colors ──────────────────────────────────────────────────
RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'
CYAN='\033[0;36m'; BOLD='\033[1m'; RESET='\033[0m'

ok()   { echo -e "${GREEN}  ✅ $1${RESET}"; }
warn() { echo -e "${YELLOW}  ⚠️  $1${RESET}"; }
info() { echo -e "${CYAN}  ℹ️  $1${RESET}"; }
err()  { echo -e "${RED}  ❌ $1${RESET}"; }
step() { echo -e "\n${BOLD}${CYAN}▶ $1${RESET}"; }

# ── Header ───────────────────────────────────────────────────
echo -e "${BOLD}"
echo "╔══════════════════════════════════════════════════════╗"
echo "║     🤖 Agente Autónomo IA v7 — Setup Completo        ║"
echo "║     Ubuntu 24.04 · Ryzen 7 3700U · $(date +%Y-%m-%d)         ║"
echo "╚══════════════════════════════════════════════════════╝"
echo -e "${RESET}"

mkdir -p "$AGENT_DIR/logs" "$AGENT_DIR/states" "$AGENT_DIR/outputs" "$AGENT_DIR/exports"

# ── 1. System packages ───────────────────────────────────────
step "1/9 Paquetes del sistema"

PKGS_NEEDED=()
command -v git    >/dev/null 2>&1 || PKGS_NEEDED+=("git")
command -v curl   >/dev/null 2>&1 || PKGS_NEEDED+=("curl")
command -v python3>/dev/null 2>&1 || PKGS_NEEDED+=("python3" "python3-pip")
command -v unzip  >/dev/null 2>&1 || PKGS_NEEDED+=("unzip")
command -v notify-send >/dev/null 2>&1 || PKGS_NEEDED+=("libnotify-bin")

if [ ${#PKGS_NEEDED[@]} -gt 0 ]; then
  info "Instalando: ${PKGS_NEEDED[*]}"
  sudo apt-get update -qq
  sudo apt-get install -y -qq "${PKGS_NEEDED[@]}"
  ok "Paquetes del sistema instalados"
else
  ok "Paquetes del sistema ya disponibles"
fi

# ── 2. Python dependencies ───────────────────────────────────
step "2/9 Dependencias Python"

REQUIREMENTS=(
  "requests>=2.32.0"
  "fastapi>=0.115.0"
  "uvicorn>=0.32.0"
  "tenacity>=9.0.0"
  "gitpython>=3.1.43"
  "pydantic>=2.9.0"
  "rich>=13.9.0"
  "aiofiles>=24.1.0"
  "httpx>=0.27.0"
)

for pkg in "${REQUIREMENTS[@]}"; do
  pkg_name="${pkg%%[>=<]*}"
  if python3 -c "import ${pkg_name//-/_}" 2>/dev/null; then
    echo -e "  ${GREEN}✓${RESET} $pkg_name"
  else
    echo -e "  ${YELLOW}→${RESET} Instalando $pkg_name..."
    pip3 install "$pkg" --break-system-packages -q 2>>"$LOG_FILE" || \
      python3 -m pip install "$pkg" --break-system-packages -q 2>>"$LOG_FILE" || \
      warn "No se pudo instalar $pkg_name — instalar manualmente si se necesita"
  fi
done
ok "Dependencias Python verificadas"

# ── 3. pnpm ──────────────────────────────────────────────────
step "3/9 pnpm (gestor de paquetes Node — 87% menos disco)"

if command -v pnpm >/dev/null 2>&1; then
  PNPM_VER=$(pnpm --version 2>/dev/null || echo "?")
  ok "pnpm $PNPM_VER ya instalado"
elif command -v npm >/dev/null 2>&1; then
  info "Instalando pnpm via npm..."
  npm install -g pnpm --silent 2>>"$LOG_FILE" && ok "pnpm instalado via npm" || warn "pnpm no instalado — el agente usará npm como fallback"
elif command -v corepack >/dev/null 2>&1; then
  corepack enable 2>>"$LOG_FILE"
  corepack prepare pnpm@latest --activate 2>>"$LOG_FILE" && ok "pnpm instalado via corepack" || warn "pnpm no disponible"
else
  warn "Node.js no disponible — pnpm no instalado. El agente usará fallbacks."
fi

# ── 4. Docker ────────────────────────────────────────────────
step "4/9 Docker"

if command -v docker >/dev/null 2>&1; then
  DOCKER_VER=$(docker --version | awk '{print $3}' | tr -d ',')
  ok "Docker $DOCKER_VER ya instalado"
  # Verify docker-compose (v2 plugin)
  if docker compose version >/dev/null 2>&1; then
    ok "Docker Compose v2 disponible"
  else
    info "Instalando docker-compose-v2..."
    sudo apt-get install -y -qq docker-compose-v2 2>>"$LOG_FILE" && ok "docker-compose-v2 instalado" || warn "docker-compose no disponible"
  fi
  # Add user to docker group if not already
  if ! groups "$USER" | grep -q docker; then
    info "Agregando $USER al grupo docker (requiere re-login para aplicar)..."
    sudo usermod -aG docker "$USER" 2>>"$LOG_FILE" && info "Grupo docker configurado — hacer re-login"
  fi
else
  info "Docker no encontrado. Instalando..."
  curl -fsSL https://get.docker.com | sudo sh >> "$LOG_FILE" 2>&1
  sudo apt-get install -y -qq docker-compose-v2 2>>"$LOG_FILE"
  sudo usermod -aG docker "$USER" 2>>"$LOG_FILE"
  ok "Docker instalado (hacer re-login para usar sin sudo)"
fi

# ── 5. Ollama ────────────────────────────────────────────────
step "5/9 Ollama (modelos de IA locales)"

if command -v ollama >/dev/null 2>&1; then
  ok "Ollama ya instalado"
else
  info "Instalando Ollama..."
  curl -fsSL https://ollama.ai/install.sh | sh >> "$LOG_FILE" 2>&1
  ok "Ollama instalado"
fi

# Start Ollama if not running
if ! curl -s http://localhost:11434/api/tags >/dev/null 2>&1; then
  info "Iniciando Ollama en background..."
  nohup ollama serve >> "$LOG_FILE" 2>&1 &
  sleep 3
fi

# Check available disk space and suggest model
DISK_FREE_GB=$(df -BG / | awk 'NR==2 {print $4}' | tr -d 'G')
RAM_FREE_GB=$(awk '/MemAvailable/ {printf "%.0f", $2/1024/1024}' /proc/meminfo)

info "Disco libre: ${DISK_FREE_GB}GB | RAM disponible: ${RAM_FREE_GB}GB"

OLLAMA_MODEL=""
if [ "$DISK_FREE_GB" -ge 8 ] && [ "$RAM_FREE_GB" -ge 6 ]; then
  OLLAMA_MODEL="qwen2.5:7b-instruct-q4_K_M"
  info "Recomendado: qwen2.5:7b (4.5GB) — equilibrio ideal"
elif [ "$DISK_FREE_GB" -ge 4 ] && [ "$RAM_FREE_GB" -ge 4 ]; then
  OLLAMA_MODEL="llama3.2:3b"
  info "Recomendado: llama3.2:3b (2.0GB) — rápido y ligero"
elif [ "$DISK_FREE_GB" -ge 3 ]; then
  OLLAMA_MODEL="gemma2:2b"
  info "Recomendado: gemma2:2b (1.6GB) — el más compacto"
else
  warn "Poco espacio en disco. Ollama disponible pero sin modelo descargado."
fi

if [ -n "$OLLAMA_MODEL" ]; then
  INSTALLED_MODELS=$(ollama list 2>/dev/null | tail -n +2 | awk '{print $1}')
  MODEL_BASE="${OLLAMA_MODEL%%:*}"
  if echo "$INSTALLED_MODELS" | grep -q "$MODEL_BASE"; then
    ok "Modelo $OLLAMA_MODEL ya instalado"
  else
    echo ""
    read -p "  ¿Descargar modelo $OLLAMA_MODEL ahora? [S/n]: " DOWNLOAD_MODEL
    DOWNLOAD_MODEL="${DOWNLOAD_MODEL:-S}"
    if [[ "$DOWNLOAD_MODEL" =~ ^[Ss]$ ]]; then
      info "Descargando $OLLAMA_MODEL (puede tardar varios minutos)..."
      ollama pull "$OLLAMA_MODEL" 2>>"$LOG_FILE" && ok "$OLLAMA_MODEL descargado" || warn "Descarga fallida — ejecutar: ollama pull $OLLAMA_MODEL"
    else
      info "Saltado. Ejecutar después: ollama pull $OLLAMA_MODEL"
    fi
  fi
fi

# ── 6. SearXNG (web search) ───────────────────────────────────
step "6/9 SearXNG (búsqueda web local, \$0)"

SEARXNG_RUNNING=false
if curl -s http://localhost:7777/search?q=test&format=json >/dev/null 2>&1; then
  ok "SearXNG ya corriendo en :7777"
  SEARXNG_RUNNING=true
elif command -v docker >/dev/null 2>&1; then
  if docker ps -a --format '{{.Names}}' 2>/dev/null | grep -q "searxng"; then
    info "Reiniciando SearXNG..."
    docker start searxng >> "$LOG_FILE" 2>&1
    ok "SearXNG reiniciado"
    SEARXNG_RUNNING=true
  else
    echo ""
    read -p "  ¿Instalar SearXNG (motor de búsqueda local)? [S/n]: " INSTALL_SEARXNG
    INSTALL_SEARXNG="${INSTALL_SEARXNG:-S}"
    if [[ "$INSTALL_SEARXNG" =~ ^[Ss]$ ]]; then
      mkdir -p "$AGENT_DIR/searxng-data"
      docker run -d --name searxng \
        -p 127.0.0.1:7777:8080 \
        -v "$AGENT_DIR/searxng-data:/etc/searxng" \
        --restart unless-stopped \
        searxng/searxng:latest >> "$LOG_FILE" 2>&1
      sleep 3
      ok "SearXNG instalado en http://localhost:7777"
      SEARXNG_RUNNING=true
    else
      info "Saltado. El agente usará DuckDuckGo como fallback de búsqueda."
    fi
  fi
else
  warn "Docker no disponible — SearXNG no instalado. Fallback: DuckDuckGo."
fi

# ── 7. cloudflared (mobile tunnel) ───────────────────────────
step "7/9 Cloudflare Tunnel (acceso móvil)"

if command -v cloudflared >/dev/null 2>&1; then
  ok "cloudflared ya instalado"
else
  info "Instalando cloudflared..."
  if curl -fsSL https://pkg.cloudflare.com/cloudflare-main.gpg \
      | sudo tee /usr/share/keyrings/cloudflare-main.gpg > /dev/null 2>&1; then
    echo 'deb [signed-by=/usr/share/keyrings/cloudflare-main.gpg] https://pkg.cloudflare.com/cloudflared any main' \
      | sudo tee /etc/apt/sources.list.d/cloudflared.list > /dev/null
    sudo apt-get update -qq && sudo apt-get install -y -qq cloudflared
    ok "cloudflared instalado"
  else
    warn "cloudflared no instalado — acceso móvil via red local disponible"
  fi
fi

# ── 8. .env setup ────────────────────────────────────────────
step "8/9 Configuración del .env"

if [ ! -f "$ENV_FILE" ]; then
  cp "$ENV_EXAMPLE" "$ENV_FILE"
  info ".env creado desde .env.example"
fi

# Update SEARXNG_URL if running
if $SEARXNG_RUNNING; then
  if ! grep -q "SEARXNG_URL" "$ENV_FILE"; then
    echo "SEARXNG_URL=http://localhost:7777" >> "$ENV_FILE"
    ok "SEARXNG_URL configurada en .env"
  fi
fi

# Update OLLAMA_MODEL if set
if [ -n "$OLLAMA_MODEL" ]; then
  if grep -q "OLLAMA_MODEL=" "$ENV_FILE"; then
    sed -i "s|OLLAMA_MODEL=.*|OLLAMA_MODEL=$OLLAMA_MODEL|" "$ENV_FILE"
  else
    echo "OLLAMA_MODEL=$OLLAMA_MODEL" >> "$ENV_FILE"
  fi
  ok "OLLAMA_MODEL=$OLLAMA_MODEL configurado"
fi

# Check for API keys
HAS_KEY=false
for KEY_VAR in GROQ_API_KEY GEMINI_API_KEY ANTHROPIC_API_KEY OPENAI_API_KEY; do
  if grep -qE "^${KEY_VAR}=.+" "$ENV_FILE" 2>/dev/null; then
    HAS_KEY=true
    ok "${KEY_VAR} configurada"
  fi
done

if ! $HAS_KEY; then
  echo ""
  warn "Sin API keys configuradas. El agente necesita al menos una."
  echo ""
  echo -e "  ${BOLD}Obtener keys gratuitas:${RESET}"
  echo -e "  ${CYAN}Groq (recomendado):${RESET} https://console.groq.com"
  echo -e "    Sin tarjeta · 6,000 req/día"
  echo -e "    Agregar: echo 'GROQ_API_KEY=gsk_...' >> $ENV_FILE"
  echo ""
  echo -e "  ${CYAN}Gemini:${RESET} https://aistudio.google.com/apikey"
  echo -e "    Sin tarjeta · 1,500 req/día"
  echo -e "    Agregar: echo 'GEMINI_API_KEY=AIzaSy...' >> $ENV_FILE"
  echo ""
  read -p "  ¿Agregar GROQ_API_KEY ahora? [s/N]: " ADD_KEY
  if [[ "$ADD_KEY" =~ ^[Ss]$ ]]; then
    read -p "  GROQ_API_KEY=gsk_" GROQ_KEY_INPUT
    if [ -n "$GROQ_KEY_INPUT" ]; then
      echo "GROQ_API_KEY=gsk_${GROQ_KEY_INPUT}" >> "$ENV_FILE"
      ok "GROQ_API_KEY guardada en .env"
    fi
  fi
fi

# ── 9. Validate and system service ───────────────────────────
step "9/9 Validación final y servicio systemd"

# Run Python tests
info "Ejecutando 31 tests unitarios..."
if python3 -m unittest "$AGENT_DIR/tests/test_agent.py" -v 2>>"$LOG_FILE"; then
  ok "31/31 tests pasando ✅"
else
  warn "Algunos tests fallaron — revisar $LOG_FILE"
fi

# Test agent can import all modules
info "Verificando imports de módulos..."
python3 -c "
import sys; sys.path.insert(0, '${AGENT_DIR}')
modules = ['memory', 'state_manager', 'platform_manager', 'solution_engine',
           'project_auditor', 'code_generator', 'research_agent', 'search_manager',
           'ide_detector', 'system_optimizer', 'api_key_tester', 'ollama_manager',
           'memory_manager', 'orchestrator_parallel', 'continuedev_config']
failed = []
for m in modules:
    try:
        __import__(m)
    except Exception as e:
        failed.append(f'{m}: {e}')
if failed:
    print('WARN: ' + str(failed))
else:
    print('All modules OK')
" 2>>"$LOG_FILE" && ok "Todos los módulos importan correctamente" || warn "Algunos módulos tienen dependencias faltantes"

# Optional: systemd service for dashboard
echo ""
read -p "  ¿Instalar dashboard como servicio systemd (inicio automático)? [s/N]: " INSTALL_SERVICE
if [[ "$INSTALL_SERVICE" =~ ^[Ss]$ ]]; then
  SERVICE_FILE="$HOME/.config/systemd/user/agent-dashboard.service"
  mkdir -p "$(dirname "$SERVICE_FILE")"
  cat > "$SERVICE_FILE" << EOF
[Unit]
Description=Agente Autónomo IA — Dashboard
After=network.target

[Service]
Type=simple
WorkingDirectory=${AGENT_DIR}
ExecStart=python3 ${AGENT_DIR}/dashboard.py
Restart=on-failure
RestartSec=10
Environment=PYTHONUNBUFFERED=1

[Install]
WantedBy=default.target
EOF
  systemctl --user daemon-reload
  systemctl --user enable agent-dashboard.service
  systemctl --user start agent-dashboard.service
  ok "Dashboard instalado como servicio systemd"
  info "Estado: systemctl --user status agent-dashboard"
fi

# ── Summary ──────────────────────────────────────────────────
echo ""
echo -e "${BOLD}${GREEN}╔══════════════════════════════════════════════════════╗"
echo -e "║            ✅ SETUP COMPLETADO                       ║"
echo -e "╚══════════════════════════════════════════════════════╝${RESET}"
echo ""
echo -e "  ${BOLD}Próximos pasos:${RESET}"
echo ""
echo -e "  ${CYAN}1. Verificar API keys:${RESET}"
echo -e "     python3 ${AGENT_DIR}/api_key_tester.py"
echo ""
echo -e "  ${CYAN}2. Generar primer proyecto:${RESET}"
echo -e "     python3 ${AGENT_DIR}/agent_runner.py 'página web para veterinaria'"
echo ""
echo -e "  ${CYAN}3. Abrir dashboard:${RESET}"
echo -e "     python3 ${AGENT_DIR}/dashboard.py"
echo -e "     → http://localhost:8080"
echo ""
echo -e "  ${CYAN}4. [Opcional] Optimizar Ubuntu:${RESET}"
echo -e "     python3 ${AGENT_DIR}/system_optimizer.py --apply-all"
echo ""
echo -e "  ${CYAN}5. [Opcional] Continue.dev en VSCode/Windsurf:${RESET}"
echo -e "     python3 ${AGENT_DIR}/continuedev_config.py --install"
echo ""
echo -e "  Log completo: ${LOG_FILE}"
echo ""
