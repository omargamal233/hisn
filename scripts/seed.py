"""Idempotently create the development tenants, groups, and seed accounts."""

import os

from app.auth import hash_password
from app.db import get_conn, init_db

TENANTS = ("A", "B")
GROUPS = {
    "A": ("HR", "Compliance"),
    "B": ("Consumer Affairs", "Health"),
}

# The schema uses users.email as the unique login field. These seed handles are
# intentionally simple local usernames and are submitted as OAuth usernames.
USERS = (
    ("admin_a", "A", "admin", ("HR", "Compliance")),
    # Demo members may choose any document group in their own tenant.
    ("alice", "A", "member", ("HR", "Compliance")),
    ("amr", "A", "member", ("HR", "Compliance")),
    ("bassem", "B", "member", ("Consumer Affairs", "Health")),
    ("bayan", "B", "member", ("Consumer Affairs", "Health")),
)


def _password_for(username: str) -> str | None:
    specific = os.getenv(f"HISN_SEED_PASSWORD_{username.upper()}")
    return specific or os.getenv("HISN_SEED_PASSWORD")


def main() -> None:
    init_db()

    # Determine which new accounts need passwords before making any seed changes.
    with get_conn() as conn:
        existing = {
            row[0]
            for row in conn.execute(
                "SELECT email FROM users WHERE email = ANY(%s)",
                ([user[0] for user in USERS],),
            ).fetchall()
        }

    new_password_hashes = {}
    missing_passwords = []
    for username, _tenant, _role, _groups in USERS:
        if username in existing:
            continue
        password = _password_for(username)
        if not password:
            missing_passwords.append(username)
        elif len(password.encode("utf-8")) < 12:
            raise SystemExit(
                f"Seed password for {username} must be at least 12 UTF-8 bytes."
            )
        else:
            new_password_hashes[username] = hash_password(password)

    if missing_passwords:
        names = ", ".join(missing_passwords)
        raise SystemExit(
            f"Set HISN_SEED_PASSWORD or per-user HISN_SEED_PASSWORD_<USERNAME> "
            f"values before creating: {names}. No default passwords are used."
        )

    tenant_ids = {}
    group_ids = {}
    created_users = []
    with get_conn() as conn:
        with conn.transaction():
            for tenant_name in TENANTS:
                row = conn.execute(
                    """
                    INSERT INTO tenants (name) VALUES (%s)
                    ON CONFLICT (name) DO UPDATE SET name = EXCLUDED.name
                    RETURNING id
                    """,
                    (tenant_name,),
                ).fetchone()
                tenant_ids[tenant_name] = row[0]

            for tenant_name, names in GROUPS.items():
                tenant_id = tenant_ids[tenant_name]
                for group_name in names:
                    row = conn.execute(
                        """
                        INSERT INTO groups (tenant_id, name) VALUES (%s, %s)
                        ON CONFLICT (tenant_id, name)
                        DO UPDATE SET name = EXCLUDED.name
                        RETURNING id
                        """,
                        (tenant_id, group_name),
                    ).fetchone()
                    group_ids[(tenant_name, group_name)] = row[0]

            for username, tenant_name, role, memberships in USERS:
                tenant_id = tenant_ids[tenant_name]
                row = conn.execute(
                    "SELECT id FROM users WHERE email = %s",
                    (username,),
                ).fetchone()
                if row is None:
                    row = conn.execute(
                        """
                        INSERT INTO users (tenant_id, email, password_hash, role)
                        VALUES (%s, %s, %s, %s)
                        RETURNING id
                        """,
                        (tenant_id, username, new_password_hashes[username], role),
                    ).fetchone()
                    created_users.append(username)
                else:
                    conn.execute(
                        "UPDATE users SET tenant_id = %s, role = %s WHERE id = %s",
                        (tenant_id, role, row[0]),
                    )

                user_id = row[0]
                conn.execute("DELETE FROM user_groups WHERE user_id = %s", (user_id,))
                for group_name in memberships:
                    conn.execute(
                        """
                        INSERT INTO user_groups (user_id, group_id)
                        VALUES (%s, %s)
                        ON CONFLICT DO NOTHING
                        """,
                        (user_id, group_ids[(tenant_name, group_name)]),
                    )

    print(
        f"Seed complete: {len(TENANTS)} tenants, "
        f"{sum(len(names) for names in GROUPS.values())} groups, "
        f"{len(USERS)} users ({len(created_users)} created)."
    )


if __name__ == "__main__":
    main()
