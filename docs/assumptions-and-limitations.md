# Assumptions and limitations

- The dataset is synthetic and designed to test analytical reasoning; it is not
  evidence about a real organisation or customer population.
- Business hours, public holidays and regional calendars are not modelled.
  Active SLA time excludes explicit `Waiting on Customer` intervals but
  otherwise uses elapsed minutes.
- Service-credit values are scenario assumptions attached to SLA policies.
  Commercial exposure is a prioritisation proxy, not a financial provision.
- Cases are attributed to the resolution/current team. A different ownership
  convention could change team comparisons for transferred cases.
- The three-month performance window is fixed to April–June 2026 for the
  portfolio narrative.
- The stalled-process threshold of six continuous active days is a control
  definition chosen for this scenario and should be calibrated in production.
- The portable Power BI semantic model embeds bounded snapshots generated from
  the same pipeline. A production deployment should bind the model directly to
  governed SQL reporting views and refresh controls.
- The PBIR structure passes Microsoft's online schema validator. Desktop
  rendering was not captured in this workspace because the installed Power BI
  Desktop build did not expose a compatible automation bridge.
- The SQL Server service required local administrator rights to start, so
  database execution must be repeated in an active SQL Server environment.
