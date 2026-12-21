"""Turn a Support Ticket into a Task when staff assign the ticket to someone, and keep the two in step.

Assigning in Desk ("Assign To" on the ticket) inserts a ToDo pointing at the ticket; the ticket
itself is not saved, so the hook sits on ToDo after_insert. The first assignment creates the Task
(assignee = custom_division_lead, the board's "assigned to") and links it back through
Support Ticket.converted_task and Task.imp_source_ticket. Later assignments leave the Task alone.

After that:
- Ticket -> Task: when the coordinator changes subject, description, priority, module, SLA or Raised By on the
  ticket, the same field is updated on the Task. Closing the ticket completes the Task.
- Task -> Ticket: when the developer completes the Task, the ticket moves to Resolved (the client
  gets the ticket_resolved push).
Only fields that changed on the ticket are copied, so the developer's own edits to other Task
fields are kept.
"""

import frappe
from frappe.utils import escape_html, getdate

# Support Ticket.priority -> Task.priority
_PRIORITY = {"Emergency": "Urgent", "Urgent": "High", "Normal": "Medium", "Low": "Low"}
_OPEN_TICKET = ("New", "Triaged", "In Progress", "Waiting on Client")
_DONE_TASK = ("Completed", "Cancelled")


def _task_subject(t):
    return (t.subject or "")[:140]


def _task_description(t):
    return escape_html(t.description or "").replace("\n", "<br>")


def on_todo_insert(doc, method=None):
    """ToDo after_insert: create the Task for a Support Ticket on its first assignment."""
    if doc.reference_type != "Support Ticket" or not doc.reference_name or not doc.allocated_to:
        return
    if doc.status != "Open":
        return
    create_task_from_ticket(doc.reference_name, doc.allocated_to, doc.assigned_by or frappe.session.user)


def create_task_from_ticket(ticket, assignee, assigned_by=None):
    """Create the Task for `ticket` and link it. Returns the Task name, or None if one already exists."""
    t = frappe.get_doc("Support Ticket", ticket)
    if t.converted_task and frappe.db.exists("Task", t.converted_task):
        return None

    task = frappe.get_doc({
        "doctype": "Task",
        "subject": _task_subject(t),
        "project": t.project,
        "description": _task_description(t),
        "priority": _PRIORITY.get(t.priority, "Medium"),
        "imp_urgency": t.priority or "Normal",
        "imp_module": t.module,
        "imp_source_ticket": t.name,
        "custom_division_lead": assignee,
        # whoever raised the ticket; the staff member who assigned it when nobody is set
        "custom_assigned_by": t.raised_by or (assigned_by if assigned_by and assigned_by != "Guest" else None),
        "exp_end_date": getdate(t.sla_due) if t.sla_due else None,
        "imp_deadline": getdate(t.sla_due) if t.sla_due else None,
    })
    task.insert(ignore_permissions=True)

    t.converted_task = task.name
    if t.status in ("New", "Triaged"):
        t.status = "In Progress"  # on_ticket_update tells the client
    t.save(ignore_permissions=True)
    return task.name


def on_ticket_update(doc, method=None):
    """Support Ticket on_update: copy the coordinator's changes to the linked Task."""
    if frappe.flags.in_ticket_task_sync or not doc.converted_task:
        return
    before = doc.get_doc_before_save()
    if not before or before.converted_task != doc.converted_task:
        return  # just linked by create_task_from_ticket; the Task is already up to date
    if not frappe.db.exists("Task", doc.converted_task):
        return

    changed = lambda f: before.get(f) != doc.get(f)  # noqa: E731
    updates = {}
    if changed("subject"):
        updates["subject"] = _task_subject(doc)
    if changed("description"):
        updates["description"] = _task_description(doc)
    if changed("priority"):
        updates["priority"] = _PRIORITY.get(doc.priority, "Medium")
        updates["imp_urgency"] = doc.priority or "Normal"
    if changed("module"):
        updates["imp_module"] = doc.module
    if changed("sla_due"):
        due = getdate(doc.sla_due) if doc.sla_due else None
        updates["exp_end_date"] = due
        updates["imp_deadline"] = due
    if changed("raised_by") and doc.raised_by:
        updates["custom_assigned_by"] = doc.raised_by
    if changed("project") and doc.project:
        updates["project"] = doc.project

    task = frappe.get_doc("Task", doc.converted_task)
    if changed("status") and doc.status == "Closed" and task.status not in _DONE_TASK:
        updates["status"] = "Completed"
    if not updates:
        return

    task.update(updates)
    frappe.flags.in_ticket_task_sync = True
    try:
        task.save(ignore_permissions=True)
    finally:
        frappe.flags.in_ticket_task_sync = False


def on_task_update(doc, method=None):
    """Task on_update: resolve the source ticket when the developer completes the Task."""
    if frappe.flags.in_ticket_task_sync or not doc.get("imp_source_ticket"):
        return
    if doc.status != "Completed" or not doc.has_value_changed("status"):
        return
    ticket = frappe.get_doc("Support Ticket", doc.imp_source_ticket)
    if ticket.converted_task != doc.name or ticket.status not in _OPEN_TICKET:
        return
    ticket.status = "Resolved"  # client_notifications.on_ticket_update sends ticket_resolved
    frappe.flags.in_ticket_task_sync = True
    try:
        ticket.save(ignore_permissions=True)
    finally:
        frappe.flags.in_ticket_task_sync = False
