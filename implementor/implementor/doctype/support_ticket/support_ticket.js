// Copyright (c) 2026, ERPGulf.com and contributors
// For license information, please see license.txt

frappe.ui.form.on("Support Ticket", {
	setup(frm) {
		// Raised By: only the client users of this ticket's customer
		frm.set_query("raised_by", () => ({
			query: "implementor.implementor.doctype.support_ticket.support_ticket.client_user_query",
			filters: { customer: frm.doc.customer },
		}));
	},

	customer(frm) {
		// customer is fetched from the project; drop a Raised By that belonged to the old customer
		if (frm.doc.raised_by) frm.set_value("raised_by", null);
	},

	raised_by(frm) {
		if (!frm.doc.customer && frm.doc.raised_by) {
			frm.set_value("raised_by", null);
			frappe.msgprint(__("Pick the project first."));
		}
	},
});
