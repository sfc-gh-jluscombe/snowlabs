## RBAC

```
ACCOUNTADMIN ── break-glass only (integrations, account params)
├── SECURITYADMIN ── owns grants, owns all users/roles below
│   └── USERADMIN ── creates users & roles
└── SYSADMIN
    └── PLATFORM_ADMIN ── owns databases, warehouses, resource monitors
        ├── DEPLOYER ─────── CREATE/ALTER objects in lab DBs (owns schemas)
        ├── DEV_ENGINEER ─── RAW.RO + STAGING.RW + ANALYTICS.RW + TRANSFORM_WH_USAGE
        ├── LOADER ───────── RAW.RW + LOAD_WH_USAGE
        └── ANALYST ──────── ANALYTICS.RO + BI_WH_USAGE

Access roles (database roles): RAW.RO / RAW.RW, STAGING.RO / STAGING.RW, ANALYTICS.RO / ANALYTICS.RW
Warehouse roles: LOAD_WH_USAGE, TRANSFORM_WH_USAGE, BI_WH_USAGE
```
