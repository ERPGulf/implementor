"""Turn a Support Ticket into a Task when staff assign the ticket to someone, and keep the two in step.

Assigning in Desk ("Assign To" on the ticket) inserts a ToDo pointing at the ticket; the ticket
itself is not saved, so the hook sits on ToDo after_insert. The first assignment creates the Task
(assignee = custom_division_lead, the board's "assigned to") and links it back through
Support Ticket.converted_task and Task.imp_source_ticket. Later assignments don't create another
Task; if the lead has been removed from the ticket, the Task moves to the person still assigned.

After that:
- Ticket -> Task: when the coordinator changes subject, description, priority, module, SLA or Raised By on the
  ticket, the same field is updated on the Task. Closing the ticket completes the Task; reopening a
  Resolved ticket reopens a Completed Task (status Working).
- Task -> Ticket: when the developer completes the Task, the ticket moves to Resolved (the client
  gets the ticket_resolved push).
Only fields that changed on the ticket are copied, so the developer's own edits to other Task
fields are kept.
"""

import frappe
from frappe import _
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
    """ToDo after_insert: create the Task for a Support Ticket on its first assignment; on a later
    assignment, hand the Task to the new person if the current lead is no longer assigned."""
    if doc.reference_type != "Support Ticket" or not doc.reference_name or not doc.allocated_to:
        return
    if doc.status != "Open":
        return
    if not create_task_from_ticket(doc.reference_name, doc.allocated_to, doc.assigned_by or frappe.session.user):
        sync_task_lead(doc.reference_name, preferred=doc.allocated_to)


def on_todo_update(doc, method=None):
    """ToDo on_update: when someone is removed from a ticket (ToDo cancelled) and they were the Task's
    lead, hand the Task to another person still assigned to the ticket."""
    if doc.reference_type != "Support Ticket" or not doc.reference_name:
        return
    if doc.status == "Cancelled" and doc.has_value_changed("status"):
        sync_task_lead(doc.reference_name)


def sync_task_lead(ticket, preferred=None):
    """Keep Task.custom_division_lead on someone with an open assignment on the ticket.
    Nothing changes while the current lead is still assigned, or when nobody is assigned at all."""
    task_name = frappe.db.get_value("Support Ticket", ticket, "converted_task")
    if not task_name or not frappe.db.exists("Task", task_name):
        return
    assigned = frappe.get_all(
        "ToDo",
        filters={"reference_type": "Support Ticket", "reference_name": ticket, "status": "Open"},
        pluck="allocated_to",
        order_by="creation desc",
    )
    lead = frappe.db.get_value("Task", task_name, "custom_division_lead")
    if not assigned or lead in assigned:
        return
    task = frappe.get_doc("Task", task_name)
    task.custom_division_lead = preferred if preferred in assigned else assigned[0]
    frappe.flags.in_ticket_task_sync = True
    try:
        task.save(ignore_permissions=True)
    finally:
        frappe.flags.in_ticket_task_sync = False


def create_task_from_ticket(ticket, assignee, assigned_by=None):
    """Create the Task for `ticket` and link it. Returns the Task name, or None if one already exists."""
    t = frappe.get_doc("Support Ticket", ticket)
    if t.converted_task and frappe.db.exists("Task", t.converted_task):
        return None

    if t.project:
        closed, title = frappe.db.get_value("Project", t.project, ["custom_close_project", "project_name"]) or (0, None)
        if closed:
            frappe.throw(
                _("Project {0} is closed. Reopen it before assigning this ticket.").format(
                    frappe.bold(title or t.project)
                ),
                title=_("Project closed"),
            )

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
    elif (
        changed("status") and before.status == "Resolved" and doc.status in _OPEN_TICKET
        and task.status == "Completed"
    ):
        # ticket reopened (e.g. the fix didn't work): reopen the Task; completing it again resolves the ticket
        updates["status"] = "Working"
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
