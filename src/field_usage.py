"""Short source-side evidence for a single display field, independent of neighbors."""

import re

_VERSUS = "renderer/VersusApp/"
_FIELDS = {
    "visible enum/role": "Witness capacity. Categories: ordinary fact witness (lay), expert witness, law enforcement witness (officer, including federal agents).",
    "visible enum/severity": "Classification of a criminal offense, e.g. felony or misdemeanor.",
    "visible enum/source": "Which side or agency supplied this exhibit.",
    "visible data/case charge": "Name of an alleged offense. Preserve the degree and mental state.",
    "visible data/objection ruling": "Judge deciding an objection to a question or answer.",
    "objection ruling": "Judge deciding an objection to a question or answer.",
    "motion ruling": "Court ruling on a motion or the argument supporting it.",
    "verdict summary": "Jury decision by count. A deadlock leaves the count unresolved.",
    "game data/options": "Possible trial actions. Preserve the scope of each choice without recommending one.",
    "juror traits": "A potential juror's disposition, used to assess how they evaluate testimony.",
    "sentencing outcome": "Sentence compared with the standard sentencing range.",
    "sentencing record": "Court announcing the standard sentencing range in months.",
    "generated case file": "Pretrial file shared by federal, state and city courts. The State denotes the prosecution. Charges are allegations.",
    "court introduction": "Judge addressing the jury pool. {0} is the defendant's name. Count means charge.",
    "court speech": "Spoken courtroom record during jury selection. Distinguish prospective jurors, seated jurors and alternates. Copy the exact court rule citation.",
}
_SHARED = {
    "juror occupation": "Prospective juror's day job. Read the entire job title in its trade.",
    "juror question": "Topic or question for a potential juror during jury selection.",
    "juror question category": "Type of question in jury selection.",
}
_SPECIFIC = {
    "renderer/PracticeDashboard/hearing schedule": "Today's hearing notice. Keep clock times and client names unchanged. The hearing type may already be localized. Free denotes an available time slot.",
    "renderer/ArraignmentOverlay/recorded appearance title": "Title of a court appearance in the case history. {0} identifies the person the hearing concerns. Preserve the hearing type.",
    "renderer/CaseWorkspaceView/case overview offer": "Short status of a plea bargain. Pending awaits a response. Acceptance of the offer precedes the change-of-plea hearing and sentencing.",
    "renderer/CaseWorkspaceView/court deadline": "Calendar badge. {0} is the hearing title. In the countdown, the number before d is days remaining and the final value is the hearing date. Keep all placeholders.",
    "renderer/career/visible evidence tag": "Short category tag in the evidence audit log. Interpret as the nature, source or evidentiary use of the item. Preserve recognizable forensic abbreviations.",
    "renderer/career/visible evidence type": "Type of evidence on an exhibit card and in the case file filter. Use a concise evidentiary category. Physical means tangible evidence, digital means electronic evidence.",
    "renderer/CaseWorkspaceView/visible data/display branch label": "Case workspace status or issue. For plea negotiations, extended to defense means the offer was sent to opposing counsel.",
    "renderer/PracticeDashboard/visible data/display branch label": "Professional wellbeing or practice status on a lawyer's dashboard.",
    "renderer/TrialView/visible data/display branch label": "Ground for a trial objection. Preserve evidence rule citations.",
    "renderer/VersusApp/visible data/display branch label": "Jury selection. Struck means removed from the panel by the named party.",
    "renderer/Main game/planner action": "Short name of a lawyer's scheduled activity. A continuance postpones a hearing. Depositions are sworn testimony outside trial.",
    "renderer/Main game/planner outcome": "End-of-day report on work performed. Preserve whether a request was filed, granted or merely planned. Paralegal bonuses affect game progress.",
    "renderer/Main game/planner suffix": "Extra effect of a scheduled action on bargaining leverage. This sentence follows the action report.",
    "renderer/Main game/communication duration": "Activity log. {0} is the complete contact report. {1} is the number of hours spent on it. Preserve fractional hours.",
    "renderer/PracticeDashboard/planner deadline": "Today's agenda. {0} is a scheduled activity. When present, {1} is a case number, never a date.",
    "renderer/Main game/referral summary": "Prosecutor's intake. Distinguish the number of detained suspects from additional referrals. A release without charge is not an acquittal.",
    "renderer/Main game/event message": "Career event or notification. Preserve who acted, the outcome, conditions and outstanding steps.",
    "renderer/TrialView/event message": "In-trial notification. Preserve the judge's ruling or jury decision and its consequences.",
    "renderer/charge catalog/name": "Criminal offense in the charge picker. Keep the degree and mental state distinct.",
    "renderer/elements/game data/statement": "One element the prosecution must prove. Fits a numbered list in jury instructions.",
    "renderer/elements/game data/label": "Short name of a legal element of an offense, also inserted into oral arguments.",
    "renderer/Main game/game data/investigatorNotes": "Investigator's note. Preserve attribution and uncertainty.",
    "renderer/Main game/game data/washington": "Washington State law explained in the game's legal reference.",
    "renderer/PracticeDashboard/deadline": "Case deadline. Preserve the triggering event and the last permissible time.",
}
_CAREER = {
    "category": "Case preparation task category. Filing means submitting documents to court.",
    "priority": "Priority of a case preparation task.",
    "tab": "Short case workspace tab. Discovery is the exchange of evidence. Experts refers to expert witnesses.",
    "investigation": "Investigation area or action. Follow-up means further inquiries.",
    "chainOfCustody": "Continuity of an exhibit's chain of custody. Distinguish intact, questionable and broken.",
    "standardOfReview": "Appellate standard of review. Use established US appellate terminology.",
    "personality": "Short description of a judge's temperament.",
    "taskType": "Category of work booked on a lawyer's calendar.",
    "mitigation": "Wellbeing activity for managing stress or burnout.",
}
_SLOTS = {"title": "exhibit title", "label": "element of an offense", "objection": "ground for an objection"}


def describe(entry):
    key = entry.get("key")
    if not isinstance(key, str):
        return None
    if key == "renderer/PracticeDashboard/license status":
        return "Attorney discipline. Status of the lawyer's license to practice law."
    if key == "renderer/PracticeDashboard/trust account":
        return "Firm finances. Tab for client money held in a lawyer's trust account."
    if key == "renderer/PracticeDashboard/bar probation":
        return "Bar discipline. Lawyer practicing under disciplinary supervision."
    if key == "renderer/CaseWorkspaceView/span/children" and entry.get("source") == "Trust":
        return "Case card metric measuring the client's confidence in their attorney."
    if entry.get("control_usage"):
        if entry.get("context_kind") == "shared":
            return "One use: " + entry["control_usage"] + " Keep the label general across uses."
        return entry["control_usage"]
    if "/verified " in key:
        field = key.split("/verified ", 1)[1]
        if "education" in field or "lecture" in field:
            return ("Law school course or examination. Preserve the scope, qualifications, negations and logical flaw of each choice. "
                    "Do not answer the question, repair a deliberately wrong option or explain which choice is correct.")
        if "witness" in field or "testimony" in field:
            return ("Witness details or testimony. Preserve who observed what, uncertainty and any contradictions. "
                    "Lay means an ordinary non-expert witness. Counsel is a lawyer, including when addressed directly.")
        if "stage introduction" in field:
            return ("The judge addresses counsel at the start of a trial stage. Convey the procedural instruction in a clear courtroom register. "
                    "The State refers to the prosecution.")
    if key == "renderer/status/display":
        return ("A short status label or an action in the daily plan. Keep a status distinct from an instruction. "
                "An outstanding offer is awaiting a response. Locking interviews means confirming arrangements.")
    if key == "renderer/trial/composite display":
        return ("Trial or legal glossary in a US courtroom simulation. Use the procedural meaning of each term. "
                "Preserve the standard of proof, exceptions and the distinction between an allegation and a finding.")
    if key == "renderer/career/report display":
        context = entry.get("context", "").lower()
        if "document" in context:
            return ("Line in a court document. Retain first-person declarations, numbering, blanks and legal citations. "
                    "Keep each right and the consequences of waiver explicit. Do not answer questions in the form.")
        if "checklist" in context:
            return "An item still to do in case preparation. Use an action, not a statement that the task is complete."
        return ("Calendar or case report. Preserve who must attend, detention status and whether a deadline is prospective or past. "
                "A court day excludes non-sitting days. Preserve all identifiers, dates, currency and placeholders.")
    if key.endswith("/indirect notification"):
        text = entry.get("source", "").casefold()
        if any(word in text for word in ("bail", "custody", "release", "remains held", "recognizance")):
            return ("Court decision on pretrial liberty. Preserve who is held or released and any conditions. "
                    "Setting bail does not mean it was posted. Release on recognizance is a promise to appear.")
        if any(word in text for word in ("brief", "supreme court", "oral argument", "petition", "appellate")):
            return ("Appeal status. Distinguish permission to review from a ruling on the merits. "
                    "Keep the party, filing deadline, court level, rule citation and percentage unchanged.")
        if any(word in text for word in ("bar exam", "rule 9", "graduated", "admission")):
            return ("Career progression. Graduation, passing the bar and admission to practice are distinct milestones. "
                    "Preserve the duration and limits of supervised student practice.")
        return ("Case activity or notification. Keep the actor, completed and pending steps distinct. "
                "Keep names, references, deadlines and placeholders. Do not add advice or make the choice for the player.")
    if key.endswith("/ledger description"):
        return ("Bank statement line. The placeholder names an expense, creditor or plan. Keep the name intact. "
                "Distinguish a scheduled automatic debit from an installment and a down payment.")
    if key == "renderer/career/sentence display":
        source = entry.get("source", "")
        if source.startswith("$"):
            return "Criminal sentence. Fine = monetary criminal punishment payable to the court. Restitution = compensation payable to the victim. {0} is a dollar amount."
        return "Criminal sentencing order. Distinguish days to serve, suspended time, probation and community custody. Concurrent terms run together."
    if key.endswith("/printed label"):
        return ("Short printed evidence label on a receipt or a breath-testing instrument report. "
                "Keep a final colon when present. A measured value or person may follow. Do not supply an example value.")
    if key.endswith("/timeline event title"):
        return ("Short event heading on a legal case timeline. Distinguish filing, scheduling, approval, refusal and completion. "
                "A motion is a procedural request and a plea is the defendant's response to charges.")
    if key.startswith("renderer/career/visible enum/"):
        return _CAREER.get(key.rsplit("/", 1)[-1])
    if key == "renderer/Main game/visible sentence/text" and entry.get("source", "").startswith("Interviewed {0} on {1}."):
        return "Witness interview report. {0} is the witness. {1} identifies the case the interview concerned, never a date. Preserve whether the account has changed."
    if key == "renderer/Main game/event message" and entry["source"].startswith("Logged {0} for {1}"):
        return "Court appearance recorded. {0} is the hearing description and {1} is the case number. Any notes are a separate report."
    if key.endswith("/event message") and entry.get("source", "").startswith("Court date "):
        return "Case activity reminder. The final placeholder identifies the client. Distinguish court today, days until court, and days since a missed date. Never infer a new court date."
    if key.endswith("/event message") and entry.get("source", "").startswith("Paid from checking"):
        return "Personal finances in the daily report. Checking is a bank account. Preserve the expense description, dollar sign and amount."
    if key in _SPECIFIC:
        return _SPECIFIC[key]
    if key == "renderer/PracticeDashboard/calendar accessibility":
        if entry["source"].startswith("Day "):
            return "Calendar screen reader. {0} = day of month." + (
                " {1} = number of scheduled events." if "{1}" in entry["source"] else "")
        return "Calendar screen reader. {0} = weekday, {1} = day of month." + (
            " {2} = number of scheduled events." if "{2}" in entry["source"] else "")
    if key.startswith(("renderer/Main game/visible data/", _VERSUS + "visible data/")):
        shared = _SHARED.get(key.rsplit("/", 1)[-1])
        if shared:
            if key.endswith("/juror occupation") and re.search(r"\bcook\b", entry.get("source", ""), re.I):
                return "Prospective juror's day job in a restaurant kitchen. The line consists of cooking stations staffed by cooks."
            return shared
    if not key.startswith(_VERSUS):
        return None
    field = key[len(_VERSUS):]
    source = entry["source"]
    if field == "visible data/display lookup instruction":
        return ("Counsel's prompt during witness examination. Lead means ask leading questions. "
                "Cross, redirect and recross are successive stages of questioning. Preserve their limits.")
    if field == "court speech" and "challenge {0} for cause" in source:
        return "Counsel requesting removal of a prospective juror. {0} is a person's name, {1} is the full argument."
    if field == "court speech" and "jurors are accepted" in source:
        return "Judge announcing the jury. {0} is a list of names."
    if field == "court speech" and source.startswith("{0} "):
        return "Jury selection. {0} is the name of a prospective juror."
    if field == "question intent":
        return "Trial strategy hint. Explain the purpose of counsel's question and its effect on the jury or evidence. Preserve any warning about objections."
    if re.fullmatch(r"game data s[0-9]+/text", field):
        return "Witness statement. Preserve what the speaker saw, inferred or heard from others."
    if field == "visible data/display property" and source in ("Produced", "Not produced"):
        return "Discovery status of an exhibit. Has the material been provided to the other side?"
    if field in ("visible data/display lookup", "span/children") and source.lower() == "the state":
        return "Player role: prosecuting party opposite defense counsel. The game covers federal, state and municipal cases. Use the role common to all three."
    if field.endswith("/children") and source.strip().lower() in {"sustained", "overruled"}:
        return "Judge ruling on an objection. Sustained upholds the objection, overruled rejects it."
    if field == "court introduction" and "{1}" in source:
        return _FIELDS[field] + " {1} is the number of criminal charges."
    slots = entry.get("display_slots")
    if isinstance(slots, (tuple, list)):
        hints = [f"{{{i}}} = {_SLOTS[kind]}" for i, kind in enumerate(slots)
                 if isinstance(kind, str) and kind in _SLOTS and f"{{{i}}}" in source]
        if hints:
            use = "Courtroom speech. " + ", ".join(hints) + "."
            if "title" in slots or "label" in slots:
                use += " Counsel addresses jurors about what evidence proves. Shared across jurisdictions."
            return use
    return _FIELDS.get(field)
