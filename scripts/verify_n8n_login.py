"""n8n girişinin .env'deki parolayla çalıştığını doğrular.

Sızıntı döndürme sonrası kontrol için kullanılır:

    python scripts/verify_n8n_login.py

Çıkış kodu 0 → giriş başarılı, 1 → başarısız.

Not: n8n girişinde 1 dakikada 5 deneme sınırı var (keyedRateLimiter).
Bu betik tek deneme yapar; art arda çalıştırmayın.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

N8N_URL = os.getenv("N8N_URL", "http://127.0.0.1:5678")
N8N_EMAIL = os.getenv("N8N_EMAIL", "admin@local.dev")


def main() -> int:
    from dotenv import dotenv_values

    env_path = ROOT / ".env"
    if not env_path.exists():
        print(f"HATA: {env_path} bulunamadi", file=sys.stderr)
        return 1

    password = dotenv_values(env_path).get("N8N_PASSWORD", "")
    if not password:
        print("HATA: .env icinde N8N_PASSWORD yok", file=sys.stderr)
        return 1

    payload = json.dumps(
        {"emailOrLdapLoginId": N8N_EMAIL, "password": password}
    ).encode()
    request = urllib.request.Request(
        f"{N8N_URL}/rest/login",
        data=payload,
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            body = json.load(response)
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:200]
        print(f"BASARISIZ: HTTP {exc.code} - {detail}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"BASARISIZ: baglanti hatasi - {exc}", file=sys.stderr)
        return 1

    if not body.get("data"):
        print("BASARISIZ: yanitta kullanici yok", file=sys.stderr)
        return 1

    print(f"BASARILI: {N8N_EMAIL} ile n8n giris dogrulandi")
    return 0


if __name__ == "__main__":
    sys.exit(main())
