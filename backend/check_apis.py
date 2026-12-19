"""Pings every external service once. Run: python check_apis.py"""
from app.services.diagnostics import run_checks

result = run_checks()
print()
for c in result["checks"]:
    mark = "OK  " if c["ok"] else "FAIL"
    print(f"[{mark}] {c['service']:24} {c['ms']:>6} ms  {c['detail']}")

print("\nUsage since start:")
for service, events in result["usage_since_start"].items():
    print(f"  {service:12} {events}")
