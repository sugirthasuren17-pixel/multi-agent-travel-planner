"""Checks a RUNNING backend against the real services (Gemini, Open-Meteo, OSM, OSRM).
Start the backend first, then run:  python smoke_test.py  [base_url]
Exit code 0 means every hard check passed. WARN lines are informative, not failures."""
import sys
import time
import uuid
from datetime import date, timedelta

import httpx

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
failures = 0


def check(name: str, ok: bool, detail: str = "") -> None:
    global failures
    if not ok:
        failures += 1
    print(f"[{'PASS' if ok else 'FAIL'}] {name}{'  ' + detail if detail else ''}")


def warn(name: str, detail: str = "") -> None:
    print(f"[WARN] {name}{'  ' + detail if detail else ''}")


def main() -> int:
    try:
        with httpx.Client(base_url=BASE, timeout=120) as c:
            health = c.get("/health").json()
            check("backend is running", health.get("status") == "ok")
            check("Gemini key is loaded", health.get("gemini_key_loaded") is True)

            # The app is private, so the check signs up a throwaway account and uses it for every request.
            email = f"smoke-{uuid.uuid4().hex[:10]}@example.com"
            signup = c.post("/auth/register", json={"email": email, "password": "smoke-test-password"})
            check("sign-up works", signup.status_code == 201, f"HTTP {signup.status_code}")
            if signup.status_code != 201:
                return 1
            c.headers["Authorization"] = f"Bearer {signup.json()['token']}"

            status = c.get("/dev/api-status")
            if status.status_code == 200:
                for item in status.json()["checks"]:
                    (check if item["ok"] else warn)(f"service: {item['service']}", f"{item['ms']} ms  {item['detail']}")
            else:
                warn("service checks skipped", "(only available in development mode)")

            start = date.today() + timedelta(days=7)
            body = {"origin": "Chennai, India", "start_date": str(start), "end_date": str(start + timedelta(days=3)),
                    "budget": 40000, "travellers": 2, "interests": ["nature", "food", "culture"], "transport_pref": "train or bus"}
            job_id = c.post("/trips/jobs", json=body).json()["job_id"]
            check("planning job started", bool(job_id))

            last, began = "", time.time()
            while True:
                job = c.get(f"/trips/jobs/{job_id}").json()
                if job["stage"] != last:
                    print(f"        step: {job['stage']} ({job['elapsed_seconds']}s)")
                    last = job["stage"]
                if job["status"] != "running":
                    break
                if time.time() - began > 900:
                    check("planning finished within 15 minutes", False)
                    return 1
                time.sleep(3)
            check("planning finished", job["status"] == "done", job.get("error") or f"in {job['elapsed_seconds']}s")
            if job["status"] != "done":
                return 1 if failures else 0
            plan_id = job["plan_id"]

            failed_steps = [e for e in job["logs"] if e["status"] == "failed"]
            if failed_steps:
                warn("some steps failed (the plan still completed)", "; ".join(e["message"][:80] for e in failed_steps))
            fallbacks = [e for e in job["logs"] if e["status"] == "fallback"]
            if fallbacks:
                warn(f"{len(fallbacks)} step(s) used a fallback", "see 'Agent steps' on the dashboard")

            plan = c.get(f"/trips/{plan_id}").json()
            check("destination chosen", bool(plan.get("selected_destination")), (plan.get("selected_destination") or {}).get("name", ""))
            check("itinerary has every day", len(plan.get("itinerary", [])) == 4)
            check("budget calculated", bool(plan.get("budget")), f"total about {plan['budget']['total_estimated']:,.0f} INR (estimate)")
            if plan["selected_destination"].get("latitude") is None:
                warn("destination has no map coordinates")

            mapped = c.get(f"/trips/{plan_id}/map").json()
            check("map has stops", mapped.get("mapped_stops", 0) > 0, f"{mapped.get('mapped_stops')}/{mapped.get('total_activities')} activities placed")
            real = len(mapped.get("attractions", []))
            (check if real else warn)("real OpenStreetMap attractions loaded", f"{real} found")
            if mapped.get("trip_route"):
                check("road route drawn", True, mapped["trip_route"]["data_quality"])

            reply = c.post(f"/trips/{plan_id}/chat", json={"message": "Why did you choose this destination?"}).json()
            (check if reply["action"] not in ("unavailable", "ai_unavailable") else warn)("assistant answers questions", reply["action"])

            pdf = c.get(f"/trips/{plan_id}/pdf")
            check("PDF export works", pdf.status_code == 200 and pdf.content.startswith(b"%PDF"), f"{len(pdf.content):,} bytes")

            check("trip appears in My trips", any(t["plan_id"] == plan_id for t in c.get("/trips").json()["trips"]))
            with httpx.Client(base_url=BASE, timeout=120) as anonymous:
                check("requests without a sign-in are refused", anonymous.get(f"/trips/{plan_id}").status_code == 401)
            c.delete(f"/trips/{plan_id}")
            print(f"\nTest trip {plan_id} deleted.")
    except httpx.ConnectError:
        check("backend is reachable", False, f"nothing is listening at {BASE}. Start uvicorn first.")
    print(f"\n{'ALL HARD CHECKS PASSED' if failures == 0 else f'{failures} CHECK(S) FAILED'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
