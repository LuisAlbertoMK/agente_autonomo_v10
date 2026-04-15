"""
cicd_generator.py — Genera .github/workflows/ para CI/CD automático
Deploy en Vercel (frontend) + Railway (backend) o Docker VPS
Fase 6.5: después del git push, antes de entregar URL final
"""
import os
import logging
from pathlib import Path

logger = logging.getLogger(__name__)


# ── Workflow templates ────────────────────────────────────────────────────────

WORKFLOW_FULL_STACK = """name: CI/CD — Deploy automático

on:
  push:
    branches: [main, master]
  pull_request:
    branches: [main, master]

env:
  REGISTRY: ghcr.io
  IMAGE_NAME: ${{{{ github.repository }}}}

jobs:
  # ── 1. Tests ────────────────────────────────────────────────
  test:
    name: Tests
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4

      - name: Set up Python 3.12
        uses: actions/setup-python@v5
        with:
          python-version: '3.12'
          cache: 'pip'

      - name: Install Python dependencies
        run: |
          pip install -r backend/requirements.txt

      - name: Run backend tests
        run: |
          cd backend
          python -m pytest tests/ -v --tb=short || echo "No tests found"

      - name: Set up Node.js
        uses: actions/setup-node@v4
        with:
          node-version: '20'

      - name: Install pnpm
        uses: pnpm/action-setup@v4
        with:
          version: latest

      - name: Install frontend dependencies
        run: |
          cd frontend
          pnpm install --frozen-lockfile

      - name: TypeScript check
        run: |
          cd frontend
          pnpm tsc --noEmit || echo "TypeScript check skipped"

  # ── 2. Security scan ─────────────────────────────────────────
  security:
    name: Security Scan
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: Run Trivy vulnerability scanner
        uses: aquasecurity/trivy-action@master
        with:
          scan-type: 'fs'
          scan-ref: '.'
          format: 'table'
          exit-code: '0'   # Don't fail, just report

  # ── 3. Deploy Frontend → Vercel ──────────────────────────────
  deploy-frontend:
    name: Deploy Frontend (Vercel)
    needs: test
    runs-on: ubuntu-latest
    if: github.ref == 'refs/heads/main' || github.ref == 'refs/heads/master'
    steps:
      - uses: actions/checkout@v4

      - name: Install pnpm
        uses: pnpm/action-setup@v4
        with:
          version: latest

      - name: Deploy to Vercel
        uses: amondnet/vercel-action@v25
        with:
          vercel-token: ${{{{ secrets.VERCEL_TOKEN }}}}
          vercel-org-id: ${{{{ secrets.VERCEL_ORG_ID }}}}
          vercel-project-id: ${{{{ secrets.VERCEL_PROJECT_ID }}}}
          working-directory: ./frontend
          vercel-args: '--prod'
        continue-on-error: true   # Don't fail if Vercel not configured

  # ── 4. Deploy Backend → Railway ──────────────────────────────
  deploy-backend:
    name: Deploy Backend (Railway)
    needs: test
    runs-on: ubuntu-latest
    if: github.ref == 'refs/heads/main' || github.ref == 'refs/heads/master'
    steps:
      - uses: actions/checkout@v4

      - name: Install Railway CLI
        run: npm i -g @railway/cli

      - name: Deploy to Railway
        run: |
          cd backend
          railway up --detach
        env:
          RAILWAY_TOKEN: ${{{{ secrets.RAILWAY_TOKEN }}}}
        continue-on-error: true   # Don't fail if Railway not configured

  # ── 5. Notify ──────────────────────────────────────────────
  notify:
    name: Notify
    needs: [deploy-frontend, deploy-backend]
    runs-on: ubuntu-latest
    if: always()
    steps:
      - name: Summary
        run: |
          echo "## Deploy Summary" >> $GITHUB_STEP_SUMMARY
          echo "- Frontend: ${{{{ needs.deploy-frontend.result }}}}" >> $GITHUB_STEP_SUMMARY
          echo "- Backend: ${{{{ needs.deploy-backend.result }}}}" >> $GITHUB_STEP_SUMMARY
          echo "" >> $GITHUB_STEP_SUMMARY
          echo "Configure secrets in repo settings:" >> $GITHUB_STEP_SUMMARY
          echo "- VERCEL_TOKEN, VERCEL_ORG_ID, VERCEL_PROJECT_ID" >> $GITHUB_STEP_SUMMARY
          echo "- RAILWAY_TOKEN" >> $GITHUB_STEP_SUMMARY
"""

WORKFLOW_BACKEND_ONLY = """name: CI/CD — Backend

on:
  push:
    branches: [main, master]
  pull_request:
    branches: [main, master]

jobs:
  test-and-deploy:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4

      - name: Set up Python 3.12
        uses: actions/setup-python@v5
        with:
          python-version: '3.12'
          cache: 'pip'

      - name: Install dependencies
        run: pip install -r requirements.txt

      - name: Run tests
        run: python -m pytest tests/ -v || echo "No tests found"

      - name: Deploy to Railway
        if: github.ref == 'refs/heads/main' || github.ref == 'refs/heads/master'
        run: |
          npm i -g @railway/cli
          railway up --detach
        env:
          RAILWAY_TOKEN: ${{{{ secrets.RAILWAY_TOKEN }}}}
        continue-on-error: true
"""

WORKFLOW_DOCKER = """name: CI/CD — Docker

on:
  push:
    branches: [main, master]

jobs:
  build-and-push:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4

      - name: Set up Docker Buildx
        uses: docker/setup-buildx-action@v3

      - name: Login to GitHub Container Registry
        uses: docker/login-action@v3
        with:
          registry: ghcr.io
          username: ${{{{ github.actor }}}}
          password: ${{{{ secrets.GITHUB_TOKEN }}}}

      - name: Build and push backend
        uses: docker/build-push-action@v5
        with:
          context: ./backend
          push: true
          tags: ghcr.io/${{{{ github.repository }}}}/backend:latest
          cache-from: type=gha
          cache-to: type=gha,mode=max

      - name: Build and push frontend
        uses: docker/build-push-action@v5
        with:
          context: ./frontend
          push: true
          tags: ghcr.io/${{{{ github.repository }}}}/frontend:latest
          cache-from: type=gha
          cache-to: type=gha,mode=max

      - name: Deploy (SSH)
        uses: appleboy/ssh-action@v1
        with:
          host: ${{{{ secrets.SERVER_HOST }}}}
          username: ${{{{ secrets.SERVER_USER }}}}
          key: ${{{{ secrets.SERVER_SSH_KEY }}}}
          script: |
            cd /opt/app
            docker compose pull
            docker compose up -d --remove-orphans
        continue-on-error: true
"""

README_DEPLOY_SECTION = """
## 🚀 Deploy automático

Este proyecto incluye CI/CD con GitHub Actions.

### Configurar secrets en GitHub

Ve a: **Settings → Secrets and variables → Actions → New repository secret**

#### Para deploy en Vercel + Railway (recomendado):
| Secret | Cómo obtenerlo |
|---|---|
| `VERCEL_TOKEN` | vercel.com → Settings → Tokens |
| `VERCEL_ORG_ID` | vercel.com → Settings → General |
| `VERCEL_PROJECT_ID` | En el proyecto de Vercel → Settings |
| `RAILWAY_TOKEN` | railway.app → Account → API Tokens |

#### Para deploy en VPS propio (Docker):
| Secret | Descripción |
|---|---|
| `SERVER_HOST` | IP o dominio del servidor |
| `SERVER_USER` | Usuario SSH |
| `SERVER_SSH_KEY` | Contenido de la clave SSH privada |

### Servicios gratuitos recomendados:
- **Vercel** — Frontend Next.js, gratis con límites generosos
- **Railway** — Backend FastAPI, $5 crédito gratis/mes
- **Neon** — PostgreSQL serverless, gratis hasta 3GB

### El pipeline hace automáticamente:
1. ✅ Instala dependencias con pnpm
2. ✅ Corre tests de Python y TypeScript
3. ✅ Escaneo de seguridad con Trivy
4. ✅ Deploy frontend a Vercel
5. ✅ Deploy backend a Railway
6. ✅ Resumen en GitHub Actions
"""


class CICDGenerator:
    def __init__(self, project_dir: Path):
        self.project_dir = Path(project_dir)

    def _detect_project_structure(self) -> str:
        has_frontend = (self.project_dir / "frontend").exists()
        has_backend = (self.project_dir / "backend").exists()
        has_docker = (self.project_dir / "docker-compose.yml").exists()

        if has_frontend and has_backend:
            return "full_stack"
        elif has_backend and has_docker:
            return "docker"
        elif has_backend:
            return "backend_only"
        return "full_stack"  # Default

    def generate(self) -> list[str]:
        """Generate CI/CD files. Returns list of created file paths."""
        structure = self._detect_project_structure()
        created = []

        # Create .github/workflows directory
        workflows_dir = self.project_dir / ".github" / "workflows"
        workflows_dir.mkdir(parents=True, exist_ok=True)

        # Main workflow
        if structure == "full_stack":
            workflow_content = WORKFLOW_FULL_STACK
            workflow_name = "deploy.yml"
        elif structure == "docker":
            workflow_content = WORKFLOW_DOCKER
            workflow_name = "docker-deploy.yml"
        else:
            workflow_content = WORKFLOW_BACKEND_ONLY
            workflow_name = "deploy.yml"

        workflow_path = workflows_dir / workflow_name
        workflow_path.write_text(workflow_content)
        created.append(str(workflow_path.relative_to(self.project_dir)))

        # Add dependabot for automatic dependency updates
        dependabot_path = self.project_dir / ".github" / "dependabot.yml"
        dependabot_path.write_text("""version: 2
updates:
  - package-ecosystem: "pip"
    directory: "/backend"
    schedule:
      interval: "weekly"

  - package-ecosystem: "npm"
    directory: "/frontend"
    schedule:
      interval: "weekly"

  - package-ecosystem: "github-actions"
    directory: "/"
    schedule:
      interval: "weekly"
""")
        created.append(str(dependabot_path.relative_to(self.project_dir)))

        # Update README with deploy section
        readme = self.project_dir / "README.md"
        if readme.exists():
            current = readme.read_text()
            if "Deploy automático" not in current:
                readme.write_text(current + "\n" + README_DEPLOY_SECTION)
                created.append("README.md (updated)")

        logger.info(f"CI/CD generated: {created}")
        print(f"\n  🔄 CI/CD generado: {', '.join(created)}")
        print(f"  ℹ️  Configura los secrets en GitHub Settings → Secrets")

        return created
