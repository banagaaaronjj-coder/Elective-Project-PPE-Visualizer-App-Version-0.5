"""MySQL database access for PPE Visualizer. Configure credentials below."""
import json
import mysql.connector
from mysql.connector import Error

DB_CONFIG = {
    "host": "localhost",
    "port": 3306,
    "user": "root",
    "password": "",  # Change this if your MySQL root account has a password.
    "database": "ppe_visualizer",
    "autocommit": False,
}

DEFAULT_SETTINGS = {
    "dark": True, "lang": "English", "accent": 0, "font": 12,
    "req": {"helmet": True, "vest": True, "goggles": True, "mask": True, "gloves": True},
}

class Database:
    def __init__(self):
        self.conn = mysql.connector.connect(**DB_CONFIG)

    def _cursor(self):
        if not self.conn.is_connected():
            self.conn.reconnect(attempts=3, delay=1)
        return self.conn.cursor(dictionary=True)

    def load_users(self):
        cur = self._cursor()
        cur.execute("SELECT * FROM users ORDER BY user_id")
        rows = cur.fetchall()
        cur.close()
        users = {}
        for row in rows:
            try:
                settings = json.loads(row.get("settings_json") or "{}")
            except (TypeError, ValueError):
                settings = {}
            merged = dict(DEFAULT_SETTINGS)
            merged["req"] = dict(DEFAULT_SETTINGS["req"])
            if isinstance(settings, dict):
                merged.update({k: v for k, v in settings.items() if k != "req"})
                if isinstance(settings.get("req"), dict):
                    merged["req"].update(settings["req"])
            username = row["username"]
            users[username] = {
                "pw": row["password_hash"], "salt": row["password_salt"],
                "id": row["id_no"], "name": row["fullname"],
                "branch": row["branch"] or "Main", "age": row["age"] or "",
                "address": row["address"] or "", "gender": row["gender"] or "Other",
                "birthdate": str(row["birthdate"] or ""), "contact": row["contact"] or "",
                "email": row["email"] or "", "set": merged,
                "db_id": row["user_id"],
            }
        return users

    def add_user(self, username, user):
        cur = self._cursor()
        cur.execute("""INSERT INTO users
            (username, password_hash, password_salt, id_no, fullname, branch, age,
             address, gender, birthdate, contact, email, role, settings_json)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'User',%s)""",
            (username, user["pw"], user["salt"], user["id"], user["name"],
             user["branch"], user["age"] or None, user["address"] or None,
             user["gender"], user["birthdate"] or None, user["contact"] or None,
             user["email"] or None, json.dumps(user["set"])))
        user_id = cur.lastrowid
        theme = "Dark" if user["set"].get("dark", True) else "Light"
        cur.execute("INSERT INTO settings (user_id, camera_index, theme, notifications) VALUES (%s,0,%s,TRUE)",
                    (user_id, theme))
        self.conn.commit()
        user["db_id"] = user_id
        cur.close()

    def update_user(self, username, user):
        cur = self._cursor()
        cur.execute("""UPDATE users SET fullname=%s, branch=%s, age=%s, address=%s,
            gender=%s, birthdate=%s, contact=%s, email=%s, settings_json=%s
            WHERE username=%s""",
            (user["name"], user["branch"], user["age"] or None,
             user["address"] or None, user["gender"], user["birthdate"] or None,
             user["contact"] or None, user["email"] or None,
             json.dumps(user["set"]), username))
        theme = "Dark" if user["set"].get("dark", True) else "Light"
        cur.execute("""INSERT INTO settings (user_id, camera_index, theme, notifications)
            SELECT user_id, 0, %s, TRUE FROM users WHERE username=%s
            ON DUPLICATE KEY UPDATE theme=VALUES(theme)""", (theme, username))
        self.conn.commit()
        cur.close()

    def add_scan(self, username, result, image_path, scanned_at):
        user = self._get_user_id(username)
        found = result["found"]
        detected = sum(1 for value in found.values() if value)
        cur = self._cursor()
        try:
            cur.execute("""INSERT INTO ppe_records
                (user_id, scan_date, verdict, total_detected, total_required,
                 missing_items, image_path)
                VALUES (%s,%s,%s,%s,5,%s,%s)""",
                (user, scanned_at, result["status"], detected,
                 json.dumps(result.get("missing", [])), image_path))
            scan_id = cur.lastrowid
            cur.execute("""INSERT INTO ppe_details
                (scan_id, helmet, vest, goggles, mask, gloves)
                VALUES (%s,%s,%s,%s,%s,%s)""",
                (scan_id, bool(found.get("helmet")), bool(found.get("vest")),
                 bool(found.get("goggles")), bool(found.get("mask")),
                 bool(found.get("gloves"))))
            cur.execute("""INSERT INTO attendance (user_id, attendance_date, time_in, status)
                VALUES (%s,%s,%s,'Present')
                ON DUPLICATE KEY UPDATE time_in=COALESCE(time_in, VALUES(time_in))""",
                (user, scanned_at.date(), scanned_at.time().replace(microsecond=0)))
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise
        finally:
            cur.close()

    def _get_user_id(self, username):
        cur = self._cursor()
        cur.execute("SELECT user_id FROM users WHERE username=%s", (username,))
        row = cur.fetchone()
        cur.close()
        if not row:
            raise ValueError("User account no longer exists")
        return row["user_id"]

    def load_records(self):
        cur = self._cursor()
        cur.execute("""SELECT p.scan_id, u.user_id, u.id_no, u.fullname, u.branch, u.gender,
            p.scan_date, p.verdict, p.missing_items, p.image_path
            FROM ppe_records p JOIN users u ON u.user_id=p.user_id
            ORDER BY p.scan_date DESC, p.scan_id DESC""")
        rows = cur.fetchall()
        cur.close()
        out = []
        for row in rows:
            try:
                missing = json.loads(row["missing_items"] or "[]")
            except (TypeError, ValueError):
                missing = []
            stamp = row["scan_date"]
            out.append({"id": row["id_no"], "name": row["fullname"],
                "branch": row["branch"] or "Main", "gender": row["gender"] or "Other",
                "date": stamp.date().isoformat(), "time": stamp.strftime("%I:%M %p"),
                "status": row["verdict"], "missing": missing, "image": row["image_path"] or "",
                "scan_id": row["scan_id"], "user_id": row.get("user_id")})
        return out

    def delete_record(self, scan_id):
        """Delete one scan (its detail rows cascade via FK) so a wrong entry can be removed."""
        cur = self._cursor()
        try:
            cur.execute("DELETE FROM ppe_records WHERE scan_id=%s", (scan_id,))
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise
        finally:
            cur.close()

    def close(self):
        if self.conn and self.conn.is_connected():
            self.conn.close()
