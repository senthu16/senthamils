"""Promote a user to admin: python make_admin.py <user_id>"""
import sqlite3
import sys
from pathlib import Path

db_path = Path(__file__).resolve().parent / "notifications.db"
if not db_path.is_file():
    print(f"Database not found at {db_path}", file=sys.stderr)
    sys.exit(1)

user_id = int(sys.argv[1]) if len(sys.argv) > 1 else int(input("User id: ").strip())

conn = sqlite3.connect(db_path)
conn.execute("UPDATE users SET role = 'admin' WHERE id = ?", (user_id,))
conn.commit()
rows = conn.execute("SELECT id, email, role FROM users ORDER BY id").fetchall()
conn.close()
print("users:", rows)
print("done: id", user_id, "is admin")
