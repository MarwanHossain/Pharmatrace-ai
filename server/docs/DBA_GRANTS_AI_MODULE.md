# PharmaTrace AI — Least-Privilege DBA Grant Instructions (AI Module)

`pharmatrace_migrator` holds DDL/DML privileges (`ALL PRIVILEGES ON <db>.*`) without `WITH GRANT OPTION`, while `pharmatrace_app` holds `SELECT` on `<db>.*` plus explicit table-level `INSERT` / `UPDATE` grants provisioned by a DBA.

Before using AI assessment persistence in development or test environments, a privileged DBA must grant `INSERT` on `ai_risk_assessments` (note: `UPDATE` and `DELETE` must **not** be granted, and are also blocked by Migration 030 triggers):

```sql
-- Isolated Test Database
GRANT INSERT ON pharmatrace_ai_test.ai_risk_assessments TO 'pharmatrace_app'@'localhost';

-- Development Database
GRANT INSERT ON pharmatrace_ai.ai_risk_assessments TO 'pharmatrace_app'@'localhost';

FLUSH PRIVILEGES;
```
