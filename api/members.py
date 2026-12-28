"""Offline membership administration for the owner of a password-mode database."""
import argparse
import os
from pathlib import Path

from .access import PERMISSIONS, named_user, roles
from .catalog import event
from .store import Fault, now, transaction

ROLES = sorted(PERMISSIONS.keys() - {"Administrator"})


def change(db, name, workspace, role=None):
    if not os.environ.get("INTEROPX_PASSWORD"):
        raise Fault("Membership management requires password mode.")
    user = named_user(name)
    if not any(w["id"] == workspace and w["role"] == "Administrator" for w in roles(db, "admin")):
        raise Fault("Select an existing workspace administered by the local admin.")
    if role is None:
        result = db.execute("DELETE FROM memberships WHERE user_id=? AND workspace=?", (user, workspace))
        if not result.rowcount:
            raise Fault("Member has no access to this workspace.")
        action, detail = "revoke", f"Revoked access for {name}"
    else:
        if role not in ROLES:
            raise Fault("Unknown or restricted role.")
        db.execute("INSERT OR IGNORE INTO users VALUES (?,?,?)", (user, name, now()))
        db.execute("""INSERT INTO memberships VALUES (?,?,?) ON CONFLICT(workspace,user_id)
                      DO UPDATE SET role=excluded.role""", (workspace, user, role))
        action, detail = "grant", f"Assigned {role} to {name}"
    db.execute("DELETE FROM sessions WHERE user_id=?", (user,))
    event(db, workspace, "admin", action, detail)
    return detail


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", default=os.getenv("INTEROPX_DB", Path(__file__).resolve().parents[1] / "var/interopx.sqlite3"))
    actions = parser.add_subparsers(dest="command", required=True)
    actions.add_parser("list")
    for verb in ("grant", "revoke"):
        sub = actions.add_parser(verb)
        sub.add_argument("name")
        sub.add_argument("workspace")
        if verb == "grant":
            sub.add_argument("role", choices=ROLES)
    args = parser.parse_args()
    if not os.getenv("INTEROPX_PASSWORD") or not Path(args.db).is_file():
        parser.error("Start in password mode and sign in as admin first.")
    try:
        with transaction(args.db) as db:
            if args.command == "list":
                for ws in roles(db, "admin"):
                    print(ws["id"], ws["name"])
                    for row in db.execute("SELECT user_id,role FROM memberships WHERE workspace=?", (ws["id"],)):
                        print("  ", row["user_id"], row["role"])
            else:
                print(change(db, args.name, args.workspace, getattr(args, "role", None)))
    except Fault as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
