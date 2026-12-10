"""Settings pages — same groups as the old Weststar One Settings home.
Each item: (id, title, description, fields or a page name). Field: (key, label, type, options/help)."""

T, TA, I, B, S, SEL, IMG = "text", "textarea", "int", "bool", "secret", "select", "image"


def H(title, help_text=""):
    """A section heading inside a settings page."""
    return ("#", title, "section", help_text)

SETTINGS = [
    ("general", "General", "Your company, numbers and hours", [
        ("company", "Company profile", "Name, address, phone, emails, hours", [H("Company"), ("company.name", "Company name", T), ("company.tagline", "Tagline", T), ("company.phone", "Phone", T), ("company.after_hours_phone", "After-hours phone", T), ("company.email", "Email", T),
            ("company.billing_email", "Billing email", T), ("company.noc_email", "NOC email", T), ("company.dispatch_email", "Dispatch email", T), H("Address & web"), ("company.address", "Address", TA), ("company.website", "Website", T),
            H("More"), ("company.hours", "Operating hours (shown to clients)", T), ("company.service_area", "Service area", T), ("company.license_number", "License number", T), ("app.timezone", "Time zone", T, "e.g. America/Denver"), ("email.signature", "Email signature", TA)]),
        ("legal", "Legal & terms", "Terms on invoices and quotes, portal terms and privacy, staff agreements and workplace notices", [
            H("Which state's law applies", "Clients in Texas get Texas law and courts; everyone else (including clients with no address) gets Arizona."),
            ("legal.az_county", "Arizona county for disputes", T), ("legal.tx_county", "Texas county for disputes", T),
            ("legal.dispute_days", "Days a client has to question a bill", I), ("legal.suspend_days", "Pause non-emergency service when this many days past due", I),
            H("Invoices & quotes", "Printed as a Terms & Conditions page on every invoice and quote. {late_policy}, {state}, {county} and the other words in braces fill in automatically."),
            ("legal.invoice_terms", "Invoice terms & conditions", TA), ("legal.quote_terms", "Quote terms & conditions", TA),
            H("Sign-in warnings", "Short notices on the sign-in screens and wherever clients write to you. Leave a box empty to use the standard wording; {company} fills in your company name."),
            ("legal.notices_on", "Show these warnings", B),
            ("legal.notice_staff", "Staff sign-in screen", TA), ("legal.notice_portal", "Client portal sign-in screen", TA),
            ("legal.notice_tickets", "Where clients open or reply to a service call (and on the “we got your request” email)", TA),
            H("Client agreements", "The Master Services Agreement the contract builder uses (Billing › Contracts › New agreement). Words in braces fill in from the contract. Changing it here affects new agreements only — signed ones keep the wording that was signed."),
            ("legal.offices", "Our offices, as agreements describe them (after “is one company, with …”)", T),
            ("legal.bill_increment", "Hourly work is billed in increments of (minutes)", I), ("legal.bill_minimum", "Minimum charge for onsite and after-hours work (e.g. one hour)", T),
            ("legal.project_hours", "A job is a project (quoted first) when it is estimated at more than (hours)", I),
            ("legal.cancel_email", "Cancellation requests go to this email", T), ("legal.transition_rate", "Hourly rate to help a client's new IT company move things over ($)", T),
            ("legal.post_cancel_rate", "Hourly rate for support after the cancellation date ($) — leave empty to use the normal hourly rate", T),
            ("legal.msa", "Master Services Agreement (MSA)", TA), ("legal.liability_months", "Liability cap: the fees paid in the last (months)", I),
            ("legal.wisp", "Information Security Agreement (WISP) — for CPAs and tax preparers", TA), ("legal.wisp_notice_hours", "WISP: hours to report a security event after we confirm it", I),
            ("legal.baa", "Business Associate Agreement (BAA) — for clients covered by HIPAA", TA), ("legal.baa_breach_days", "BAA: days to report a breach after we discover it", I),
            H("Client portal", "Clients tick “I agree” to the terms on their first sign-in, and again whenever you change them."),
            ("legal.portal_gate", "Ask clients to agree on their first portal sign-in", B),
            ("legal.portal_terms", "Client portal terms of use", TA), ("legal.privacy", "Privacy policy", TA),
            H("Staff", "Staff agree at sign-in. Changing a text (or the handbook link) asks everyone to agree again."),
            ("legal.staff_gate", "Ask staff to agree at sign-in", B), ("legal.staff_ack_months", "Repeat the confidentiality agreement every (months, 0 = only when changed)", I),
            ("legal.staff_confidentiality", "Confidentiality & acceptable use", TA),
            ("legal.handbook_url", "Employee handbook link (Google Drive, etc.)", T), ("legal.handbook_ack", "Handbook acknowledgment", TA),
            H("Workplace notices", "Used to show the right federal and state notices in My HR › Notices."),
            ("legal.employee_count", "Number of employees", I), ("legal.tx_workers_comp", "Texas: do you carry workers' compensation insurance?", SEL, ["yes", "no"]),
        ]),
        ("numbers", "Numbers & rates", "Ticket prefix, tax, hourly & mileage rates", [("numbers.ticket_prefix", "Ticket prefix (default T-)", T), ("numbers.ticket_padding", "Ticket number digits (0 = no padding)", I),
            ("numbers.invoice_prefix", "Invoice prefix (default INV-)", T), ("numbers.invoice_padding", "Invoice number digits", I),
            ("numbers.quote_prefix", "Quote prefix (default QT-)", T), ("numbers.quote_padding", "Quote number digits", I),
            ("numbers.contract_prefix", "Contract prefix (default CT-)", T), ("numbers.project_prefix", "Project prefix (default PRJ-)", T), ("billing.default_tax_rate", "Default tax rate %", T), ("billing.hourly_rate", "Default hourly rate", T), ("billing.mileage_rate", "Mileage rate per mile", T), ("billing.net_terms", "Default net terms (days)", I)]),
        ("hours", "Hours & switches", "Business hours and helpdesk switches", [("app.business_hours", "Business hours", T), ("tickets.auto_assign", "Auto-assign new tickets", B)]),
        ("branding", "Branding & logo", "Logo, app name and the sign-in page", [H("Logo"), ("brand.logo", "Logo", IMG, "PNG, JPG, WebP or SVG, up to 2 MB. A wide logo on a transparent background looks best. Shown on sign-in, in the menu and in the client portal."),
            H("Names & colour"), ("brand.color", "Brand colour for emails and documents (e.g. #0A4B85)", T), ("brand.app_name", "App name", T), ("brand.welcome", "Dashboard welcome", T),
            H("Sign-in page"), ("brand.login_heading", "Headline", T, "e.g. One vendor. One bill. One phone number."), ("brand.login_text", "Text under the headline", TA),
            ("brand.login_color", "Sign-in panel colour (e.g. #894d10)", T), ("brand.login_terms", "Terms people must agree to before signing in (leave blank for none)", TA)]),
        ("company_extras", "Company extras", "Social links, Google review link", [("company.review_link", "Google review link", T), ("company.social", "Social links", TA)]),
    ]),
    ("helpdesk", "Helpdesk", "How tickets come in, get routed and answered", [
        ("tickets", "Ticket settings", "Categories, work types, default priority, auto-close", [("tickets.categories", "Categories (one per line)", TA), ("tickets.work_types", "Work types (one per line)", TA), ("tickets.email_priority", "Priority for tickets that come in by email", SEL, ["Low", "Medium", "High", "Critical"]), ("tickets.auto_close_days", "Auto-close resolved tickets after (days)", I), ("tickets.auto_add_contacts", "Add unknown senders from a client's domain as contacts", B),
            ("tickets.signoff_breakfix_required", "Break/fix clients must sign off before a ticket can be closed", B, "The customer confirms the work is done, everything works, and they agree to the charges. Techs can override with a reason.")]),
        ("sla", "SLA targets", "Response and resolve times by priority", [("tickets.sla_critical_min", "Critical: respond within (minutes)", I), ("tickets.sla_high_min", "High: respond within (minutes)", I), ("tickets.sla_medium_min", "Medium: respond within (minutes)", I), ("tickets.sla_low_min", "Low: respond within (minutes)", I),
            ("tickets.resolve_critical_hours", "Critical: resolve within (hours)", I), ("tickets.resolve_high_hours", "High: resolve within (hours)", I), ("tickets.resolve_medium_hours", "Medium: resolve within (hours)", I), ("tickets.resolve_low_hours", "Low: resolve within (hours)", I)]),
        ("email_in", "Email to ticket", "Turn email to support@ into tickets (Google Workspace mailbox)", [H("Mailbox"), ("email.fetch_enabled", "Check the mailbox for new email every minute", B), ("email.imap_user", "Mailbox (e.g. support@weststarmsp.com)", T), ("email.imap_password", "App password for that mailbox", S, "Not needed when the Google mailbox is connected in Settings › Email sending"), ("email.imap_host", "IMAP server", T), ("email.imap_port", "IMAP port", I), ("email.imap_folder", "Folder", T), H("Alert senders", "Monitoring tools (backups, alerts…) send automatic mail; list them here so it still becomes tickets"), ("tickets.alert_senders", "Alert senders (one address or domain per line)", TA), H("Blocked senders", "Email from these never becomes a ticket — for junk, or an old vendor that keeps sending alerts"), ("tickets.blocked_senders", "Blocked senders (one address or domain per line, e.g. alerts@oldvendor.com or oldvendor.com)", TA)]),
        ("ticket_emails", "Ticket emails", "What clients get by email and the subject lines", [H("Alerts to your team", "Email the techs when a new ticket is waiting. Already-assigned tickets go only to that person. Each person can choose all, only theirs, or none in their Profile."),
            ("tickets.staff_alert", "Email the team when a new ticket comes in", B),
            ("tickets.staff_alert_which", "Which new tickets", SEL, ["client", "all"], "client = ones that came in from clients, email, the portal or monitoring (not ones a staff member typed in). all = every new ticket."),
            ("tickets.staff_alert_roles", "Send to these roles (comma-separated: admin, manager, help_desk, tech)", T),
            ("tickets.staff_alert_monitoring", "Include monitoring / backup alert tickets", B),
            ("tickets.staff_alert_to", "Also send to (e.g. a techs@ group, optional)", T),
            ("tickets.staff_alert_replies", "Email the assigned tech when the client replies (the whole team if nobody is assigned)", B),
            H("Emails to clients"), ("tickets.email_ack", "Email the client when a ticket is created (\"we got your request\")", B), ("tickets.email_on_close", "Email the client when a ticket is resolved or closed", B),
            ("tickets.email_new_subject", "Subject: new ticket", T, "{number} and {subject} are filled in. Keep {number} so replies find the ticket."), ("tickets.email_reply_subject", "Subject: our replies", T), ("tickets.email_closed_subject", "Subject: resolved", T), ("tickets.closed_footer", "Message added to the resolved email", TA)]),
        ("afterhours", "Office hours & after hours", "Help desk hours and the after-hours note in replies", [("helpdesk.open", "Opens (24-hour, e.g. 07:00)", T), ("helpdesk.close", "Closes (e.g. 16:30)", T), ("helpdesk.days", "Open days (e.g. Mon,Tue,Wed,Thu,Fri)", T), H("Due times", "How the respond-by and resolve-by times on tickets are worked out"), ("tickets.sla_business_hours", "Due times count office hours only (a 4-hour ticket at 4 PM Friday is due Monday morning)", B), ("tickets.sla_critical_247", "Critical tickets count around the clock", B), H("On every service call"), ("tickets.require_hours", "Require the client's business hours on every service call (portal and new-ticket form; email tickets use the hours saved on the client)", B), H("What clients see"), ("tickets.show_hours", "Show our office hours on the portal's new service call form and in the \"we got your request\" email", B), H("After hours"), ("tickets.afterhours_enabled", "Add the after-hours note to the \"we got your request\" email", B), ("tickets.afterhours_message", "After-hours note", TA)]),
        ("queues", "Helpdesk queues", "Level 1, Level 2, Billing, Dev, Bug Reports", "queues"),
        ("saved_replies", "Saved replies", "Reply templates", [("tickets.saved_replies", "Saved replies (separate with a line of ---)", TA)]),
        ("portal", "Customer portal", "What clients can see and do in the portal", [H("Access"), ("portal.enabled", "Portal is on", B), ("portal.welcome", "Welcome message on the portal home page", TA), ("portal.magic_links", "Allow \"Email me a sign-in link\"", B), ("portal.reopen_hours", "Clients can reopen a closed ticket for (hours)", I),
            H("What clients can see", "Service calls only is the safe default: clients sign in to open and follow service calls, and nothing about money or contracts is reachable from the portal."),
            ("portal.service_only", "Service calls only — hide everything below (invoices, quotes, contracts, policies, assets, help articles, messages)", B),
            ("portal.show_invoices", "Show invoices & AutoPay (normally off: clients pay from the invoice email link, no sign-in)", B), ("portal.show_billing", "Show quotes", B), ("portal.show_contracts", "Show contracts", B), ("portal.show_policies", "Show policies", B), ("portal.show_assets", "Show assets", B), ("portal.show_kb", "Show help articles", B), ("portal.show_messages", "Show secure messages", B)]),
    ]),
    ("comms", "Email & messaging", "Email, chat and phone connections", [
        ("email", "Email sending", "How Weststar One sends email to clients and staff", [H("Provider"), ("email.provider", "Provider", SEL, ["Google Workspace (Gmail API)", "Gmail / SMTP", "SMTP2GO (HTTPS)"]),
            H("Addresses"), ("email.from_address", "Send from", T), ("email.from_name", "From name (e.g. Weststar Helpdesk)", T), ("email.support_address", "Replies go to (also gets staff alerts)", T),
            H("Gmail / SMTP", "Only used when the provider is Gmail / SMTP"), ("email.smtp_host", "SMTP server", T), ("email.smtp_port", "SMTP port", I), ("email.smtp_user", "SMTP username (the mailbox, e.g. support@weststarmsp.com)", T), ("email.smtp_password", "SMTP password (Google: an app password)", S),
            H("SMTP2GO", "Only used when the provider is SMTP2GO"), ("email.smtp2go_api_key", "SMTP2GO API key", S)]),
        ("email_designs", "Email designs", "See every email clients get, with your logo and colour", "email_designs"),
        ("google_chat", "Google Chat", "Ticket alerts in Google Chat", [("chat.webhook_url", "Webhook URL", S), ("chat.notify_new_ticket", "Alert on new tickets from email", B), ("chat.notify_client_replies", "Alert when a client replies", B)]),
        ("phone", "Phone system", "Yeastar PBX, call sync and recordings", [("phone.yeastar_host", "Yeastar address", T), ("phone.yeastar_client_id", "Client ID", T), ("phone.yeastar_secret", "Client secret", S)]),
    ]),
    ("billing", "Billing & documents", "Invoices, quotes, contracts and getting paid", [
        ("invoice_defaults", "Invoice defaults", "Terms, notes, payment instructions, email subjects", [("billing.invoice_terms", "Terms & conditions (printed on every invoice)", TA, "{late_fee} and {grace_days} are filled in from Late fees."), ("billing.invoice_footer", "Invoice footer", TA), ("billing.invoice_note", "Default invoice note", TA),
            ("billing.payment_instructions", "Payment instructions", TA), ("billing.paid_message", "Paid message", T), ("billing.tax_label", "Tax label", T), ("billing.currency_symbol", "Currency symbol", T),
            ("billing.public_links", "Clients can open invoices (and pay), quotes (and approve) and contracts (and sign) from the email link without signing in", B),
            ("billing.invoice_email_subject", "Invoice email subject", T),
            H("Payment reminders", "Automatic emails to clients about unpaid invoices, each with the view-and-pay link. Sent between 8 AM and 6 PM, never twice, and never to clients on AutoPay. See them under Billing › Receivables."),
            ("billing.reminders_on", "Send automatic payment reminders", B), ("billing.remind_before_days", "Days before the due date (e.g. 3; blank = none)", T),
            ("billing.remind_on_due", "On the due date", B), ("billing.remind_after_days", "Days after the due date (comma-separated, e.g. 7, 14, 30)", T),
            ("billing.reminder_note", "Extra line added to every reminder (optional)", TA),
            H("Ready to bill", "Billing › Ready to bill turns unbilled ticket time, mileage and sign-off parts into draft invoices."),
            ("billing.labor_taxable", "Charge tax on labor", SEL, ["no", "yes"]),
            H("Renewals", "Heads-up emails for renewals, domains and SSL certificates, and the price on renewal quotes."),
            ("renewals.notice_days", "Heads-up this many days ahead", I), ("renewals.notify_to", "Send heads-ups to (blank = support address)", T),
            ("renewals.markup_pct", "Renewal quote markup % over cost", T),
            ("billing.afterhours_rate", "After-hours hourly rate", T), ("billing.afterhours_minimum", "After-hours minimum charge", T)]),
        ("late_fees", "Late fees", "Late fee amount, grace period and notice", [("billing.late_fee_enabled", "Charge late fees automatically", B, "Checked every few hours. The fee is added to the invoice as a line, the client is emailed and a note goes on their account."), ("billing.late_fee_type", "Late fee type", SEL, ["flat", "percent"]), ("billing.late_fee_flat", "Flat fee", T), ("billing.late_fee_pct", "Percent per month", T),
            ("billing.late_fee_grace_days", "Charge once an invoice is more than", I), ("billing.late_fee_repeat", "Add another fee every 30 days while it stays unpaid", B),
            ("billing.late_notice", "Late notice (printed in red on overdue invoices)", TA, "{late_fee} and {grace_days} are filled in with the amounts above.")]),
        ("quote_defaults", "Quote defaults", "Terms, disclaimer, acceptance text", [("billing.quote_terms", "Quote terms", TA), ("billing.quote_disclaimer", "Disclaimer", TA), ("billing.quote_acceptance_text", "Acceptance text", TA), ("billing.quote_footer", "Quote footer", T),
            ("billing.quote_valid_days", "Quotes are good for (days)", I), ("billing.quote_deposit_pct", "Deposit %", I), ("billing.quote_deposit_invoice", "When a quote with a deposit is accepted, create the deposit invoice and show the client a Pay deposit button", B), ("billing.quote_email_subject", "Quote email subject", T)]),
        ("contract_defaults", "Contract defaults", "Standard terms and legal clauses", [("billing.contract_terms", "Default terms", TA), ("billing.contract_services", "Extra services for the contract builder — one per line: the name, a colon, then what the client is told (e.g. Printer support: Support of your printers and copiers, including drivers and scan-to-email)", TA), ("billing.contract_months", "Default length (months)", I), ("billing.contract_auto_renew", "Renew automatically", B),
            ("billing.contract_notice_days", "Cancellation notice (days)", I), ("billing.contract_early_term_pct", "Early termination fee %", I), ("billing.contract_state", "Governing state", T), ("billing.contract_county", "Court county", T),
            ("billing.contract_indemnification", "Indemnification", TA), ("billing.contract_insurance", "Insurance", TA), ("billing.contract_nonsolicitation", "Non-solicitation", TA), ("billing.contract_email_subject", "Contract email subject", T), ("billing.policy_review_months", "Review policies every (months)", I)]),
        ("payments", "Payments & AutoPay", "Stripe card / ACH payments and AutoPay", [H("Stripe"), ("stripe.publishable_key", "Stripe publishable key", T), ("stripe.secret_key", "Stripe secret key", S), ("stripe.webhook_secret", "Stripe webhook signing secret (whsec_…)", S),
            H("AutoPay"), ("autopay.enabled", "AutoPay is on", B), ("autopay.timing", "Charge AutoPay invoices", SEL, ["immediate", "due_date"]),
            ("autopay.retry_days", "If a charge fails, try again after (days)", I), ("autopay.max_attempts", "Stop after this many tries", I)]),
    ]),
    ("people", "People & access", "Who can sign in and what they can do", [
        ("users", "Staff users", "Accounts, roles, H/R access, password and 2FA resets", "users"),
        ("portal_groups", "Portal groups", "What each kind of client portal user can see", "portal_groups"),
        ("signin", "Sign-in & 2FA", "Google Workspace sign-in, two-factor rules, session timeout", [("google.client_id", "Google OAuth client ID", T), ("google.client_secret", "Google OAuth client secret", S), ("google.domains", "Allowed Google Workspace domains (comma-separated, e.g. weststarmsp.com, dsotv.com)", T), ("google.counts_as_2fa", "Google sign-in counts as two-factor (turn on 2-Step Verification enforcement in Google Admin)", SEL, ["yes", "no"]), ("security.password_login", "Password sign-in (once Google is set up)", SEL, ["everyone", "admins"], "admins = only admins can still use a password, as a backup if Google is down"), ("security.require_mfa", "Require two-factor sign-in for", SEL, ["privileged", "everyone", "nobody"], "privileged = admins, managers and anyone with H/R access (recommended)"), ("security.idle_minutes", "Sign out after idle (minutes)", I), ("tech.stay_days", "Tech app on phones: stay signed in for (days, 0–30)", I, "Phones that open /tech/ skip the idle sign-out for this many days so techs aren't signing in all day. 0 = same as the website.")]),
    ]),
    ("integrations", "Integrations & automation", "Other apps, AI and scheduled jobs", [
        ("integrations", "All integrations", "Every connected app at a glance: status, last sync, test and sync buttons", "integrations"),
        ("msp360", "MSP360 backups", "Backup health per client, tickets for failed plans", [H("Connection", "API login and password from MSP360 › Settings › General › API credentials (not your portal sign-in)"),
            ("msp360.enabled", "Sync MSP360 every 15 minutes", B), ("msp360.login", "API login", T), ("msp360.password", "API password", S), ("msp360.base_url", "API address", T),
            H("Tickets for failed backups"), ("msp360.ticket_on_failure", "Open a ticket when a backup plan fails", B), ("msp360.ticket_priority", "Ticket priority", SEL, ["Critical", "High", "Medium", "Low"]),
            ("msp360.queue", "Put the ticket in", T), ("msp360.overdue_hours", "Treat an overdue plan as failed after", I),
            ("msp360.auto_resolve", "Resolve the ticket automatically when the backup succeeds again", B)]),
        ("ai", "AI assistant", "Ticket triage, summaries, reply drafts and automatic first responses", [H("Connection"), ("ai.provider", "Provider", SEL, ["none", "gemini", "anthropic", "openai", "ollama"]), ("ai.model", "Model (e.g. gemini-2.5-flash)", T), ("ai.api_key", "API key", S), ("ai.base_url", "Server address (Ollama or OpenAI-compatible only)", T),
            H("On tickets"), ("ai.triage", "Suggest category, priority and queue on new tickets", B), ("ai.summary", "Summarize button", B), ("ai.suggest", "Draft reply button", B),
            H("Automatic first response", "Emails new email and portal tickets a helpful first reply with things to try"), ("ai.first_response", "Send an automatic first response", B), ("ai.first_response_when", "When", SEL, ["always", "after_hours"]), ("ai.first_response_skip", "Never for tickets mentioning", T)]),
        ("staffshield", "StaffShield training", "Security training: connection, price per trainee, sync", "staffshield"),
        ("jobs", "Scheduled jobs", "Background jobs and when they last ran", "jobs"),
        ("backups", "Backups", "Back up now, nightly backups, download and restore", "backups"),
        ("gdrive", "Google Drive backup", "Keep a copy of every signed contract in your Google Drive", [("drive.contracts_enabled", "Save a copy of every signed contract to Google Drive", B),
            ("drive.folder", "Folder name in Drive (each client gets their own folder inside it)", T)]),
        ("offsite", "Backup schedule & off-site copy", "Nightly time, how long to keep them, and Wasabi / S3", [("backup.nightly", "Back up automatically every night", B), ("backup.hour", "Nightly backup hour (0–23, office time)", I), ("backup.keep_days", "Keep backups for (days)", I), H("Off-site copy", "Every backup is also copied here when filled in. Wasabi endpoint e.g. s3.us-west-1.wasabisys.com."), ("backup.s3_endpoint", "Endpoint", T), ("backup.s3_region", "Region", T), ("backup.s3_bucket", "Bucket", T), ("backup.s3_prefix", "Folder", T), ("backup.s3_key", "Access key", S), ("backup.s3_secret", "Secret key", S)]),
    ]),
    ("system", "Security & system", "Keep the app safe, backed up and up to date", [
        ("my_security", "My sign-in & 2FA", "Your password, two-factor and active sessions", "my_security"),
        ("audit", "Audit log", "Who changed what", "audit"),
        ("security_log", "Security log", "Sign-in attempts and lockouts", "security_log"),
        ("support", "System support", "Database size, storage, versions, crashes and clean-up — only for people given access", "support"),
        ("health", "Speed & server health", "Why things are slow: server load, memory, database speed and slow pages", "health"),
        ("import", "Import from old Weststar One", "How to bring tickets and data across", "import"),
    ]),
]


# Shown (and used) when a setting has never been saved.
DEFAULTS = {
    "legal.az_county": "Maricopa", "legal.tx_county": "El Paso", "legal.dispute_days": "10", "legal.suspend_days": "30",
    "legal.notices_on": "true", "legal.staff_gate": "true", "legal.portal_gate": "true", "legal.staff_ack_months": "12", "legal.tx_workers_comp": "yes",
    "billing.public_links": "true", "billing.reminders_on": "false", "billing.remind_before_days": "3", "billing.remind_on_due": "true", "billing.remind_after_days": "7, 14, 30", "billing.labor_taxable": "no", "renewals.notice_days": "30", "backup.nightly": "true", "backup.hour": "2", "backup.keep_days": "14", "renewals.markup_pct": "0", "billing.quote_deposit_invoice": "true",
    "portal.enabled": "true", "portal.service_only": "true", "portal.magic_links": "true", "portal.reopen_hours": "48", "portal.show_billing": "true", "portal.show_invoices": "false", "portal.show_contracts": "true",
    "portal.show_policies": "true", "portal.show_assets": "true", "portal.show_kb": "true", "portal.show_messages": "true",
    "tickets.email_ack": "true", "tickets.staff_alert": "true", "legal.liability_months": "12", "legal.wisp_notice_hours": "72", "legal.bill_increment": "15", "legal.bill_minimum": "one hour", "legal.project_hours": "4", "legal.cancel_email": "chervey@weststarmsp.com", "legal.transition_rate": "175", "legal.offices": "its corporate office in El Paso, Texas and a local office in Phoenix, Arizona", "legal.baa_breach_days": "10", "tickets.sla_business_hours": "true", "tickets.sla_critical_247": "true", "tickets.show_hours": "true", "tickets.require_hours": "true", "tickets.staff_alert_replies": "true", "tickets.staff_alert_which": "client", "tickets.staff_alert_roles": "admin, manager, help_desk, tech", "tickets.staff_alert_monitoring": "true", "tickets.email_on_close": "true", "tickets.auto_add_contacts": "true", "tickets.email_priority": "Medium",
    "chat.notify_new_ticket": "true", "chat.notify_client_replies": "true", "email.imap_host": "imap.gmail.com", "email.imap_port": "993",
    "email.imap_folder": "INBOX", "drive.contracts_enabled": "true", "drive.folder": "Weststar ONE - Signed contracts", "email.smtp_host": "smtp.gmail.com", "email.smtp_port": "587", "email.fetch_enabled": "false",
    "email.provider": "Gmail / SMTP", "autopay.enabled": "true", "autopay.timing": "immediate", "autopay.retry_days": "3", "autopay.max_attempts": "4",
    "tickets.email_new_subject": "[{number}] {subject}", "billing.late_fee_repeat": "true", "tickets.signoff_breakfix_required": "true", "ai.triage": "true", "ai.suggest": "true", "ai.summary": "true", "ai.first_response": "false",
    "ai.first_response_when": "always", "google.counts_as_2fa": "yes", "security.idle_minutes": "30", "tech.stay_days": "7", "security.password_login": "everyone",
    "security.require_mfa": "privileged", "tickets.auto_close_days": "7", "billing.late_fee_type": "flat", "brand.app_name": "Weststar ONE", "msp360.base_url": "https://api.mspbackups.com", "msp360.ticket_on_failure": "true", "msp360.auto_resolve": "true", "msp360.ticket_priority": "High", "msp360.overdue_hours": "36", "ai.first_response_skip": "security, outage, critical", "tickets.email_reply_subject": "Re: [{number}] {subject}", "tickets.email_closed_subject": "[{number}] Resolved: {subject}",
}


def all_pages():
    for gid, gtitle, gdesc, items in SETTINGS:
        for item in items:
            yield gid, gtitle, item


def find(page_id):
    for _gid, gtitle, item in all_pages():
        if item[0] == page_id:
            return gtitle, item
    return None, None


def field_specs(item):
    out = []
    for f in item[3]:
        key, label, typ = f[0], f[1], f[2]
        if typ == "section":
            out.append({"key": "", "label": label, "type": "section", "options": None, "help": f[3] if len(f) > 3 else ""})
            continue
        options = f[3] if len(f) > 3 and isinstance(f[3], list) else None
        help_text = f[4] if len(f) > 4 else (f[3] if len(f) > 3 and isinstance(f[3], str) else "")
        out.append({"key": key, "label": label, "type": typ, "options": options, "help": help_text})
    return out


ALL_FIELDS = {f["key"]: f for _g, _t, item in all_pages() if isinstance(item[3], list) for f in field_specs(item) if f["type"] != "section"}

# How each page looks on the Settings home tile grid (same icons and colours as the old Weststar One).
GROUP_ICONS = {"general": "bi-sliders", "helpdesk": "bi-headset", "comms": "bi-envelope-paper", "billing": "bi-receipt",
               "people": "bi-people", "integrations": "bi-plug", "system": "bi-shield-lock"}
TILE_LOOK = {
    "company": ("bi-building", "#d97706"), "legal": ("bi-bank2", "#475569"), "numbers": ("bi-123", "#059669"), "hours": ("bi-clock", "#2563eb"),
    "branding": ("bi-brush", "#db2777"), "company_extras": ("bi-megaphone", "#ea580c"),
    "tickets": ("bi-ticket-detailed", "#6366f1"), "sla": ("bi-stopwatch", "#dc2626"), "email_in": ("bi-inbox", "#0891b2"),
    "ticket_emails": ("bi-envelope-check", "#2563eb"), "afterhours": ("bi-moon-stars", "#4f46e5"), "queues": ("bi-diagram-3", "#2c5cc5"),
    "saved_replies": ("bi-chat-left-quote", "#0d9488"), "portal": ("bi-globe", "#0891b2"),
    "email": ("bi-envelope-paper", "#2563eb"), "email_designs": ("bi-envelope-heart", "#c25f76"), "google_chat": ("bi-chat-square-text", "#1a73e8"),
    "phone": ("bi-telephone", "#0067c5"),
    "invoice_defaults": ("bi-receipt-cutoff", "#ea580c"), "late_fees": ("bi-hourglass-split", "#dc2626"), "quote_defaults": ("bi-file-earmark-text", "#0891b2"),
    "contract_defaults": ("bi-file-earmark-richtext", "#7c3aed"), "payments": ("bi-credit-card", "#059669"),
    "users": ("bi-people", "#16a34a"), "portal_groups": ("bi-people-fill", "#0d9488"), "signin": ("bi-key", "#7c3aed"),
    "integrations": ("bi-plug", "#9333ea"), "msp360": ("bi-cloud-check", "#0e7490"), "staffshield": ("bi-mortarboard", "#2457d6"),
    "ai": ("bi-stars", "#9333ea"), "jobs": ("bi-clock-history", "#0d9488"), "offsite": ("bi-cloud-download", "#059669"),
    "my_security": ("bi-shield-lock", "#dc2626"), "audit": ("bi-journal-text", "#6b7280"), "security_log": ("bi-shield-exclamation", "#b91c1c"), "health": ("bi-speedometer2", "#0891b2"), "backups": ("bi-cloud-arrow-up", "#0d9488"), "support": ("bi-tools", "#7c3aed"),
    "import": ("bi-truck", "#0f766e"),
}


def _legal_defaults():
    from .legal_texts import DOCS
    for k, (_t, text, _w) in DOCS.items():
        DEFAULTS.setdefault(f"legal.{k}", text)


_legal_defaults()
