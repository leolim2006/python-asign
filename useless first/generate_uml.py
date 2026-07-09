"""Generates uml_class_diagram.png / .svg from the app's class structure using graphviz."""
import graphviz

g = graphviz.Digraph("UML", format="svg")
g.attr(rankdir="TB", fontname="Helvetica", splines="ortho", nodesep="0.6", ranksep="0.8")
g.attr("node", shape="record", fontname="Helvetica", fontsize="10")

def cls(name, attrs, methods):
    attr_lines = r"\l".join(attrs) + r"\l" if attrs else ""
    method_lines = r"\l".join(methods) + r"\l" if methods else ""
    label = f"{{{name}|{attr_lines}|{method_lines}}}"
    return label

g.node("Database", cls("Database", ["-conn: Connection"], ["+_create_tables()", "+_seed_data()", "+close()"]))
g.node("User", cls("User", ["+id: int", "+name: str", "+role: str", "+email: str"], []))
g.node("Facility", cls("Facility", ["+id: int", "+name: str", "+category: str", "+type: str",
                                     "+capacity: int", "+location: str", "+condition: str", "+status: str"], []))
g.node("Booking", cls("Booking", ["+id: int", "+facility_id: int", "+user_id: int", "+booking_date: str",
                                   "+start_time: str", "+end_time: str", "+purpose: str", "+status: str"], []))
g.node("MaintenanceLog", cls("MaintenanceLog", ["+id: int", "+facility_id: int", "+log_date: str",
                                                  "+description: str", "+status: str", "+reported_by: str"], []))
g.node("UsageLog", cls("UsageLog", ["+id: int", "+facility_id: int", "+booking_id: int",
                                     "+check_in: str", "+check_out: str", "+notes: str"], []))

g.node("UserManager", cls("UserManager", ["-db: Database"],
                           ["+list_users()", "+add_user()", "+get_user()"]))
g.node("FacilityManager", cls("FacilityManager", ["-db: Database"],
                               ["+list_facilities()", "+add_facility()", "+update_facility()",
                                "+delete_facility()", "+set_condition()", "+utilization_report()"]))
g.node("BookingManager", cls("BookingManager", ["-db: Database", "-fm: FacilityManager"],
                              ["+has_conflict()", "+create_booking()", "+list_bookings()",
                               "+update_status()", "+reschedule()", "+cancel_booking()",
                               "+upcoming_bookings()"]))
g.node("MaintenanceManager", cls("MaintenanceManager", ["-db: Database", "-fm: FacilityManager"],
                                  ["+log_issue()", "+update_status()", "+list_logs()"]))
g.node("UsageManager", cls("UsageManager", ["-db: Database"],
                            ["+check_in()", "+check_out()", "+list_logs()"]))

g.node("FacilityBookingApp", cls("FacilityBookingApp",
        ["+db, user_mgr, facility_mgr,", "+booking_mgr, maintenance_mgr,", "+usage_mgr, notebook"],
        ["+refresh_all_booking_tabs()"]))
g.node("DashboardTab", cls("DashboardTab", [], ["+refresh()"]))
g.node("BookingTab", cls("BookingTab (a,b,c)", ["+category: str"],
                          ["+submit_booking()", "+change_status()", "+reschedule_selected()", "+refresh()"]))
g.node("FacilityTab", cls("FacilityTab (d)", [], ["+add_facility()", "+update_condition()", "+delete_facility()"]))
g.node("MaintenanceTab", cls("MaintenanceTab (e)", [], ["+log_issue()", "+set_log_status()", "+check_in()", "+check_out()"]))
g.node("ReportsTab", cls("ReportsTab", [], ["+export_csv()", "+refresh()"]))

# Manager -> Database / dependencies
for m in ["UserManager", "FacilityManager", "BookingManager", "MaintenanceManager", "UsageManager"]:
    g.edge(m, "Database", label="uses", style="dashed", arrowhead="vee")

g.edge("BookingManager", "FacilityManager", label="validates via", style="dashed", arrowhead="vee")
g.edge("MaintenanceManager", "FacilityManager", label="updates condition", style="dashed", arrowhead="vee")

# Manager -> entity managed
g.edge("UserManager", "User", label="manages", style="dotted", arrowhead="vee")
g.edge("FacilityManager", "Facility", label="manages", style="dotted", arrowhead="vee")
g.edge("BookingManager", "Booking", label="manages", style="dotted", arrowhead="vee")
g.edge("MaintenanceManager", "MaintenanceLog", label="manages", style="dotted", arrowhead="vee")
g.edge("UsageManager", "UsageLog", label="manages", style="dotted", arrowhead="vee")

# entity relationships
g.edge("Facility", "Booking", label="1 -- *", arrowhead="none")
g.edge("Facility", "MaintenanceLog", label="1 -- *", arrowhead="none")
g.edge("Facility", "UsageLog", label="1 -- *", arrowhead="none")
g.edge("User", "Booking", label="1 -- *", arrowhead="none")
g.edge("Booking", "UsageLog", label="1 -- 0..1", arrowhead="none")

# App composition
for t in ["UserManager", "FacilityManager", "BookingManager", "MaintenanceManager", "UsageManager",
          "DashboardTab", "BookingTab", "FacilityTab", "MaintenanceTab", "ReportsTab"]:
    g.edge("FacilityBookingApp", t, arrowhead="diamond", dir="back")

g.render("uml_class_diagram", cleanup=True)
print("Rendered uml_class_diagram.svg")
