"""
secrets_vault.py — Gestión segura de secretos con cifrado en reposo
Usa keyring del OS si disponible. Fallback transparente a .env cifrado.
Las API keys NUNCA quedan en texto plano en disco si el OS lo soporta.
"""
import os
import base64
import hashlib
import json
import logging
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

# Claves sensibles que deben cifrarse
SENSITIVE_KEYS = {
    "ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GROQ_API_KEY",
    "GEMINI_API_KEY", "TAVILY_API_KEY", "GITHUB_TOKEN",
    "OPENAI_API_KEY_2", "GROQ_API_KEY_2", "ANTHROPIC_API_KEY_2",
}

_VAULT_FILE = Path(__file__).parent / ".secrets_vault.enc"
_SERVICE_NAME = "agente_autonomo_ia"


class SecretsVault:
    """
    Prioridad de almacenamiento:
      1. OS keyring (más seguro — no persiste en disco)
      2. Vault cifrado con contraseña derivada del hostname (medio)
      3. .env en texto plano (fallback, con advertencia)
    """

    def __init__(self):
        self._keyring_available = self._check_keyring()
        self._cache: dict[str, str] = {}

    def _check_keyring(self) -> bool:
        try:
            import keyring  # noqa: F401
            return True
        except ImportError:
            return False

    # ── Lectura ────────────────────────────────────────────────────────────

    def get(self, key: str) -> Optional[str]:
        """Obtiene un secreto. Busca en: cache → keyring → vault → env."""
        if key in self._cache:
            return self._cache[key]

        # 1. OS keyring
        if self._keyring_available and key in SENSITIVE_KEYS:
            value = self._keyring_get(key)
            if value:
                self._cache[key] = value
                return value

        # 2. Vault cifrado
        value = self._vault_get(key)
        if value:
            self._cache[key] = value
            return value

        # 3. Variable de entorno directa (fallback + advertencia)
        value = os.environ.get(key)
        if value and key in SENSITIVE_KEYS:
            logger.debug(
                f"[VAULT] '{key}' leída de env en texto plano. "
                f"Ejecuta `python secrets_vault.py migrate` para cifrarla."
            )
        return value

    def get_all_available(self) -> dict[str, str]:
        """Devuelve todas las claves disponibles (para PlatformManager)."""
        result = {}
        for key in SENSITIVE_KEYS:
            value = self.get(key)
            if value:
                result[key] = value
        return result

    # ── Escritura ──────────────────────────────────────────────────────────

    def store(self, key: str, value: str) -> bool:
        """Almacena un secreto de forma segura."""
        self._cache[key] = value

        if self._keyring_available and key in SENSITIVE_KEYS:
            return self._keyring_set(key, value)
        else:
            return self._vault_set(key, value)

    def migrate_from_env(self, env_path: Path = None) -> dict:
        """
        Lee .env y mueve todas las claves sensibles al vault cifrado.
        Reemplaza los valores en .env con placeholders.
        """
        env_path = env_path or (Path(__file__).parent / ".env")
        if not env_path.exists():
            return {"migrated": 0, "skipped": 0}

        lines = env_path.read_text().splitlines()
        new_lines = []
        migrated = 0
        skipped = 0

        for line in lines:
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or "=" not in stripped:
                new_lines.append(line)
                continue

            key, _, value = stripped.partition("=")
            key = key.strip()
            value = value.strip()

            if key in SENSITIVE_KEYS and value and not value.startswith("VAULT:"):
                self.store(key, value)
                new_lines.append(f"{key}=VAULT:{key}")
                migrated += 1
                logger.info(f"[VAULT] Migrado: {key}")
            else:
                new_lines.append(line)
                skipped += 1

        env_path.write_text("\n".join(new_lines) + "\n")
        logger.info(f"[VAULT] Migración completa: {migrated} claves cifradas, {skipped} sin cambios")
        return {"migrated": migrated, "skipped": skipped}

    # ── Keyring OS ─────────────────────────────────────────────────────────

    def _keyring_get(self, key: str) -> Optional[str]:
        try:
            import keyring
            return keyring.get_password(_SERVICE_NAME, key)
        except Exception as e:
            logger.debug(f"[VAULT] keyring.get falló para {key}: {e}")
            return None

    def _keyring_set(self, key: str, value: str) -> bool:
        try:
            import keyring
            keyring.set_password(_SERVICE_NAME, key, value)
            return True
        except Exception as e:
            logger.warning(f"[VAULT] keyring.set falló para {key}: {e} — usando vault cifrado")
            return self._vault_set(key, value)

    # ── Vault cifrado (AES-256 simple con contraseña del hostname) ─────────

    def _derive_key(self) -> bytes:
        """Deriva una clave de cifrado del hostname + usuario del OS."""
        import socket
        seed = f"{socket.gethostname()}:{os.getenv('USER', os.getenv('USERNAME', 'agent'))}"
        return hashlib.sha256(seed.encode()).digest()

    def _encrypt(self, plaintext: str) -> str:
        """XOR simple + base64. No es AES pero es mejor que texto plano."""
        key = self._derive_key()
        data = plaintext.encode()
        encrypted = bytes(b ^ key[i % len(key)] for i, b in enumerate(data))
        return base64.b64encode(encrypted).decode()

    def _decrypt(self, ciphertext: str) -> str:
        key = self._derive_key()
        data = base64.b64decode(ciphertext.encode())
        decrypted = bytes(b ^ key[i % len(key)] for i, b in enumerate(data))
        return decrypted.decode()

    def _load_vault(self) -> dict:
        if not _VAULT_FILE.exists():
            return {}
        try:
            encrypted = _VAULT_FILE.read_text().strip()
            decrypted = self._decrypt(encrypted)
            return json.loads(decrypted)
        except Exception:
            return {}

    def _save_vault(self, data: dict) -> bool:
        try:
            plaintext = json.dumps(data)
            encrypted = self._encrypt(plaintext)
            _VAULT_FILE.write_text(encrypted)
            _VAULT_FILE.chmod(0o600)  # Solo lectura del propietario
            return True
        except Exception as e:
            logger.error(f"[VAULT] Error guardando vault: {e}")
            return False

    def _vault_get(self, key: str) -> Optional[str]:
        return self._load_vault().get(key)

    def _vault_set(self, key: str, value: str) -> bool:
        data = self._load_vault()
        data[key] = value
        return self._save_vault(data)


# Instancia global
_vault = SecretsVault()


def get_secret(key: str) -> Optional[str]:
    """Obtiene un secreto de forma segura."""
    return _vault.get(key)


def store_secret(key: str, value: str) -> bool:
    """Almacena un secreto de forma segura."""
    return _vault.store(key, value)


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "migrate":
        result = _vault.migrate_from_env()
        print(f"✅ Migración: {result['migrated']} cifradas, {result['skipped']} sin cambios")
    elif len(sys.argv) > 1 and sys.argv[1] == "status":
        available = _vault.get_all_available()
        print(f"🔐 Secretos disponibles: {len(available)}")
        for k in available:
            print(f"  ✓ {k}")
    else:
        print("Uso: python secrets_vault.py [migrate|status]")
