# UML Class Diagram — University Facilities Booking App

```mermaid
classDiagram
    class Database {
        -conn: sqlite3.Connection
        +_create_tables()
        +_seed_data()
        +close()
    }

    class User {
        +id: int
        +name: str
        +role: str
        +email: str
    }

    class Facility {
        +id: int
        +name: str
        +category: str
        +type: str
        +capacity: int
        +location: str
        +condition: str
        +status: str
    }

    class Booking {
        +id: int
        +facility_id: int
        +user_id: int
        +booking_date: str
        +start_time: str
        +end_time: str
        +purpose: str
        +status: str
        +created_at: str
    }

    class MaintenanceLog {
        +id: int
        +facility_id: int
        +log_date: str
        +description: str
        +status: str
        +reported_by: str
    }

    class UsageLog {
        +id: int
        +facility_id: int
        +booking_id: int
        +check_in: str
        +check_out: str
        +notes: str
    }

    class UserManager {
        -db: Database
        +list_users()
        +add_user(name, role, email)
        +get_user(user_id)
    }

    class FacilityManager {
        -db: Database
        +list_facilities(category)
        +get_facility(facility_id)
        +add_facility(...)
        +update_facility(facility_id, fields)
        +delete_facility(facility_id)
        +set_condition(facility_id, condition)
        +utilization_report()
    }

    class BookingManager {
        -db: Database
        -fm: FacilityManager
        +has_conflict(...)
        +create_booking(...)
        +list_bookings(category, status, search_text)
        +get_booking(booking_id)
        +update_status(booking_id, new_status)
        +reschedule(booking_id, date, start, end)
        +cancel_booking(booking_id)
        +upcoming_bookings(days_ahead)
    }

    class MaintenanceManager {
        -db: Database
        -fm: FacilityManager
        +log_issue(facility_id, description, reported_by)
        +update_status(log_id, status)
        +list_logs(facility_id, status)
    }

    class UsageManager {
        -db: Database
        +check_in(facility_id, booking_id, notes)
        +check_out(usage_log_id)
        +list_logs(facility_id)
    }

    class FacilityBookingApp {
        +db: Database
        +user_mgr: UserManager
        +facility_mgr: FacilityManager
        +booking_mgr: BookingManager
        +maintenance_mgr: MaintenanceManager
        +usage_mgr: UsageManager
        +notebook: ttk.Notebook
        +refresh_all_booking_tabs()
    }

    class DashboardTab
    class BookingTab {
        +category: str
        +submit_booking()
        +change_status(status)
        +reschedule_selected()
        +refresh()
    }
    class FacilityTab {
        +add_facility()
        +update_condition()
        +delete_facility()
    }
    class MaintenanceTab {
        +log_issue()
        +set_log_status(status)
        +check_in()
        +check_out()
    }
    class ReportsTab {
        +export_csv()
    }

    %% ---- Manager -> Database ----
    UserManager --> Database : uses
    FacilityManager --> Database : uses
    BookingManager --> Database : uses
    BookingManager --> FacilityManager : validates via
    MaintenanceManager --> Database : uses
    MaintenanceManager --> FacilityManager : updates condition
    UsageManager --> Database : uses

    %% ---- Entities managed ----
    UserManager ..> User : manages
    FacilityManager ..> Facility : manages
    BookingManager ..> Booking : manages
    MaintenanceManager ..> MaintenanceLog : manages
    UsageManager ..> UsageLog : manages

    %% ---- Entity relationships ----
    Facility "1" --> "many" Booking : is booked in
    Facility "1" --> "many" MaintenanceLog : has
    Facility "1" --> "many" UsageLog : has
    User "1" --> "many" Booking : makes
    Booking "1" --> "0..1" UsageLog : generates

    %% ---- App composition ----
    FacilityBookingApp *-- UserManager
    FacilityBookingApp *-- FacilityManager
    FacilityBookingApp *-- BookingManager
    FacilityBookingApp *-- MaintenanceManager
    FacilityBookingApp *-- UsageManager
    FacilityBookingApp *-- DashboardTab
    FacilityBookingApp *-- BookingTab : Room / Sports / Equipment (x3)
    FacilityBookingApp *-- FacilityTab
    FacilityBookingApp *-- MaintenanceTab
    FacilityBookingApp *-- ReportsTab
```

### Notes on design decisions
- **BookingTab is reused for modules (a), (b) and (c)** — Room, Sports, and Equipment
  bookings all share identical business rules (conflict checking, status workflow),
  so a single generic `BookingTab` class is instantiated three times with a different
  `category` filter, avoiding duplicated GUI code.
- **FacilityManager (module d)** owns the master data (capacity, condition, location)
  for every facility regardless of category.
- **MaintenanceManager and UsageManager (module e)** are kept as separate classes
  since they represent two distinct logs (repair history vs. actual usage/check-in
  records), even though both reference `Facility`.
