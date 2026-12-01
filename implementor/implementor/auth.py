import base64
import io
import json
import os
from base64 import b64encode
import frappe
from frappe.utils import today, get_url
from frappe.email.doctype.email_template.email_template import get_email_template
from frappe.utils.pdf import get_pdf

import frappe
import requests
from frappe import _
from pyqrcode import create as qr_create
from werkzeug.wrappers import Response
import frappe


def is_admin(user=None):
    user = user or frappe.session.user
    if user == "Administrator":
        return True
    roles = frappe.get_roles(user)
    return "System Manager" in roles or "Project Overseer" in roles

def get_task_permission_query_conditions(user=None):
    user = user or frappe.session.user
    if is_admin(user):
        return ""
    u = frappe.db.escape(user)
    return f"""(
        `tabTask`.`owner` = {u}
        OR `tabTask`.`custom_assigned_by` = {u}
        OR `tabTask`.`custom_division_lead` = {u}
        OR `tabTask`.`completed_by` = {u}
    )"""
def has_task_permission(doc, user=None, permission_type=None):
    user = user or frappe.session.user
    if is_admin(user):
        return True
    return user in {doc.owner, doc.custom_assigned_by, doc.custom_division_lead}

# ---------------- PROJECT (read-only, derived from Task + ToDo) ----------------

def get_project_permission_query_conditions(user=None):
    user = user or frappe.session.user
    if is_admin(user):
        return ""
    u = frappe.db.escape(user)
    return f"""(
        `tabProject`.`name` in (
            select distinct `project` from `tabTask`
            where `tabTask`.`project` is not null
            and (
                `tabTask`.`owner` = {u}
                or `tabTask`.`custom_assigned_by` = {u}
                or `tabTask`.`custom_division_lead` = {u}
                OR `tabTask`.`completed_by` = {u}
            )
        )
        or `tabProject`.`name` in (
            select distinct `reference_name` from `tabToDo`
            where `tabToDo`.`reference_type` = 'Project'
            and (
                `tabToDo`.`allocated_to` = {u}
                or `tabToDo`.`assigned_by` = {u}
            )
        )
    )"""

def has_project_permission(doc, user=None, permission_type=None):
    user = user or frappe.session.user
    if is_admin(user):
        return True

    if permission_type and permission_type != "read":
        return False  # non-admins never get write/create/delete on Project

    via_task = frappe.get_all(
        "Task",
        filters={"project": doc.name},
        or_filters=[
            ["owner", "=", user],
            ["custom_assigned_by", "=", user],
            ["custom_division_lead", "=", user],
            ["completed_by", "=", user],
        ],
        limit=1,
    )
    if via_task:
        return True

    via_todo = frappe.get_all(
        "ToDo",
        filters={"reference_type": "Project", "reference_name": doc.name},
        or_filters=[
            ["allocated_to", "=", user],
            ["assigned_by", "=", user],
        ],
        limit=1,
    )
    return bool(via_todo)
def get_todo_permission_query_conditions(user=None):
    user = user or frappe.session.user
    if is_admin(user):
        return ""
    u = frappe.db.escape(user)
    return f"""(
        `tabToDo`.`owner` = {u}
        OR `tabToDo`.`assigned_by` = {u}
        OR `tabToDo`.`allocated_to` = {u}
    )"""
def has_todo_permission(doc, user=None, permission_type=None):
    user = user or frappe.session.user
    if is_admin(user):
        return True
    return user in {doc.allocated_to, doc.assigned_by}



AUTH_ERROR = _("Authentication failed")
def log_activity(subject, status, user=None):
    """Write a debug entry to Activity Log, swallowing any insert errors."""
    try:
        frappe.get_doc({
            "doctype": "Activity Log",
            "subject": subject,
            "user": user or "Guest",
            "full_name": user or "Guest",
            "status": status,
        }).insert(ignore_permissions=True)
        frappe.db.commit()
    except Exception as log_err:
        frappe.log_error(f"Activity Log insert failed: {log_err}", "generate_token_secure: Activity Log Error")


def whoami():
    """
    Get current session user.

    Returns:
        Current session username or raises error
    """
    try:
        return frappe.session.user
    except Exception:
        frappe.throw(AUTH_ERROR)


@frappe.whitelist(allow_guest=True)
def generate_token_secure(api_key, api_secret, app_key):
    # NOTE: api_secret is a password. Do not log it in plaintext.
    frappe.log_error(
        "generate_token_secure: Function Call",
        f"[generate_token_secure] Called with username: {api_key}",
    )

    log_activity(
        subject=f"[DEBUG] generate_token_secure called | username: {api_key}",
        status="",
        user=api_key,
    )

    try:
        try:
            app_key = base64.b64decode(app_key).decode("utf-8")
        except Exception as e:
            frappe.log_error(
                "generate_token_secure: Decode Error",
                f"[generate_token_secure] Base64 decode failed | username: {api_key} | error: {str(e)}",
            )
            log_activity(
                subject=f"[DEBUG] Base64 decode failed | username: {api_key} | error: {str(e)}",
                status="Failed",
                user=api_key,
            )
            return Response(
                json.dumps({"message": "Security Parameters are not valid", "user_count": 0}),
                status=401,
                mimetype="application/json",
            )

        client = frappe.db.get_value(
            "OAuth Client",
            {"app_name": app_key},
            ["name", "client_id", "client_secret", "user"],
            as_dict=True,
        )

        if not client:
            frappe.log_error(
                "generate_token_secure: OAuth Client Missing",
                f"[generate_token_secure] OAuth client not found | app_key: {app_key} | username: {api_key}",
            )
            log_activity(
                subject=f"[DEBUG] OAuth client not found | app_key: {app_key} | username: {api_key}",
                status="Failed",
                user=api_key,
            )
            return Response(
                json.dumps({"message": "Security Parameters are not valid", "user_count": 0}),
                status=401,
                mimetype="application/json",
            )

        client_id = client.client_id
        client_secret = client.client_secret

        url = frappe.local.conf.host_name + "/api/method/frappe.integrations.oauth2.get_token"

        payload = {
            "username": api_key,
            "password": api_secret,
            "grant_type": "password",
            "client_id": client_id,
            "client_secret": client_secret,
        }
        headers = {"Content-Type": "application/x-www-form-urlencoded"}

        response = requests.post(url, data=payload, headers=headers)

        if response.status_code == 200:
            result_data = response.json()

            log_activity(
                subject=f"[DEBUG] Token generated successfully | username: {api_key}",
                status="Success",
                user=api_key,
            )

            return Response(
                json.dumps({"data": result_data}),
                status=200,
                mimetype="application/json",
            )
        else:
            frappe.log_error(
                "generate_token_secure: Token Request Failed",
                f"[generate_token_secure] Token request failed | username: {api_key} | HTTP {response.status_code} | response: {response.text}",
            )
            log_activity(
                subject=f"[DEBUG] Token request failed | username: {api_key} | HTTP {response.status_code}",
                status="Failed",
                user=api_key,
            )
            return Response(
                response.text,
                status=401,
                mimetype="application/json",
            )

    except Exception as e:
        frappe.log_error(
            "generate_token_secure: Exception",
            f"[generate_token_secure] Unhandled exception | username: {api_key} | error: {str(e)}",
        )
        log_activity(
            subject=f"[DEBUG] Unhandled exception | username: {api_key} | error: {str(e)}",
            status="Failed",
            user=api_key,
        )
        return Response(
            json.dumps({"message": str(e), "user_count": 0}),
            status=500,
            mimetype="application/json",
        )

@frappe.whitelist(allow_guest=False)
def create_refresh_token(refresh_token):
    """
    Create a new access token using a refresh token.

    Args:
        refresh_token: Refresh token string

    Returns:
        Response with new token data or error message
    """
    url = f"{frappe.local.conf.host_name}/api/method/frappe.integrations.oauth2.get_token"

    payload = f"grant_type=refresh_token&refresh_token={refresh_token}"
    headers = {"Content-Type": "application/x-www-form-urlencoded"}

    try:
        response = requests.post(url, headers=headers, data=payload)

        if response.status_code == 200:
            try:
                message_json = response.json()
                new_message = {
                    "access_token": message_json["access_token"],
                    "expires_in": message_json["expires_in"],
                    "token_type": message_json["token_type"],
                    "scope": message_json["scope"],
                    "refresh_token": message_json["refresh_token"],
                }

                return Response(
                    json.dumps({"data": new_message}),
                    status=200,
                    mimetype="application/json",
                )
            except (json.JSONDecodeError, KeyError) as e:
                return Response(
                    json.dumps({"data": f"Error decoding JSON: {e}"}),
                    status=401,
                    mimetype="application/json",
                )
        else:
            return Response(
                json.dumps({"data": response.text}),
                status=401,
                mimetype="application/json",
            )
    except Exception as e:
        return Response(
            json.dumps({"data": f"Error: {str(e)}"}),
            status=500,
            mimetype="application/json",
        )


def create_qr_code(doc, method):
    """Create QR Code after inserting Employee"""
    if not hasattr(doc, 'custom_qr_code'):
        return

    fields = frappe.get_meta('Employee').fields
    auth_client_name = frappe.db.get_value("OAuth Client", {}, "name")
    if auth_client_name:
        auth_client = frappe.get_doc("OAuth Client", auth_client_name)
    else:
        frappe.throw("No OAuth Client found")
    app_name = auth_client.app_name
    if not app_name:
        frappe.throw(_('App name missing in OAuth Client'))

    app_key = base64.b64encode(app_name.encode()).decode("utf-8")

    for field in fields:
        if field.fieldname == 'custom_qr_code' and field.fieldtype == 'Attach Image':

            company_name = frappe.db.get_value('Company', doc.company, 'company_name')
            if not company_name:
                frappe.throw(_('Company name missing for {} in the company document'.format(doc.company)))

            if not doc.name:
                frappe.throw(_('Employee code missing in the document'))

            if not doc.first_name:
                frappe.throw(_('First name missing for {} in the document'.format(doc.name)))

            last_name = doc.last_name if doc.last_name else ""

            if not doc.user_id:
                frappe.throw(_('User ID missing for {} in the document'.format(doc.name)))

            if not frappe.local.conf.host_name:
                frappe.throw(_('API URL (host_name) is missing in site config'))

            if not app_key:
                frappe.throw(_('App key could not be generated'))

            cleaned = (
                f"Company: {company_name}"
                f" Employee_Code: {doc.name}"
                f" Full_Name: {doc.first_name}  {last_name}"
                f" Photo: {doc.custom_photo_}"
                f" User_id: {doc.user_id}"
                f" API: {frappe.local.conf.host_name}"
                f" App_key: {app_key}"
            )

            base64_string = b64encode(cleaned.encode()).decode()

            qr_image = io.BytesIO()
            url = qr_create(base64_string, error='L')
            url.png(qr_image, scale=2, quiet_zone=1)

            filename = f"QR-CODE-{doc.name}.png".replace(os.path.sep, "__")

            for old_file in frappe.get_all("File", filters={"file_name": filename}, pluck="name"):
                frappe.delete_doc("File", old_file, ignore_permissions=True, delete_permanently=True)

            _file = frappe.get_doc({
                "doctype": "File",
                "file_name": filename,
                "content": qr_image.getvalue(),
                "is_private": 0
            })

            _file.save()

            doc.db_set('custom_qr_code', _file.file_url)
            doc.notify_update()

            break

def delete_qr_code_file(doc, method):
    """Delete QR Code on deleted sales invoice"""


    if hasattr(doc, 'custom_qr_code'):
        if doc.get('custom_qr_code'):
            file_doc = frappe.get_list('File', {
                'file_url': doc.custom_qr_code,
                'attached_to_doctype': doc.doctype,
                'attached_to_name': doc.name
            })
            if len(file_doc):
                frappe.delete_doc('File', file_doc[0].name)


def _get_recipients(user_list):
    if not user_list:
        return []
    emails = frappe.get_all(
        "User",
        filters={"name": ["in", user_list]},
        pluck="email"
    )
    return [e for e in emails if e]   # drop blanks/None

def _get_tasks():
    return frappe.get_all(
        "Task",
        fields=[
            "name", "subject","project.project_name as project_name","project",
            "custom_division_lead", "status", "priority",
            "completed_by", "completed_on", "imp_deadline"
        ],
        order_by="imp_deadline asc"
    )


def _send_summary(period_label, recipients_field, template_field):
    """Shared logic for daily/weekly task summary, sent as PDF attachment"""

    settings = frappe.get_single("Implementor Settings")

    recipient_users = [row.user for row in settings.get(recipients_field) or []]
    if not recipient_users:
        frappe.log_error(f"DEBUG: No recipients configured for {period_label} task summary")
        return
    frappe.log_error(f"DEBUG:{recipient_users}")
    recipients = _get_recipients(recipient_users)
    frappe.log_error(f"DEBUG:{recipients}")
    if not recipients:
        frappe.log_error(f"DEBUG: No valid emails found for {period_label} recipients")
        return

    tasks = _get_tasks()
    for t in tasks:
        t["project"] = t.get("project") or "No Project"
        t["project_name"] = t.get("project_name") or ""
        t["custom_division_lead"] = t.get("custom_division_lead") or "Unassigned"

    frappe.log_error(f"DEBUG: found {len(tasks)} tasks for {period_label} summary")

    template_name = settings.get(template_field)

    try:
        if template_name:
            rendered = get_email_template(template_name, {"tasks": tasks})
            subject = rendered.get("subject")
            html_body = rendered.get("message")
        else:
            subject = f"{period_label.capitalize()} Task Summary - {today()}"
            html_body = "<p>No template configured.</p>"

        pdf_content = get_pdf(html_body)
    except Exception:
        frappe.log_error(frappe.get_traceback(), f"{period_label} summary render/PDF failed")
        return

    try:
        frappe.sendmail(
            recipients=recipients,
            subject=subject,
            message=f"<p>Please find attached the {period_label} task summary.</p>",
            attachments=[{
                "fname": f"{period_label}_task_summary_{today()}.pdf",
                "fcontent": pdf_content
            }]
        )
    except Exception:
        frappe.log_error(frappe.get_traceback(), f"{period_label} summary sendmail failed")
        return

    frappe.log_error(f"DEBUG: {period_label} summary PDF sent successfully")


DAILY_SUMMARY_MAX_ROWS = 10  # per employee; keeps the email under Gmail's clipping limit
_SUMMARY_PRIORITY_ORDER = {"Urgent": 0, "High": 1, "Medium": 2, "Low": 3}
_SUMMARY_INACTIVE = ("Completed", "Cancelled", "Template")


def _plural(count, word):
    return f"{count} {word}" if count == 1 else f"{count} {word}s"


def _build_daily_summary(tasks, full_names, on_date, base_url=""):
    """Group tasks by employee for the daily email.

    Lists only what matters for the day: tasks still active, plus tasks
    completed on on_date. Returns {"report_date", "totals", "employees"}.
    """
    from urllib.parse import quote
    from frappe.utils import getdate, formatdate

    from datetime import timedelta
    on_date = getdate(on_date)
    yesterday = on_date - timedelta(days=1)
    week_start = on_date - timedelta(days=6)
    groups = {}

    for t in tasks:
        status = t.get("status") or "Open"
        if status in ("Cancelled", "Template"):
            continue

        completed_on = t.get("completed_on")
        if status == "Completed":
            done_day = getdate(completed_on) if completed_on else getdate(t.get("modified"))
            if not (week_start <= done_day <= on_date):
                continue

        due = t.get("imp_deadline") or t.get("exp_end_date")
        due = getdate(due) if due else None
        active = status not in _SUMMARY_INACTIVE
        overdue = active and (status == "Overdue" or bool(due and due < on_date))

        user = t.get("custom_division_lead") or ""
        g = groups.setdefault(user, {
            "user": user,
            "name": full_names.get(user) or user or "Unassigned",
            "tasks": [], "today": [], "yesterday": [], "week": 0,
            "active": 0, "open": 0, "working": 0, "review": 0, "overdue": 0,
        })

        row = {
            "name": t.get("name"),
            "subject": (t.get("subject") or "").strip(),
            "project": t.get("project_name") or t.get("project") or "No Project",
            "status": "Overdue" if overdue else status,
            "priority": t.get("priority") or "Low",
            "due": formatdate(due, "d MMM") if due else "",
            "days_late": (on_date - due).days if (overdue and due) else 0,
            "overdue": overdue,
            "url": f"{base_url}/app/task/{t.get('name')}",
            "_due": due,
        }

        if not active:
            g["week"] += 1
            if done_day == on_date:
                g["today"].append(row)
            elif done_day == yesterday:
                g["yesterday"].append(row)
            continue

        g["tasks"].append(row)
        g["active"] += 1
        if overdue:
            g["overdue"] += 1
        if status == "Working":
            g["working"] += 1
        elif status == "Pending Review":
            g["review"] += 1
        else:
            g["open"] += 1

    employees = []
    for g in groups.values():
        g["tasks"].sort(key=lambda r: (
            0 if r["overdue"] else 1,
            _SUMMARY_PRIORITY_ORDER.get(r["priority"], 9),
            0 if r["status"] == "Working" else 1,
            str(r["_due"] or "9999"),
        ))
        g["done_today"] = len(g["today"])
        g["more"] = max(0, len(g["tasks"]) - DAILY_SUMMARY_MAX_ROWS)
        g["tasks"] = g["tasks"][:DAILY_SUMMARY_MAX_ROWS]
        g["more_url"] = (
            f"{base_url}/app/task?custom_division_lead="
            + (quote(g["user"]) if g["user"] else quote('["is","not set"]'))
            + "&status=" + quote('["not in",["Completed","Cancelled","Template"]]')
        )

        parts = []
        if g["done_today"]:
            parts.append(f"Completed {_plural(g['done_today'], 'task')} today.")
        else:
            parts.append("Nothing completed today.")
        if g["active"]:
            split = []
            if g["working"]:
                split.append(f"{g['working']} in progress")
            if g["review"]:
                split.append(f"{g['review']} pending review")
            if g["open"]:
                split.append(f"{g['open']} not started")
            parts.append(f"{_plural(g['active'], 'task')} still active ({', '.join(split)}).")
        else:
            parts.append("No active tasks.")
        if g["overdue"]:
            parts.append(f"{_plural(g['overdue'], 'task')} overdue.")
        g["summary"] = " ".join(parts)
        employees.append(g)

    # Named employees A-Z, the Unassigned bucket last
    employees.sort(key=lambda g: (g["user"] == "", g["name"].lower()))

    totals = {
        "active": sum(g["active"] for g in employees),
        "working": sum(g["working"] for g in employees),
        "review": sum(g["review"] for g in employees),
        "overdue": sum(g["overdue"] for g in employees),
        "today": sum(len(g["today"]) for g in employees),
        "yesterday": sum(len(g["yesterday"]) for g in employees),
        "week": sum(g["week"] for g in employees),
        "employees": len([g for g in employees if g["user"]]),
    }
    return {
        "report_date": formatdate(on_date, "EEEE, d MMMM yyyy"),
        "totals": totals,
        "employees": employees,
    }


def _get_task_activity(on_date):
    """Users with any task activity on on_date / the day before.

    Activity = created, edited or completed a task, changed its status,
    commented on a task, or wrote a Wall Post.
    Returns {"today": set(users), "yesterday": set(users)}.
    """
    from datetime import timedelta
    from frappe.utils import getdate

    on_date = getdate(on_date)
    yesterday = on_date - timedelta(days=1)
    start = f"{yesterday} 00:00:00"
    seen = {on_date: set(), yesterday: set()}

    def mark(rows, user_field, date_field):
        for r in rows:
            user, when = r.get(user_field), r.get(date_field)
            if user and when and getdate(when) in seen:
                seen[getdate(when)].add(user)

    mark(frappe.get_all("Task", filters={"creation": [">=", start]},
        fields=["owner", "creation"]), "owner", "creation")
    mark(frappe.get_all("Task", filters={"modified": [">=", start]},
        fields=["modified_by", "modified"]), "modified_by", "modified")
    mark(frappe.get_all("Task", filters={"completed_on": [">=", yesterday]},
        fields=["completed_by", "completed_on"]), "completed_by", "completed_on")
    mark(frappe.get_all("Version", filters={"ref_doctype": "Task", "creation": [">=", start]},
        fields=["owner", "creation"]), "owner", "creation")
    mark(frappe.get_all("Comment", filters={"reference_doctype": "Task", "creation": [">=", start]},
        fields=["owner", "creation"]), "owner", "creation")
    mark(frappe.get_all("Wall Post", filters={"posted_on": [">=", start]},
        fields=["user", "posted_on"]), "user", "posted_on")

    return {"today": seen[on_date], "yesterday": seen[yesterday]}


def send_daily_task_summary():
    """Send the daily task summary in the email body, one section per employee"""
    settings = frappe.get_single("Implementor Settings")

    recipient_users = [row.user for row in settings.get("recipient_for_daily_task_summary") or []]
    recipients = _get_recipients(recipient_users)
    if not recipients:
        frappe.log_error(title="daily summary", message="No recipients configured for daily task summary")
        return

    tasks = frappe.get_all(
        "Task",
        fields=[
            "name", "subject", "project", "project.project_name as project_name",
            "custom_division_lead", "status", "priority",
            "completed_on", "imp_deadline", "exp_end_date", "modified",
        ],
    )
    users = {t.get("custom_division_lead") for t in tasks if t.get("custom_division_lead")}
    full_names = {
        u.name: u.full_name
        for u in frappe.get_all("User", filters={"name": ["in", list(users)]}, fields=["name", "full_name"])
    } if users else {}

    context = _build_daily_summary(tasks, full_names, today(), get_url())

    activity = _get_task_activity(today())
    staff = [e for e in context["employees"] if e["user"]]
    context["not_reported_today"] = [
        e["name"] for e in staff if not e["today"] and e["user"] not in activity["today"]
    ]
    context["not_reported_yesterday"] = [
        e["name"] for e in staff if not e["yesterday"] and e["user"] not in activity["yesterday"]
    ]

    try:
        message = frappe.render_template("templates/emails/daily_task_summary.html", context)
        frappe.sendmail(
            recipients=recipients,
            subject=f"Daily Task Summary - {context['report_date']}",
            message=message,
        )
    except Exception:
        frappe.log_error(title="daily summary email failed", message=frappe.get_traceback())


def send_weekly_task_summary():
    """Send weekly task summary as a PDF attachment"""
    _send_summary("weekly", "recipient_for_weeklytask_summary", "weekly_summary_template")