"""Generate development RSA keys for JWT signing into ``secrets/dev/``.

Run automatically by ``scripts/bootstrap.ps1``. Never commit the output.
"""

from __future__ import annotations

import sys
from pathlib import Path

from aerotrace_shared.security import generate_rsa_key_pair


def main() -> int:
    target = Path("secrets") / "dev"
    target.mkdir(parents=True, exist_ok=True)
    private_path = target / "jwt_private.pem"
    public_path = target / "jwt_public.pem"

    if private_path.exists() and public_path.exists():
        print(f"Development keys already present at {target}; leaving them untouched.")
        return 0

    private_pem, public_pem = generate_rsa_key_pair()
    private_path.write_bytes(private_pem)
    public_path.write_bytes(public_pem)
    print(f"Wrote development RSA keys to {target} (git-ignored).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
