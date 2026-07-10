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





import csv
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from datetime import date
from pathlib import Path

from database import (
    Database, UserManager, FacilityManager, BookingManager,
    MaintenanceManager, UsageManager, AuthManager,
)
import theme
import assets
import barcode_gen
from id_scanner import CameraScanDialog
from widgets import ImageCarousel, attach_row_hover, restripe, confirm, StatCard, NavItem, shadow_wrap, page_header, DateEntry, ThemeToggle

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

        form = ttk.LabelFrame(left, text=f"New {self.category} Booking Request",
                               style="Card.TLabelframe", padding=12)
        form.pack(fill="x", pady=(0, 10))

        ttk.Label(form, text="Facility:").grid(row=0, column=0, sticky="w", padx=4, pady=5)
        self.facility_cb = ttk.Combobox(form, state="readonly", width=28)
        self.facility_cb.grid(row=0, column=1, padx=4, pady=5)
        self.facility_cb.bind("<<ComboboxSelected>>", lambda e: self._update_preview())

        ttk.Label(form, text="Requested by:").grid(row=0, column=2, sticky="w", padx=4, pady=5)
        self.user_cb = ttk.Combobox(form, state="readonly", width=22)
        self.user_cb.grid(row=0, column=3, padx=4, pady=5)

        ttk.Label(form, text="Date:").grid(row=1, column=0, sticky="w", padx=4, pady=5)
        self.date_entry = DateEntry(form, order="ymd", width=12)
        self.date_entry.insert(0, date.today().isoformat())
        self.date_entry.grid(row=1, column=1, sticky="w", padx=4, pady=5)

        ttk.Label(form, text="Start (HH:MM):").grid(row=1, column=2, sticky="w", padx=4, pady=5)
        self.start_entry = ttk.Entry(form, width=10)
        self.start_entry.insert(0, "09:00")
        self.start_entry.grid(row=1, column=3, sticky="w", padx=4, pady=5)

        ttk.Label(form, text="End (HH:MM):").grid(row=1, column=4, sticky="w", padx=4, pady=5)
        self.end_entry = ttk.Entry(form, width=10)
        self.end_entry.insert(0, "10:00")
        self.end_entry.grid(row=1, column=5, sticky="w", padx=4, pady=5)

        ttk.Label(form, text="Purpose:").grid(row=2, column=0, sticky="w", padx=4, pady=5)
        self.purpose_entry = ttk.Entry(form, width=50)
        self.purpose_entry.grid(row=2, column=1, columnspan=3, sticky="we", padx=4, pady=5)

        ttk.Button(form, text="Submit Request", style="Primary.TButton",
                   command=self.submit_booking).grid(row=2, column=5, padx=4, pady=5, sticky="e")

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
        for row in self.tree.get_children():
            self.tree.delete(row)
        status = self.status_filter.get()
        text = self.search_entry.get().strip()
        for b in self.app.booking_mgr.list_bookings(self.category, status, text):
            self.tree.insert("", "end", iid=b["id"], values=(
                b["id"], b["facility_name"], b["user_name"], b["booking_date"],
                b["start_time"], b["end_time"], b["purpose"] or "", b["status"]
            ), tags=(tag_for_status(b["status"]),))
        restripe(self.tree)
        self._update_preview()

    def submit_booking(self):
        fac_label = self.facility_cb.get()
        user_label = self.user_cb.get()
        booking_date = self.date_entry.get().strip()
        start_time = self.start_entry.get().strip()
        end_time = self.end_entry.get().strip()
        purpose = self.purpose_entry.get().strip()
        if not all((fac_label, user_label, booking_date, start_time, end_time, purpose)):
            messagebox.showwarning(
                "Missing info",
                "Please fill in facility, requester, date, start time, end time, and purpose.",
            )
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
            messagebox.showinfo("Success", "Booking request submitted (status: Pending).")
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
        win = tk.Toplevel(self)
        win.title("Reschedule Booking")
        win.configure(bg=theme.BG)
        win.resizable(False, False)
        pad = dict(padx=10, pady=6)
        ttk.Label(win, text="New date:").grid(row=0, column=0, sticky="w", **pad)
        d = DateEntry(win, order="ymd", width=12)
        d.insert(0, date.today().isoformat())
        d.grid(row=0, column=1, **pad)
        ttk.Label(win, text="New start (HH:MM):").grid(row=1, column=0, sticky="w", **pad)
        s = ttk.Entry(win); s.insert(0, "09:00"); s.grid(row=1, column=1, **pad)
        ttk.Label(win, text="New end (HH:MM):").grid(row=2, column=0, sticky="w", **pad)
        e = ttk.Entry(win); e.insert(0, "10:00"); e.grid(row=2, column=1, **pad)

        def confirm_reschedule():
            summary = (f"Move this booking to {d.get().strip()} "
                       f"{s.get().strip()}-{e.get().strip()}?")
            if not confirm("Confirm Reschedule", summary):
                return
            try:
                self.app.booking_mgr.reschedule(bid, d.get().strip(), s.get().strip(), e.get().strip())
                messagebox.showinfo("Success", "Booking rescheduled.")
                win.destroy()
                self.refresh()
                self.app.refresh_dashboard()
            except ValueError as ex:
                messagebox.showerror("Error", str(ex))

        ttk.Button(win, text="Confirm", style="Primary.TButton",
                   command=confirm_reschedule).grid(row=3, column=0, columnspan=2, pady=10)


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

        columns = ("id", "name", "category", "type", "capacity", "location", "condition", "status")
        self.tree = ttk.Treeview(left, columns=columns, show="headings", height=14)
        headers = ["ID", "Name", "Category", "Type", "Cap.", "Location", "Condition", "Status"]
        widths = [40, 130, 90, 110, 50, 130, 120, 90]
        for c, h, w in zip(columns, headers, widths):
            self.tree.heading(c, text=h)
            self.tree.column(c, width=w, anchor="center")
        self.tree.pack(fill="both", expand=True)
        self._setup_tree(self.tree)
        self.tree.bind("<<TreeviewSelect>>", self._on_select)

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
        messagebox.showinfo("Added", f"Facility '{name}' added.")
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
        messagebox.showinfo("Picture uploaded", f"Picture updated for '{f['name']}'.")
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
# Manage Users tab - user directory + student ID card capture
# ==========================================================================
class UserTab(BaseTab):
    def __init__(self, master, app):
        self._selected_id = None
        super().__init__(master, app)

    def _build_ui(self):
        self._page_header("Manage Users",
                           "Add and update user records, or scan a student ID card with your "
                           "webcam to auto-fill the details.")

        body = ttk.Frame(self)
        body.pack(fill="both", expand=True)

        left = ttk.Frame(body)
        left.pack(side="left", fill="both", expand=True)

        preview_outer, preview_card = shadow_wrap(body)
        preview_outer.pack(side="right", fill="y", padx=(14, 0))
        right = tk.Frame(preview_card, bg=theme.SURFACE)
        right.pack(fill="both", expand=True, padx=14, pady=14)
        tk.Label(right, text="BARCODE PREVIEW", bg=theme.SURFACE, fg=theme.MUTED_TEXT,
                 font=(theme.FONT_FAMILY, 8, "bold")).pack(anchor="w", pady=(0, 8))
        self.barcode_canvas = tk.Canvas(right, width=280, height=110, highlightthickness=0,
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
        self.sid_entry = ttk.Entry(form, width=22)
        self.sid_entry.grid(row=1, column=1, padx=4, pady=5)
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

        columns = ("id", "name", "role", "email", "student_id", "expiry_date", "barcode_number")
        self.tree = ttk.Treeview(left, columns=columns, show="headings", height=13)
        headers = ["ID", "Name", "Role", "Email", "Student ID", "Expiry", "Barcode No."]
        widths = [40, 150, 80, 170, 100, 90, 110]
        for c, h, w in zip(columns, headers, widths):
            self.tree.heading(c, text=h)
            self.tree.column(c, width=w, anchor="center")
        self.tree.pack(fill="both", expand=True)
        self._setup_tree(self.tree)
        self.tree.bind("<<TreeviewSelect>>", self._on_select)

    # ---- barcode preview -------------------------------------------------
    def _draw_barcode_placeholder(self, message):
        self.barcode_canvas.delete("all")
        self.barcode_canvas.create_rectangle(0, 0, 280, 110, fill=theme.NEUTRAL, outline="")
        self.barcode_canvas.create_text(140, 55, text=message, fill=theme.MUTED_TEXT,
                                         font=(theme.FONT_FAMILY, 9), justify="center")

    def _show_barcode_for(self, number):
        path = barcode_gen.get_barcode_image(number) if number else None
        if not path:
            self._draw_barcode_placeholder("No barcode number\non file for this user")
            return
        from PIL import Image, ImageTk
        img = Image.open(path)
        img.thumbnail((270, 100))
        self._barcode_photo = ImageTk.PhotoImage(img)
        self.barcode_canvas.delete("all")
        self.barcode_canvas.create_image(140, 55, image=self._barcode_photo)

    def _preview_typed_barcode(self):
        self._show_barcode_for(self.barcode_entry.get().strip())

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

    def _clear_form(self):
        self._selected_id = None
        self.tree.selection_remove(self.tree.selection())
        for entry in (self.name_entry, self.email_entry, self.sid_entry,
                      self.expiry_entry, self.barcode_entry):
            entry.delete(0, "end")
        self.role_cb.current(0)
        self._draw_barcode_placeholder("Select a user\nor scan a card")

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
        for u in self.app.user_mgr.list_users():
            self.tree.insert("", "end", iid=u["id"], values=(
                u["id"], u["name"], u["role"], u["email"] or "",
                u["student_id"] or "", u["expiry_date"] or "", u["barcode_number"] or ""
            ))
        restripe(self.tree)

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
        messagebox.showinfo("Added", f"User '{data['name']}' added.")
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
        messagebox.showinfo("Updated", "User record updated.")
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
        self.maint_tree = ttk.Treeview(maint_frame, columns=cols, show="headings", height=12)
        for c, h, w in zip(cols, ["ID", "Facility", "Date", "Description", "Status"], [30, 110, 80, 220, 90]):
            self.maint_tree.heading(c, text=h)
            self.maint_tree.column(c, width=w, anchor="center" if c != "description" else "w")
        self.maint_tree.pack(fill="both", expand=True, pady=8)
        self._setup_tree(self.maint_tree)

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
        self.usage_tree = ttk.Treeview(usage_frame, columns=ucols, show="headings", height=12)
        for c, h, w in zip(ucols, ["ID", "Facility", "Check In", "Check Out", "Notes"], [30, 110, 140, 140, 120]):
            self.usage_tree.heading(c, text=h)
            self.usage_tree.column(c, width=w, anchor="center")
        self.usage_tree.pack(fill="both", expand=True, pady=8)
        self._setup_tree(self.usage_tree)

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
        for m in self.app.maintenance_mgr.list_logs():
            self.maint_tree.insert("", "end", iid=m["id"], values=(
                m["id"], m["facility_name"], m["log_date"], m["description"] or "", m["status"]
            ))
        restripe(self.maint_tree)

        for row in self.usage_tree.get_children():
            self.usage_tree.delete(row)
        for u in self.app.usage_mgr.list_logs():
            self.usage_tree.insert("", "end", iid=u["id"], values=(
                u["id"], u["facility_name"], u["check_in"] or "", u["check_out"] or "", u["notes"] or ""
            ))
        restripe(self.usage_tree)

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
        messagebox.showinfo("Exported", f"Bookings exported to:\n{path}")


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

        self.db = Database()
        self.auth_mgr = AuthManager(self.db)

        self._build_ui()
        self.protocol("WM_DELETE_WINDOW", self._on_cancel)

    def _build_ui(self):
        center = tk.Frame(self, bg=theme.BG)
        center.pack(expand=True)

        card_shadow, card = shadow_wrap(center)
        card_shadow.pack(padx=10, pady=10)
        card.pack_propagate(False)
        card.configure(width=860, height=540)

        row = tk.Frame(card, bg=theme.SURFACE)
        row.pack(fill="both", expand=True)

        # ---- left: gradient brand panel (baked-in title/tagline image) ----
        from PIL import Image, ImageTk
        panel_size = (340, 540)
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

        tk.Label(inner, text="Welcome back", bg=theme.SURFACE, fg=theme.TEXT,
                 font=(theme.FONT_FAMILY, 18, "bold")).pack(anchor="w")
        tk.Label(inner, text="Sign in with your administrator account to continue.",
                 bg=theme.SURFACE, fg=theme.MUTED_TEXT, wraplength=320, justify="left",
                 font=(theme.FONT_FAMILY, 9)).pack(anchor="w", pady=(4, 26))

        tk.Label(inner, text="Username", bg=theme.SURFACE, fg=theme.TEXT,
                 font=(theme.FONT_FAMILY, 9, "bold")).pack(anchor="w")
        self.username_entry = ttk.Entry(inner, width=30)
        self.username_entry.pack(pady=(3, 14), fill="x")

        tk.Label(inner, text="Password", bg=theme.SURFACE, fg=theme.TEXT,
                 font=(theme.FONT_FAMILY, 9, "bold")).pack(anchor="w")
        pw_row = tk.Frame(inner, bg=theme.SURFACE)
        pw_row.pack(fill="x", pady=(3, 4))
        self.password_entry = ttk.Entry(pw_row, show="\u2022")
        self.password_entry.pack(side="left", fill="x", expand=True)
        self._show_pw = False
        self.toggle_btn = ttk.Button(pw_row, text="Show", width=6, style="Neutral.TButton",
                                      command=self._toggle_pw)
        self.toggle_btn.pack(side="left", padx=(6, 0))

        self.error_label = tk.Label(inner, text="", bg=theme.SURFACE, fg=theme.DANGER,
                                     font=(theme.FONT_FAMILY, 9), wraplength=280, justify="left")
        self.error_label.pack(anchor="w", pady=(6, 12))

        ttk.Button(inner, text="Sign In", style="Primary.TButton",
                   command=self._attempt_login).pack(fill="x")

        tk.Label(inner, text=f"Default admin login: {AuthManager.DEFAULT_USERNAME} / "
                             f"{AuthManager.DEFAULT_PASSWORD}",
                 bg=theme.SURFACE, fg=theme.MUTED_TEXT, font=(theme.FONT_FAMILY, 8)).pack(pady=(18, 0))

        self.username_entry.focus_set()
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
            self.username = username
            self.db.close()
            self.destroy()
        else:
            self.error_label.configure(text="Invalid username or password. Please try again.")
            self.password_entry.delete(0, "end")
            self.password_entry.focus_set()

    def _on_cancel(self):
        self.authenticated = False
        try:
            self.db.close()
        except Exception:
            pass
        self.destroy()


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

        self._build_ui()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    # ---- (re)builds the whole window body -------------------------------
    def _build_ui(self):
        """Builds the sidebar + topbar + tabs. Called once at startup and
        again after a light/dark mode switch, since plain tk widgets bake
        their colours in at creation time and can't just be recoloured."""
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

        self.dashboard_tab = DashboardTab(self.content, self)
        self.room_tab = BookingTab(self.content, self, "Room", ["Lecture Hall", "Classroom", "Lab"])
        self.sports_tab = BookingTab(self.content, self, "Sports", ["Gym", "Court", "Pool", "Field"])
        self.equipment_tab = BookingTab(self.content, self, "Equipment",
                                         ["Projector", "Laptop", "Lab Instrument"])
        self.facility_tab = FacilityTab(self.content, self)
        self.maintenance_tab = MaintenanceTab(self.content, self)
        self.reports_tab = ReportsTab(self.content, self)
        self.users_tab = UserTab(self.content, self)

        self._tabs = {
            "dashboard": self.dashboard_tab,
            "room": self.room_tab,
            "sports": self.sports_tab,
            "equipment": self.equipment_tab,
            "facility": self.facility_tab,
            "maintenance": self.maintenance_tab,
            "users": self.users_tab,
            "reports": self.reports_tab,
        }
        for frame in self._tabs.values():
            frame.grid(row=0, column=0, sticky="nsew")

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
        theme.set_mode("dark" if is_dark else "light", root=self)
        self._build_ui()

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
            self.logout_requested = True
            self.db.close()
            self.destroy()

    def _on_close(self):
        if confirm("Exit Application", "Are you sure you want to exit?"):
            self.db.close()
            self.destroy()


if __name__ == "__main__":
    while True:
        login = LoginWindow()
        login.mainloop()
        if not login.authenticated:
            break
        app = FacilityBookingApp(current_admin=login.username)
        app.mainloop()
        if not app.logout_requested:
            break
