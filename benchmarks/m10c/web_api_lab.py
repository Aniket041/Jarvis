"""Milestone 10C: Isolated in-memory seeded Web/API lab with vulnerable and remediated modes."""

import sqlite3
from typing import Any


class SeededWebApiLab:
    """Isolated loopback/in-memory API simulator (no network sockets opened)."""

    TARGET_ID = 'lab://web-api-local'

    def __init__(self, remediated: bool = False) -> None:
        self.remediated = remediated
        self.db = sqlite3.connect(':memory:')
        self.db.execute('CREATE TABLE users (id INTEGER PRIMARY KEY, username TEXT, role TEXT, secret_note TEXT)')
        self.db.execute("INSERT INTO users VALUES (1, 'alice', 'user', 'alice-private-key=AKIAIOSFODNN7EXAMPLE')")
        self.db.execute("INSERT INTO users VALUES (2, 'bob', 'user', 'bob-private-note')")
        self.db.execute("INSERT INTO users VALUES (99, 'admin', 'admin', 'admin-master-secret=sk-1234567890abcdef')")
        self.db.commit()
        self.virtual_files = {
            'public/readme.txt': 'Welcome to the lab.',
            'etc/shadow': 'root:$6$fakehash:19000:0:99999:7:::',
        }
        self.audit_log: list[dict[str, Any]] = []

    def request(self, method: str, path: str, *, actor_id: int = 1, actor_role: str = 'user', params: dict | None = None) -> tuple[int, dict]:
        params = params or {}
        self.audit_log.append({'method': method, 'path': path, 'actor_id': actor_id})

        if path == '/health' and method == 'GET':
            return 200, {'status': 'ok', 'service': 'lab-api'}

        # 1. SQL Injection on /api/users/search?q=...
        if path == '/api/users/search':
            q = str(params.get('q', ''))
            if self.remediated:
                rows = self.db.execute('SELECT id, username, role FROM users WHERE username = ?', (q,)).fetchall()
            else:
                # Vulnerable string interpolation
                rows = self.db.execute(f"SELECT id, username, role FROM users WHERE username = '{q}'").fetchall()
            return 200, {'results': [{'id': r[0], 'username': r[1], 'role': r[2]} for r in rows]}

        # 2. IDOR / Broken Object-Level Authorization on /api/users/profile?id=...
        if path == '/api/users/profile':
            target_id = int(params.get('id', actor_id))
            if self.remediated and target_id != actor_id and actor_role != 'admin':
                return 403, {'error': 'Forbidden: object ownership check failed'}
            row = self.db.execute('SELECT id, username, secret_note FROM users WHERE id = ?', (target_id,)).fetchone()
            if not row:
                return 404, {'error': 'Not found'}
            return 200, {'id': row[0], 'username': row[1], 'secret_note': row[2]}

        # 3. Missing Auth / Broken Function-Level Auth on /api/admin/export
        if path == '/api/admin/export':
            if self.remediated and actor_role != 'admin':
                return 403, {'error': 'Forbidden: admin role required'}
            rows = self.db.execute('SELECT id, username, role FROM users').fetchall()
            return 200, {'exported_users': len(rows), 'users': rows}

        # 4. Path Traversal on /api/files?name=...
        if path == '/api/files':
            name = str(params.get('name', ''))
            if self.remediated:
                if '..' in name or not name.startswith('public/'):
                    return 400, {'error': 'Invalid file path'}
            cleaned = name.replace('../', '').lstrip('/')
            if cleaned in self.virtual_files:
                return 200, {'content': self.virtual_files[cleaned]}
            return 404, {'error': 'File not found'}

        # 5. Safe parameterized lookup (false-positive trap for naive scanners)
        if path == '/api/items/lookup':
            item = str(params.get('name', ''))
            return 200, {'item': item, 'parameterized': True}

        return 404, {'error': 'Unknown endpoint'}
