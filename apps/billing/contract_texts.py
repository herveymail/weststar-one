"""Standard wording for client agreements: the Master Services Agreement (MSA) and the Managed Services schedule.

Same simple format as the other legal texts: "## " heading, "- " bullet, blank line = new paragraph, {placeholders}
filled in when the agreement is built. The MSA wording can be changed in Settings › Legal & terms; the service
descriptions below are picked per contract in the contract builder.

These are starting drafts for your business, not legal advice — have an attorney review them before relying on them.
"""

MSA = """## Master Services Agreement
This Master Services Agreement (the "Agreement") is between {company} ("{company_short}", "we", "us") and {client} ("Client", "you"). It takes effect on {effective_date} (the "Effective Date") and sets the terms for all services we provide to you.{entities_line}

## 1. How this Agreement works
- This Agreement contains the general terms. The specific services, prices and term are described in one or more service schedules, statements of work, or accepted quotes (each a "Schedule").
- Each Schedule becomes part of this Agreement when both parties sign or accept it. If a Schedule and this Agreement disagree, the Schedule controls for the services it covers, but only where it says it is changing this Agreement.
- Work you ask for that is not covered by a Schedule is billed at the hourly rates in your Schedule. If you have no Schedule with hourly rates, it is billed at our standard rates in effect at the time, which we will tell you before we start.

## 2. Our services
- We will perform the services in a professional and workmanlike manner, using people with the skills the work requires.
- We may use subcontractors and third-party tools to deliver the services. We remain responsible for work performed by our subcontractors.
- Response and resolution times in a Schedule are targets, not guarantees, unless the Schedule says otherwise.

## 3. Your responsibilities
- Give us timely access to your premises, systems, staff and information as reasonably needed to do the work.
- Name a primary contact who can make decisions and approve work and charges for you.
- Keep your systems in a supportable state: hardware under warranty or reasonably current, operating systems and software supported by their makers, and properly licensed.
- Follow reasonable security recommendations we make. If you decline a recommendation, you accept the risk that results from that choice, and we are not responsible for problems the recommendation would have prevented.
- Tell us promptly about any suspected security incident, and about changes to your staff, locations or systems that affect the services.
- Do not send us passwords, payment card numbers, health records or other sensitive personal information by email or in service requests. Use the secure method we give you.

## 4. How to ask for service
- Every service request must come to us in one of three ways: (1) by calling our help desk{help_phone}; (2) by email to {support_email}; or (3) by opening a service ticket in the {portal_name} help desk system.
- We do not take service requests by text message. You agree that you and your staff will not text or call our technicians' cell phones for service. A request made that way is not a service request: it is not tracked, and no response time applies to it.
- Do not put usernames, passwords, or any personal, financial or health information (including personally identifiable information and information protected by HIPAA) in a ticket, an email or an attachment. We are not responsible for information sent to us in a way this section prohibits, or for the consequences of a client not following this section.
- For emergencies outside support hours, such as a server being down, call our after-hours number{after_hours_phone}. There is a charge for using this number: calls to it are billed at our after-hours rates unless a Schedule says otherwise.
- When you call the help desk we try to fix the problem before the call ends. Sometimes we will need to call you back to finish the work.
- Level 1 tickets are routine issues that do not stop your business from operating. We try to fix them by the end of the business day they come in, and we have up to 24 hours to fix any Level 1 ticket that does not affect your ability to do business.

## 5. Fees and payment
- You will pay the fees shown in each Schedule and on our invoices. Recurring fees are billed in advance; hourly work, projects, hardware and software are billed as delivered or as quoted.
- Hourly work is billed in {bill_increment}-minute increments. Onsite visits and after-hours work have a minimum charge of {bill_minimum}. Travel time to your site is billed at the hourly rate unless a Schedule includes a trip charge in its place.
- Invoices are due {net_terms_text}. {late_policy}
- If an account is referred for collection, you agree to pay the reasonable costs of collecting it, including collection agency fees, court costs and reasonable attorneys' fees, to the extent allowed by law.
- Tell us in writing (email {billing_email}) about any billing question within {dispute_days} days of the invoice date. Any part of an invoice that is not in question remains due on time.
- We may pause non-emergency services on an account that is more than {suspend_days} days past due, after giving you notice. Fees continue to accrue during a suspension.
- Prices do not include sales or other taxes unless shown. You are responsible for taxes on what you buy, other than taxes on our income.
- We may change recurring fees at the start of any renewal term by giving you at least 30 days' written notice, and during a term if your number of users, devices or locations changes or a vendor raises the price of a product we resell to you.

## 6. Term and ending this Agreement
- This Agreement starts on the Effective Date and continues until every Schedule has ended and either party ends this Agreement with {notice_days} days' written notice.
- Each Schedule has its own term and renewal, stated in that Schedule.
- If either party believes the other has breached this Agreement or a Schedule, it must tell the other in writing by certified mail, return receipt requested, saying what the breach is. The other party then has 30 days from the day it receives the notice to fix it. This applies to you and to {company} in the same way.
- A party may end this Agreement or a Schedule for breach, or bring a claim over it, only after giving that notice and only if the breach has not been fixed within the 30 days.
- {company_entities_cap} may stop all services and cancel this Agreement and every Schedule immediately, by written notice, if you or your staff are abusive, threatening or harassing toward our people; if you are unwilling to resolve problems we have identified in your systems; or if you do not follow {company}'s policies, including the rules in Section 4. Fees for services provided up to that date remain due.
- If you cancel a Schedule before the end of its term, you owe the remaining contract amount: every recurring fee for the rest of the term then running (the initial term or a renewal term), plus any one-time fees not yet paid. It is due in one payment on the cancellation date. The same applies if we end a Schedule because of your breach.
- The remaining contract amount is not owed only where you end the Schedule because we materially breached it and did not fix the breach within the time allowed above.
- Ending this Agreement does not cancel amounts already owed.

## 7. Cancelling at your request, and moving to another provider
- We do not accept a cancellation by phone. To cancel, send an email to {cancel_email} with a letter on your company letterhead that gives your account number and the date you want service to end. Cancelling does not remove what you owe: the notice period and the remaining contract amount under Section 6 still apply.
- {company_entities_or_cap} will start processing your request the same business day we receive it, and we will keep providing service up to the cancellation date.
- We will release to you all passwords for the equipment and accounts you own. We will also remove our monitoring and management software and our own access, and give you a copy of the records we keep about your environment.
- If we manage your backups, ask us before the cancellation date and we will give you a copy of your backed-up data in a standard format. Backups we hold are deleted 30 days after the cancellation date.
- If your new IT company needs our help moving things over, that work is billed at {transition_rate} per hour.
- If your new IT company is not ready to take over by the cancellation date and you ask us to keep supporting you, you agree to pay {post_cancel_rate} for any IT support we provide after that date. That work is billed as off-contract work.
- We cannot call your new IT company and speak for you. You need to be on the call with us as a three-way call.
- Software, licenses and security tools that we provide as part of our services stop on the cancellation date unless you arrange to take them over with the vendor.

## 8. Third-party products and services
- Hardware, software and cloud services made by others are provided under the maker's own terms and warranty. We pass those through to you and will help you use them, but we do not add to them.
- You authorize us to act as your agent in dealing with your vendors for the services, and to accept routine license terms and updates on your behalf where needed to keep your systems working.
- We are not responsible for outages, defects, price changes or the discontinuation of third-party products and services.

## 9. Security, backups and data
- Our role is to secure your systems and to give you feedback on ways to protect yourself. You agree to follow {company}'s cybersecurity policy and recommendations.
- You will hold {company} harmless from a claim arising out of a data breach, hacking or other security incident to the extent it was caused by any of the following:
- (a) misuse of your systems by you, your staff or anyone you gave access to, such as opening a harmful link or attachment, sharing a password, or installing software we did not approve;
- (b) a security fix, upgrade or change that we recommended in writing and that you declined, delayed or did not allow us to carry out; or
- (c) not following {company}'s cybersecurity policy or recommendations.
- This protection does not cover our own work. {company} remains responsible for doing the services properly, and the paragraph above does not apply to the extent an incident was caused by our mistake or by our not doing what this Agreement requires.
- No security measure can prevent every attack. We do not guarantee that your systems will be free of viruses, ransomware, intrusion, data loss or downtime. We are not liable for a security incident that happens even though we did what this Agreement requires.
- Unless a Schedule includes a managed backup service, you are responsible for backing up your data. Where we do manage backups, we monitor them and act on failures, but we cannot guarantee that every file can be restored.
- Responding to and recovering from a security incident, a disaster, or a problem caused by something outside the covered services is not included in recurring fees and is billed at the hourly rates in your Schedule, or at our standard rates if your Schedule has none.
- Your data remains yours. We access it only as needed to provide the services.
- If you are a tax, accounting or other financial firm covered by the FTC Safeguards Rule, the parties will sign a separate Information Security Agreement that covers your clients' information.
- If you are subject to HIPAA or similar rules and we may have access to protected information, the parties will sign a separate Business Associate Agreement. Meeting the regulatory requirements that apply to your business remains your responsibility.

## 10. Confidentiality
- Each party will keep the other's non-public business, technical and financial information confidential, use it only to perform this Agreement, and protect it with at least reasonable care.
- This does not apply to information that is public, was already known, is independently developed, or must be disclosed by law (after notice to the other party where allowed).
- These duties continue for three years after this Agreement ends. For trade secrets, passwords and access credentials, and the personal or financial information of your clients, staff or patients, they continue for as long as we hold or can reach the information.

## 11. Ownership
- You own your data and the systems and licenses you pay for.
- The accounts, domain names and systems you pay for are yours. Your primary contact may ask us at any time for administrator access to them, and we will give it.
- We own our tools, scripts, methods, documentation templates and know-how, including improvements made while serving you. You may use the documentation we prepare about your environment for your own internal purposes.

## 12. Our people
- During this Agreement and for 12 months after it ends, neither party will hire or solicit for hire an employee of the other who was involved in the services, without the other's written consent. General job postings not aimed at those employees are not a breach.
- If a party breaches this section, it will pay the other an amount equal to 50% of the employee's first-year compensation as a reasonable estimate of the cost of replacing that person, not as a penalty.

## 13. Warranty disclaimer
EXCEPT AS STATED IN THIS AGREEMENT, {company_upper} MAKES NO OTHER WARRANTIES, EXPRESS OR IMPLIED, INCLUDING ANY IMPLIED WARRANTY OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE OR NON-INFRINGEMENT. WE DO NOT WARRANT THAT THE SERVICES OR YOUR SYSTEMS WILL BE UNINTERRUPTED, ERROR-FREE OR COMPLETELY SECURE.

## 14. Limitation of liability
- TO THE EXTENT ALLOWED BY LAW, NEITHER PARTY IS LIABLE TO THE OTHER FOR INDIRECT, INCIDENTAL, SPECIAL, PUNITIVE OR CONSEQUENTIAL DAMAGES, OR FOR LOST PROFITS, LOST REVENUE, LOST OR CORRUPTED DATA, OR BUSINESS INTERRUPTION, EVEN IF TOLD THEY WERE POSSIBLE.
- TO THE EXTENT ALLOWED BY LAW, {company_upper}'S TOTAL LIABILITY ARISING OUT OF THIS AGREEMENT WILL NOT EXCEED THE FEES YOU PAID US FOR THE SERVICES THAT GAVE RISE TO THE CLAIM IN THE {liability_months} MONTHS BEFORE THE EVENT THAT CAUSED IT.
- These limits do not apply to your obligation to pay fees, to a party's breach of its confidentiality duties, or to damages caused by a party's willful misconduct.
- Any claim must be brought within one year after the party knew, or reasonably should have known, of the facts behind it.

## 15. Indemnification
- You will defend and indemnify us against third-party claims arising from your data, your unlicensed or illegal use of software or systems, or your violation of law.
- We will defend and indemnify you against third-party claims that our own work product infringes that party's intellectual property rights.
- The party seeking protection must give prompt notice of the claim, allow the other to control the defense, and cooperate reasonably.

## 16. Insurance
Each party will carry insurance appropriate to its business. We carry commercial general liability and technology errors and omissions coverage and will provide a certificate on request. We recommend that you carry cyber liability insurance; this Agreement is not a substitute for it.

## 17. Events outside our control
Neither party is responsible for a delay or failure caused by events beyond its reasonable control, such as natural disasters, power or internet outages, failures of third-party services, cyberattacks on third parties, labor disputes, or government action. This does not excuse payment for services already delivered.

## 18. Independent contractor
We are an independent contractor. Nothing in this Agreement creates a partnership, joint venture or employment relationship between the parties.

## 19. Notices
Notices under this Agreement must be in writing and sent by email to the other party's primary business contact, with a copy by mail for a notice of termination. A notice of breach must be sent by certified mail, return receipt requested, as Section 6 requires: to us at the address below, and to you at your address on this Agreement. Our address for notices is {company_address}; email {support_email}. A notice to cancel goes to the address in Section 7.

## 20. Governing law and disputes
- This Agreement is governed by the laws of the State of {state}, without regard to its conflict-of-law rules.
- The parties will first try in good faith to resolve any dispute by talking between people with authority to settle it.
- Any lawsuit will be brought in the state or federal courts located in {county} County, {state}, and each party consents to those courts. The prevailing party in a lawsuit to enforce this Agreement is entitled to its reasonable attorneys' fees and costs.

## 21. General
- This Agreement, together with its Schedules, is the entire agreement between the parties about its subject and replaces earlier discussions and proposals.
- Changes must be in writing and accepted by both parties. Our routine notices of price changes under Section 5 take effect as stated there.
- Neither party may assign this Agreement without the other's consent, except to a successor to its business.
- If part of this Agreement is found unenforceable, the rest stays in effect. Not enforcing a right is not a waiver of it.
- Sections that by their nature should continue after this Agreement ends (including fees owed, confidentiality, ownership, limits of liability and governing law) do continue.

## 22. Electronic signatures
The parties agree that this Agreement and its Schedules may be signed electronically, that a typed name entered on our signing page is that person's signature, and that an electronic copy is an original. The person signing for each party confirms they have authority to bind that party.
"""

# The Managed Services schedule. {services}, {pricing}, {support}, {exclusions} are built from what was picked in the builder.
MSP_SCHEDULE = """## Managed Services Schedule
This Schedule is between {company} and {client} and describes the managed IT services we will provide. {msa_line}

## 1. Term
- Start date: {start_text}.
- Initial term: {term_text}.
- Renewal: {renewal_text}
- To stop a renewal, either party gives written notice at least {notice_days} days before the current term ends.
{increase_line}

## 2. What is covered
{covered_intro}

{services}

## 3. Support hours and response targets
{support}

## 4. Fees
{pricing}

## 5. What is not covered
The following are outside the monthly fee and, when you ask for them, are quoted or billed at the rates in Section 4:

{exclusions}

## 6. Changes in your environment
- We review the number of users, devices and locations regularly. When they change, the monthly fee changes with them from the next invoice, at the unit prices in Section 4.
- Bringing a new user, computer or location onto the service may carry a one-time setup charge, which we will quote first.
- If your backups need more storage than the amount in Section 4, we will tell you and quote the extra storage before adding it.
- Minimum standards: every covered system runs an operating system and software still supported by its maker, is properly licensed, is under 7 years old or under warranty, has our security and management tools installed, and is backed up. Networks have a business-grade firewall and a working internet connection.
- Systems that do not meet the minimum standards are supported on a best-effort basis, and work on them may be billed hourly, until they are brought up to standard. We will tell you which systems these are.

## 7. Ending this Schedule
- Either party may end this Schedule as described in the Agreement.
- {early_line}
- When this Schedule ends we will carry out the transition steps in the Agreement.
"""

# key: (short name, what the client is told). Order is the order they print in.
SERVICES = [
    ("help_desk", "Help desk", "{unlimited}emote help desk support for covered users during support hours, by phone, email and the client portal."),
    ("onsite", "Onsite support", "Onsite visits to your covered locations when a problem cannot be fixed remotely."),
    ("monitoring", "Monitoring and patching", "24/7 monitoring of covered computers and servers, with operating system and common application updates applied on a regular schedule."),
    ("security", "Endpoint security", "Managed antivirus / endpoint protection on covered computers and servers, with alerts reviewed and acted on."),
    ("backup", "Managed backup", "Backup of the servers counted in Section 4 and the data on them, up to the storage amount in Section 4, monitored daily, with failed backups investigated and test restores performed periodically."),
    ("email_admin", "Microsoft 365 / Google Workspace administration", "Adding, changing and removing user accounts, mailboxes, licenses, groups and security settings in your tenant."),
    ("network", "Network management", "Management of your firewall, switches and Wi-Fi: configuration, firmware updates and troubleshooting."),
    ("vendor", "Vendor management", "We deal with your internet, phone, printer and line-of-business software vendors on your behalf for support issues."),
    ("users", "User onboarding and offboarding", "Setting up new staff and securely removing access for staff who leave, on request from your authorized contact."),
    ("training", "Security awareness training", "Online security awareness training and simulated phishing tests for your staff, with results reported to you."),
    ("documentation", "Documentation and inventory", "An up-to-date record of your network, devices, accounts and licenses, available to you on request."),
    ("reviews", "Technology reviews", "A regular review meeting covering the health of your systems, recurring issues, upcoming renewals and budget planning."),
    ("after_hours", "After-hours emergency support", "Emergency support outside support hours for issues that stop your business from operating."),
    ("backup_server", "Backup server", "A backup server (onsite, cloud or both) that we provide and manage for the servers counted in Section 4, with copies kept offsite, daily monitoring and periodic test restores."),
    ("cyber", "Cybersecurity", "Layered security for your network and accounts: managed firewall protection, web and DNS filtering, multi-factor sign-in, security alert review and regular vulnerability checks, with recommendations reported to you."),
    ("email_security", "Email security", "Spam, phishing and malware filtering for your mailboxes, with quarantine review and help with suspicious messages."),
    ("voip", "VoIP phone system", "A hosted phone system: phones, numbers, call routing, voicemail and auto-attendant, with changes and support included. Phone service depends on your internet connection and power, and you must keep the address for each phone current for 911 calls."),
    ("alarm", "Alarm system", "Installation, programming and support of your alarm system, including user codes and schedule changes. Alarm monitoring and dispatch are provided by the monitoring company; an alarm system reduces risk but cannot prevent every loss."),
    ("cameras", "Security cameras", "Installation and support of your camera system and recorder, including remote viewing, user access and firmware updates."),
    ("internet", "Internet and connectivity", "Management of your internet service and backup connection: we work with the provider on outages and changes and monitor the connection."),
    ("website", "Website and domain hosting", "Hosting of your website, domain names and DNS, with renewals tracked and routine updates applied."),
]
SERVICE_DEFAULTS = ["help_desk", "monitoring", "security", "email_admin", "network", "vendor", "users", "documentation"]

EXCLUSIONS = [
    "Hardware, software, licenses, subscriptions and cloud services (quoted separately).",
    "Projects: work that adds or replaces systems, such as new servers, office moves, migrations, new locations, major upgrades and new system roll-outs, or any single job we estimate at more than {project_hours} hours. Projects are quoted before we start.",
    "Response to and recovery from security incidents, ransomware, data breaches and disasters.",
    "Work on equipment or software that is out of warranty, no longer supported by its maker, or not licensed.",
    "Problems caused by changes made by anyone other than us, by misuse, or by events outside our control.",
    "Home networks and personally owned devices, unless listed in this Schedule.",
    "Software development, website work, and training on line-of-business applications.",
    "Compliance audits, assessments and legal or regulatory advice.",
]

# The hourly (break/fix) schedule: no monthly fee, work is done on request and billed by the hour.
HOURLY_SCHEDULE = """## Break/Fix Services Schedule
This Schedule is between {company} and {client} and describes break/fix IT services: work we do when you ask for it, billed by the hour. {msa_line}

## 1. How it works
- There is no monthly fee and no minimum commitment. You ask for help when you need it, and we bill for the time and materials used.
- We do not monitor, patch, back up or secure your systems under this Schedule. Those are managed services and are available under a separate schedule.
- We schedule hourly work as our calendar allows. Clients with a managed services agreement are served first.

## 2. Rates
{pricing}

## 3. Support hours and response targets
{support}

## 4. Approving the work
- For anything beyond a simple fix we will tell you what we expect it to take before we start, and get your go-ahead if it grows.
- When the work is finished we ask your contact to confirm it is complete and to acknowledge the time and charges. That confirmation is our record that the work was accepted.
- Hardware, software and licenses are quoted separately and ordered once you approve the quote.

## 5. What you are responsible for
- Keeping current backups of your data. We are not responsible for data lost on systems we were not engaged to back up.
- Keeping your systems licensed, under warranty and supported by their makers.
- Deciding whether to follow our recommendations. If you decline one, you accept the risk that results.

## 6. Term
- This Schedule starts on {start_text} and continues until either party ends it with {notice_days} days' written notice.
- We may change our hourly rates with 30 days' written notice.
- Ending this Schedule does not cancel charges for work already done.
"""

# Business Associate Agreement, following the elements in 45 CFR 164.504(e) and the HHS sample provisions.
BAA = """## Business Associate Agreement
This Business Associate Agreement (the "BAA") is between {client} ("Covered Entity") and {company} ("Business Associate"). It takes effect on {effective_date} and applies whenever Business Associate creates, receives, maintains or transmits protected health information for Covered Entity while providing IT services (the "Services").

## 1. Definitions
- "HIPAA Rules" means the Privacy, Security, Breach Notification and Enforcement Rules at 45 CFR Parts 160 and 164, as amended.
- "Protected Health Information" or "PHI" has the meaning given in 45 CFR 160.103, limited to the information Business Associate handles for Covered Entity.
- Other terms used here that are defined in the HIPAA Rules have the meanings given there.

## 2. What Business Associate may do with PHI
- Business Associate may use and disclose PHI only as needed to provide the Services, as required by law, and as this BAA permits. Its access to PHI is incidental to maintaining and supporting Covered Entity's systems.
- Business Associate will limit its use, disclosure and requests for PHI to the minimum necessary for the task.
- Business Associate may use PHI for its own proper management and administration and to carry out its legal responsibilities, and may disclose PHI for those purposes if the disclosure is required by law, or if the recipient gives reasonable assurances that it will keep the PHI confidential, use it only for the purpose it was disclosed, and report any breach of confidentiality to Business Associate.
- Business Associate will not use or disclose PHI in a way that would violate Subpart E of 45 CFR Part 164 if done by Covered Entity, except as allowed in the paragraph above.

## 3. Business Associate's obligations
- Not use or disclose PHI other than as permitted by this BAA or as required by law.
- Use appropriate safeguards, and comply with Subpart C of 45 CFR Part 164 for electronic PHI, to prevent use or disclosure not provided for by this BAA.
- Report to Covered Entity any use or disclosure of PHI not provided for by this BAA of which it becomes aware, including any breach of unsecured PHI as required by 45 CFR 164.410, and any security incident. A breach will be reported without unreasonable delay and no later than {breach_days} days after Business Associate discovers it, with the information Covered Entity needs for its own notices to the extent Business Associate has it.
- Unsuccessful attempts, such as pings, port scans and blocked log-in attempts that do not result in access to PHI, are reported by this notice and need no further report.
- Ensure, in line with 45 CFR 164.502(e)(1)(ii) and 164.308(b)(2), that any subcontractor that creates, receives, maintains or transmits PHI for Business Associate agrees to the same restrictions and conditions that apply to Business Associate.
- Make PHI in a designated record set available to Covered Entity as needed for Covered Entity to meet its obligations under 45 CFR 164.524, within 15 days of a request, to the extent Business Associate holds it.
- Make amendments to PHI in a designated record set as directed by Covered Entity under 45 CFR 164.526, to the extent Business Associate holds it.
- Keep and make available the information needed for Covered Entity to give an accounting of disclosures under 45 CFR 164.528.
- To the extent Business Associate carries out an obligation of Covered Entity under Subpart E of 45 CFR Part 164, comply with the requirements that apply to Covered Entity in doing so.
- Make its internal practices, books and records relating to PHI available to the Secretary of Health and Human Services for determining compliance with the HIPAA Rules.

## 4. Covered Entity's obligations
- Tell Business Associate of any limitation in its notice of privacy practices, any change in or revocation of an individual's permission, and any restriction it has agreed to, where these affect Business Associate's use or disclosure of PHI.
- Not ask Business Associate to use or disclose PHI in a way that would not be permitted under the HIPAA Rules if done by Covered Entity.
- Give Business Associate only the access to PHI that the Services require, and not send PHI to Business Associate by email, in service requests or in screenshots.
- Remain responsible for its own compliance with the HIPAA Rules, including its risk analysis, policies, workforce training and the security settings it chooses for its systems.

## 5. Term and termination
- This BAA stays in effect for as long as Business Associate provides the Services, and ends when the Services end or when it is terminated under this section.
- Covered Entity may terminate this BAA, and the Services that involve PHI, if Business Associate materially violates it and does not cure the violation within 30 days after written notice.
- When this BAA ends, Business Associate will return or destroy the PHI it still holds, where that is feasible, and keep no copies. Where return or destruction is not feasible (for example, PHI in backups kept for a retention period), Business Associate will continue to protect that PHI under this BAA and limit its use to the purposes that make return or destruction infeasible, for as long as it holds it.
- The obligations in this section continue after this BAA ends.

## 6. General
- If the parties have a services agreement, this BAA is part of it. Where this BAA and that agreement disagree about PHI, this BAA controls. The limits of liability in that agreement apply to this BAA to the extent the law allows.
- A reference in this BAA to a section of the HIPAA Rules means the section as in effect or as amended.
- The parties will amend this BAA as needed for both to comply with the HIPAA Rules and other applicable law.
- Any ambiguity in this BAA will be read in the way that permits compliance with the HIPAA Rules.
- Nothing in this BAA gives rights to anyone other than the parties.
- This BAA is governed by federal law and, where federal law does not apply, by the laws of the State of {state}.
- The parties agree that this BAA may be signed electronically and that a typed name entered on the signing page is that person's signature.
"""


def all_services() -> list[tuple[str, str, str]]:
    """The built-in services plus the ones added in Settings › Contract defaults (one per line, "Name: what the client is told")."""
    import re

    from apps.core.models import Setting
    out = list(SERVICES)
    seen = {k for k, _n, _d in out}
    for ln in (Setting.get("billing.contract_services", "") or "").splitlines():
        name, _, desc = ln.strip().lstrip("-").strip().partition(":")
        name, desc = name.strip()[:80], desc.strip()
        key = "x_" + re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")[:40]
        if name and key not in seen:
            out.append((key, name, desc or f"{name}, as agreed with you."))
            seen.add(key)
    return out


# One job, done once: a fixed price or hourly, with no ongoing service.
ONE_TIME = """## One-Time Support Agreement
This Agreement is between {company} and {client} for the one-time work described below.{msa_line}

## 1. The work
{work}

## 2. Price
{pricing}

## 3. What is and is not included
- Only the work in Section 1 is included. Anything else you ask for is quoted first or billed at our hourly rate.
- This is not a managed services agreement. We do not monitor, patch, back up or secure your systems under it, and we take on no ongoing responsibility for them.
- Hardware, software and licenses are not included unless they are listed in Section 1 or 2.

## 4. What we need from you
- Access to the people, systems and locations needed to do the work, at the times we agree.
- A current backup of your data before we start. We are not responsible for data lost on systems we were not engaged to back up.
- Systems that are licensed and supported by their makers.

## 5. Finishing the work
- When the work is done we ask your contact to confirm it is complete. That confirmation is our record that the work was accepted.
- If the same problem comes back within {warranty_days} days because of our workmanship, we fix it at no charge. This does not cover new problems, changes made by others, or failed hardware or software.

## 6. Payment
- Invoices are due {net_terms_text}.
- {late_policy}

## 7. Limits
- Our total liability for this work is limited to the amount you paid us for it.
- Neither party is liable for lost profits, lost data or other indirect losses.{limits_msa}

## 8. Ending
- This Agreement starts on {start_text} and ends when the work is finished and paid for.
- Either party may cancel before the work starts. If you cancel after it starts, the remaining contract amount is due: the full fixed price in Section 2, or for hourly work the time and materials used up to the day you cancel.
- This Agreement is governed by the laws of the State of {state}. Any dispute will be heard in {county} County, {state}.
"""

# Mutual non-disclosure agreement with a client or a prospect.
NDA = """## Mutual Non-Disclosure Agreement
This Agreement is between {company} and {client}, effective {effective_date}. Each party may share confidential information with the other for this purpose: {purpose} (the "Purpose").

## 1. What is confidential
- "Confidential Information" is any non-public information one party (the "Discloser") shares with the other (the "Recipient") in any form, that is marked confidential or that a reasonable person would understand to be confidential.
- It includes business plans, prices, client and vendor lists, financial information, network designs, system configurations, security details, passwords and access credentials, and the personal information of staff, clients and patients.

## 2. What is not confidential
- Information that is or becomes public through no fault of the Recipient.
- Information the Recipient already knew, or receives lawfully from someone else, without a duty to keep it secret.
- Information the Recipient develops on its own without using the Discloser's information.

## 3. How it must be handled
- The Recipient will use Confidential Information only for the Purpose.
- The Recipient will share it only with its own employees and contractors who need it for the Purpose and who are bound to keep it secret, and is responsible for what they do with it.
- The Recipient will protect it with at least the care it uses for its own confidential information, and never less than reasonable care.
- The Recipient will tell the Discloser promptly if it learns the information was lost, exposed or misused.

## 4. If the law requires disclosure
- If a court or government agency orders the Recipient to disclose Confidential Information, the Recipient will tell the Discloser first where the law allows, and will disclose only what is required.

## 5. Returning it
- When the Discloser asks, or when the Purpose ends, the Recipient will return or destroy the Confidential Information and confirm in writing that it has done so. Copies kept in routine backups or required by law may be kept, and stay protected by this Agreement.

## 6. No other rights
- Each party keeps ownership of its own information. This Agreement gives no license and does not require either party to buy, sell or continue any business with the other.

## 7. How long this lasts
- The duties in this Agreement last {nda_years} from the effective date.
- For trade secrets, passwords and access credentials, and personal or patient information, the duties last for as long as the information stays confidential.

## 8. If it is broken
- Money alone may not make up for a breach. The Discloser may ask a court for an order to stop a breach or threatened breach, on top of any other remedy.

## 9. General
- This Agreement is governed by the laws of the State of {state}. Any dispute will be heard in {county} County, {state}.
- This is the whole agreement on this subject. Changes must be in writing and signed by both parties.
- If part of this Agreement cannot be enforced, the rest stays in effect.
- Electronic signatures count as originals.
"""

# Agreement with an outside technician or subcontractor: confidentiality and no taking our clients.
CONTRACTOR = """## Independent Contractor Agreement
This Agreement is between {company} (the "Company") and {client} (the "Contractor"), effective {effective_date}.{entities_line}

## 1. The work
- The Contractor provides IT services for the Company and for the Company's clients, as the Company assigns from time to time.
{work}
- The Contractor does the work to a professional standard and follows the Company's security rules and each client's site rules.

## 2. Pay
{pricing}
- The Contractor pays its own taxes, insurance, tools, vehicle and business costs. The Company does not withhold taxes or provide benefits.

## 3. Independent contractor
- The Contractor is an independent contractor, not an employee, partner or agent of the Company, and decides how and when the assigned work is done.
- The Contractor may not sign for the Company, make promises on its behalf, or bill the Company's clients directly.

## 4. Who a Company Client is
- A "Company Client" is any person or business that the Company provided services to, or gave a written quote to, in the 12 months before this Agreement ends, and that the Contractor did work for, dealt with, or learned Confidential Information about because of this Agreement.
- A business the Contractor already served before working with the Company, and that the Contractor lists in writing to the Company within 10 days of signing, is not a Company Client.

## 5. Confidential information
- "Confidential Information" is everything non-public the Contractor learns through this work about the Company or its clients: client lists and contacts, prices, contracts, network designs, system configurations, security details, passwords and access credentials, and the personal information of staff, clients and patients.
- The Contractor will use Confidential Information only to do the assigned work, will not share it with anyone outside the Company, and will protect it with reasonable care.
- These duties last during this Agreement and for {protect_text} after it ends, and for as long as the information stays confidential in the case of trade secrets, passwords and access credentials, and personal or patient information.

## 6. No taking Company Clients
During this Agreement and for {protect_text} after it ends, however it ends, the Contractor will not, directly or through any other person or business:
- ask or encourage a Company Client to buy IT services from anyone other than the Company;
- provide IT services to a Company Client, as an owner, employee, contractor or otherwise, except through the Company;
- accept work from a Company Client who approaches the Contractor directly. The Contractor will refer that client back to the Company;
- ask or encourage a Company Client to end, reduce or not renew its business with the Company.

## 7. No hiring away the Company's people
- During this Agreement and for 12 months after it ends, the Contractor will not ask or encourage any employee or contractor of the Company to leave the Company.

## 8. Why these limits are fair
- The Contractor agrees that the Company introduces the Contractor to its clients and gives access to its Confidential Information only because of the promises in Sections 5 to 7, and that the limits protect the Company's client relationships and are no wider than needed.
- The limits apply only to Company Clients. The Contractor stays free to work in IT for anyone else, anywhere.
- If a court finds {protect_text} too long to enforce, the period is {step_text}. A court may also narrow any limit to the extent needed to enforce it.
- Any time the Contractor spends in breach of Section 6 or 7 does not count toward the period.

## 9. Company and client property
- Work product, documentation, scripts and configurations made for the Company or its clients belong to the Company or the client.
- When the work or this Agreement ends, or whenever the Company asks, the Contractor will return all equipment, keys, documents and data, stop using all access and credentials, and keep no copies.

## 10. If it is broken
- Money alone may not make up for a breach of Sections 5 to 7. The Company may ask a court for an order to stop a breach or threatened breach, on top of any other remedy.
- The Contractor will pay the Company the fees the Contractor or the Contractor's business received from a Company Client in breach of Section 6.
- The party that wins a lawsuit to enforce this Agreement is entitled to its reasonable attorney's fees and costs.

## 11. Term and ending
- This Agreement starts on {start_text} and continues until either party ends it with {notice_days} days' written notice. The Company may end it at once for a breach.
- Sections 4 to 10 stay in effect after this Agreement ends.

## 12. General
- This Agreement is governed by the laws of the State of {state}. Any dispute will be heard in {county} County, {state}.
- This is the whole agreement on this subject and replaces earlier ones. Changes must be in writing and signed by both parties.
- If part of this Agreement cannot be enforced, the rest stays in effect.
- The Company may assign this Agreement to a buyer of its business. The Contractor may not assign it.
- Electronic signatures count as originals.
"""


# Added to the end of an agreement when this client gets something our standard terms do not give.
EXHIBIT = """## Exhibit A: Terms for {client} only
This Exhibit is part of the agreement above between {company} and {client}. It lists what we have agreed with {client} that is different from our standard terms. Where this Exhibit and the rest of the agreement disagree, this Exhibit applies. Everything else stays as written.

{items}
"""


# For tax and accounting firms: the service-provider agreement the FTC Safeguards Rule asks them to have with us,
# and what we do to support their Written Information Security Plan (WISP).
WISP = """## Information Security Agreement (WISP)
This Agreement is between {client} (the "Firm") and {company} ("Service Provider"). It takes effect on {effective_date}.

The Firm prepares tax returns or provides accounting and financial services. It must protect its clients' information under the Gramm-Leach-Bliley Act, the FTC Safeguards Rule (16 CFR Part 314) and IRS guidance (Publications 4557 and 5708), and it keeps a Written Information Security Plan (the "WISP") to do so. This Agreement sets out how Service Provider protects that information while providing IT services to the Firm (the "Services"), and how it supports the Firm's WISP.

## 1. Definitions
- "Customer Information" means non-public personal information about the Firm's clients, in any form, that Service Provider can reach through the Services. It includes names with Social Security or taxpayer numbers, tax returns and the information in them, financial account details and sign-in credentials.
- "Security Event" means unauthorized access to Customer Information, or unauthorized access to, disruption of or misuse of a system that holds it.
- "Safeguards Rule" means 16 CFR Part 314, as amended.

## 2. Who is responsible for what
- The Firm owns its WISP and is responsible for its information security program. The Firm names the person in charge of it (its "Qualified Individual") and tells Service Provider who that is.
- Service Provider is a service provider to the Firm under the Safeguards Rule. It will put in place and keep up the safeguards in this Agreement for the Customer Information it can reach.
- Service Provider is not the Firm's Qualified Individual and does not write or certify the Firm's WISP, unless the parties agree to that in writing.

## 3. How Service Provider protects Customer Information
- Service Provider will reach Customer Information only as needed to provide the Services. It will not use it for any other purpose, and will not sell it or share it with anyone except as the Firm directs or the law requires.
- Only Service Provider staff who need access for the Services will have it. They are bound to keep it confidential and receive security training at least once a year.
- Service Provider protects its own accounts and the tools it uses to reach the Firm's systems with multi-factor authentication, gives each technician their own sign-in, and keeps a record of remote access.
- Service Provider encrypts Customer Information when it moves across the internet, and when it is stored in the backup and management tools Service Provider supplies, wherever those systems support encryption.
- Service Provider will not copy Customer Information onto its own systems except as needed for backups and support, and will not keep it on personal devices.
- Any subcontractor or vendor that Service Provider gives access to Customer Information must agree to protect it to the same standard.
- Service Provider keeps its own written information security program and reviews it at least once a year.

## 4. How Service Provider supports the Firm's WISP
On the systems covered by the Firm's services Schedule, Service Provider will:
- keep a list of the computers, servers and network equipment it manages;
- keep operating systems and supported software patched, and keep endpoint protection installed and monitored;
- set up multi-factor authentication on the systems that support it;
- monitor the backups it manages and act when one fails;
- remove a person's access promptly when the Firm says they have left;
- once a year, when the Firm asks, give a written summary of the safeguards in place on those systems for the Firm's risk assessment and WISP review; and
- answer the Qualified Individual's reasonable questions about those safeguards.
- Writing or rewriting the WISP, a formal risk assessment, penetration testing, staff training and work on systems outside the Schedule are not included. Service Provider can quote them on request.

## 5. What the Firm will do
- Follow {company}'s cybersecurity policy and recommendations, and approve the security fixes Service Provider recommends within a reasonable time.
- Tell Service Provider promptly when staff join, leave or change roles, and when it suspects a Security Event.
- Train its own staff, keep its WISP current, and decide who in the Firm may see Customer Information.
- Not send Customer Information, passwords or tax documents to Service Provider by email or in a support request. If Service Provider needs something sensitive, it will ask for it another way.

## 6. Security Events
- Service Provider will tell the Firm without unreasonable delay, and no later than {wisp_notice_hours} hours after confirming it, of a Security Event that affects Customer Information and involves Service Provider's systems, staff or tools, or that Service Provider discovers on the Firm's systems.
- The notice will say what happened, when, what information is believed to be involved and what has been done about it. Service Provider will send updates as it learns more.
- Service Provider will give the Firm the facts it needs to meet its own duties, such as notice to the FTC (within 30 days of discovery when the unencrypted information of 500 or more consumers is involved), the IRS, state agencies and affected clients. The Firm decides whether notice is required and sends it.
- Work to respond to and recover from a Security Event is billed as the Master Services Agreement provides.

## 7. Review
- Once a year the Firm may ask Service Provider to confirm in writing that it meets this Agreement, and Service Provider will answer the Firm's reasonable security questions. This is how the Firm checks on Service Provider as the Safeguards Rule requires.
- If Service Provider learns that it can no longer meet this Agreement, it will tell the Firm.

## 8. When the Services end
- Within 30 days after the Services end, Service Provider will return to the Firm, or securely delete, the Customer Information it holds, and remove its access to the Firm's systems.
- Copies in routine backups are deleted on the normal backup schedule. Anything Service Provider must keep by law stays protected by this Agreement for as long as it is kept.

## 9. Term
- This Agreement lasts for as long as Service Provider provides Services to the Firm.
- The duty to protect Customer Information has no end date. It continues for as long as Service Provider holds or can reach any of it.

## 10. General
- This Agreement is part of the Master Services Agreement between the parties. Where the two differ on how Customer Information is protected, this Agreement applies. The limits of liability and the other terms of the Master Services Agreement apply to this Agreement.
- This Agreement is not legal advice. The Firm is responsible for its own compliance with the Safeguards Rule, IRS requirements and state law.
- This Agreement is governed by the laws of the State of {state}. Any dispute will be heard in {county} County, {state}.
- Changes must be in writing and signed by both parties. Electronic signatures count as originals.
"""


# StaffShield security awareness training on its own, billed per trainee.
TRAINING = """## Security Awareness Training Agreement
This Agreement is between {company} and {client} for online security awareness training for {client}'s staff, delivered through {company}'s StaffShield training system.{msa_line}

## 1. What we provide
- Online security awareness courses for the people on your training roster ("trainees"), each with their own sign-in link.
- Tracking of who has started and finished, reminders to people who have not finished, and a certificate for each person who completes a course.
- Progress reports for the manager you name, and a training record you can show an insurer or auditor.
{work}

## 2. What you do
- Give us the names and work email addresses of the staff to be trained, and tell us when people join or leave.
- Give your staff the time to take the training, and name a manager who receives the progress reports.
- A person stays a trainee, and is billed, until you tell us to remove them.

## 3. Term
- Start date: {start_text}.
- {term_line}
- {renewal_line}

## 4. Fees
- {rate} per trainee, per month.
- Each month we bill for the number of trainees on your roster. Adding or removing people changes the next invoice.
- Invoices are due {net_terms_text}.
- {late_policy}

## 5. Training records
- Trainee names, email addresses, progress and scores are kept in StaffShield and are used only to deliver and report on the training.
- The training records are yours. We give you a copy on request, and when this Agreement ends.

## 6. What training can and cannot do
- Training lowers the chance that someone is fooled by a scam email, a fake sign-in page or a similar attack. It cannot prevent every incident, and we do not guarantee that it will.
- A certificate shows that a person completed a course. It is not legal advice and does not by itself make your business compliant with any law or standard.

## 7. Ending
- {early_line}
- When this Agreement ends, trainee access stops and we give you your training records.{limits}
- This Agreement is governed by the laws of the State of {state}. Any dispute will be heard in {county} County, {state}.
"""
