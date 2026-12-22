# Copyright (c) 2026, ERPGulf.com and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class SupportTicket(Document):
	def validate(self):
		self.set_customer_from_project()
		self.validate_raised_by()

	def set_customer_from_project(self):
		"""The ticket always belongs to its project's customer, so it can't land under the wrong company."""
		if not self.project:
			return
		customer = frappe.db.get_value("Project", self.project, "customer")
		if customer:
			self.customer = customer
		elif self.is_new() or self.has_value_changed("project"):
			frappe.throw(_("Project {0} has no customer set.").format(self.project))

	def validate_raised_by(self):
		"""A client user picked as Raised By must belong to the ticket's customer.
		Staff users are left alone (older tickets, staff testing the app)."""
		if not self.raised_by or not (self.is_new() or self.has_value_changed("raised_by") or self.has_value_changed("customer")):
			return
		from implementor.client_notifications import has_client_role
		from implementor.client_api import _customers_for_user

		if has_client_role(self.raised_by) and self.customer not in _customers_for_user(self.raised_by):
			frappe.throw(
				_("{0} is not a client user of {1}.").format(frappe.bold(self.raised_by), frappe.bold(self.customer))
			)


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def client_user_query(doctype, txt, searchfield, start, page_len, filters):
	"""Raised By dropdown: client users (Client Admin / Client User) linked to the customer through Contact."""
	from implementor.client_notifications import _client_users
	frappe.has_permission("Support Ticket", "read")
	customer = (filters or {}).get("customer")
	if not customer:
		return []
	users = _client_users(customer)
	if not users:
		return []
	return frappe.get_all(
		"User",
		filters={"name": ["in", users], "enabled": 1},
		or_filters={"name": ["like", f"%{txt}%"], "full_name": ["like", f"%{txt}%"]} if txt else None,
		fields=["name", "full_name"],
		order_by="full_name asc",
		limit_start=start,
		limit_page_length=page_len,
		as_list=True,
	)
