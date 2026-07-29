# Power BI report

Open `ServiceOperationsSLA.pbip` in a Power BI Desktop version that supports
Power BI Projects, PBIR and TMDL.

## Pages

1. **Executive Overview** — current SLA health, six-month backlog trend,
   backlog concentration and team scorecard.
2. **Billing Root Cause** — Payment Verification driver evidence and a
   four-week intervention recommendation.

The report is stored as readable source:

- `ServiceOperationsSLA.Report/` contains two pages and 13 PBIR visuals.
- `ServiceOperationsSLA.SemanticModel/` contains four TMDL tables and explicit
  DAX measures.
- `StaticResources/RegisteredResources/` contains the custom report theme.

The model embeds bounded CSV snapshots so the project is portable. Regenerate
it after changing outputs:

```powershell
python scripts/build_power_bi_project.py
```

`previews/` contains portfolio-safe design previews generated from those same
outputs. They are deliberately labelled as previews and are not presented as
Power BI Desktop screenshots.
