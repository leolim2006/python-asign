# University Facilities Booking App

A standalone desktop application (Python + Tkinter + SQLite) for managing campus
facility bookings, built around the five required modules plus several extra
features.

## Requirements
- Python 3.8+ (uses only the standard library — `tkinter`, `sqlite3`, `csv`)
- No external packages need to be installed to **run** the app.

## How to run
```bash
python main.py
```
A file called `facility_booking.db` will be created automatically in the same
folder on first run, pre-loaded with sample users and facilities so you can
start testing immediately.

## Files
| File                     | Purpose                                                            |
|--------------------------|---------------------------------------------------------------------|
| `database.py`            | SQLite schema + all manager/business-logic classes                 |
| `main.py`                | Tkinter GUI (run this file)                                         |
| `uml_class_diagram.md`   | UML class diagram source (Mermaid) with design notes                |
| `uml_class_diagram.svg`  | Rendered UML class diagram (image)                                  |
| `generate_uml.py`        | Script used to render the UML diagram (needs `graphviz` pip package) |

## Modules implemented

| # | Requirement | Where |
|---|---|---|
| a | Room Reservation Management | "Room Reservations" tab + `BookingManager` |
| b | Sports & Recreation Facility Booking | "Sports & Recreation" tab + `BookingManager` |
| c | Equipment Booking Management | "Equipment Booking" tab + `BookingManager` |
| d | Facility & Resource Management | "Facility & Resources" tab + `FacilityManager` |
| e | Facility Usage & Maintenance Management | "Usage & Maintenance" tab + `MaintenanceManager` / `UsageManager` |

Modules (a), (b), and (c) share one generic `BookingTab` GUI class and one
`BookingManager` engine — the only difference is which facility `category`
is being filtered on. This keeps the booking workflow (request → approve →
complete/cancel → reschedule) consistent everywhere.

## Extra features added on top of the brief
1. **Dashboard tab** — live counts (total facilities, pending/approved bookings,
   facilities under maintenance) and a list of upcoming approved bookings.
2. **Conflict detection** — the system automatically blocks a new booking if it
   overlaps an existing Pending/Approved booking for the same facility.
3. **Booking status workflow** — Pending → Approved → Completed, or Cancelled,
   with a one-click **Reschedule** dialog that re-checks for conflicts.
4. **Search & filter** — filter bookings by status and free-text search across
   facility name, requester, and purpose.
5. **Facility condition tracking** — Good / Fair / Under Maintenance / Out of
   Service; a facility can't be booked while under maintenance.
6. **Maintenance workflow** — logging an issue automatically flags the facility
   as "Under Maintenance"; resolving the log automatically restores it to "Good".
7. **Usage logs (check-in / check-out)** — separate from bookings, tracks actual
   real-time facility usage.
8. **Reports tab** — per-facility utilization report (total/approved/cancelled
   bookings) and **CSV export** of all bookings.
9. **Seed data** — the app starts with sample users and 10 sample facilities
   (rooms, sports facilities, equipment) so it's immediately testable.

## Suggested things to try
1. Go to **Room Reservations**, submit a booking for "LR-101" on any date/time.
2. Try submitting a second booking for the same room with an overlapping time
   — you'll get a conflict error.
3. Select the booking in the table and click **Approve**, then **Reschedule**.
4. Go to **Facility & Resources**, select a facility, set condition to
   "Under Maintenance", then go back to **Room Reservations** and try to book
   it — it will be rejected.
5. Go to **Usage & Maintenance** and log a maintenance issue, then mark it
   "Resolved" — check the facility's condition automatically reverts to "Good".
6. Check the **Dashboard** and **Reports** tabs to see live statistics and
   export bookings to CSV.
