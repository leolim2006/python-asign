"""
main.py
University Facilities Booking App - Tkinter GUI
--------------------------------------------------
Run with:  python main.py

Modules implemented (tabs):
  1. Dashboard              - overview stats + facility image carousel + upcoming approved bookings
  2. Room Reservations      - module (a)
  3. Sports & Recreation    - module (b)
  4. Equipment Booking      - module (c)
  5. Facility & Resources   - module (d)  (admin CRUD of master records)
  6. Usage & Maintenance    - module (e)
  7. Reports                - extra feature: utilization stats + CSV export

Visual layer: theme.py (colours/ttk styles), widgets.py (image carousel,
row-hover highlight, confirmation prompts), assets.py (procedurally
generated facility photo-cards used by the carousel).



"""





import os
import csv
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from datetime import date, datetime, timedelta
from pathlib import Path

from database import (
    Database, UserManager, FacilityManager, BookingManager,
    MaintenanceManager, UsageManager, AuthManager, StudentAuthManager,
)
import theme
import assets
import barcode_gen
from id_scanner import CameraScanDialog
from widgets import (ImageCarousel, attach_row_hover, restripe, confirm, StatCard, NavItem,
                     shadow_wrap, page_header, DateEntry, ThemeToggle, ToastManager, EmptyState,
                     BigCalendar, TimeSlotTimeline, ScrollableFrame, DateTimeRangePicker)

APP_TITLE = "University Facilities Booking App"
BASE_DIR = Path(__file__).resolve().parent
LOGO_CANDIDATES = (
    BASE_DIR / "Logo Picture" / "logo.png",
    BASE_DIR / "Logo Picture" / "Logo.png.png",
)


# ==========================================================================
# small shared helpers
# ==========================================================================
def tag_for_status(status):
    return f"status_{status}"


def tag_for_condition(condition):
    return f"cond_{condition}"


def style_new_tree(tree):
    theme.style_treeview_tags(tree)
    attach_row_hover(tree)
    
def sort_treeview(tree, col, reverse=False):
    data = []

    for item in tree.get_children():
        value = tree.set(item, col)

        # Try sorting as numbers
        try:
            value = float(value)
        except ValueError:
            value = value.lower()

        data.append((value, item))

    data.sort(reverse=reverse)

    for index, (_, item) in enumerate(data):
        tree.move(item, "", index)

    # Reset all headings
    for c in tree["columns"]:
        tree.heading(
            c,
            text=c,
            command=lambda c=c: sort_treeview(tree, c, False)
        )

    arrow = " ▲" if reverse else " ▼"

    tree.heading(
        col,
        text=col + arrow,
        command=lambda: sort_treeview(tree, col, not reverse)
    )

def enable_sort(tree):
    for col in tree["columns"]:
        tree.heading(
            col,
            text=col,
            command=lambda c=col: sort_treeview(tree, c, False)
        )    

def load_logo_image(size):
    for path in LOGO_CANDIDATES:
        if path.exists():
            try:
                from PIL import Image, ImageTk
                image = Image.open(path).resize((size, size), Image.LANCZOS)
                return ImageTk.PhotoImage(image)
            except Exception:
                try:
                    return tk.PhotoImage(file=str(path))
                except Exception:
                    return None
    return None


def logo_widget(master, size, bg):
    photo = load_logo_image(size)
    if photo:
        label = tk.Label(master, image=photo, bg=bg, width=size, height=size)
        label.image = photo
        return label

    logo = tk.Canvas(master, width=size, height=size, highlightthickness=0, bg=bg)
    logo.create_rectangle(0, 0, size, size, fill=theme.PRIMARY, outline="")
    logo.create_text(size // 2, size // 2, text="UF", fill="white",
                     font=(theme.FONT_FAMILY, max(10, size // 3), "bold"))
    return logo


def facility_caption(f):
    return f"{f['name']}  ({f['type']}, {f['location'] or 'Unassigned'})"


# ==========================================================================
# Base class for every tab in the sidebar
# ==========================================================================
class BaseTab(ttk.Frame):
    """
    Common lifecycle shared by every tab: build the widgets once in
    `_build_ui()`, then load live data in `refresh()`. Subclasses only need
    to implement those two methods - the constructor boilerplate that used
    to be copy-pasted into every tab (padding, keeping a reference to the
    app, build-then-refresh) now lives here exactly once.

    If a subclass needs extra constructor arguments (e.g. `BookingTab`'s
    `category` / `type_options`), set them as attributes *before* calling
    `super().__init__(...)`, since `_build_ui()` runs during that call.
    """
    PADDING = 14

    def __init__(self, master, app):
        super().__init__(master, padding=self.PADDING)
        self.app = app
        self._build_ui()
        self.refresh()

    def _build_ui(self):
        raise NotImplementedError("Subclasses must implement _build_ui().")

    def refresh(self):
        raise NotImplementedError("Subclasses must implement refresh().")

    # ---- small helpers reused by most tabs ----------------------------
    def _page_header(self, title, subtitle=None):
        return page_header(self, title, subtitle)

    def _setup_tree(self, tree):
        """Applies the shared styling/hover/click-to-sort behaviour to a Treeview."""
        style_new_tree(tree)
        enable_sort(tree)

    def toast(self, message, kind="success"):
        """Non-blocking notification in the corner of the window, instead of
        a modal messagebox, for routine confirmations (saved/added/updated)."""
        self.app.show_toast(message, kind=kind)


# ==========================================================================
# Reusable booking tab (used for Room / Sports / Equipment - modules a,b,c)
# ==========================================================================
class BookingTab(BaseTab):
    def __init__(self, master, app, category, type_options):
        self.category = category
        self.type_options = type_options
        super().__init__(master, app)

    # ---------------- UI construction ----------------
    def _build_ui(self):
        self._page_header(f"{self.category} Bookings",
                           f"Submit, approve, reschedule and track {self.category.lower()} bookings.")

        body = ttk.Frame(self)
        body.pack(fill="both", expand=True)

        left = ttk.Frame(body)
        left.pack(side="left", fill="both", expand=True)

        preview_outer, preview_card = shadow_wrap(body)
        preview_outer.pack(side="right", fill="y", padx=(14, 0))
        right = tk.Frame(preview_card, bg=theme.SURFACE, width=220)
        right.pack(fill="both", expand=True, padx=14, pady=14)
        right.pack_propagate(False)
        tk.Label(right, text="SELECTED FACILITY", bg=theme.SURFACE, fg=theme.MUTED_TEXT,
                 font=(theme.FONT_FAMILY, 8, "bold")).pack(anchor="w")
        self.preview_canvas = tk.Canvas(right, width=200, height=100, highlightthickness=0,
                                         bg=theme.NEUTRAL)
        self.preview_canvas.pack(pady=(8, 8))
        self.preview_name = tk.Label(right, text="No facility selected", bg=theme.SURFACE,
                                      fg=theme.TEXT, font=(theme.FONT_FAMILY, 11, "bold"),
                                      wraplength=200, justify="left")
        self.preview_name.pack(anchor="w")
        self.preview_info = tk.Label(right, text="", bg=theme.SURFACE, fg=theme.MUTED_TEXT,
                                      font=(theme.FONT_FAMILY, 9), wraplength=200, justify="left")
        self.preview_info.pack(anchor="w", pady=(4, 0))

        tk.Frame(right, bg=theme.BORDER, height=1).pack(fill="x", pady=12)

        cal_header = tk.Frame(right, bg=theme.SURFACE)
        cal_header.pack(fill="x")
        tk.Label(cal_header, text="BOOKING CALENDAR", bg=theme.SURFACE, fg=theme.MUTED_TEXT,
                 font=(theme.FONT_FAMILY, 8, "bold")).pack(side="left", anchor="w")
        self.cal_clear_lbl = tk.Label(cal_header, text="Show all", bg=theme.SURFACE, fg=theme.PRIMARY,
                                       font=(theme.FONT_FAMILY, 8, "underline"), cursor="hand2")
        self.cal_clear_lbl.bind("<Button-1>", lambda e: self._clear_calendar_filter())
        self.cal_clear_lbl.pack(side="right")
        self.cal_clear_lbl.pack_forget()  # only shown once a date filter is active

        self._calendar_filter_date = None
        self.booking_calendar = BigCalendar(right, on_pick=self._on_calendar_date_pick)
        self.booking_calendar.pack(pady=(6, 4))
        tk.Label(right, text="Dates with a dot have bookings \u2014 click one to filter the table below.",
                 bg=theme.SURFACE, fg=theme.MUTED_TEXT, font=(theme.FONT_FAMILY, 8),
                 wraplength=200, justify="left").pack(anchor="w")

        form = ttk.LabelFrame(left, text=f"New {self.category} Booking Request",
                               style="Card.TLabelframe", padding=12)
        form.pack(fill="x", pady=(0, 10))

        picker_row = tk.Frame(form, bg=theme.SURFACE)
        picker_row.pack(fill="x", pady=(0, 12))
        ttk.Label(picker_row, text="Facility:").pack(side="left")
        self.facility_cb = ttk.Combobox(picker_row, state="readonly", width=28)
        self.facility_cb.pack(side="left", padx=(6, 18))
        self.facility_cb.bind("<<ComboboxSelected>>", lambda e: self._on_facility_change())

        ttk.Label(picker_row, text="Requested by:").pack(side="left")
        self.user_cb = ttk.Combobox(picker_row, state="readonly", width=22)
        self.user_cb.pack(side="left", padx=(6, 0))

        self.picker = DateTimeRangePicker(form, timeline_height=220)
        self.picker.pack(fill="both", expand=True)
        self.picker.set_booked_provider(self._booked_ranges_for)

        purpose_row = tk.Frame(form, bg=theme.SURFACE)
        purpose_row.pack(fill="x", pady=(10, 0))
        ttk.Label(purpose_row, text="Purpose:").pack(side="left")
        self.purpose_entry = ttk.Entry(purpose_row)
        self.purpose_entry.pack(side="left", fill="x", expand=True, padx=(8, 10))
        ttk.Button(purpose_row, text="Submit Request", style="Primary.TButton",
                   command=self.submit_booking).pack(side="right")

        # ---- filter bar ----
        filter_bar = ttk.Frame(left)
        filter_bar.pack(fill="x", pady=(0, 6))
        ttk.Label(filter_bar, text="Filter status:").pack(side="left")
        self.status_filter = ttk.Combobox(
            filter_bar, state="readonly", width=12,
            values=["All", "Pending", "Approved", "Cancelled", "Completed"]
        )
        self.status_filter.set("All")
        self.status_filter.pack(side="left", padx=4)
        self.status_filter.bind("<<ComboboxSelected>>", lambda e: self.refresh())

        ttk.Label(filter_bar, text="Search:").pack(side="left", padx=(12, 0))
        self.search_entry = ttk.Entry(filter_bar, width=20)
        self.search_entry.pack(side="left", padx=4)
        ttk.Button(filter_bar, text="Search", style="Neutral.TButton",
                   command=self.refresh).pack(side="left", padx=(4, 0))
        ttk.Button(filter_bar, text="Refresh", style="Neutral.TButton",
                   command=self.refresh).pack(side="left", padx=6)
        self.result_lbl = ttk.Label(filter_bar, style="Muted.TLabel", text="")
        self.result_lbl.pack(side="right")

        # ---- table ----
        table_wrap = ttk.Frame(left, style="Surface.TFrame")
        table_wrap.pack(fill="both", expand=True)
        columns = ("id", "facility", "user", "date", "start", "end", "purpose", "status")
        self.tree = ttk.Treeview(table_wrap, columns=columns, show="headings", height=12)
        headers = ["ID", "Facility", "Requested By", "Date", "Start", "End", "Purpose", "Status"]
        widths = [40, 130, 120, 90, 60, 60, 220, 90]
        for c, h, w in zip(columns, headers, widths):
            self.tree.heading(c, text=h)
            self.tree.column(c, width=w, anchor="center" if c != "purpose" else "w")
        self.tree.pack(fill="both", expand=True)
        self._setup_tree(self.tree)
        self._empty_state = EmptyState(
            table_wrap, icon="\U0001F4C5", title=f"No {self.category.lower()} bookings found",
            subtitle="Try clearing the filter/search above, or submit a new request.")

        # ---- action buttons ----
        actions = ttk.Frame(left)
        actions.pack(fill="x", pady=8)
        ttk.Button(actions, text="Approve", style="Success.TButton",
                   command=lambda: self.change_status("Approved")).pack(side="left", padx=4)
        ttk.Button(actions, text="Complete", style="Neutral.TButton",
                   command=lambda: self.change_status("Completed")).pack(side="left", padx=4)
        ttk.Button(actions, text="Cancel Booking", style="Danger.TButton",
                   command=lambda: self.change_status("Cancelled")).pack(side="left", padx=4)
        ttk.Button(actions, text="Reschedule", style="Neutral.TButton",
                   command=self.reschedule_selected).pack(side="left", padx=4)

    # ---------------- data helpers ----------------
    def _facility_map(self):
        facilities = self.app.facility_mgr.list_facilities(self.category)
        self._facility_rows = {f["id"]: f for f in facilities}
        self._facilities = {f"{f['name']} ({f['type']})": f["id"] for f in facilities}
        self.facility_cb["values"] = list(self._facilities.keys())

    def _user_map(self):
        users = self.app.user_mgr.list_users()
        self._users = {f"{u['name']} [{u['role']}]": u["id"] for u in users}
        self.user_cb["values"] = list(self._users.keys())

    def _on_calendar_date_pick(self, picked_date):
        self._calendar_filter_date = picked_date.isoformat()
        self.cal_clear_lbl.pack(side="right")
        self._apply_filters()

    def _clear_calendar_filter(self):
        self._calendar_filter_date = None
        self.cal_clear_lbl.pack_forget()
        self._apply_filters()

    def _on_facility_change(self):
        self._update_preview()
        if hasattr(self, "picker"):
            self.picker.refresh_booked()

    def _booked_ranges_for(self, target_date):
        label = self.facility_cb.get()
        if not label or label not in getattr(self, "_facilities", {}):
            ranges = []
        else:
            fid = self._facilities[label]
            ranges = [
                (b["start_time"], b["end_time"])
                for b in self.app.booking_mgr.list_bookings(None, None, None)
                if b["facility_id"] == fid and b["booking_date"] == target_date
                and b["status"] in ("Pending", "Approved")
            ]
        if target_date == date.today().isoformat():
            ranges.append(("00:00", datetime.now().strftime("%H:%M")))
        return ranges

    def _update_preview(self):
        label = self.facility_cb.get()
        self.preview_canvas.delete("all")
        if not label or label not in self._facilities:
            self.preview_name.configure(text="No facility selected")
            self.preview_info.configure(text="")
            return
        f = self._facility_rows[self._facilities[label]]
        try:
            from PIL import Image, ImageTk
            path = assets.get_facility_card(f)
            img = Image.open(path).resize((200, 100))
            self._preview_photo = ImageTk.PhotoImage(img)
            self.preview_canvas.create_image(0, 0, anchor="nw", image=self._preview_photo)
        except Exception:
            self.preview_canvas.create_rectangle(0, 0, 200, 115, fill=theme.NEUTRAL, outline="")
        self.preview_name.configure(text=f["name"])
        self.preview_info.configure(
            text=f"{f['type']} • {f['location'] or 'Unassigned'}\nCapacity {f['capacity']} • {f['condition']}"
        )

    def refresh(self):
        self._facility_map()
        self._user_map()
        status = self.status_filter.get()
        text = self.search_entry.get().strip()
        self._rows = self.app.booking_mgr.list_bookings(self.category, status, text)
        self.booking_calendar.set_marked_dates(
            date.fromisoformat(b["booking_date"]) for b in self._rows
        )
        self._update_preview()
        if hasattr(self, "picker"):
            self.picker.refresh_booked()
        self._apply_filters()

    def _apply_filters(self):
        for row in self.tree.get_children():
            self.tree.delete(row)
        rows = self._rows
        if self._calendar_filter_date:
            rows = [b for b in rows if b["booking_date"] == self._calendar_filter_date]
        for b in rows:
            self.tree.insert("", "end", iid=b["id"], values=(
                b["id"], b["facility_name"], b["user_name"], b["booking_date"],
                b["start_time"], b["end_time"], b["purpose"] or "", b["status"]
            ), tags=(tag_for_status(b["status"]),))
        restripe(self.tree)
        count = len(rows)
        if self._calendar_filter_date:
            self.result_lbl.configure(
                text=f"{count} booking{'s' if count != 1 else ''} on {self._calendar_filter_date}")
        else:
            self.result_lbl.configure(text=f"{count} booking{'s' if count != 1 else ''}")
        if count:
            self._empty_state.hide()
        else:
            self._empty_state.show()

    def submit_booking(self):
        fac_label = self.facility_cb.get()
        user_label = self.user_cb.get()
        booking_date, start_time, end_time = self.picker.get_selection()
        purpose = self.purpose_entry.get().strip()
        if not (fac_label and user_label):
            messagebox.showwarning("Missing info", "Please choose a facility and requester first.")
            return
        if not (start_time and end_time):
            messagebox.showwarning(
                "Missing info",
                "Please click a time slot on the timeline (click a second slot to pick a range).",
            )
            return
        if not purpose:
            messagebox.showwarning("Missing info", "Please enter a purpose for this booking.")
            return
        details = (
            f"Facility: {fac_label}\nRequested by: {user_label}\n"
            f"Date: {booking_date}\n"
            f"Time: {start_time} - {end_time}\n\n"
            "Submit this booking request?"
        )
        if not confirm("Confirm Booking Request", details):
            return
        try:
            self.app.booking_mgr.create_booking(
                self._facilities[fac_label],
                self._users[user_label],
                booking_date,
                start_time,
                end_time,
                purpose,
            )
            self.toast("Booking request submitted (status: Pending).")
            self.purpose_entry.delete(0, "end")
            self.refresh()
            self.app.refresh_dashboard()
        except ValueError as e:
            messagebox.showerror("Booking error", str(e))

    def _selected_id(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showwarning("No selection", "Please select a booking first.")
            return None
        return int(sel[0])

    def change_status(self, new_status):
        bid = self._selected_id()
        if bid is None:
            return
        vals = self.tree.item(bid, "values")
        facility, requester = vals[1], vals[2]
        verb = {"Approved": "approve", "Completed": "mark as completed",
                "Cancelled": "cancel"}.get(new_status, "update")
        danger = new_status == "Cancelled"
        if not confirm(f"{new_status} Booking",
                       f"Are you sure you want to {verb} the booking for "
                       f"'{facility}' requested by {requester}?", danger=danger):
            return
        try:
            self.app.booking_mgr.update_status(bid, new_status)
        except ValueError as exc:
            messagebox.showerror("Booking error", str(exc))
            return
        self.refresh()
        self.app.refresh_dashboard()

    def reschedule_selected(self):
        bid = self._selected_id()
        if bid is None:
            return
        booking = self.app.booking_mgr.get_booking(bid)
        if booking is None:
            return
        lock_reason = self.app.booking_mgr.reschedule_lock_reason(booking)
        if lock_reason:
            messagebox.showwarning("Can't reschedule", lock_reason)
            return
        win = tk.Toplevel(self)
        win.title("Reschedule Booking")
        win.configure(bg=theme.BG)
        win.resizable(False, False)

        tk.Label(win, text=f"{booking['facility_name']} \u2014 requested by {booking['user_name']}",
                 bg=theme.BG, fg=theme.TEXT, font=(theme.FONT_FAMILY, 10, "bold")
                 ).pack(anchor="w", padx=16, pady=(16, 2))
        tk.Label(win, text=f"Currently: {booking['booking_date']}  {booking['start_time']} \u2013 {booking['end_time']}",
                 bg=theme.BG, fg=theme.MUTED_TEXT, font=(theme.FONT_FAMILY, 9)
                 ).pack(anchor="w", padx=16, pady=(0, 10))

        picker = DateTimeRangePicker(
            win, timeline_height=220,
            initial_date=date.fromisoformat(booking["booking_date"]),
            initial_start=booking["start_time"], initial_end=booking["end_time"])
        picker.pack(padx=16)

        def booked_ranges(target_date):
            ranges = [
                (b["start_time"], b["end_time"])
                for b in self.app.booking_mgr.list_bookings(None, None, None)
                if b["facility_id"] == booking["facility_id"] and b["booking_date"] == target_date
                and b["status"] in ("Pending", "Approved") and b["id"] != bid
            ]
            if target_date == date.today().isoformat():
                ranges.append(("00:00", datetime.now().strftime("%H:%M")))
            return ranges
        picker.set_booked_provider(booked_ranges)

        def confirm_reschedule():
            new_date, new_start, new_end = picker.get_selection()
            if not (new_start and new_end):
                messagebox.showwarning("Missing info", "Please pick a time slot on the timeline.")
                return
            summary = f"Move this booking to {new_date}\n{new_start} \u2013 {new_end}?"
            if not confirm("Confirm Reschedule", summary):
                return
            try:
                self.app.booking_mgr.reschedule(bid, new_date, new_start, new_end)
                self.toast("Booking rescheduled.")
                win.destroy()
                self.refresh()
                self.app.refresh_dashboard()
            except ValueError as ex:
                messagebox.showerror("Error", str(ex))

        ttk.Button(win, text="Confirm", style="Primary.TButton",
                   command=confirm_reschedule).pack(pady=(10, 16))


# ==========================================================================
# Facility & Resource Management tab (module d)
# ==========================================================================
class FacilityTab(BaseTab):
    def _build_ui(self):
        self._selected_facility_id = None
        self._page_header("Facility & Resource Management",
                           "Add, update, and retire rooms, sports venues and equipment.")

        body = ttk.Frame(self)
        body.pack(fill="both", expand=True)

        left = ttk.Frame(body)
        left.pack(side="left", fill="both", expand=True)

        preview_outer, preview_card = shadow_wrap(body)
        preview_outer.pack(side="right", fill="y", padx=(14, 0))
        right = tk.Frame(preview_card, bg=theme.SURFACE)
        right.pack(fill="both", expand=True, padx=14, pady=14)
        tk.Label(right, text="PREVIEW", bg=theme.SURFACE, fg=theme.MUTED_TEXT,
                 font=(theme.FONT_FAMILY, 8, "bold")).pack(anchor="w", pady=(0, 6))
        self.carousel = ImageCarousel(right, width=280, height=140, autoplay_ms=0,
                                       on_select=self._select_from_carousel)
        self.carousel.pack()
        self.image_status_label = tk.Label(right, text="No facility selected", bg=theme.SURFACE,
                                           fg=theme.MUTED_TEXT, font=(theme.FONT_FAMILY, 8),
                                           wraplength=260, justify="left")
        self.image_status_label.pack(anchor="w", pady=(8, 0))

        form = ttk.LabelFrame(left, text="Add / Update Facility Master Record",
                               style="Card.TLabelframe", padding=12)
        form.pack(fill="x", pady=(0, 10))

        ttk.Label(form, text="Name:").grid(row=0, column=0, padx=4, pady=5, sticky="w")
        self.name_entry = ttk.Entry(form, width=20)
        self.name_entry.grid(row=0, column=1, padx=4, pady=5)

        ttk.Label(form, text="Category:").grid(row=0, column=2, padx=4, pady=5, sticky="w")
        self.cat_cb = ttk.Combobox(form, state="readonly", width=12, values=["Room", "Sports", "Equipment"])
        self.cat_cb.current(0)
        self.cat_cb.grid(row=0, column=3, padx=4, pady=5)

        ttk.Label(form, text="Type:").grid(row=0, column=4, padx=4, pady=5, sticky="w")
        self.type_entry = ttk.Entry(form, width=16)
        self.type_entry.grid(row=0, column=5, padx=4, pady=5)

        ttk.Label(form, text="Capacity:").grid(row=1, column=0, padx=4, pady=5, sticky="w")
        self.cap_entry = ttk.Entry(form, width=8)
        self.cap_entry.insert(0, "0")
        self.cap_entry.grid(row=1, column=1, padx=4, pady=5, sticky="w")

        ttk.Label(form, text="Location:").grid(row=1, column=2, padx=4, pady=5, sticky="w")
        self.loc_entry = ttk.Entry(form, width=20)
        self.loc_entry.grid(row=1, column=3, padx=4, pady=5)

        ttk.Label(form, text="Condition:").grid(row=1, column=4, padx=4, pady=5, sticky="w")
        self.cond_cb = ttk.Combobox(form, state="readonly", width=16,
                                     values=["Good", "Fair", "Under Maintenance", "Out of Service"])
        self.cond_cb.current(0)
        self.cond_cb.grid(row=1, column=5, padx=4, pady=5)

        btns = ttk.Frame(form)
        btns.grid(row=2, column=0, columnspan=6, pady=8)
        ttk.Button(btns, text="Add New Facility", style="Primary.TButton",
                   command=self.add_facility).pack(side="left", padx=4)
        ttk.Button(btns, text="Update Selected Details", style="Neutral.TButton",
                   command=self.update_selected_facility).pack(side="left", padx=4)
        ttk.Button(btns, text="Upload Picture", style="Success.TButton",
                   command=self.upload_picture).pack(side="left", padx=4)
        ttk.Button(btns, text="Delete Selected", style="Danger.TButton",
                   command=self.delete_facility).pack(side="left", padx=4)

        table_header = ttk.Frame(left)
        table_header.pack(fill="x", pady=(0, 4))
        self.result_lbl = ttk.Label(table_header, style="Muted.TLabel", text="")
        self.result_lbl.pack(side="right")

        table_wrap = ttk.Frame(left, style="Surface.TFrame")
        table_wrap.pack(fill="both", expand=True)
        columns = ("id", "name", "category", "type", "capacity", "location", "condition", "status")
        self.tree = ttk.Treeview(table_wrap, columns=columns, show="headings", height=14)
        headers = ["ID", "Name", "Category", "Type", "Cap.", "Location", "Condition", "Status"]
        widths = [40, 130, 90, 110, 50, 130, 120, 90]
        for c, h, w in zip(columns, headers, widths):
            self.tree.heading(c, text=h)
            self.tree.column(c, width=w, anchor="center")
        self.tree.pack(fill="both", expand=True)
        self._setup_tree(self.tree)
        self.tree.bind("<<TreeviewSelect>>", self._on_select)
        self._empty_state = EmptyState(
            table_wrap, icon="\U0001F3E2", title="No facilities yet",
            subtitle="Add your first room, sports venue, or equipment using the form above.")

    def _on_select(self, _event):
        sel = self.tree.selection()
        if not sel:
            return
        f = self.app.facility_mgr.get_facility(int(sel[0]))
        if f is None:
            return
        self._selected_facility_id = f["id"]
        self._fill_form(f)
        image_path = f["image_path"] if "image_path" in f.keys() else ""
        self.image_status_label.configure(
            text="Custom picture uploaded" if image_path else "Using generated preview"
        )
        self.cond_cb.set(f["condition"])
        if f["id"] in self._id_to_slide:
            self.carousel.go_to(self._id_to_slide[f["id"]])

    def _fill_form(self, facility):
        self.name_entry.delete(0, "end"); self.name_entry.insert(0, facility["name"])
        self.cat_cb.set(facility["category"])
        self.type_entry.delete(0, "end"); self.type_entry.insert(0, facility["type"])
        self.cap_entry.delete(0, "end"); self.cap_entry.insert(0, str(facility["capacity"]))
        self.loc_entry.delete(0, "end"); self.loc_entry.insert(0, facility["location"])
        self.cond_cb.set(facility["condition"])

    def _select_from_carousel(self, index):
        if index < len(self._slide_ids):
            fid = self._slide_ids[index]
            if self.tree.exists(fid):
                self.tree.selection_set(fid)
                self.tree.see(fid)

    def refresh(self):
        for row in self.tree.get_children():
            self.tree.delete(row)
        facilities = self.app.facility_mgr.list_facilities()
        for f in facilities:
            self.tree.insert("", "end", iid=f["id"], values=(
                f["id"], f["name"], f["category"], f["type"], f["capacity"],
                f["location"], f["condition"], f["status"]
            ), tags=(tag_for_condition(f["condition"]),))
        restripe(self.tree)
        count = len(facilities)
        self.result_lbl.configure(text=f"{count} facilit{'y' if count == 1 else 'ies'}")
        if count:
            self._empty_state.hide()
        else:
            self._empty_state.show()

        paths = [assets.get_facility_card(f) for f in facilities]
        captions = [facility_caption(f) for f in facilities]
        self._slide_ids = [f["id"] for f in facilities]
        self._id_to_slide = {fid: i for i, fid in enumerate(self._slide_ids)}
        self.carousel.set_slides(paths, captions)

    def add_facility(self):
        name = self.name_entry.get().strip()
        ftype = self.type_entry.get().strip()
        location = self.loc_entry.get().strip()
        if not name or not ftype or not location:
            messagebox.showwarning("Missing info", "Name, Type, and Location are required.")
            return
        try:
            cap = int(self.cap_entry.get().strip() or 0)
        except ValueError:
            messagebox.showerror("Invalid", "Capacity must be a number.")
            return
        summary = (f"Add new facility '{name}' ({self.cat_cb.get()} - {ftype}), "
                   f"capacity {cap}, at {self.loc_entry.get().strip() or 'Unassigned'}?")
        if not confirm("Confirm Add Facility", summary):
            return
        try:
            self.app.facility_mgr.add_facility(
                name, self.cat_cb.get(), ftype, cap, location, self.cond_cb.get()
            )
        except ValueError as exc:
            messagebox.showerror("Invalid data", str(exc))
            return
        self.toast(f"Facility '{name}' added.")
        self.name_entry.delete(0, "end"); self.type_entry.delete(0, "end"); self.loc_entry.delete(0, "end")
        self.refresh()
        self.app.refresh_all_booking_tabs()
        self.app.refresh_dashboard()

    def update_selected_facility(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showwarning("No selection", "Select a facility first.")
            return
        f = self.app.facility_mgr.get_facility(int(sel[0]))
        name = self.name_entry.get().strip()
        category = self.cat_cb.get().strip()
        ftype = self.type_entry.get().strip()
        location = self.loc_entry.get().strip()
        condition = self.cond_cb.get().strip()
        if not all((name, category, ftype, location, condition)):
            messagebox.showwarning("Missing info", "Name, category, type, location, and condition are required.")
            return
        try:
            cap = int(self.cap_entry.get().strip())
        except ValueError:
            messagebox.showerror("Invalid", "Capacity must be a number.")
            return
        if not confirm("Confirm Facility Update", f"Update details for '{f['name']}'?"):
            return
        status = "Maintenance" if condition in ("Under Maintenance", "Out of Service") else "Available"
        self.app.facility_mgr.update_facility(
            int(sel[0]),
            name=name,
            category=category,
            type=ftype,
            capacity=cap,
            location=location,
            condition=condition,
            status=status,
        )
        self.refresh()
        self.tree.selection_set(sel[0])
        self.tree.see(sel[0])
        self.app.refresh_all_booking_tabs()
        self.app.refresh_dashboard()

    def upload_picture(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showwarning("No selection", "Select a facility or resource first.")
            return
        f = self.app.facility_mgr.get_facility(int(sel[0]))
        path = filedialog.askopenfilename(
            title=f"Choose picture for {f['name']}",
            filetypes=[
                ("Image files", "*.png *.jpg *.jpeg *.bmp *.gif"),
                ("All files", "*.*"),
            ],
        )
        if not path:
            return
        try:
            saved_path = assets.save_facility_image(f["id"], path)
            self.app.facility_mgr.update_facility(f["id"], image_path=saved_path)
        except Exception as exc:
            messagebox.showerror("Upload failed", str(exc))
            return
        self.toast(f"Picture updated for '{f['name']}'.")
        self.refresh()
        self.tree.selection_set(f["id"])
        self.tree.see(f["id"])
        self.app.refresh_all_booking_tabs()
        self.app.refresh_dashboard()

    def delete_facility(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showwarning("No selection", "Select a facility first.")
            return
        f = self.app.facility_mgr.get_facility(int(sel[0]))
        if confirm("Delete Facility",
                   f"Delete '{f['name']}' and all its related bookings/logs? "
                   "This cannot be undone.", danger=True):
            self.app.facility_mgr.delete_facility(int(sel[0]))
            self.refresh()
            self.app.refresh_all_booking_tabs()
            self.app.refresh_dashboard()


# ==========================================================================
# Small modal: admin sets/resets a user's password directly. Passwords are
# always hashed at rest (see UserManager.set_password) so there's no way to
# *view* the current one - this dialog only ever writes a brand-new one.
# ==========================================================================
class SetPasswordDialog(tk.Toplevel):
    def __init__(self, master, target_name, on_submit):
        super().__init__(master)
        self.title(f"Set Password - {target_name}")
        self.configure(bg=theme.BG)
        self.resizable(False, False)
        self.transient(master)
        self.grab_set()
        self.on_submit = on_submit

        pad = ttk.Frame(self, padding=18)
        pad.pack(fill="both", expand=True)
        ttk.Label(pad, text=f"New password for {target_name}",
                  style="SubHeading.TLabel").pack(anchor="w")
        ttk.Label(pad, text="At least 6 characters. This immediately replaces their "
                            "current password - it can't be viewed afterwards, only reset again.",
                  style="Muted.TLabel", wraplength=300, justify="left").pack(anchor="w", pady=(4, 14))

        ttk.Label(pad, text="New Password:").pack(anchor="w")
        self.new_entry = ttk.Entry(pad, show="\u2022", width=30)
        self.new_entry.pack(anchor="w", pady=(2, 10))
        self.new_entry.bind("<KeyRelease>", lambda e: self._live_check())

        ttk.Label(pad, text="Confirm Password:").pack(anchor="w")
        self.confirm_entry = ttk.Entry(pad, show="\u2022", width=30)
        self.confirm_entry.pack(anchor="w", pady=(2, 4))
        self.confirm_entry.bind("<KeyRelease>", lambda e: self._live_check())

        self.status_lbl = ttk.Label(pad, text="", style="Muted.TLabel", wraplength=300, justify="left")
        self.status_lbl.pack(anchor="w", pady=(4, 12))

        btns = ttk.Frame(pad)
        btns.pack(fill="x")
        ttk.Button(btns, text="Save Password", style="Primary.TButton",
                   command=self._submit).pack(side="right")
        ttk.Button(btns, text="Cancel", style="Neutral.TButton",
                   command=self.destroy).pack(side="right", padx=(0, 6))

        self.new_entry.focus_set()
        self.bind("<Return>", lambda e: self._submit())
        self.bind("<Escape>", lambda e: self.destroy())

    def _live_check(self):
        """Updates the status line as the admin types, before Save is even
        clicked - so a mismatch or too-short password is obvious right away
        instead of only surfacing after submitting."""
        new = self.new_entry.get()
        conf = self.confirm_entry.get()
        if not new and not conf:
            self.status_lbl.configure(text="", foreground=theme.MUTED_TEXT)
        elif len(new) < 6:
            self.status_lbl.configure(text="Password must be at least 6 characters.",
                                       foreground=theme.MUTED_TEXT)
        elif not conf:
            self.status_lbl.configure(text="Now confirm the password below.",
                                       foreground=theme.MUTED_TEXT)
        elif new != conf:
            self.status_lbl.configure(text="\u2717 Passwords do not match.", foreground=theme.DANGER)
        else:
            self.status_lbl.configure(text="\u2713 Passwords match.", foreground=theme.SUCCESS)

    def _submit(self):
        new = self.new_entry.get()
        conf = self.confirm_entry.get()
        if new != conf:
            self.status_lbl.configure(text="\u2717 Passwords do not match.", foreground=theme.DANGER)
            return
        try:
            self.on_submit(new)
        except ValueError as exc:
            self.status_lbl.configure(text=str(exc), foreground=theme.DANGER)
            return
        self.destroy()


# ==========================================================================
# Manage Users tab - user directory, ID card capture, photos & passwords
# ==========================================================================
class UserTab(BaseTab):
    AVATAR_SIZE = 100

    def __init__(self, master, app):
        self._selected_id = None
        self._directory_slide_ids = []
        self._directory_id_to_slide = {}
        super().__init__(master, app)

    def _build_ui(self):
        self._page_header("Manage Users",
                           "Add and update user records, scan a student ID card with your webcam, "
                           "manage profile photos, and set or reset passwords.")

        content = ttk.Frame(self)
        content.pack(fill="both", expand=True)

        body = ttk.Frame(content)
        body.pack(fill="both", expand=True)

        left = ttk.Frame(body)
        left.pack(side="left", fill="both", expand=True)

        preview_outer, preview_card = shadow_wrap(body)
        preview_outer.pack(side="right", fill="y", padx=(14, 0))
        right = tk.Frame(preview_card, bg=theme.SURFACE, width=250)
        right.pack(fill="both", expand=True, padx=14, pady=14)

        tk.Label(right, text="SELECTED USER", bg=theme.SURFACE, fg=theme.MUTED_TEXT,
                 font=(theme.FONT_FAMILY, 8, "bold")).pack(anchor="w")

        self.avatar_canvas = tk.Canvas(right, width=self.AVATAR_SIZE, height=self.AVATAR_SIZE,
                                        highlightthickness=0, bg=theme.NEUTRAL)
        self.avatar_canvas.pack(pady=(8, 6))
        self._avatar_photo = None

        self.user_name_lbl = tk.Label(right, text="No user selected", bg=theme.SURFACE, fg=theme.TEXT,
                                       font=(theme.FONT_FAMILY, 12, "bold"), wraplength=210, justify="center")
        self.user_name_lbl.pack()
        self.user_role_lbl = tk.Label(right, text="", bg=theme.SURFACE, fg=theme.MUTED_TEXT,
                                       font=(theme.FONT_FAMILY, 9))
        self.user_role_lbl.pack(pady=(0, 10))

        ttk.Button(right, text="Upload Photo", style="Neutral.TButton",
                   command=self.upload_photo).pack(fill="x", pady=(0, 8))

        self.pw_status_lbl = tk.Label(right, text="", bg=theme.SURFACE, fg=theme.MUTED_TEXT,
                                       font=(theme.FONT_FAMILY, 9, "bold"), wraplength=210, justify="left")
        self.pw_status_lbl.pack(anchor="w", pady=(2, 6))
        ttk.Button(right, text="Set / Reset Password", style="Primary.TButton",
                   command=self.open_password_dialog).pack(fill="x")

        tk.Frame(right, bg=theme.BORDER, height=1).pack(fill="x", pady=12)

        tk.Label(right, text="BARCODE PREVIEW", bg=theme.SURFACE, fg=theme.MUTED_TEXT,
                 font=(theme.FONT_FAMILY, 8, "bold")).pack(anchor="w", pady=(0, 8))
        self.barcode_canvas = tk.Canvas(right, width=250, height=100, highlightthickness=0,
                                         bg=theme.SURFACE)
        self.barcode_canvas.pack()
        self._barcode_photo = None
        self._draw_barcode_placeholder("Select a user\nor scan a card")

        form = ttk.LabelFrame(left, text="Add / Update User Record",
                               style="Card.TLabelframe", padding=12)
        form.pack(fill="x", pady=(0, 10))

        ttk.Label(form, text="Name:").grid(row=0, column=0, padx=4, pady=5, sticky="w")
        self.name_entry = ttk.Entry(form, width=22)
        self.name_entry.grid(row=0, column=1, padx=4, pady=5)

        ttk.Label(form, text="Role:").grid(row=0, column=2, padx=4, pady=5, sticky="w")
        self.role_cb = ttk.Combobox(form, state="readonly", width=12,
                                     values=["Student", "Faculty", "Staff", "Admin"])
        self.role_cb.current(0)
        self.role_cb.grid(row=0, column=3, padx=4, pady=5)

        ttk.Label(form, text="Email:").grid(row=0, column=4, padx=4, pady=5, sticky="w")
        self.email_entry = ttk.Entry(form, width=22)
        self.email_entry.grid(row=0, column=5, padx=4, pady=5)

        ttk.Label(form, text="Student ID:").grid(row=1, column=0, padx=4, pady=5, sticky="w")
        self.sid_var = tk.StringVar()
        self.sid_entry = ttk.Entry(form, width=22, textvariable=self.sid_var)
        self.sid_entry.grid(row=1, column=1, padx=4, pady=5)
        self.sid_var.trace_add("write", self._auto_upper_sid)
        ttk.Label(form, text="format: 23WMR12345", style="Muted.TLabel").grid(
            row=1, column=1, padx=(4, 0), pady=(24, 0), sticky="w")

        ttk.Label(form, text="Expiry Date:").grid(row=1, column=2, padx=4, pady=5, sticky="w")
        self.expiry_entry = DateEntry(form, order="dmy", width=11)
        self.expiry_entry.grid(row=1, column=3, padx=4, pady=5, sticky="w")
        ttk.Label(form, text="format: DD-MM-YYYY", style="Muted.TLabel").grid(
            row=1, column=3, padx=(4, 0), pady=(24, 0), sticky="w")

        ttk.Label(form, text="Barcode No.:").grid(row=1, column=4, padx=4, pady=5, sticky="w")
        self.barcode_entry = ttk.Entry(form, width=18)
        self.barcode_entry.grid(row=1, column=5, padx=4, pady=5)
        self.barcode_entry.bind("<KeyRelease>", lambda e: self._preview_typed_barcode())

        btns = ttk.Frame(form)
        btns.grid(row=2, column=0, columnspan=6, pady=(10, 2))
        ttk.Button(btns, text="\U0001F4F7 Scan ID Card (Webcam)", style="Success.TButton",
                   command=self.open_scanner).pack(side="left", padx=4)
        ttk.Button(btns, text="Add New User", style="Primary.TButton",
                   command=self.add_user).pack(side="left", padx=4)
        ttk.Button(btns, text="Update Selected", style="Neutral.TButton",
                   command=self.update_user).pack(side="left", padx=4)
        ttk.Button(btns, text="Delete Selected", style="Danger.TButton",
                   command=self.delete_user).pack(side="left", padx=4)
        ttk.Button(btns, text="Clear Form", style="Ghost.TButton",
                   command=self._clear_form).pack(side="left", padx=4)

        table_header = ttk.Frame(left)
        table_header.pack(fill="x", pady=(0, 4))
        self.result_lbl = ttk.Label(table_header, style="Muted.TLabel", text="")
        self.result_lbl.pack(side="right")

        table_wrap = ttk.Frame(left, style="Surface.TFrame")
        table_wrap.pack(fill="both", expand=True)
        columns = ("id", "name", "role", "email", "student_id", "expiry_date",
                   "barcode_number", "password_status")
        self.tree = ttk.Treeview(table_wrap, columns=columns, show="headings", height=12)
        headers = ["ID", "Name", "Role", "Email", "Student ID", "Expiry", "Barcode No.", "Password"]
        widths = [36, 140, 75, 160, 95, 85, 100, 90]
        for c, h, w in zip(columns, headers, widths):
            self.tree.heading(c, text=h)
            self.tree.column(c, width=w, anchor="center")
        self.tree.pack(fill="both", expand=True)
        self._setup_tree(self.tree)
        self.tree.tag_configure("pw_set", foreground=theme.SUCCESS)
        self.tree.tag_configure("pw_unset", foreground=theme.MUTED_TEXT)
        self.tree.bind("<<TreeviewSelect>>", self._on_select)
        self._empty_state = EmptyState(
            table_wrap, icon="\U0001F465", title="No users yet",
            subtitle="Add your first user with the form above, or scan a student ID card.")

        showcase_outer, showcase_card = shadow_wrap(content)
        showcase_outer.pack(fill="x", pady=(14, 0))
        showcase_inner = tk.Frame(showcase_card, bg=theme.SURFACE)
        showcase_inner.pack(fill="both", expand=True, padx=14, pady=12)
        tk.Label(showcase_inner, text="USER DIRECTORY SHOWCASE", bg=theme.SURFACE, fg=theme.MUTED_TEXT,
                 font=(theme.FONT_FAMILY, 8, "bold")).pack(anchor="w", pady=(0, 6))
        self.directory_carousel = ImageCarousel(showcase_inner, width=680, height=150,
                                                 autoplay_ms=5000, on_select=self._select_from_carousel)
        self.directory_carousel.pack()

    # ---- avatar preview ----------------------------------------------------
    def _render_avatar(self, user=None):
        self.avatar_canvas.delete("all")
        size = self.AVATAR_SIZE
        if user is None:
            self.avatar_canvas.create_rectangle(0, 0, size, size, fill=theme.NEUTRAL, outline="")
            self.avatar_canvas.create_text(size / 2, size / 2, text="?",
                                            font=(theme.FONT_FAMILY, 26, "bold"), fill=theme.MUTED_TEXT)
            return
        custom = user["profile_picture"] if "profile_picture" in user.keys() else None
        path = assets.get_avatar("user", user["id"], user["name"], role=user["role"], custom_path=custom)
        from PIL import Image, ImageTk
        img = Image.open(path).resize((size, size), Image.LANCZOS)
        self._avatar_photo = ImageTk.PhotoImage(img)
        self.avatar_canvas.create_image(0, 0, anchor="nw", image=self._avatar_photo)

    def _update_password_status(self, user):
        has_pw = self.app.user_mgr.has_password(user["id"])
        if has_pw:
            self.pw_status_lbl.configure(text="\u2713 Password set", foreground=theme.SUCCESS)
        else:
            self.pw_status_lbl.configure(
                text="No password yet - claimed on the user's first student-portal sign-in.",
                foreground=theme.MUTED_TEXT)

    # ---- barcode preview -------------------------------------------------
    def _draw_barcode_placeholder(self, message):
        self.barcode_canvas.delete("all")
        self.barcode_canvas.create_rectangle(0, 0, 250, 100, fill=theme.NEUTRAL, outline="")
        self.barcode_canvas.create_text(125, 50, text=message, fill=theme.MUTED_TEXT,
                                         font=(theme.FONT_FAMILY, 9), justify="center")

    def _show_barcode_for(self, number):
        path = barcode_gen.get_barcode_image(number) if number else None
        if not path:
            self._draw_barcode_placeholder("No barcode number\non file for this user")
            return
        from PIL import Image, ImageTk
        img = Image.open(path)
        img.thumbnail((240, 90))
        self._barcode_photo = ImageTk.PhotoImage(img)
        self.barcode_canvas.delete("all")
        self.barcode_canvas.create_image(125, 50, image=self._barcode_photo)

    def _preview_typed_barcode(self):
        self._show_barcode_for(self.barcode_entry.get().strip())

    def _auto_upper_sid(self, *_args):
        current = self.sid_var.get()
        upper = current.upper()
        if upper != current:
            cursor = self.sid_entry.index("insert")
            self.sid_var.set(upper)
            self.sid_entry.icursor(cursor)

    # ---- directory showcase carousel ---------------------------------------
    def _select_from_carousel(self, index):
        if index < len(self._directory_slide_ids):
            uid = self._directory_slide_ids[index]
            if self.tree.exists(uid):
                self.tree.selection_set(uid)
                self.tree.see(uid)

    # ---- selection / form helpers -----------------------------------------
    def _on_select(self, _event):
        sel = self.tree.selection()
        if not sel:
            return
        u = self.app.user_mgr.get_user(int(sel[0]))
        if u is None:
            return
        self._selected_id = u["id"]
        self.name_entry.delete(0, "end"); self.name_entry.insert(0, u["name"])
        self.role_cb.set(u["role"])
        self.email_entry.delete(0, "end"); self.email_entry.insert(0, u["email"] or "")
        self.sid_entry.delete(0, "end"); self.sid_entry.insert(0, u["student_id"] or "")
        self.expiry_entry.delete(0, "end"); self.expiry_entry.insert(0, u["expiry_date"] or "")
        self.barcode_entry.delete(0, "end"); self.barcode_entry.insert(0, u["barcode_number"] or "")
        self._show_barcode_for(u["barcode_number"])
        self.user_name_lbl.configure(text=u["name"])
        self.user_role_lbl.configure(text=u["role"])
        self._render_avatar(u)
        self._update_password_status(u)
        if u["id"] in self._directory_id_to_slide:
            self.directory_carousel.go_to(self._directory_id_to_slide[u["id"]])

    def _clear_form(self):
        self._selected_id = None
        self.tree.selection_remove(self.tree.selection())
        for entry in (self.name_entry, self.email_entry, self.sid_entry,
                      self.expiry_entry, self.barcode_entry):
            entry.delete(0, "end")
        self.role_cb.current(0)
        self._draw_barcode_placeholder("Select a user\nor scan a card")
        self.user_name_lbl.configure(text="No user selected")
        self.user_role_lbl.configure(text="")
        self.pw_status_lbl.configure(text="")
        self._render_avatar(None)

    def _collect_form(self):
        return dict(
            name=self.name_entry.get().strip(),
            role=self.role_cb.get(),
            email=self.email_entry.get().strip(),
            student_id=self.sid_entry.get().strip().upper(),
            expiry_date=self.expiry_entry.get().strip(),
            barcode_number=self.barcode_entry.get().strip(),
        )

    def _missing_user_fields(self, data):
        labels = {
            "name": "Name",
            "role": "Role",
            "email": "Email",
            "student_id": "Student ID",
            "expiry_date": "Expiry Date",
            "barcode_number": "Barcode No.",
        }
        return [label for key, label in labels.items() if not data.get(key)]

    # ---- webcam scan -------------------------------------------------------
    def open_scanner(self):
        CameraScanDialog(self, on_result=self._apply_scan_result)

    def _apply_scan_result(self, fields):
        """Called immediately after each capture in the scan dialog - fills
        in whatever was detected. Student ID cards don't print an email or
        role, so those two are auto-filled from the student ID instead of
        being left blank (still editable, same as every other field)."""
        if fields.get("name"):
            self.name_entry.delete(0, "end"); self.name_entry.insert(0, fields["name"])
        if fields.get("student_id"):
            self.sid_entry.delete(0, "end"); self.sid_entry.insert(0, fields["student_id"])
            self.role_cb.set(self.app.user_mgr.DEFAULT_SCAN_ROLE)
            if not self.email_entry.get().strip():
                suggested = self.app.user_mgr.suggest_email(fields["student_id"])
                if suggested:
                    self.email_entry.delete(0, "end"); self.email_entry.insert(0, suggested)
        if fields.get("expiry_date"):
            self.expiry_entry.delete(0, "end"); self.expiry_entry.insert(0, fields["expiry_date"])
        if fields.get("barcode_number"):
            self.barcode_entry.delete(0, "end"); self.barcode_entry.insert(0, fields["barcode_number"])
            self._show_barcode_for(fields["barcode_number"])

    # ---- CRUD --------------------------------------------------------------
    def refresh(self):
        for row in self.tree.get_children():
            self.tree.delete(row)
        users = self.app.user_mgr.list_users()
        for u in users:
            has_pw = self.app.user_mgr.has_password(u["id"])
            self.tree.insert("", "end", iid=u["id"], values=(
                u["id"], u["name"], u["role"], u["email"] or "",
                u["student_id"] or "", u["expiry_date"] or "", u["barcode_number"] or "",
                "Set" if has_pw else "Not set"
            ), tags=("pw_set" if has_pw else "pw_unset",))
        restripe(self.tree)
        count = len(users)
        self.result_lbl.configure(text=f"{count} user{'s' if count != 1 else ''}")
        if count:
            self._empty_state.hide()
        else:
            self._empty_state.show()

        paths = [assets.get_person_card(
                    "user", u["id"], u["name"], role=u["role"],
                    subtitle=f"{u['role']}  •  {u['student_id'] or u['email'] or ''}",
                    status="Password set" if self.app.user_mgr.has_password(u["id"]) else "No password set",
                    custom_path=u["profile_picture"] if "profile_picture" in u.keys() else None)
                 for u in users]
        captions = [f"{u['name']}  ({u['role']})" for u in users]
        self._directory_slide_ids = [u["id"] for u in users]
        self._directory_id_to_slide = {uid: i for i, uid in enumerate(self._directory_slide_ids)}
        self.directory_carousel.set_slides(paths, captions)

        if self._selected_id is not None:
            u = self.app.user_mgr.get_user(self._selected_id)
            if u:
                self._update_password_status(u)

    def add_user(self):
        data = self._collect_form()
        missing = self._missing_user_fields(data)
        if missing:
            messagebox.showwarning("Missing info", "Please fill in: " + ", ".join(missing) + ".")
            return
        if not self.app.user_mgr.validate_email(data["email"]):
            messagebox.showwarning("Invalid email", "Please enter a valid email address.")
            return
        if not confirm("Confirm Add User", f"Add new user '{data['name']}' ({data['role']})?"):
            return
        try:
            self.app.user_mgr.add_user(**data)
        except ValueError as exc:
            messagebox.showerror("Invalid data", str(exc))
            return
        self.toast(f"User '{data['name']}' added.")
        self._clear_form()
        self.refresh()

    def update_user(self):
        if self._selected_id is None:
            messagebox.showwarning("No selection", "Select a user first.")
            return
        data = self._collect_form()
        missing = self._missing_user_fields(data)
        if missing:
            messagebox.showwarning("Missing info", "Please fill in: " + ", ".join(missing) + ".")
            return
        if not self.app.user_mgr.validate_email(data["email"]):
            messagebox.showwarning("Invalid email", "Please enter a valid email address.")
            return
        if not confirm("Confirm Update", f"Update record for '{data['name']}'?"):
            return
        try:
            self.app.user_mgr.update_user(self._selected_id, **data)
        except ValueError as exc:
            messagebox.showerror("Invalid data", str(exc))
            return
        self.toast("User record updated.")
        self.refresh()

    def delete_user(self):
        if self._selected_id is None:
            messagebox.showwarning("No selection", "Select a user first.")
            return
        u = self.app.user_mgr.get_user(self._selected_id)
        if confirm("Delete User", f"Delete '{u['name']}'? This cannot be undone.", danger=True):
            self.app.user_mgr.delete_user(self._selected_id)
            self._clear_form()
            self.refresh()

    # ---- photo & password management ---------------------------------------
    def upload_photo(self):
        if self._selected_id is None:
            messagebox.showwarning("No selection", "Select a user first.")
            return
        u = self.app.user_mgr.get_user(self._selected_id)
        path = filedialog.askopenfilename(
            title=f"Choose a profile photo for {u['name']}",
            filetypes=[("Image files", "*.png *.jpg *.jpeg *.bmp *.gif"), ("All files", "*.*")],
        )
        if not path:
            return
        try:
            saved_path = assets.save_profile_photo("user", u["id"], path)
            self.app.user_mgr.update_profile_picture(u["id"], saved_path)
        except Exception as exc:
            messagebox.showerror("Upload failed", str(exc))
            return
        self.toast(f"Profile photo updated for '{u['name']}'.")
        self.refresh()
        self.tree.selection_set(u["id"])
        self.tree.see(u["id"])

    def open_password_dialog(self):
        if self._selected_id is None:
            messagebox.showwarning("No selection", "Select a user first.")
            return
        u = self.app.user_mgr.get_user(self._selected_id)
        SetPasswordDialog(self, u["name"], on_submit=lambda pw: self._do_set_password(u["id"], u["name"], pw))

    def _do_set_password(self, user_id, name, new_password):
        self.app.user_mgr.set_password(user_id, new_password)  # raises ValueError if too short
        self.toast(f"Password for '{name}' has been set.")
        self.refresh()
        self.tree.selection_set(user_id)
        self.tree.see(user_id)


# ==========================================================================
# Usage & Maintenance tab (module e)
# ==========================================================================
class MaintenanceTab(BaseTab):
    def _build_ui(self):
        self._page_header("Usage & Maintenance",
                           "Log issues, track repairs, and record check-ins and check-outs.")

        top = ttk.PanedWindow(self, orient="horizontal")
        top.pack(fill="both", expand=True)

        # ---- Maintenance panel ----
        maint_frame = ttk.LabelFrame(top, text="Maintenance Logs", style="Card.TLabelframe", padding=10)
        top.add(maint_frame, weight=1)

        form = ttk.Frame(maint_frame)
        form.pack(fill="x")
        ttk.Label(form, text="Facility:").grid(row=0, column=0, padx=3, pady=4, sticky="w")
        self.facility_cb = ttk.Combobox(form, state="readonly", width=22)
        self.facility_cb.grid(row=0, column=1, padx=3, pady=4)
        ttk.Label(form, text="Reported by:").grid(row=0, column=2, padx=3, pady=4, sticky="w")
        self.reporter_entry = ttk.Entry(form, width=16)
        self.reporter_entry.grid(row=0, column=3, padx=3, pady=4)
        ttk.Label(form, text="Description:").grid(row=1, column=0, padx=3, pady=4, sticky="w")
        self.desc_entry = ttk.Entry(form, width=40)
        self.desc_entry.grid(row=1, column=1, columnspan=3, padx=3, pady=4, sticky="we")
        ttk.Button(form, text="Log Issue", style="Primary.TButton",
                   command=self.log_issue).grid(row=1, column=4, padx=4)

        cols = ("id", "facility", "date", "description", "status")
        maint_table_wrap = ttk.Frame(maint_frame, style="Surface.TFrame")
        maint_table_wrap.pack(fill="both", expand=True, pady=8)
        self.maint_tree = ttk.Treeview(maint_table_wrap, columns=cols, show="headings", height=12)
        for c, h, w in zip(cols, ["ID", "Facility", "Date", "Description", "Status"], [30, 110, 80, 220, 90]):
            self.maint_tree.heading(c, text=h)
            self.maint_tree.column(c, width=w, anchor="center" if c != "description" else "w")
        self.maint_tree.pack(fill="both", expand=True)
        self._setup_tree(self.maint_tree)
        self._maint_empty = EmptyState(
            maint_table_wrap, icon="\U0001F527", title="No maintenance logs",
            subtitle="Log an issue using the form above to start tracking repairs.")

        mbtns = ttk.Frame(maint_frame)
        mbtns.pack(fill="x")
        ttk.Button(mbtns, text="Mark In Progress", style="Neutral.TButton",
                   command=lambda: self.set_log_status("In Progress")).pack(side="left", padx=3)
        ttk.Button(mbtns, text="Mark Resolved", style="Success.TButton",
                   command=lambda: self.set_log_status("Resolved")).pack(side="left", padx=3)

        # ---- Usage panel ----
        usage_frame = ttk.LabelFrame(top, text="Usage Logs (Check-in / Check-out)",
                                      style="Card.TLabelframe", padding=10)
        top.add(usage_frame, weight=1)

        uform = ttk.Frame(usage_frame)
        uform.pack(fill="x")
        ttk.Label(uform, text="Facility:").grid(row=0, column=0, padx=3, pady=4, sticky="w")
        self.usage_facility_cb = ttk.Combobox(uform, state="readonly", width=22)
        self.usage_facility_cb.grid(row=0, column=1, padx=3, pady=4)
        ttk.Button(uform, text="Check In", style="Primary.TButton",
                   command=self.check_in).grid(row=0, column=2, padx=4)

        ucols = ("id", "facility", "check_in", "check_out", "notes")
        usage_table_wrap = ttk.Frame(usage_frame, style="Surface.TFrame")
        usage_table_wrap.pack(fill="both", expand=True, pady=8)
        self.usage_tree = ttk.Treeview(usage_table_wrap, columns=ucols, show="headings", height=12)
        for c, h, w in zip(ucols, ["ID", "Facility", "Check In", "Check Out", "Notes"], [30, 110, 140, 140, 120]):
            self.usage_tree.heading(c, text=h)
            self.usage_tree.column(c, width=w, anchor="center")
        self.usage_tree.pack(fill="both", expand=True)
        self._setup_tree(self.usage_tree)
        self._usage_empty = EmptyState(
            usage_table_wrap, icon="\U0001F550", title="No usage logs",
            subtitle="Check in to a facility above to start a usage log.")

        ttk.Button(usage_frame, text="Check Out Selected", style="Neutral.TButton",
                   command=self.check_out).pack(anchor="w")

    def _facility_map(self):
        facilities = self.app.facility_mgr.list_facilities()
        self._facilities = {f"{f['name']} ({f['category']})": f["id"] for f in facilities}
        self.facility_cb["values"] = list(self._facilities.keys())
        self.usage_facility_cb["values"] = list(self._facilities.keys())

    def refresh(self):
        self._facility_map()
        for row in self.maint_tree.get_children():
            self.maint_tree.delete(row)
        maint_logs = self.app.maintenance_mgr.list_logs()
        for m in maint_logs:
            self.maint_tree.insert("", "end", iid=m["id"], values=(
                m["id"], m["facility_name"], m["log_date"], m["description"] or "", m["status"]
            ))
        restripe(self.maint_tree)
        (self._maint_empty.hide if maint_logs else self._maint_empty.show)()

        for row in self.usage_tree.get_children():
            self.usage_tree.delete(row)
        usage_logs = self.app.usage_mgr.list_logs()
        for u in usage_logs:
            self.usage_tree.insert("", "end", iid=u["id"], values=(
                u["id"], u["facility_name"], u["check_in"] or "", u["check_out"] or "", u["notes"] or ""
            ))
        restripe(self.usage_tree)
        (self._usage_empty.hide if usage_logs else self._usage_empty.show)()

    def log_issue(self):
        label = self.facility_cb.get()
        desc = self.desc_entry.get().strip()
        reporter = self.reporter_entry.get().strip()
        if not label or not desc or not reporter:
            messagebox.showwarning("Missing", "Please fill in facility, reporter, and description.")
            return
        if not confirm("Confirm Maintenance Log",
                       f"Log a maintenance issue for '{label}'?\n\n"
                       f"Description: {desc}\nReported by: {reporter}\n\n"
                       "This will mark the facility as 'Under Maintenance'."):
            return
        try:
            self.app.maintenance_mgr.log_issue(self._facilities[label], desc, reporter)
        except ValueError as exc:
            messagebox.showerror("Invalid data", str(exc))
            return
        self.desc_entry.delete(0, "end")
        self.reporter_entry.delete(0, "end")
        self.refresh()
        self.app.refresh_all_booking_tabs()
        self.app.facility_tab.refresh()
        self.app.refresh_dashboard()

    def set_log_status(self, status):
        sel = self.maint_tree.selection()
        if not sel:
            messagebox.showwarning("No selection", "Select a log entry.")
            return
        vals = self.maint_tree.item(sel[0], "values")
        if not confirm(f"Mark as {status}",
                       f"Mark the maintenance log for '{vals[1]}' as '{status}'?"):
            return
        self.app.maintenance_mgr.update_status(int(sel[0]), status)
        self.refresh()
        self.app.facility_tab.refresh()
        self.app.refresh_dashboard()

    def check_in(self):
        label = self.usage_facility_cb.get()
        if not label:
            messagebox.showwarning("Missing", "Choose a facility.")
            return
        if not confirm("Confirm Check-In", f"Check in to '{label}' now?"):
            return
        self.app.usage_mgr.check_in(self._facilities[label])
        self.refresh()

    def check_out(self):
        sel = self.usage_tree.selection()
        if not sel:
            messagebox.showwarning("No selection", "Select a usage log entry.")
            return
        vals = self.usage_tree.item(sel[0], "values")
        if not confirm("Confirm Check-Out", f"Check out of '{vals[1]}' now?"):
            return
        self.app.usage_mgr.check_out(int(sel[0]))
        self.refresh()


# ==========================================================================
# Dashboard tab (extra feature)
# ==========================================================================
class DashboardTab(BaseTab):
    PADDING = 16

    def _build_ui(self):
        header_wrap = tk.Frame(self, bg=theme.BG)
        header_wrap.pack(fill="x")
        title_box = tk.Frame(header_wrap, bg=theme.BG)
        title_box.pack(side="left", fill="x", expand=True)
        tk.Label(title_box, text=APP_TITLE, bg=theme.BG, fg=theme.TEXT,
                 font=(theme.FONT_FAMILY, 20, "bold")).pack(anchor="w")
        tk.Label(title_box, text="A quick look at everything happening across campus facilities today.",
                 bg=theme.BG, fg=theme.MUTED_TEXT, font=(theme.FONT_FAMILY, 10)).pack(anchor="w", pady=(2, 0))
        ttk.Button(header_wrap, text="Refresh", style="Ghost.TButton",
                   command=self.refresh).pack(side="right", anchor="n")
        tk.Frame(self, bg=theme.PRIMARY, height=3).pack(fill="x", pady=(10, 16))

        self.stats_frame = tk.Frame(self, bg=theme.BG)
        self.stats_frame.pack(fill="x")

        body = ttk.Frame(self)
        body.pack(fill="both", expand=True, pady=(16, 0))

        left = ttk.Frame(body)
        left.pack(side="left", fill="both", expand=True)

        carousel_outer, carousel_card = shadow_wrap(body)
        carousel_outer.pack(side="right", fill="y", padx=(14, 0))
        right = tk.Frame(carousel_card, bg=theme.SURFACE)
        right.pack(fill="both", expand=True, padx=14, pady=14)
        tk.Label(right, text="FACILITIES SHOWCASE", bg=theme.SURFACE, fg=theme.MUTED_TEXT,
                 font=(theme.FONT_FAMILY, 8, "bold")).pack(anchor="w", pady=(0, 6))
        self.carousel = ImageCarousel(right, width=340, height=170)
        self.carousel.pack()

        tk.Label(left, text="Upcoming Approved Bookings (next 3 days)", bg=theme.BG, fg=theme.TEXT,
                  font=(theme.FONT_FAMILY, 12, "bold")).pack(anchor="w", pady=(0, 8))
        cols = ("facility", "user", "date", "start", "end")
        self.tree = ttk.Treeview(left, columns=cols, show="headings", height=10)
        for c, h in zip(cols, ["Facility", "Requested By", "Date", "Start", "End"]):
            self.tree.heading(c, text=h)
            self.tree.column(c, width=140, anchor="center")
        self.tree.pack(fill="both", expand=True)
        self._setup_tree(self.tree)

    def refresh(self):
        for w in self.stats_frame.winfo_children():
            w.destroy()
        facilities = self.app.facility_mgr.list_facilities()
        bookings = self.app.booking_mgr.list_bookings()
        pending = sum(1 for b in bookings if b["status"] == "Pending")
        approved = sum(1 for b in bookings if b["status"] == "Approved")
        maintenance = sum(1 for f in facilities if f["condition"] in ("Under Maintenance", "Out of Service"))

        cards = [
            ("\U0001F3E2", "Total Facilities", len(facilities)),
            ("\U0001F4C5", "Total Bookings", len(bookings)),
            ("\u23F3", "Pending Requests", pending),
            ("\u2705", "Approved Bookings", approved),
            ("\U0001F6E0", "Under Maintenance", maintenance),
        ]
        for i, (icon, label, value) in enumerate(cards):
            accent = theme.STAT_ACCENTS[i % len(theme.STAT_ACCENTS)]
            card = StatCard(self.stats_frame, icon, value, label, accent=accent)
            card.outer.grid(row=0, column=i, padx=6, sticky="we")
            self.stats_frame.grid_columnconfigure(i, weight=1)

        for row in self.tree.get_children():
            self.tree.delete(row)
        for b in self.app.booking_mgr.upcoming_bookings(days_ahead=3):
            self.tree.insert("", "end", values=(
                b["facility_name"], b["user_name"], b["booking_date"], b["start_time"], b["end_time"]
            ))
        restripe(self.tree)

        paths = [assets.get_facility_card(f) for f in facilities]
        captions = [facility_caption(f) for f in facilities]
        self.carousel.set_slides(paths, captions)


# ==========================================================================
# Reports tab (extra feature)
# ==========================================================================
class ReportsTab(BaseTab):
    def _build_ui(self):
        self._page_header("Facility Utilization Report",
                           "See booking activity per facility and export records to CSV.")
        cols = ("name", "category", "total", "approved", "cancelled")
        self.tree = ttk.Treeview(self, columns=cols, show="headings", height=14)
        for c, h in zip(cols, ["Facility", "Category", "Total Bookings", "Approved", "Cancelled"]):
            self.tree.heading(c, text=h)
            self.tree.column(c, width=140, anchor="center")
        self.tree.pack(fill="both", expand=True, pady=10)
        self._setup_tree(self.tree)

        btns = ttk.Frame(self)
        btns.pack(fill="x")
        ttk.Button(btns, text="Refresh", style="Neutral.TButton",
                   command=self.refresh).pack(side="left", padx=4)
        ttk.Button(btns, text="Export Bookings to CSV", style="Primary.TButton",
                   command=self.export_csv).pack(side="left", padx=4)

    def refresh(self):
        for row in self.tree.get_children():
            self.tree.delete(row)
        for r in self.app.facility_mgr.utilization_report():
            self.tree.insert("", "end", values=(
                r["name"], r["category"], r["total_bookings"] or 0,
                r["approved"] or 0, r["cancelled"] or 0
            ))
        restripe(self.tree)

    def export_csv(self):
        if not confirm("Export Bookings", "Export all bookings to a CSV file?"):
            return
        path = filedialog.asksaveasfilename(defaultextension=".csv",
                                             filetypes=[("CSV files", "*.csv")],
                                             initialfile="bookings_export.csv")
        if not path:
            return
        bookings = self.app.booking_mgr.list_bookings()
        with open(path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["ID", "Facility", "Category", "Requested By", "Date",
                              "Start", "End", "Purpose", "Status"])
            for b in bookings:
                writer.writerow([b["id"], b["facility_name"], b["category"], b["user_name"],
                                  b["booking_date"], b["start_time"], b["end_time"],
                                  b["purpose"], b["status"]])
        self.toast(f"Bookings exported to: {path}")


# ==========================================================================
# Login window - admin-only gate shown before the main application
# ==========================================================================
class LoginWindow(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"Sign In - {APP_TITLE}")
        self.geometry("1300x780")
        self.resizable(False, False)
        theme.apply_theme(self)
        self.configure(bg=theme.BG)

        self.authenticated = False
        self.username = None
        self.login_role = None          # "admin" or "student", once signed in
        self.student_user = None        # the users-table row for a student sign-in

        self.db = Database()
        self.auth_mgr = AuthManager(self.db)
        self.user_mgr = UserManager(self.db)
        self.student_auth = StudentAuthManager(self.db, self.user_mgr)

        self._mode = "admin"
        self._build_ui()
        self.protocol("WM_DELETE_WINDOW", self._on_cancel)

    def _build_ui(self):
        center = tk.Frame(self, bg=theme.BG)
        center.pack(expand=True)

        card_shadow, card = shadow_wrap(center)
        card_shadow.pack(padx=10, pady=10)
        card.pack_propagate(False)
        card.configure(width=860, height=560)

        row = tk.Frame(card, bg=theme.SURFACE)
        row.pack(fill="both", expand=True)

        # ---- left: gradient brand panel (baked-in title/tagline image) ----
        from PIL import Image, ImageTk
        panel_size = (340, 560)
        panel_path = assets.get_brand_panel(panel_size, title="Facilities Hub",
                                             subtitle="Book smarter. Manage better.")
        self._brand_photo = ImageTk.PhotoImage(Image.open(panel_path))
        brand = tk.Label(row, image=self._brand_photo, bd=0)
        brand.pack(side="left", fill="y")

        # ---- right: sign-in form ----
        wrap = tk.Frame(row, bg=theme.SURFACE, width=520)
        wrap.pack(side="left", fill="both", expand=True)
        inner = tk.Frame(wrap, bg=theme.SURFACE)
        inner.place(relx=0.5, rely=0.5, anchor="center")

        # ---- mode switch: Staff/Admin vs Student ----
        toggle_row = tk.Frame(inner, bg=theme.SURFACE)
        toggle_row.pack(anchor="w", pady=(0, 20))
        self.admin_mode_btn = ttk.Button(toggle_row, text="Staff / Admin", width=14,
                                          command=lambda: self._set_mode("admin"))
        self.admin_mode_btn.pack(side="left")
        self.student_mode_btn = ttk.Button(toggle_row, text="Student", width=14,
                                            command=lambda: self._set_mode("student"))
        self.student_mode_btn.pack(side="left", padx=(6, 0))

        self.form_frame = tk.Frame(inner, bg=theme.SURFACE, width=340)
        self.form_frame.pack(fill="both")

        self._build_admin_form()
        self._build_student_form()
        self._set_mode("admin")

    # ---- admin (staff) sign-in form ---------------------------------------
    def _build_admin_form(self):
        f = self.admin_form = tk.Frame(self.form_frame, bg=theme.SURFACE)

        tk.Label(f, text="Welcome back", bg=theme.SURFACE, fg=theme.TEXT,
                 font=(theme.FONT_FAMILY, 18, "bold")).pack(anchor="w")
        tk.Label(f, text="Sign in with your administrator account to continue.",
                 bg=theme.SURFACE, fg=theme.MUTED_TEXT, wraplength=320, justify="left",
                 font=(theme.FONT_FAMILY, 9)).pack(anchor="w", pady=(4, 26))

        tk.Label(f, text="Username", bg=theme.SURFACE, fg=theme.TEXT,
                 font=(theme.FONT_FAMILY, 9, "bold")).pack(anchor="w")
        self.username_entry = ttk.Entry(f, width=30)
        self.username_entry.pack(pady=(3, 14), fill="x")

        tk.Label(f, text="Password", bg=theme.SURFACE, fg=theme.TEXT,
                 font=(theme.FONT_FAMILY, 9, "bold")).pack(anchor="w")
        pw_row = tk.Frame(f, bg=theme.SURFACE)
        pw_row.pack(fill="x", pady=(3, 4))
        self.password_entry = ttk.Entry(pw_row, show="\u2022")
        self.password_entry.pack(side="left", fill="x", expand=True)
        self._show_pw = False
        self.toggle_btn = ttk.Button(pw_row, text="Show", width=6, style="Neutral.TButton",
                                      command=self._toggle_pw)
        self.toggle_btn.pack(side="left", padx=(6, 0))

        self.error_label = tk.Label(f, text="", bg=theme.SURFACE, fg=theme.DANGER,
                                     font=(theme.FONT_FAMILY, 9), wraplength=280, justify="left")
        self.error_label.pack(anchor="w", pady=(6, 12))

        ttk.Button(f, text="Sign In", style="Primary.TButton",
                   command=self._attempt_login).pack(fill="x")

        tk.Label(f, text=f"Default admin login: {AuthManager.DEFAULT_USERNAME} / "
                         f"{AuthManager.DEFAULT_PASSWORD}",
                 bg=theme.SURFACE, fg=theme.MUTED_TEXT, font=(theme.FONT_FAMILY, 8)).pack(pady=(18, 0))

        self.username_entry.bind("<Return>", lambda e: self.password_entry.focus_set())
        self.password_entry.bind("<Return>", lambda e: self._attempt_login())

    def _toggle_pw(self):
        self._show_pw = not self._show_pw
        self.password_entry.configure(show="" if self._show_pw else "\u2022")
        self.toggle_btn.configure(text="Hide" if self._show_pw else "Show")

    def _attempt_login(self):
        username = self.username_entry.get().strip()
        password = self.password_entry.get()
        if not username or not password:
            self.error_label.configure(text="Please enter both username and password.")
            return
        if self.auth_mgr.verify_login(username, password):
            self.authenticated = True
            self.login_role = "admin"
            self.username = username
            self.db.close()
            self.destroy()
        else:
            self.error_label.configure(text="Invalid username or password. Please try again.")
            self.password_entry.delete(0, "end")
            self.password_entry.focus_set()

    # ---- student sign-in form ----------------------------------------------
    def _build_student_form(self):
        f = self.student_form = tk.Frame(self.form_frame, bg=theme.SURFACE)

        tk.Label(f, text="Student sign in", bg=theme.SURFACE, fg=theme.TEXT,
                 font=(theme.FONT_FAMILY, 18, "bold")).pack(anchor="w")
        tk.Label(f, text="Sign in with your Student ID to book facilities, check "
                          "availability, and manage your profile.",
                 bg=theme.SURFACE, fg=theme.MUTED_TEXT, wraplength=320, justify="left",
                 font=(theme.FONT_FAMILY, 9)).pack(anchor="w", pady=(4, 26))

        tk.Label(f, text="Student ID", bg=theme.SURFACE, fg=theme.TEXT,
                 font=(theme.FONT_FAMILY, 9, "bold")).pack(anchor="w")
        self.sid_var = tk.StringVar()
        self.sid_entry = ttk.Entry(f, width=30, textvariable=self.sid_var)
        self.sid_entry.pack(pady=(3, 14), fill="x")
        self.sid_var.trace_add("write", self._auto_upper_sid)

        tk.Label(f, text="Password", bg=theme.SURFACE, fg=theme.TEXT,
                 font=(theme.FONT_FAMILY, 9, "bold")).pack(anchor="w")
        spw_row = tk.Frame(f, bg=theme.SURFACE)
        spw_row.pack(fill="x", pady=(3, 4))
        self.spassword_entry = ttk.Entry(spw_row, show="\u2022")
        self.spassword_entry.pack(side="left", fill="x", expand=True)
        self._show_spw = False
        self.stoggle_btn = ttk.Button(spw_row, text="Show", width=6, style="Neutral.TButton",
                                       command=self._toggle_spw)
        self.stoggle_btn.pack(side="left", padx=(6, 0))

        self.student_error_label = tk.Label(f, text="", bg=theme.SURFACE, fg=theme.DANGER,
                                             font=(theme.FONT_FAMILY, 9), wraplength=280, justify="left")
        self.student_error_label.pack(anchor="w", pady=(6, 12))

        ttk.Button(f, text="Sign In", style="Primary.TButton",
                   command=self._attempt_student_login).pack(fill="x")

        tk.Label(f, text="First time signing in? Enter your Student ID and choose a "
                          "password (6+ characters) - it will become your account password.",
                 bg=theme.SURFACE, fg=theme.MUTED_TEXT, wraplength=320, justify="left",
                 font=(theme.FONT_FAMILY, 8)).pack(pady=(18, 0), anchor="w")

        self.sid_entry.bind("<Return>", lambda e: self.spassword_entry.focus_set())
        self.spassword_entry.bind("<Return>", lambda e: self._attempt_student_login())

    def _auto_upper_sid(self, *_args):
        current = self.sid_var.get()
        upper = current.upper()
        if upper != current:
            cursor = self.sid_entry.index("insert")
            self.sid_var.set(upper)
            self.sid_entry.icursor(cursor)

    def _toggle_spw(self):
        self._show_spw = not self._show_spw
        self.spassword_entry.configure(show="" if self._show_spw else "\u2022")
        self.stoggle_btn.configure(text="Hide" if self._show_spw else "Show")

    def _attempt_student_login(self):
        student_id = self.sid_entry.get().strip().upper()
        password = self.spassword_entry.get()
        if not student_id or not password:
            self.student_error_label.configure(text="Please enter both Student ID and password.")
            return
        student = self.student_auth.find_student(student_id)
        if student is None:
            self.student_error_label.configure(
                text="No student account found with that Student ID.")
            return
        first_time = not self.user_mgr.has_password(student["id"])
        user = self.student_auth.verify_login(student_id, password)
        if user is None:
            if first_time:
                self.student_error_label.configure(
                    text="Please choose a password of at least 6 characters.")
            else:
                self.student_error_label.configure(
                    text="Incorrect password. Please try again.")
            self.spassword_entry.delete(0, "end")
            self.spassword_entry.focus_set()
            return
        self.authenticated = True
        self.login_role = "student"
        self.student_user = user
        self.db.close()
        self.destroy()

    # ---- mode switching ----------------------------------------------------
    def _set_mode(self, mode):
        self._mode = mode
        is_admin = mode == "admin"
        self.admin_mode_btn.configure(style="Primary.TButton" if is_admin else "Neutral.TButton")
        self.student_mode_btn.configure(style="Neutral.TButton" if is_admin else "Primary.TButton")
        if is_admin:
            self.student_form.pack_forget()
            self.admin_form.pack(fill="both")
            self.username_entry.focus_set()
        else:
            self.admin_form.pack_forget()
            self.student_form.pack(fill="both")
            self.sid_entry.focus_set()

    def _on_cancel(self):
        self.authenticated = False
        try:
            self.db.close()
        except Exception:
            pass
        self.destroy()


# ==========================================================================
# Student portal tabs - booking, availability, and self-service profile.
# Deliberately separate from BookingTab/UserTab: a student may only book
# for themselves, browse (not manage) facilities, and edit their own
# profile - never anyone else's record or the facility master data.
# ==========================================================================
class StudentBookingTab(BaseTab):
    def _build_ui(self):
        self._page_header("Book a Facility",
                           "Reserve a room, sports facility, or piece of equipment for yourself.")

        body = ttk.Frame(self)
        body.pack(fill="both", expand=True)

        left = ttk.Frame(body)
        left.pack(side="left", fill="both", expand=True)

        preview_outer, preview_card = shadow_wrap(body)
        preview_outer.pack(side="right", fill="y", padx=(14, 0))
        right = tk.Frame(preview_card, bg=theme.SURFACE, width=220)
        right.pack(fill="both", expand=True, padx=14, pady=14)
        right.pack_propagate(False)
        tk.Label(right, text="SELECTED FACILITY", bg=theme.SURFACE, fg=theme.MUTED_TEXT,
                 font=(theme.FONT_FAMILY, 8, "bold")).pack(anchor="w")
        self.preview_canvas = tk.Canvas(right, width=200, height=100, highlightthickness=0,
                                         bg=theme.NEUTRAL)
        self.preview_canvas.pack(pady=(8, 8))
        self.preview_name = tk.Label(right, text="No facility selected", bg=theme.SURFACE,
                                      fg=theme.TEXT, font=(theme.FONT_FAMILY, 11, "bold"),
                                      wraplength=200, justify="left")
        self.preview_name.pack(anchor="w")
        self.preview_info = tk.Label(right, text="", bg=theme.SURFACE, fg=theme.MUTED_TEXT,
                                      font=(theme.FONT_FAMILY, 9), wraplength=200, justify="left")
        self.preview_info.pack(anchor="w", pady=(4, 0))

        tk.Frame(right, bg=theme.BORDER, height=1).pack(fill="x", pady=12)

        tk.Label(right, text="FACILITIES SHOWCASE", bg=theme.SURFACE, fg=theme.MUTED_TEXT,
                 font=(theme.FONT_FAMILY, 8, "bold")).pack(anchor="w", pady=(0, 6))
        self.showcase_carousel = ImageCarousel(right, width=200, height=120, autoplay_ms=4500,
                                                on_select=self._select_from_showcase)
        self.showcase_carousel.pack()
        tk.Label(right, text="Browse what's available - click a photo to select it above.",
                 bg=theme.SURFACE, fg=theme.MUTED_TEXT, font=(theme.FONT_FAMILY, 8),
                 wraplength=200, justify="left").pack(anchor="w", pady=(6, 0))

        form = ttk.LabelFrame(left, text="New Booking Request", style="Card.TLabelframe", padding=12)
        form.pack(fill="x", pady=(0, 10))

        picker_row = tk.Frame(form, bg=theme.SURFACE)
        picker_row.pack(fill="x", pady=(0, 12))
        tk.Label(picker_row, text="Category:", bg=theme.SURFACE, fg=theme.TEXT,
                 font=(theme.FONT_FAMILY, 9)).pack(side="left")
        self.category_cb = ttk.Combobox(picker_row, state="readonly", width=14,
                                         values=["Room", "Sports", "Equipment"])
        self.category_cb.set("Room")
        self.category_cb.pack(side="left", padx=(6, 18))
        self.category_cb.bind("<<ComboboxSelected>>", lambda e: self._facility_map())

        tk.Label(picker_row, text="Facility:", bg=theme.SURFACE, fg=theme.TEXT,
                 font=(theme.FONT_FAMILY, 9)).pack(side="left")
        self.facility_cb = ttk.Combobox(picker_row, state="readonly", width=32)
        self.facility_cb.pack(side="left", padx=(6, 0))
        self.facility_cb.bind("<<ComboboxSelected>>", lambda e: self._on_facility_change())

        steps = tk.Frame(form, bg=theme.SURFACE)
        steps.pack(fill="both", expand=True)

        cal_col = tk.Frame(steps, bg=theme.SURFACE)
        cal_col.pack(side="left", padx=(0, 20), anchor="n")
        tk.Label(cal_col, text="1. Pick a date", bg=theme.SURFACE, fg=theme.TEXT,
                 font=(theme.FONT_FAMILY, 9, "bold")).pack(anchor="w", pady=(0, 6))
        self.calendar = BigCalendar(cal_col, on_pick=self._on_date_pick)
        self.calendar.pack()

        time_col = tk.Frame(steps, bg=theme.SURFACE)
        time_col.pack(side="left", fill="both", expand=True)
        tk.Label(time_col, text="2. Pick a time \u2014 click a slot, then click again to set the end",
                 bg=theme.SURFACE, fg=theme.TEXT, font=(theme.FONT_FAMILY, 9, "bold")).pack(anchor="w", pady=(0, 6))

        legend = tk.Frame(time_col, bg=theme.SURFACE)
        legend.pack(anchor="w", pady=(0, 6))
        for color, text in ((theme.SURFACE, "Available"), (theme.PRIMARY, "Selected"), (theme.NEUTRAL, "Booked")):
            sw = tk.Frame(legend, bg=color, width=12, height=12, highlightthickness=1,
                          highlightbackground=theme.BORDER, highlightcolor=theme.BORDER)
            sw.pack(side="left", padx=(0, 4))
            sw.pack_propagate(False)
            tk.Label(legend, text=text, bg=theme.SURFACE, fg=theme.MUTED_TEXT,
                     font=(theme.FONT_FAMILY, 8)).pack(side="left", padx=(0, 12))

        self.timeline = TimeSlotTimeline(time_col, on_range_pick=lambda s, e: self._update_selection_label())
        self.timeline.pack(fill="both", expand=True)

        self.selection_lbl = tk.Label(form, text="Select a date and time above to continue.",
                                       bg=theme.SURFACE, fg=theme.MUTED_TEXT, font=(theme.FONT_FAMILY, 9))
        self.selection_lbl.pack(anchor="w", pady=(10, 0))

        purpose_row = tk.Frame(form, bg=theme.SURFACE)
        purpose_row.pack(fill="x", pady=(8, 0))
        tk.Label(purpose_row, text="Purpose:", bg=theme.SURFACE, fg=theme.TEXT,
                 font=(theme.FONT_FAMILY, 9)).pack(side="left")
        self.purpose_entry = ttk.Entry(purpose_row)
        self.purpose_entry.pack(side="left", fill="x", expand=True, padx=(8, 10))
        ttk.Button(purpose_row, text="Submit Request", style="Primary.TButton",
                   command=self.submit_booking).pack(side="right")

        ttk.Label(left, text="My Bookings", style="SubHeading.TLabel").pack(anchor="w", pady=(8, 4))

        filter_bar = ttk.Frame(left)
        filter_bar.pack(fill="x", pady=(0, 6))
        ttk.Label(filter_bar, text="Filter status:").pack(side="left")
        self.status_filter = ttk.Combobox(
            filter_bar, state="readonly", width=12,
            values=["All", "Pending", "Approved", "Cancelled", "Completed"]
        )
        self.status_filter.set("All")
        self.status_filter.pack(side="left", padx=4)
        self.status_filter.bind("<<ComboboxSelected>>", lambda e: self.refresh())
        ttk.Button(filter_bar, text="Refresh", style="Neutral.TButton",
                   command=self.refresh).pack(side="left", padx=6)

        table_wrap = ttk.Frame(left, style="Surface.TFrame")
        table_wrap.pack(fill="both", expand=True)
        columns = ("id", "facility", "category", "date", "start", "end", "purpose", "status")
        self.tree = ttk.Treeview(table_wrap, columns=columns, show="headings", height=11)
        headers = ["ID", "Facility", "Category", "Date", "Start", "End", "Purpose", "Status"]
        widths = [40, 150, 90, 90, 60, 60, 220, 90]
        for c, h, w in zip(columns, headers, widths):
            self.tree.heading(c, text=h)
            self.tree.column(c, width=w, anchor="center" if c != "purpose" else "w")
        self.tree.pack(fill="both", expand=True)
        self._setup_tree(self.tree)
        self._empty_state = EmptyState(
            table_wrap, icon="\U0001F4C5", title="No bookings yet",
            subtitle="Submit a booking request above to see it show up here.")

        actions = ttk.Frame(left)
        actions.pack(fill="x", pady=8)
        ttk.Button(actions, text="Cancel Booking", style="Danger.TButton",
                   command=self.cancel_selected).pack(side="left", padx=4)
        ttk.Button(actions, text="Reschedule", style="Neutral.TButton",
                   command=self.reschedule_selected).pack(side="left", padx=4)

    # ---------------- data helpers ----------------
    def _facility_map(self):
        category = self.category_cb.get()
        facilities = self.app.facility_mgr.list_facilities(category)
        self._facility_rows = {f["id"]: f for f in facilities}
        self._facilities = {f"{f['name']} ({f['type']})": f["id"] for f in facilities}
        self.facility_cb["values"] = list(self._facilities.keys())
        if self.facility_cb.get() not in self._facilities:
            self.facility_cb.set("")
        self._update_preview()
        self._refresh_timeline()

        paths = [assets.get_facility_card(f) for f in facilities]
        captions = [f["name"] for f in facilities]
        self._showcase_ids = [f["id"] for f in facilities]
        self.showcase_carousel.set_slides(paths, captions)

    def _on_facility_change(self):
        self._update_preview()
        self._refresh_timeline()

    def _on_date_pick(self, _picked_date):
        self._refresh_timeline()

    def _refresh_timeline(self):
        if not hasattr(self, "timeline"):
            return
        self.timeline.clear_selection()
        target_date = self.calendar.get_selected().isoformat()
        past_range = [("00:00", datetime.now().strftime("%H:%M"))] \
            if target_date == date.today().isoformat() else []
        label = self.facility_cb.get()
        if not label or label not in self._facilities:
            self.timeline.set_booked(past_range)
            self._update_selection_label()
            return
        fid = self._facilities[label]
        ranges = [
            (b["start_time"], b["end_time"])
            for b in self.app.booking_mgr.list_bookings(None, None, None)
            if b["facility_id"] == fid and b["booking_date"] == target_date
            and b["status"] in ("Pending", "Approved")
        ]
        self.timeline.set_booked(ranges + past_range)
        self._update_selection_label()

    def _update_selection_label(self):
        s, e = self.timeline.get_range()
        if s and e:
            d = self.calendar.get_selected()
            self.selection_lbl.configure(
                text=f"Selected: {d.strftime('%a, %d %b %Y')}  \u2022  {s} \u2013 {e}",
                fg=theme.PRIMARY)
        else:
            self.selection_lbl.configure(text="Select a date and time above to continue.",
                                          fg=theme.MUTED_TEXT)

    def _select_from_showcase(self, index):
        if index < len(self._showcase_ids):
            fid = self._showcase_ids[index]
            f = self._facility_rows.get(fid)
            if f:
                label = f"{f['name']} ({f['type']})"
                self.facility_cb.set(label)
                self._update_preview()
                self._refresh_timeline()

    def _update_preview(self):
        label = self.facility_cb.get()
        self.preview_canvas.delete("all")
        if not label or label not in self._facilities:
            self.preview_name.configure(text="No facility selected")
            self.preview_info.configure(text="")
            return
        f = self._facility_rows[self._facilities[label]]
        try:
            from PIL import Image, ImageTk
            path = assets.get_facility_card(f)
            img = Image.open(path).resize((200, 100))
            self._preview_photo = ImageTk.PhotoImage(img)
            self.preview_canvas.create_image(0, 0, anchor="nw", image=self._preview_photo)
        except Exception:
            self.preview_canvas.create_rectangle(0, 0, 200, 100, fill=theme.NEUTRAL, outline="")
        self.preview_name.configure(text=f["name"])
        self.preview_info.configure(
            text=f"{f['type']} • {f['location'] or 'Unassigned'}\nCapacity {f['capacity']} • {f['condition']}"
        )

    def refresh(self):
        self._facility_map()
        for row in self.tree.get_children():
            self.tree.delete(row)
        status = self.status_filter.get()
        count = 0
        for b in self.app.booking_mgr.list_bookings(None, status, None):
            if b["user_id"] != self.app.student_id:
                continue
            self.tree.insert("", "end", iid=b["id"], values=(
                b["id"], b["facility_name"], b["category"], b["booking_date"],
                b["start_time"], b["end_time"], b["purpose"] or "", b["status"]
            ), tags=(tag_for_status(b["status"]),))
            count += 1
        restripe(self.tree)
        (self._empty_state.hide if count else self._empty_state.show)()

    def submit_booking(self):
        fac_label = self.facility_cb.get()
        if not fac_label or fac_label not in self._facilities:
            messagebox.showwarning("Missing info", "Please choose a facility first.")
            return
        booking_date = self.calendar.get_selected().isoformat()
        start_time, end_time = self.timeline.get_range()
        if not (start_time and end_time):
            messagebox.showwarning(
                "Missing info",
                "Please click a time slot on the timeline (click a second slot to pick a range).",
            )
            return
        purpose = self.purpose_entry.get().strip()
        if not purpose:
            messagebox.showwarning("Missing info", "Please enter a purpose for this booking.")
            return
        details = (
            f"Facility: {fac_label}\nDate: {booking_date}\n"
            f"Time: {start_time} - {end_time}\n\n"
            "Submit this booking request?"
        )
        if not confirm("Confirm Booking Request", details):
            return
        try:
            self.app.booking_mgr.create_booking(
                self._facilities[fac_label],
                self.app.student_id,
                booking_date,
                start_time,
                end_time,
                purpose,
            )
            self.toast("Booking request submitted (status: Pending).")
            self.purpose_entry.delete(0, "end")
            self._refresh_timeline()
            self.refresh()
        except ValueError as e:
            messagebox.showerror("Booking error", str(e))

    def _selected_id(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showwarning("No selection", "Please select one of your bookings first.")
            return None
        return int(sel[0])

    def cancel_selected(self):
        bid = self._selected_id()
        if bid is None:
            return
        if not confirm("Cancel Booking", "Are you sure you want to cancel this booking?", danger=True):
            return
        try:
            self.app.booking_mgr.cancel_booking(bid)
        except ValueError as exc:
            messagebox.showerror("Booking error", str(exc))
            return
        self.refresh()

    def reschedule_selected(self):
        bid = self._selected_id()
        if bid is None:
            return
        booking = self.app.booking_mgr.get_booking(bid)
        if booking is None:
            return
        lock_reason = self.app.booking_mgr.reschedule_lock_reason(booking)
        if lock_reason:
            messagebox.showwarning("Can't reschedule", lock_reason)
            return
        win = tk.Toplevel(self)
        win.title("Reschedule Booking")
        win.configure(bg=theme.BG)
        win.resizable(False, False)

        tk.Label(win, text=booking["facility_name"], bg=theme.BG, fg=theme.TEXT,
                 font=(theme.FONT_FAMILY, 10, "bold")).pack(anchor="w", padx=16, pady=(16, 2))
        tk.Label(win, text=f"Currently: {booking['booking_date']}  {booking['start_time']} \u2013 {booking['end_time']}",
                 bg=theme.BG, fg=theme.MUTED_TEXT, font=(theme.FONT_FAMILY, 9)
                 ).pack(anchor="w", padx=16, pady=(0, 10))

        picker = DateTimeRangePicker(
            win, timeline_height=220,
            initial_date=date.fromisoformat(booking["booking_date"]),
            initial_start=booking["start_time"], initial_end=booking["end_time"])
        picker.pack(padx=16)

        def booked_ranges(target_date):
            ranges = [
                (b["start_time"], b["end_time"])
                for b in self.app.booking_mgr.list_bookings(None, None, None)
                if b["facility_id"] == booking["facility_id"] and b["booking_date"] == target_date
                and b["status"] in ("Pending", "Approved") and b["id"] != bid
            ]
            if target_date == date.today().isoformat():
                ranges.append(("00:00", datetime.now().strftime("%H:%M")))
            return ranges
        picker.set_booked_provider(booked_ranges)

        def do_reschedule():
            new_date, new_start, new_end = picker.get_selection()
            if not (new_start and new_end):
                messagebox.showwarning("Missing info", "Please pick a time slot on the timeline.")
                return
            try:
                self.app.booking_mgr.reschedule(bid, new_date, new_start, new_end)
            except ValueError as exc:
                messagebox.showerror("Booking error", str(exc))
                return
            self.toast("Booking rescheduled.")
            win.destroy()
            self.refresh()

        ttk.Button(win, text="Save", style="Primary.TButton",
                   command=do_reschedule).pack(pady=(10, 16))


class StudentAvailabilityTab(BaseTab):
    def _build_ui(self):
        self._page_header("Check Availability",
                           "See which facilities are free (and when they're booked) for a given date.")

        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(0, 10))
        ttk.Label(bar, text="Category:").pack(side="left")
        self.category_cb = ttk.Combobox(bar, state="readonly", width=14,
                                         values=["All", "Room", "Sports", "Equipment"])
        self.category_cb.set("All")
        self.category_cb.pack(side="left", padx=4)
        ttk.Label(bar, text="Date:").pack(side="left", padx=(12, 0))
        self.date_entry = DateEntry(bar, order="ymd", width=12)
        self.date_entry.insert(0, date.today().isoformat())
        self.date_entry.pack(side="left", padx=4)
        ttk.Button(bar, text="Check Availability", style="Primary.TButton",
                   command=self.refresh).pack(side="left", padx=8)

        columns = ("facility", "category", "type", "location", "capacity", "condition", "booked_slots")
        table_wrap = ttk.Frame(self, style="Surface.TFrame")
        table_wrap.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(table_wrap, columns=columns, show="headings", height=16)
        headers = ["Facility", "Category", "Type", "Location", "Capacity", "Condition", "Booked Slots"]
        widths = [140, 90, 110, 110, 80, 130, 260]
        for c, h, w in zip(columns, headers, widths):
            self.tree.heading(c, text=h)
            self.tree.column(c, width=w, anchor="center" if c != "booked_slots" else "w")
        self.tree.pack(fill="both", expand=True)
        self._setup_tree(self.tree)
        self._empty_state = EmptyState(
            table_wrap, icon="\U0001F3E2", title="No facilities in this category",
            subtitle="Try a different category.")

    def refresh(self):
        for row in self.tree.get_children():
            self.tree.delete(row)
        category = self.category_cb.get()
        target_date = self.date_entry.get().strip() or date.today().isoformat()
        facilities = self.app.facility_mgr.list_facilities(category)
        bookings = self.app.booking_mgr.list_bookings(category if category != "All" else None)
        by_facility = {}
        for b in bookings:
            if b["booking_date"] != target_date or b["status"] not in ("Pending", "Approved"):
                continue
            by_facility.setdefault(b["facility_id"], []).append(f"{b['start_time']}-{b['end_time']}")
        for f in facilities:
            slots = sorted(by_facility.get(f["id"], []))
            booked_text = ", ".join(slots) if slots else "Free all day"
            self.tree.insert("", "end", iid=f["id"], values=(
                f["name"], f["category"], f["type"], f["location"] or "Unassigned",
                f["capacity"], f["condition"], booked_text
            ), tags=(tag_for_condition(f["condition"]),))
        restripe(self.tree)
        (self._empty_state.hide if facilities else self._empty_state.show)()


class StudentProfileTab(BaseTab):
    """
    Self-service profile: a student can update their own name/email,
    upload a profile picture, and reset their own password. Institutional
    card data (Student ID, card expiry, barcode number) stays read-only
    here - it can only be changed by facilities staff in Manage Users.
    """
    PIC_SIZE = 140

    def _build_ui(self):
        self._page_header("My Profile", "View your details, update your photo, and manage your password.")

        body = ttk.Frame(self)
        body.pack(fill="both", expand=True)

        left_outer, left_card = shadow_wrap(body)
        left_outer.pack(side="left", fill="y", padx=(0, 16))
        left = tk.Frame(left_card, bg=theme.SURFACE, width=220)
        left.pack(fill="both", expand=True, padx=18, pady=18)

        self.pic_canvas = tk.Canvas(left, width=self.PIC_SIZE, height=self.PIC_SIZE,
                                     highlightthickness=0, bg=theme.NEUTRAL)
        self.pic_canvas.pack()
        ttk.Button(left, text="Change Photo", style="Neutral.TButton",
                   command=self.change_photo).pack(pady=(10, 0), fill="x")

        self.name_lbl = tk.Label(left, text="", bg=theme.SURFACE, fg=theme.TEXT,
                                  font=(theme.FONT_FAMILY, 13, "bold"), wraplength=200)
        self.name_lbl.pack(pady=(14, 0))
        self.sid_lbl = tk.Label(left, text="", bg=theme.SURFACE, fg=theme.MUTED_TEXT,
                                 font=(theme.FONT_FAMILY, 9))
        self.sid_lbl.pack()

        right = ttk.Frame(body)
        right.pack(side="left", fill="both", expand=True)

        info = ttk.LabelFrame(right, text="Account Information", style="Card.TLabelframe", padding=14)
        info.pack(fill="x", pady=(0, 14))

        ttk.Label(info, text="Full Name:").grid(row=0, column=0, sticky="w", padx=4, pady=6)
        self.name_entry = ttk.Entry(info, width=32)
        self.name_entry.grid(row=0, column=1, padx=4, pady=6)

        ttk.Label(info, text="Email:").grid(row=0, column=2, sticky="w", padx=4, pady=6)
        self.email_entry = ttk.Entry(info, width=32)
        self.email_entry.grid(row=0, column=3, padx=4, pady=6)

        ttk.Label(info, text="Student ID:").grid(row=1, column=0, sticky="w", padx=4, pady=6)
        self.sid_value_lbl = ttk.Label(info, text="", style="OnCardMuted.TLabel")
        self.sid_value_lbl.grid(row=1, column=1, sticky="w", padx=4)

        ttk.Label(info, text="Card Expiry:").grid(row=1, column=2, sticky="w", padx=4, pady=6)
        self.expiry_value_lbl = ttk.Label(info, text="", style="OnCardMuted.TLabel")
        self.expiry_value_lbl.grid(row=1, column=3, sticky="w", padx=4)

        ttk.Label(info, text="Barcode No.:").grid(row=2, column=0, sticky="w", padx=4, pady=6)
        self.barcode_value_lbl = ttk.Label(info, text="", style="OnCardMuted.TLabel")
        self.barcode_value_lbl.grid(row=2, column=1, sticky="w", padx=4)

        ttk.Label(info, text="Student ID, card expiry, and barcode number are set from your ID "
                              "card and can only be changed by facilities staff.",
                  style="Muted.TLabel", wraplength=480, justify="left").grid(
            row=3, column=0, columnspan=4, sticky="w", padx=4, pady=(8, 0))

        ttk.Button(info, text="Save Changes", style="Primary.TButton",
                   command=self.save_profile).grid(row=4, column=3, sticky="e", padx=4, pady=(12, 0))

        pw = ttk.LabelFrame(right, text="Change Password", style="Card.TLabelframe", padding=14)
        pw.pack(fill="x")
        ttk.Label(pw, text="Current Password:").grid(row=0, column=0, sticky="w", padx=4, pady=6)
        self.cur_pw_entry = ttk.Entry(pw, show="\u2022", width=24)
        self.cur_pw_entry.grid(row=0, column=1, padx=4, pady=6)
        ttk.Label(pw, text="New Password:").grid(row=1, column=0, sticky="w", padx=4, pady=6)
        self.new_pw_entry = ttk.Entry(pw, show="\u2022", width=24)
        self.new_pw_entry.grid(row=1, column=1, padx=4, pady=6)
        ttk.Label(pw, text="Confirm New Password:").grid(row=2, column=0, sticky="w", padx=4, pady=6)
        self.confirm_pw_entry = ttk.Entry(pw, show="\u2022", width=24)
        self.confirm_pw_entry.grid(row=2, column=1, padx=4, pady=6)
        self.pw_status_lbl = ttk.Label(pw, text="", style="Muted.TLabel")
        self.pw_status_lbl.grid(row=3, column=0, columnspan=2, sticky="w", padx=4, pady=(4, 0))
        ttk.Button(pw, text="Update Password", style="Primary.TButton",
                   command=self.change_password).grid(row=1, column=2, padx=10)

    def refresh(self):
        user = self.app.user_mgr.get_user(self.app.student_id)
        if user is None:
            return
        self._user = user
        self.name_lbl.configure(text=user["name"])
        self.sid_lbl.configure(text=user["student_id"])
        self.name_entry.delete(0, "end")
        self.name_entry.insert(0, user["name"])
        self.email_entry.delete(0, "end")
        self.email_entry.insert(0, user["email"])
        self.sid_value_lbl.configure(text=user["student_id"])
        self.expiry_value_lbl.configure(text=user["expiry_date"])
        self.barcode_value_lbl.configure(text=user["barcode_number"])
        self._render_picture(user["profile_picture"])

    def _render_picture(self, path):
        self.pic_canvas.delete("all")
        try:
            if not path or not os.path.exists(path):
                raise FileNotFoundError
            from PIL import Image, ImageTk
            img = Image.open(path).resize((self.PIC_SIZE, self.PIC_SIZE), Image.LANCZOS)
            self._pic_photo = ImageTk.PhotoImage(img)
            self.pic_canvas.create_image(0, 0, anchor="nw", image=self._pic_photo)
        except Exception:
            self.pic_canvas.create_rectangle(0, 0, self.PIC_SIZE, self.PIC_SIZE,
                                              fill=theme.NEUTRAL, outline="")
            words = (self._user["name"].split() if self._user else [])[:2]
            initials = "".join(w[0] for w in words).upper() if words else "?"
            self.pic_canvas.create_text(self.PIC_SIZE / 2, self.PIC_SIZE / 2, text=initials,
                                         font=(theme.FONT_FAMILY, 34, "bold"), fill=theme.MUTED_TEXT)

    def change_photo(self):
        path = filedialog.askopenfilename(
            title="Choose a profile photo",
            filetypes=[("Image files", "*.png *.jpg *.jpeg *.gif *.bmp")])
        if not path:
            return
        try:
            from PIL import Image
            base_dir = Path(__file__).resolve().parent
            pics_dir = base_dir / "assets" / "profile_pics"
            pics_dir.mkdir(parents=True, exist_ok=True)
            dest = pics_dir / f"user_{self.app.student_id}.png"
            img = Image.open(path).convert("RGB")
            # Crop to a centered square first so odd aspect-ratio photos
            # still fill the avatar slot without distortion.
            w, h = img.size
            side = min(w, h)
            left = (w - side) // 2
            top = (h - side) // 2
            img = img.crop((left, top, left + side, top + side)).resize((300, 300), Image.LANCZOS)
            img.save(dest, "PNG")
        except Exception as exc:
            messagebox.showerror("Photo error", f"Could not use that image:\n{exc}")
            return
        self.app.user_mgr.update_profile_picture(self.app.student_id, str(dest))
        self.refresh()

    def save_profile(self):
        name = self.name_entry.get().strip()
        email = self.email_entry.get().strip()
        if not name or not email:
            messagebox.showwarning("Missing info", "Name and email cannot be empty.")
            return
        try:
            self.app.user_mgr.update_user(self.app.student_id, name=name, email=email)
        except ValueError as exc:
            messagebox.showerror("Profile error", str(exc))
            return
        self.toast("Your profile has been updated.")
        self.refresh()

    def change_password(self):
        current = self.cur_pw_entry.get()
        new = self.new_pw_entry.get()
        confirm_new = self.confirm_pw_entry.get()
        if not self.app.user_mgr.verify_password(self.app.student_id, current):
            self.pw_status_lbl.configure(text="Current password is incorrect.", foreground=theme.DANGER)
            return
        if new != confirm_new:
            self.pw_status_lbl.configure(text="New passwords do not match.", foreground=theme.DANGER)
            return
        try:
            self.app.user_mgr.set_password(self.app.student_id, new)
        except ValueError as exc:
            self.pw_status_lbl.configure(text=str(exc), foreground=theme.DANGER)
            return
        self.cur_pw_entry.delete(0, "end")
        self.new_pw_entry.delete(0, "end")
        self.confirm_pw_entry.delete(0, "end")
        self.pw_status_lbl.configure(text="Password updated successfully.", foreground=theme.SUCCESS)


# ==========================================================================
# Student portal application - the window shown after a student signs in
# ==========================================================================
class StudentApp(tk.Tk):
    def __init__(self, current_student):
        super().__init__()
        self.title(f"{APP_TITLE} - Student Portal")
        self.geometry("1180x740")
        self.minsize(1000, 640)

        self.current_student = current_student
        self.student_id = current_student["id"]
        self.logout_requested = False
        self._current_tab_key = "book"

        theme.apply_theme(self)

        self.db = Database()
        self.user_mgr = UserManager(self.db)
        self.facility_mgr = FacilityManager(self.db)
        self.booking_mgr = BookingManager(self.db, self.facility_mgr)

        self._toasts = ToastManager(self)
        self._build_ui()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self._due_check_job = None
        self._check_due_bookings()

    def show_toast(self, message, kind="success"):
        self._toasts.show(message, kind=kind)

    def _check_due_bookings(self):
        """Runs every 30s off the real clock: any of this student's
        'Approved' bookings whose end time has passed get auto-marked
        'Completed', with a toast per booking so it isn't a silent change."""
        try:
            completed = self.booking_mgr.auto_complete_due_bookings(user_id=self.student_id)
        except Exception:
            completed = []
        for b in completed:
            self.show_toast(
                f"'{b['facility_name']}' booking on {b['booking_date']} "
                f"({b['start_time']}\u2013{b['end_time']}) is now Completed \u2014 time's up.",
                kind="info")
        if completed and hasattr(self, "book_tab"):
            self.book_tab.refresh()
        self._due_check_job = self.after(30000, self._check_due_bookings)

    def _cancel_due_check(self):
        if self._due_check_job:
            try:
                self.after_cancel(self._due_check_job)
            except Exception:
                pass
            self._due_check_job = None

    def _build_ui(self):
        for child in self.winfo_children():
            child.destroy()

        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=1)

        self._build_sidebar()

        content_outer = tk.Frame(self, bg=theme.BG)
        content_outer.grid(row=0, column=1, sticky="nsew")
        content_outer.grid_rowconfigure(1, weight=1)
        content_outer.grid_columnconfigure(0, weight=1)

        self._build_topbar(content_outer)

        self.content = tk.Frame(content_outer, bg=theme.BG)
        self.content.grid(row=1, column=0, sticky="nsew", padx=24, pady=(10, 20))
        self.content.grid_rowconfigure(0, weight=1)
        self.content.grid_columnconfigure(0, weight=1)

        self._content_scroll = ScrollableFrame(self.content, bg=theme.BG)
        self._content_scroll.grid(row=0, column=0, sticky="nsew")
        tabs_parent = self._content_scroll.body

        self.book_tab = StudentBookingTab(tabs_parent, self)
        self.availability_tab = StudentAvailabilityTab(tabs_parent, self)
        self.profile_tab = StudentProfileTab(tabs_parent, self)

        self._tabs = {
            "book": self.book_tab,
            "availability": self.availability_tab,
            "profile": self.profile_tab,
        }
        for frame in self._tabs.values():
            frame.grid(row=0, column=0, sticky="nsew")
        tabs_parent.grid_rowconfigure(0, weight=1)
        tabs_parent.grid_columnconfigure(0, weight=1)

        self.show_tab(self._current_tab_key)

    def _build_topbar(self, parent):
        topbar = tk.Frame(parent, bg=theme.BG)
        topbar.grid(row=0, column=0, sticky="ew", padx=24, pady=(16, 0))

        right = tk.Frame(topbar, bg=theme.BG)
        right.pack(side="right")

        is_dark = theme.AppTheme.MODE == "dark"
        self._theme_label = tk.Label(
            right, text="Dark Mode" if is_dark else "Light Mode",
            bg=theme.BG, fg=theme.MUTED_TEXT, font=(theme.FONT_FAMILY, 9, "bold"))
        self._theme_label.pack(side="left", padx=(0, 8))

        self.theme_toggle = ThemeToggle(right, is_dark=is_dark, container_bg=theme.BG,
                                         command=self._on_theme_toggle)
        self.theme_toggle.pack(side="left")

        return topbar

    def _on_theme_toggle(self, is_dark):
        old_mode = theme.AppTheme.MODE
        new_mode = "dark" if is_dark else "light"
        theme.set_mode(new_mode, root=self)
        theme.live_recolor(self, old_mode, new_mode)
        self._theme_label.configure(text="Dark Mode" if is_dark else "Light Mode")

    def _build_sidebar(self):
        sidebar = tk.Frame(self, bg=theme.SIDEBAR_BG, width=220)
        sidebar.grid(row=0, column=0, sticky="ns")
        sidebar.grid_propagate(False)

        brand = tk.Frame(sidebar, bg=theme.SIDEBAR_BG)
        brand.pack(fill="x", padx=18, pady=(22, 18))
        logo = logo_widget(brand, 38, theme.SIDEBAR_BG)
        logo.pack(side="left")
        text_box = tk.Frame(brand, bg=theme.SIDEBAR_BG)
        text_box.pack(side="left", padx=(10, 0))
        tk.Label(text_box, text="Facilities Hub", bg=theme.SIDEBAR_BG, fg="white",
                 font=(theme.FONT_FAMILY, 12, "bold")).pack(anchor="w")
        tk.Label(text_box, text="Student Portal", bg=theme.SIDEBAR_BG, fg=theme.SIDEBAR_TEXT_MUTED,
                 font=(theme.FONT_FAMILY, 8)).pack(anchor="w")

        tk.Frame(sidebar, bg=theme.SIDEBAR_BG_HOVER, height=1).pack(fill="x", padx=18, pady=(0, 10))

        nav_defs = [
            ("book", "\U0001F4C5", "Book a Facility"),
            ("availability", "\U0001F50D", "Check Availability"),
            ("profile", "\U0001F464", "My Profile"),
        ]
        self._nav_items = {}
        for key, icon, label in nav_defs:
            item = NavItem(sidebar, icon, label, command=lambda k=key: self.show_tab(k))
            item.pack(fill="x", padx=10, pady=2)
            self._nav_items[key] = item

        footer = tk.Frame(sidebar, bg=theme.SIDEBAR_BG)
        footer.pack(side="bottom", fill="x", padx=18, pady=16)
        tk.Label(footer, text=f"Signed in as {self.current_student['name']}", bg=theme.SIDEBAR_BG,
                 fg=theme.SIDEBAR_TEXT_MUTED, font=(theme.FONT_FAMILY, 8)).pack(anchor="w")
        logout_lbl = tk.Label(footer, text="\u23FB  Log Out", bg=theme.SIDEBAR_BG,
                               fg=theme.SIDEBAR_ACCENT, font=(theme.FONT_FAMILY, 9, "bold"),
                               cursor="hand2")
        logout_lbl.pack(anchor="w", pady=(8, 0))
        logout_lbl.bind("<Button-1>", lambda e: self._request_logout())
        logout_lbl.bind("<Enter>", lambda e: logout_lbl.configure(fg="white"))
        logout_lbl.bind("<Leave>", lambda e: logout_lbl.configure(fg=theme.SIDEBAR_ACCENT))

    def show_tab(self, key):
        self._current_tab_key = key
        for k, item in self._nav_items.items():
            item.set_active(k == key)
        frame = self._tabs[key]
        frame.tkraise()
        if hasattr(frame, "refresh"):
            frame.refresh()

    def _request_logout(self):
        if confirm("Log Out", "Are you sure you want to log out?"):
            self._cancel_due_check()
            self.logout_requested = True
            self.db.close()
            self.destroy()

    def _on_close(self):
        if confirm("Exit Application", "Are you sure you want to exit?"):
            self._cancel_due_check()
            self.db.close()
            self.destroy()


# ==========================================================================
# Admin's own profile tab - photo, account info, change-password
# ==========================================================================
class AdminProfileTab(BaseTab):
    """
    Self-service profile for the signed-in admin/staff account: upload a
    profile photo and change their own password (current password required).
    Mirrors StudentProfileTab's layout for visual consistency across the app.
    """
    PIC_SIZE = 140

    def _build_ui(self):
        self._page_header("My Profile", "View your account, update your photo, and manage your password.")

        body = ttk.Frame(self)
        body.pack(fill="both", expand=True)

        left_outer, left_card = shadow_wrap(body)
        left_outer.pack(side="left", fill="y", padx=(0, 16))
        left = tk.Frame(left_card, bg=theme.SURFACE, width=220)
        left.pack(fill="both", expand=True, padx=18, pady=18)

        self.pic_canvas = tk.Canvas(left, width=self.PIC_SIZE, height=self.PIC_SIZE,
                                     highlightthickness=0, bg=theme.NEUTRAL)
        self.pic_canvas.pack()
        ttk.Button(left, text="Change Photo", style="Neutral.TButton",
                   command=self.change_photo).pack(pady=(10, 0), fill="x")

        self.name_lbl = tk.Label(left, text="", bg=theme.SURFACE, fg=theme.TEXT,
                                  font=(theme.FONT_FAMILY, 13, "bold"), wraplength=200)
        self.name_lbl.pack(pady=(14, 0))
        self.role_lbl = tk.Label(left, text="Administrator", bg=theme.SURFACE, fg=theme.MUTED_TEXT,
                                  font=(theme.FONT_FAMILY, 9))
        self.role_lbl.pack()

        right = ttk.Frame(body)
        right.pack(side="left", fill="both", expand=True)

        info = ttk.LabelFrame(right, text="Account Information", style="Card.TLabelframe", padding=14)
        info.pack(fill="x", pady=(0, 14))
        ttk.Label(info, text="Username:").grid(row=0, column=0, sticky="w", padx=4, pady=6)
        self.username_lbl = ttk.Label(info, text="", style="OnCardHeading.TLabel")
        self.username_lbl.grid(row=0, column=1, sticky="w", padx=4, pady=6)
        ttk.Label(info, text="Account Created:").grid(row=0, column=2, sticky="w", padx=4, pady=6)
        self.created_lbl = ttk.Label(info, text="", style="OnCardMuted.TLabel")
        self.created_lbl.grid(row=0, column=3, sticky="w", padx=4, pady=6)
        ttk.Label(info, text="Usernames identify staff accounts and can't be changed here - "
                              "contact another admin if yours needs to change.",
                  style="Muted.TLabel", wraplength=480, justify="left").grid(
            row=1, column=0, columnspan=4, sticky="w", padx=4, pady=(8, 0))

        pw = ttk.LabelFrame(right, text="Change Password", style="Card.TLabelframe", padding=14)
        pw.pack(fill="x")
        ttk.Label(pw, text="Current Password:").grid(row=0, column=0, sticky="w", padx=4, pady=6)
        self.cur_pw_entry = ttk.Entry(pw, show="\u2022", width=24)
        self.cur_pw_entry.grid(row=0, column=1, padx=4, pady=6)
        ttk.Label(pw, text="New Password:").grid(row=1, column=0, sticky="w", padx=4, pady=6)
        self.new_pw_entry = ttk.Entry(pw, show="\u2022", width=24)
        self.new_pw_entry.grid(row=1, column=1, padx=4, pady=6)
        ttk.Label(pw, text="Confirm New Password:").grid(row=2, column=0, sticky="w", padx=4, pady=6)
        self.confirm_pw_entry = ttk.Entry(pw, show="\u2022", width=24)
        self.confirm_pw_entry.grid(row=2, column=1, padx=4, pady=6)
        self.pw_status_lbl = ttk.Label(pw, text="", style="Muted.TLabel")
        self.pw_status_lbl.grid(row=3, column=0, columnspan=2, sticky="w", padx=4, pady=(4, 0))
        ttk.Button(pw, text="Update Password", style="Primary.TButton",
                   command=self.change_password).grid(row=1, column=2, padx=10)

    def refresh(self):
        admin = self.app.auth_mgr.get_admin(self.app.current_admin)
        if admin is None:
            return
        self._admin = admin
        self.name_lbl.configure(text=admin["username"])
        self.username_lbl.configure(text=admin["username"])
        self.created_lbl.configure(text=(admin["created_at"] or "")[:10])
        self._render_picture(admin["profile_picture"] if "profile_picture" in admin.keys() else None)

    def _render_picture(self, path):
        self.pic_canvas.delete("all")
        custom = path if path else None
        avatar_path = assets.get_avatar("admin", self.app.current_admin, self.app.current_admin,
                                         role="Admin", custom_path=custom)
        from PIL import Image, ImageTk
        img = Image.open(avatar_path).resize((self.PIC_SIZE, self.PIC_SIZE), Image.LANCZOS)
        self._pic_photo = ImageTk.PhotoImage(img)
        self.pic_canvas.create_image(0, 0, anchor="nw", image=self._pic_photo)

    def change_photo(self):
        path = filedialog.askopenfilename(
            title="Choose a profile photo",
            filetypes=[("Image files", "*.png *.jpg *.jpeg *.gif *.bmp")])
        if not path:
            return
        try:
            saved_path = assets.save_profile_photo("admin", self.app.current_admin, path)
        except Exception as exc:
            messagebox.showerror("Photo error", f"Could not use that image:\n{exc}")
            return
        self.app.auth_mgr.update_profile_picture(self.app.current_admin, saved_path)
        self.refresh()

    def change_password(self):
        current = self.cur_pw_entry.get()
        new = self.new_pw_entry.get()
        confirm_new = self.confirm_pw_entry.get()
        if not self.app.auth_mgr.verify_login(self.app.current_admin, current):
            self.pw_status_lbl.configure(text="Current password is incorrect.", foreground=theme.DANGER)
            return
        if len(new.strip()) < 6:
            self.pw_status_lbl.configure(text="New password must be at least 6 characters.",
                                          foreground=theme.DANGER)
            return
        if new != confirm_new:
            self.pw_status_lbl.configure(text="New passwords do not match.", foreground=theme.DANGER)
            return
        self.app.auth_mgr.change_password(self.app.current_admin, new)
        self.cur_pw_entry.delete(0, "end")
        self.new_pw_entry.delete(0, "end")
        self.confirm_pw_entry.delete(0, "end")
        self.pw_status_lbl.configure(text="Password updated successfully.", foreground=theme.SUCCESS)


# ==========================================================================
# Main application
# ==========================================================================
class FacilityBookingApp(tk.Tk):
    def __init__(self, current_admin="Admin"):
        super().__init__()
        self.title(APP_TITLE)
        self.geometry("1260x780")
        self.minsize(1100, 680)

        self.current_admin = current_admin
        self.logout_requested = False
        self._current_tab_key = "dashboard"

        theme.apply_theme(self)

        self.db = Database()
        self.user_mgr = UserManager(self.db)
        self.facility_mgr = FacilityManager(self.db)
        self.booking_mgr = BookingManager(self.db, self.facility_mgr)
        self.maintenance_mgr = MaintenanceManager(self.db, self.facility_mgr)
        self.usage_mgr = UsageManager(self.db)
        self.auth_mgr = AuthManager(self.db)

        self._toasts = ToastManager(self)
        self._build_ui()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self._due_check_job = None
        self._check_due_bookings()

    def show_toast(self, message, kind="success"):
        self._toasts.show(message, kind=kind)

    def _check_due_bookings(self):
        """Runs every 30s off the real clock: any 'Approved' booking whose
        end time has passed - across every student and facility - gets
        auto-marked 'Completed', with a toast per booking so admin sees it
        happen instead of the status silently changing underneath them."""
        try:
            completed = self.booking_mgr.auto_complete_due_bookings()
        except Exception:
            completed = []
        for b in completed:
            self.show_toast(
                f"'{b['facility_name']}' booking for {b['user_name']} on {b['booking_date']} "
                f"({b['start_time']}\u2013{b['end_time']}) is now Completed \u2014 time's up.",
                kind="info")
        if completed:
            self.refresh_all_booking_tabs()
            self.refresh_dashboard()
        self._due_check_job = self.after(30000, self._check_due_bookings)

    def _cancel_due_check(self):
        if self._due_check_job:
            try:
                self.after_cancel(self._due_check_job)
            except Exception:
                pass
            self._due_check_job = None

    # ---- (re)builds the whole window body -------------------------------
    def _build_ui(self):
        """Builds the sidebar + topbar + tabs. Called once at startup only -
        a light/dark mode switch now recolours the existing widgets in place
        (see `theme.live_recolor`) instead of rebuilding anything."""
        for child in self.winfo_children():
            child.destroy()

        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=1)

        self._build_sidebar()

        content_outer = tk.Frame(self, bg=theme.BG)
        content_outer.grid(row=0, column=1, sticky="nsew")
        content_outer.grid_rowconfigure(1, weight=1)
        content_outer.grid_columnconfigure(0, weight=1)

        self._build_topbar(content_outer)

        self.content = tk.Frame(content_outer, bg=theme.BG)
        self.content.grid(row=1, column=0, sticky="nsew", padx=24, pady=(10, 20))
        self.content.grid_rowconfigure(0, weight=1)
        self.content.grid_columnconfigure(0, weight=1)

        self._content_scroll = ScrollableFrame(self.content, bg=theme.BG)
        self._content_scroll.grid(row=0, column=0, sticky="nsew")
        tabs_parent = self._content_scroll.body

        self.dashboard_tab = DashboardTab(tabs_parent, self)
        self.room_tab = BookingTab(tabs_parent, self, "Room", ["Lecture Hall", "Classroom", "Lab"])
        self.sports_tab = BookingTab(tabs_parent, self, "Sports", ["Gym", "Court", "Pool", "Field"])
        self.equipment_tab = BookingTab(tabs_parent, self, "Equipment",
                                         ["Projector", "Laptop", "Lab Instrument"])
        self.facility_tab = FacilityTab(tabs_parent, self)
        self.maintenance_tab = MaintenanceTab(tabs_parent, self)
        self.reports_tab = ReportsTab(tabs_parent, self)
        self.users_tab = UserTab(tabs_parent, self)
        self.admin_profile_tab = AdminProfileTab(tabs_parent, self)

        self._tabs = {
            "dashboard": self.dashboard_tab,
            "room": self.room_tab,
            "sports": self.sports_tab,
            "equipment": self.equipment_tab,
            "facility": self.facility_tab,
            "maintenance": self.maintenance_tab,
            "users": self.users_tab,
            "reports": self.reports_tab,
            "admin_profile": self.admin_profile_tab,
        }
        for frame in self._tabs.values():
            frame.grid(row=0, column=0, sticky="nsew")
        tabs_parent.grid_rowconfigure(0, weight=1)
        tabs_parent.grid_columnconfigure(0, weight=1)

        self.show_tab(self._current_tab_key)

    def _build_topbar(self, parent):
        """Thin bar above the page content holding the light/dark switch,
        top-right."""
        topbar = tk.Frame(parent, bg=theme.BG)
        topbar.grid(row=0, column=0, sticky="ew", padx=24, pady=(16, 0))

        right = tk.Frame(topbar, bg=theme.BG)
        right.pack(side="right")

        is_dark = theme.AppTheme.MODE == "dark"
        self._theme_label = tk.Label(
            right, text="Dark Mode" if is_dark else "Light Mode",
            bg=theme.BG, fg=theme.MUTED_TEXT, font=(theme.FONT_FAMILY, 9, "bold"))
        self._theme_label.pack(side="left", padx=(0, 8))

        self.theme_toggle = ThemeToggle(right, is_dark=is_dark, container_bg=theme.BG,
                                         command=self._on_theme_toggle)
        self.theme_toggle.pack(side="left")

        return topbar

    def _on_theme_toggle(self, is_dark):
        old_mode = theme.AppTheme.MODE
        new_mode = "dark" if is_dark else "light"
        theme.set_mode(new_mode, root=self)
        theme.live_recolor(self, old_mode, new_mode)
        self._theme_label.configure(text="Dark Mode" if is_dark else "Light Mode")

    def _build_sidebar(self):
        sidebar = tk.Frame(self, bg=theme.SIDEBAR_BG, width=220)
        sidebar.grid(row=0, column=0, sticky="ns")
        sidebar.grid_propagate(False)

        brand = tk.Frame(sidebar, bg=theme.SIDEBAR_BG)
        brand.pack(fill="x", padx=18, pady=(22, 18))
        logo = logo_widget(brand, 38, theme.SIDEBAR_BG)
        logo.pack(side="left")
        text_box = tk.Frame(brand, bg=theme.SIDEBAR_BG)
        text_box.pack(side="left", padx=(10, 0))
        tk.Label(text_box, text="Facilities Hub", bg=theme.SIDEBAR_BG, fg="white",
                 font=(theme.FONT_FAMILY, 12, "bold")).pack(anchor="w")
        tk.Label(text_box, text="Booking System", bg=theme.SIDEBAR_BG, fg=theme.SIDEBAR_TEXT_MUTED,
                 font=(theme.FONT_FAMILY, 8)).pack(anchor="w")

        tk.Frame(sidebar, bg=theme.SIDEBAR_BG_HOVER, height=1).pack(fill="x", padx=18, pady=(0, 10))

        nav_defs = [
            ("dashboard", "\U0001F3E0", "Dashboard"),
            ("room", "\U0001F3EB", "Room Reservations"),
            ("sports", "\U0001F3C0", "Sports & Recreation"),
            ("equipment", "\U0001F4FD", "Equipment Booking"),
            ("facility", "\U0001F5C2", "Facility & Resources"),
            ("maintenance", "\U0001F6E0", "Usage & Maintenance"),
            ("users", "\U0001F464", "Manage Users"),
            ("reports", "\U0001F4CA", "Reports"),
            ("admin_profile", "\U0001F9D1", "My Profile"),

        ]
        self._nav_items = {}
        for key, icon, label in nav_defs:
            item = NavItem(sidebar, icon, label, command=lambda k=key: self.show_tab(k))
            item.pack(fill="x", padx=10, pady=2)
            self._nav_items[key] = item

        footer = tk.Frame(sidebar, bg=theme.SIDEBAR_BG)
        footer.pack(side="bottom", fill="x", padx=18, pady=16)
        tk.Label(footer, text=f"Signed in as {self.current_admin}", bg=theme.SIDEBAR_BG,
                 fg=theme.SIDEBAR_TEXT_MUTED, font=(theme.FONT_FAMILY, 8)).pack(anchor="w")
        logout_lbl = tk.Label(footer, text="\u23FB  Log Out", bg=theme.SIDEBAR_BG,
                               fg=theme.SIDEBAR_ACCENT, font=(theme.FONT_FAMILY, 9, "bold"),
                               cursor="hand2")
        logout_lbl.pack(anchor="w", pady=(8, 0))
        logout_lbl.bind("<Button-1>", lambda e: self._request_logout())
        logout_lbl.bind("<Enter>", lambda e: logout_lbl.configure(fg="white"))
        logout_lbl.bind("<Leave>", lambda e: logout_lbl.configure(fg=theme.SIDEBAR_ACCENT))

    def show_tab(self, key):
        self._current_tab_key = key
        for k, item in self._nav_items.items():
            item.set_active(k == key)
        frame = self._tabs[key]
        frame.tkraise()
        if hasattr(frame, "refresh"):
            frame.refresh()

    def refresh_all_booking_tabs(self):
        for t in (self.room_tab, self.sports_tab, self.equipment_tab):
            t.refresh()

    def refresh_dashboard(self):
        self.dashboard_tab.refresh()

    def _request_logout(self):
        if confirm("Log Out", "Are you sure you want to log out?"):
            self._cancel_due_check()
            self.logout_requested = True
            self.db.close()
            self.destroy()

    def _on_close(self):
        if confirm("Exit Application", "Are you sure you want to exit?"):
            self._cancel_due_check()
            self.db.close()
            self.destroy()


if __name__ == "__main__":
    while True:
        login = LoginWindow()
        login.mainloop()
        if not login.authenticated:
            break
        if login.login_role == "student":
            app = StudentApp(current_student=login.student_user)
        else:
            app = FacilityBookingApp(current_admin=login.username)
        app.mainloop()
        if not app.logout_requested:
            break