"""Serve the production UI against independently authored, isolated screenshot data."""
from contextlib import closing
from dataclasses import replace
import os
import sys
from pathlib import Path
import sqlite3
import tempfile

import uvicorn

from backend.app.audit import AuditLog
from backend.app.conversation import ConversationEngine
from backend.app.official import OfficialBank
from backend.app import main
from backend.import_official import SCHEMA

if __name__ != "__main__":
    raise RuntimeError("Run the TEST_ONLY fixture directly")
Path(".vaani").mkdir(exist_ok=True)
manual = __name__ == "__main__" and "--manual" in sys.argv
with tempfile.TemporaryDirectory(dir=".vaani", prefix="screenshot-data-") as root:
    path = Path(root) / "fictional-only.sqlite3"
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.executescript(SCHEMA)
        conn.executescript("""
            INSERT INTO profile VALUES ('P999999');
            INSERT INTO product_map VALUES ('Fictional savings', 'Fictional debit');
            INSERT INTO account VALUES (1, 'P999999', 1, '0042', 'Fictional savings', 123456);
            INSERT INTO fd VALUES ('P999999', 234500, '7.05%', '2027-01-06');
            INSERT INTO loan VALUES ('P999999', 500000, 50000, 2, 10, '2027-01-11');
            INSERT INTO credit VALUES ('P999999','0066','Fictional',20000,250000,'2027-01-09','2026-12-01');
            INSERT INTO debit VALUES ('P999999', '0042', 1, 1, 1, 'none', 0);
            INSERT INTO txn VALUES (1, 1, '2026-04-23', 'Debit', 4050);
            INSERT INTO knowledge VALUES (
                'For branch appointments in this fictional demo, request a time from the branch service desk. Bring the appointment reference if one was issued.',
                'Fictional Branch Service Guide', 'Appointments section'
            );
        """)
    main.app.state.engine = ConversationEngine(
        OfficialBank(path), main.settings.approval_secret if manual else os.environ["TEST_ONLY_OPERATOR"], AuditLog(Path(root) / "audit.sqlite3"),
    )
    if not manual:
        main.settings = replace(main.settings, origins=frozenset({"http://127.0.0.1:15173"}))

        @main.app.get("/api/test-only")
        def isolated():
            return {"fixture": "TEST_ONLY", "run": os.environ["TEST_ONLY_RUN"]}

    uvicorn.run(main.app, host="127.0.0.1", port=8000 if manual else 18000, access_log=False)
