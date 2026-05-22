import tkinter as tk
from tkinter import ttk, messagebox
import sqlite3
import datetime
import pandas as pd
from fpdf import FPDF
import os
from tkcalendar import DateEntry

# --- Database Setup ---
def setup_database():
    """Initializes the database tables."""
    conn = sqlite3.connect("attendance.db")
    cursor = conn.cursor()
    
    # Create Attendance Records Table (Now includes admin_user column)
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            admin_user TEXT NOT NULL,
            name TEXT NOT NULL,
            date TEXT NOT NULL,
            status TEXT NOT NULL
        )
    ''')
    
    # Create Admin Users Table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS admin (
            username TEXT PRIMARY KEY,
            password TEXT NOT NULL
        )
    ''')
    
    # Insert default admin if the table is empty
    cursor.execute("SELECT * FROM admin")
    if not cursor.fetchone():
        cursor.execute("INSERT INTO admin (username, password) VALUES ('admin', 'admin123')")
        
    conn.commit()
    conn.close()


# --- Login Screen ---
class LoginApp:
    def __init__(self, root):
        self.root = root
        self.root.title("System Login")
        self.root.geometry("400x350")
        self.root.eval('tk::PlaceWindow . center')
        self.root.config(padx=30, pady=30)

        # Title
        tk.Label(self.root, text="System Login", font=("Helvetica", 18, "bold")).pack(pady=(0, 20))

        # Username
        tk.Label(self.root, text="Username:", font=("Helvetica", 11)).pack(anchor="w")
        self.username_entry = tk.Entry(self.root, font=("Helvetica", 12), width=30)
        self.username_entry.pack(pady=(0, 15))

        # Password
        tk.Label(self.root, text="Password:", font=("Helvetica", 11)).pack(anchor="w")
        self.password_entry = tk.Entry(self.root, font=("Helvetica", 12), width=30, show="*")
        self.password_entry.pack(pady=(0, 20))

        # Buttons
        tk.Button(self.root, text="Login", bg="#2196F3", fg="white", font=("Helvetica", 12, "bold"), width=28, command=self.check_login).pack(pady=(0, 10))
        tk.Button(self.root, text="Create New Account", bg="#9E9E9E", fg="white", font=("Helvetica", 10, "bold"), width=28, command=self.go_to_signup).pack()

        self.root.bind('<Return>', lambda event: self.check_login())

    def check_login(self):
        username = self.username_entry.get().strip()
        password = self.password_entry.get().strip()

        conn = sqlite3.connect("attendance.db")
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM admin WHERE username=? AND password=?", (username, password))
        user = cursor.fetchone()
        conn.close()

        if user:
            self.clear_window()
            # Launch main application and pass the username
            AttendanceApp(self.root, current_user=username)
        else:
            messagebox.showerror("Login Failed", "Invalid Username or Password.")

    def go_to_signup(self):
        self.clear_window()
        SignupApp(self.root)

    def clear_window(self):
        self.root.unbind('<Return>')
        for widget in self.root.winfo_children():
            widget.destroy()


# --- Signup Screen ---
class SignupApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Create Account")
        self.root.geometry("400x420")
        self.root.eval('tk::PlaceWindow . center')
        self.root.config(padx=30, pady=30)

        tk.Label(self.root, text="Create Account", font=("Helvetica", 18, "bold")).pack(pady=(0, 20))

        tk.Label(self.root, text="New Username:", font=("Helvetica", 11)).pack(anchor="w")
        self.username_entry = tk.Entry(self.root, font=("Helvetica", 12), width=30)
        self.username_entry.pack(pady=(0, 10))

        tk.Label(self.root, text="Password:", font=("Helvetica", 11)).pack(anchor="w")
        self.password_entry = tk.Entry(self.root, font=("Helvetica", 12), width=30, show="*")
        self.password_entry.pack(pady=(0, 10))

        tk.Label(self.root, text="Confirm Password:", font=("Helvetica", 11)).pack(anchor="w")
        self.confirm_entry = tk.Entry(self.root, font=("Helvetica", 12), width=30, show="*")
        self.confirm_entry.pack(pady=(0, 20))

        tk.Button(self.root, text="Sign Up", bg="#4CAF50", fg="white", font=("Helvetica", 12, "bold"), width=28, command=self.register_user).pack(pady=(0, 10))
        tk.Button(self.root, text="Back to Login", bg="#9E9E9E", fg="white", font=("Helvetica", 10, "bold"), width=28, command=self.go_to_login).pack()

    def register_user(self):
        username = self.username_entry.get().strip()
        password = self.password_entry.get().strip()
        confirm = self.confirm_entry.get().strip()

        if not username or not password:
            messagebox.showerror("Error", "Fields cannot be empty!")
            return
        if password != confirm:
            messagebox.showerror("Error", "Passwords do not match!")
            return

        conn = sqlite3.connect("attendance.db")
        cursor = conn.cursor()
        
        try:
            cursor.execute("INSERT INTO admin (username, password) VALUES (?, ?)", (username, password))
            conn.commit()
            messagebox.showinfo("Success", "Account created successfully!\nYou can now log in.")
            self.go_to_login()
        except sqlite3.IntegrityError:
            messagebox.showerror("Error", "Username already exists. Choose a different one.")
        finally:
            conn.close()

    def go_to_login(self):
        for widget in self.root.winfo_children():
            widget.destroy()
        LoginApp(self.root)


# --- Main Application ---
class AttendanceApp:
    def __init__(self, root, current_user):
        self.root = root
        self.current_user = current_user
        self.root.title(f"Attendance Management System - Logged in as: {self.current_user}")
        self.root.geometry("850x650")
        self.root.eval('tk::PlaceWindow . center')
        self.root.config(padx=20, pady=20)

        self.editing_id = None 
        self.conn = sqlite3.connect("attendance.db")
        self.cursor = self.conn.cursor()

        # --- UI Components ---
        header_frame = tk.Frame(self.root)
        header_frame.pack(fill="x", pady=(0, 10))
        
        tk.Label(header_frame, text="Attendance Management System", font=("Helvetica", 18, "bold")).pack(side="left")
        # Bug fixed here: side="right" only appears once
        tk.Label(header_frame, text=f"User: {self.current_user}", font=("Helvetica", 10, "italic"), fg="gray").pack(side="right")

        # --- Input Frame ---
        input_frame = tk.LabelFrame(self.root, text="Mark / Edit Attendance", font=("Helvetica", 10, "bold"), padx=10, pady=10)
        input_frame.pack(fill="x", pady=5)

        tk.Label(input_frame, text="Date:", font=("Helvetica", 11)).grid(row=0, column=0, padx=5, pady=5)
        self.date_entry = DateEntry(input_frame, width=12, background='darkblue', foreground='white', borderwidth=2, date_pattern='y-mm-dd', font=("Helvetica", 11))
        self.date_entry.grid(row=0, column=1, padx=5, pady=5)

        tk.Label(input_frame, text="Name:", font=("Helvetica", 11)).grid(row=0, column=2, padx=5, pady=5)
        self.name_entry = tk.Entry(input_frame, font=("Helvetica", 11), width=20)
        self.name_entry.grid(row=0, column=3, padx=5, pady=5)

        tk.Label(input_frame, text="Status:", font=("Helvetica", 11)).grid(row=0, column=4, padx=5, pady=5)
        self.status_var = tk.StringVar(value="Present")
        status_combo = ttk.Combobox(input_frame, textvariable=self.status_var, values=["Present", "Absent", "Late"], state="readonly", width=10, font=("Helvetica", 11))
        status_combo.grid(row=0, column=5, padx=5, pady=5)

        self.submit_btn = tk.Button(input_frame, text="Mark Attendance", bg="#4CAF50", fg="white", font=("Helvetica", 10, "bold"), command=self.add_record)
        self.submit_btn.grid(row=0, column=6, padx=15, pady=5)

        # --- Filter & Actions Frame ---
        action_frame = tk.Frame(self.root)
        action_frame.pack(fill="x", pady=5)

        tk.Label(action_frame, text="Filter by Date:", font=("Helvetica", 10)).pack(side="left", padx=5)
        self.filter_date = DateEntry(action_frame, width=12, background='gray', foreground='white', borderwidth=2, date_pattern='y-mm-dd')
        self.filter_date.pack(side="left", padx=5)
        
        tk.Button(action_frame, text="Search", bg="#607D8B", fg="white", command=self.filter_data).pack(side="left", padx=5)
        tk.Button(action_frame, text="Show All", bg="#9E9E9E", fg="white", command=lambda: self.load_data()).pack(side="left", padx=5)

        tk.Button(action_frame, text="Delete Selected", bg="#f44336", fg="white", font=("Helvetica", 9, "bold"), command=self.delete_record).pack(side="right", padx=5)
        tk.Button(action_frame, text="Edit Selected", bg="#FF9800", fg="black", font=("Helvetica", 9, "bold"), command=self.load_edit_data).pack(side="right", padx=5)

        # --- Treeview (Data Table) ---
        columns = ("ID", "Name", "Date", "Status")
        self.tree = ttk.Treeview(self.root, columns=columns, show="headings", height=12)
        
        for col in columns:
            self.tree.heading(col, text=col)
            self.tree.column(col, anchor="center", width=150)
        
        self.tree.column("ID", width=50)
        self.tree.pack(fill="both", expand=True, pady=10)

        # --- Export & Settings Frame ---
        bottom_frame = tk.Frame(self.root)
        bottom_frame.pack(fill="x", pady=5)
        
        tk.Button(bottom_frame, text="Export to Excel", bg="#2196F3", fg="white", font=("Helvetica", 10, "bold"), command=self.export_excel).pack(side="left", padx=5)
        tk.Button(bottom_frame, text="Export to PDF", bg="#E91E63", fg="white", font=("Helvetica", 10, "bold"), command=self.export_pdf).pack(side="left", padx=5)
        
        tk.Button(bottom_frame, text="Logout", bg="#f44336", fg="white", font=("Helvetica", 10, "bold"), command=self.logout).pack(side="right", padx=5)
        tk.Button(bottom_frame, text="Change Password", bg="#607D8B", fg="white", font=("Helvetica", 10, "bold"), command=self.open_password_dialog).pack(side="right", padx=5)

        self.load_data()

    # --- Database & UI Operations ---
    def load_data(self, specific_date=None):
        for row in self.tree.get_children():
            self.tree.delete(row)
            
        if specific_date:
            # Only loads records matching the current logged-in user and date
            self.cursor.execute("SELECT id, name, date, status FROM records WHERE admin_user=? AND date=? ORDER BY id DESC", (self.current_user, specific_date))
        else:
            # Only loads records matching the current logged-in user
            self.cursor.execute("SELECT id, name, date, status FROM records WHERE admin_user=? ORDER BY date DESC, id DESC", (self.current_user,))
            
        for row in self.cursor.fetchall():
            self.tree.insert("", tk.END, values=row)

    def filter_data(self):
        self.load_data(self.filter_date.get())

    def add_record(self):
        name = self.name_entry.get().strip()
        status = self.status_var.get()
        date = self.date_entry.get()

        if not name:
            messagebox.showerror("Error", "Name cannot be empty!")
            return

        # Inserts the record along with the current_user's name
        self.cursor.execute("INSERT INTO records (admin_user, name, date, status) VALUES (?, ?, ?, ?)", (self.current_user, name, date, status))
        self.conn.commit()
        self.name_entry.delete(0, tk.END)
        self.load_data()

    def load_edit_data(self):
        selected_item = self.tree.selection()
        if not selected_item:
            messagebox.showwarning("Warning", "Please select a record to edit.")
            return

        item = self.tree.item(selected_item[0])
        record_id, name, record_date, status = item['values']

        self.editing_id = record_id
        self.name_entry.delete(0, tk.END)
        self.name_entry.insert(0, name)
        self.date_entry.set_date(datetime.datetime.strptime(record_date, "%Y-%m-%d").date())
        self.status_var.set(status)
        self.submit_btn.config(text="Update Record", bg="#FF9800", fg="black", command=self.update_record)

    def update_record(self):
        name = self.name_entry.get().strip()
        if not name: return

        self.cursor.execute("UPDATE records SET name=?, date=?, status=? WHERE id=? AND admin_user=?", 
                            (name, self.date_entry.get(), self.status_var.get(), self.editing_id, self.current_user))
        self.conn.commit()

        self.editing_id = None
        self.name_entry.delete(0, tk.END)
        self.date_entry.set_date(datetime.date.today())
        self.submit_btn.config(text="Mark Attendance", bg="#4CAF50", fg="white", command=self.add_record)
        self.load_data()
        messagebox.showinfo("Success", "Record updated successfully!")

    def delete_record(self):
        selected_item = self.tree.selection()
        if not selected_item: return
        if messagebox.askyesno("Confirm", "Delete selected record(s)?"):
            for item in selected_item:
                record_id = self.tree.item(item, "values")[0]
                self.cursor.execute("DELETE FROM records WHERE id=? AND admin_user=?", (record_id, self.current_user))
                self.conn.commit()
            self.load_data()

    # --- Change Password Dialog ---
    def open_password_dialog(self):
        dialog = tk.Toplevel(self.root)
        dialog.title("Change Password")
        dialog.geometry("350x300")
        dialog.transient(self.root)
        dialog.grab_set() 
        dialog.config(padx=20, pady=20)

        tk.Label(dialog, text="Old Password:", font=("Helvetica", 10)).pack(anchor="w")
        old_pw = tk.Entry(dialog, show="*", width=30, font=("Helvetica", 11))
        old_pw.pack(pady=(0, 10))

        tk.Label(dialog, text="New Password:", font=("Helvetica", 10)).pack(anchor="w")
        new_pw = tk.Entry(dialog, show="*", width=30, font=("Helvetica", 11))
        new_pw.pack(pady=(0, 10))

        tk.Label(dialog, text="Confirm New Password:", font=("Helvetica", 10)).pack(anchor="w")
        conf_pw = tk.Entry(dialog, show="*", width=30, font=("Helvetica", 11))
        conf_pw.pack(pady=(0, 15))

        def save_password():
            self.cursor.execute("SELECT password FROM admin WHERE username=?", (self.current_user,))
            current_db_pw = self.cursor.fetchone()[0]

            if old_pw.get() != current_db_pw:
                messagebox.showerror("Error", "Incorrect old password!", parent=dialog)
                return
            if new_pw.get() != conf_pw.get():
                messagebox.showerror("Error", "New passwords do not match!", parent=dialog)
                return
            if len(new_pw.get()) < 4:
                messagebox.showerror("Error", "Password must be at least 4 characters.", parent=dialog)
                return

            self.cursor.execute("UPDATE admin SET password=? WHERE username=?", (new_pw.get(), self.current_user))
            self.conn.commit()
            messagebox.showinfo("Success", "Password updated successfully!", parent=dialog)
            dialog.destroy()

        tk.Button(dialog, text="Update Password", bg="#4CAF50", fg="white", font=("Helvetica", 10, "bold"), command=save_password).pack(fill="x")

    # --- Export & Navigation ---
    def export_excel(self):
        try:
            # Query limited to the current user's data
            df = pd.read_sql_query("SELECT id, name, date, status FROM records WHERE admin_user=? ORDER BY date DESC", self.conn, params=(self.current_user,))
            if df.empty: return messagebox.showinfo("Info", "No data to export.")
            filename = f"Attendance_Report_{self.current_user}_{datetime.date.today()}.xlsx"
            df.to_excel(filename, index=False)
            messagebox.showinfo("Success", f"Data exported successfully to\n{os.path.abspath(filename)}")
        except Exception as e:
            messagebox.showerror("Error", f"Failed to export to Excel:\n{e}")

    def export_pdf(self):
        try:
            # Query limited to the current user's data
            self.cursor.execute("SELECT id, name, date, status FROM records WHERE admin_user=? ORDER BY date DESC", (self.current_user,))
            rows = self.cursor.fetchall()
            if not rows: return messagebox.showinfo("Info", "No data to export.")

            pdf = FPDF()
            pdf.add_page()
            pdf.set_font("Arial", 'B', 16)
            pdf.cell(190, 10, f"Attendance Report - {self.current_user}", ln=True, align='C')
            pdf.ln(10)

            pdf.set_font("Arial", 'B', 12)
            for header in ["ID", "Name", "Date", "Status"]:
                width = 30 if header == "ID" else 80 if header == "Name" else 40
                pdf.cell(width, 10, header, border=1, align='C')
            pdf.ln()

            pdf.set_font("Arial", '', 12)
            for row in rows:
                pdf.cell(30, 10, str(row[0]), border=1, align='C')
                pdf.cell(80, 10, str(row[1]), border=1, align='C')
                pdf.cell(40, 10, str(row[2]), border=1, align='C')
                pdf.cell(40, 10, str(row[3]), border=1, align='C')
                pdf.ln()

            filename = f"Attendance_Report_{self.current_user}_{datetime.date.today()}.pdf"
            pdf.output(filename)
            messagebox.showinfo("Success", f"Data exported successfully to\n{os.path.abspath(filename)}")
        except Exception as e:
            messagebox.showerror("Error", f"Failed to export to PDF:\n{e}")

    def logout(self):
        if hasattr(self, 'conn'): self.conn.close()
        for widget in self.root.winfo_children(): widget.destroy()
        LoginApp(self.root)

    def __del__(self):
        if hasattr(self, 'conn'): self.conn.close()

if __name__ == "__main__":
    setup_database()
    root = tk.Tk()
    app = LoginApp(root)
    root.mainloop()
