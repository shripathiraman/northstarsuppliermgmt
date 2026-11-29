# nothstarsuppliermgmt

## Demo seed data

Set `NORTHSTAR_SEED_PASSWORD` in the environment, then run:

```powershell
.\.venv\Scripts\python.exe -m backend.seed
```

The seed is repeatable and populates the existing users, suppliers, contracts,
approvals, versions, and audit tables. It does not create database objects.