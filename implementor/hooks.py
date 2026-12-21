app_name = "implementor"
app_title = "Implementor"
app_publisher = "ERPGulf.com"
app_description = "Implementor"
app_email = "support@erpgulf.com"
app_license = "mit"

# fixtures = []
# fixtures = [
#     "Role",
#     {"dt": "Custom Field", "filters": [["dt", "in", ["Project", "Task", "ToDo", "User", "Customer", "Employee","Notification Log"]]]},
#     {"dt": "Report", "filters": [["module", "=", "Implementor"]]},

# ]
fixtures = [
    {"dt": "Custom Field", "filters": [["module", "=", "Implementor"]]},
    {"dt": "Property Setter", "filters": [["module", "=", "Implementor"]]},
    {"dt": "Report", "filters": [["module", "=", "Implementor"]]},
    {"dt": "Workflow", "filters": [["name", "in", ["Project Delivery Workflow", "Task Status Workflow"]]]},
]

permission_query_conditions = {
	    "Task": "implementor.implementor.auth.get_task_permission_query_conditions",
		"ToDo": "implementor.implementor.auth.get_todo_permission_query_conditions",

}
has_permission = {
    "Task": "implementor.implementor.auth.has_task_permission",
    "ToDo": "implementor.implementor.auth.has_todo_permission",
}
# Apps
# ------------------

# required_apps = []

# Each item in the list will be shown as an app in the apps page
# add_to_apps_screen = [
# 	{
# 		"name": "implementor",
# 		"logo": "/assets/implementor/logo.png",
# 		"title": "Implementor",
# 		"route": "/implementor",
# 		"has_permission": "implementor.api.permission.has_app_permission"
# 	}
# ]

# Includes in <head>
# ------------------

# include js, css files in header of desk.html
# app_include_css = "/assets/implementor/css/implementor.css"
# app_include_js = "/assets/implementor/js/implementor.js"

# include js, css files in header of web template
# web_include_css = "/assets/implementor/css/implementor.css"
# web_include_js = "/assets/implementor/js/implementor.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "implementor/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
# doctype_js = {"doctype" : "public/js/doctype.js"}
# doctype_list_js = {"doctype" : "public/js/doctype_list.js"}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Svg Icons
# ------------------
# include app icons in desk
# app_include_icons = "implementor/public/icons.svg"

# Home Pages
# ----------

# application home page (will override Website Settings)
# home_page = "login"

# website user home page (by Role)
# role_home_page = {
# 	"Role": "home_page"
# }

# Generators
# ----------

# automatically create page for each record of this doctype
# website_generators = ["Web Page"]

# automatically load and sync documents of this doctype from downstream apps
# importable_doctypes = [doctype_1]

# Jinja
# ----------

# add methods and filters to jinja environment
# jinja = {
# 	"methods": "implementor.utils.jinja_methods",
# 	"filters": "implementor.utils.jinja_filters"
# }

# Installation
# ------------

# before_install = "implementor.install.before_install"
# after_install = "implementor.install.after_install"

# Uninstallation
# ------------

# before_uninstall = "implementor.uninstall.before_uninstall"
# after_uninstall = "implementor.uninstall.after_uninstall"

# Integration Setup
# ------------------
# To set up dependencies/integrations with other apps
# Name of the app being installed is passed as an argument

# before_app_install = "implementor.utils.before_app_install"
# after_app_install = "implementor.utils.after_app_install"

# Integration Cleanup
# -------------------
# To clean up dependencies/integrations with other apps
# Name of the app being uninstalled is passed as an argument

# before_app_uninstall = "implementor.utils.before_app_uninstall"
# after_app_uninstall = "implementor.utils.after_app_uninstall"

# Build
# ------------------
# To hook into the build process

# after_build = "implementor.build.after_build"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "implementor.notifications.get_notification_config"

# Permissions
# -----------
# Permissions evaluated in scripted ways

# permission_query_conditions = {
# 	"Event": "frappe.desk.doctype.event.event.get_permission_query_conditions",
# }
#
# has_permission = {
# 	"Event": "frappe.desk.doctype.event.event.has_permission",
# }

# Document Events
# ---------------
# Hook on document methods and events
doc_events = {
    "Task": {
        "validate": "implementor.api.validate",
        "on_update": "implementor.ticket_tasks.on_task_update",
    },
    "ToDo": {
        "validate": [
            "implementor.api.validate",
            "implementor.client_api.validate_todo",
        ],
        "on_update": [
            "implementor.client_notifications.on_todo_update",
            "implementor.ticket_tasks.on_todo_update",
        ],
        "after_insert": "implementor.ticket_tasks.on_todo_insert",
    },
    "Project": {
        "before_save": [
            "implementor.amc.create_amc_milestone",
            "implementor.client_api.stamp_milestone_completion",
        ],
        "on_update": "implementor.client_notifications.on_project_update",
    },
    "Employee": {
        "on_update": "implementor.client_api.sync_employee_token",
    },
    "Support Ticket": {
        "on_update": [
            "implementor.client_notifications.on_ticket_update",
            "implementor.ticket_tasks.on_ticket_update",
        ],
    },
    "Comment": {
        "after_insert": "implementor.client_notifications.on_comment_insert",
    },
    "Training Session": {
        "on_update": "implementor.client_notifications.on_training_update",
    },
}
# doc_events = {
# 	"Employee": {
#         "on_update": "implementor.implementor.auth.pycreate_qr_code",
#         "on_trash": "implementor.implementor.auth.delete_qr_code_file"

#     },
# 	# "*": {
# 	# 	"on_update": "method",
# 	# 	"on_cancel": "method",
# 	# 	"on_trash": "method"
# 	# }
# }

# doc_events = {
# 	# "ToDo": {
# 	# 	"after_insert": "implementor.rollup.on_todo",
# 	# 	"on_update": "implementor.rollup.on_todo",
# 	# 	"on_trash": "implementor.rollup.on_todo",
# 	# },
# 	# "Task": {
# 	# 	"on_update": "implementor.rollup.on_task",
# 	# },
# 	"Employee": {
#         "on_update": "implementor.implementor.auth.create_qr_code",
#         "on_trash": "implementor.implementor.auth.delete_qr_code_file"

#     },
# }
# scheduler_events = {
#     "cron": {
#         "*/15 * * * *": [
#             "implementor.implementor.auth.send_daily_task_summary",
#             "implementor.implementor.auth.send_weekly_task_summary",
#         ],
#     }
# }
scheduler_events = {
    "cron": {
        "0 22 * * *": [
            "implementor.implementor.auth.send_daily_task_summary"
        ],
        "0 22 * * 0": [
            "implementor.implementor.auth.send_weekly_task_summary"
        ],
        "*/10 * * * *": [
            "implementor.client_api.refresh_oci_backups"
        ],
        "*/5 * * * *": ["implementor.client_api.check_server_status"],
        "0 8 * * *": ["implementor.client_notifications.daily_reminders"],
    }
}

# Testing
# -------

# before_tests = "implementor.install.before_tests"

# Extend DocType Class
# ------------------------------
#
# Specify custom mixins to extend the standard doctype controller.
# extend_doctype_class = {
# 	"Task": "implementor.custom.task.CustomTaskMixin"
# }

# Overriding Methods
# ------------------------------
#
# override_whitelisted_methods = {
# 	"frappe.desk.doctype.event.event.get_events": "implementor.event.get_events"
# }
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
# 	"Task": "implementor.task.get_dashboard_data"
# }

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

# ignore_links_on_delete = ["Communication", "ToDo"]

# Request Events
# ----------------
# before_request = ["implementor.utils.before_request"]
# after_request = ["implementor.utils.after_request"]

# Job Events
# ----------
# before_job = ["implementor.utils.before_job"]
# after_job = ["implementor.utils.after_job"]

# User Data Protection
# --------------------

# user_data_fields = [
# 	{
# 		"doctype": "{doctype_1}",
# 		"filter_by": "{filter_by}",
# 		"redact_fields": ["{field_1}", "{field_2}"],
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_2}",
# 		"filter_by": "{filter_by}",
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_3}",
# 		"strict": False,
# 	},
# 	{
# 		"doctype": "{doctype_4}"
# 	}
# ]

# Authentication and authorization
# --------------------------------

# auth_hooks = [
# 	"implementor.auth.validate"
# ]

# Automatically update python controller files with type annotations for this app.
# export_python_type_annotations = True

# default_log_clearing_doctypes = {
# 	"Logging DocType Name": 30  # days to retain logs
# }

# Translation
# ------------
# List of apps whose translatable strings should be excluded from this app's translations.
# ignore_translatable_strings_from = []

