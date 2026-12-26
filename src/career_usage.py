"""Source-scoped hints for verified career and court display fields."""
import re


def _court_abbreviation(key, source):
    if not isinstance(source, str) or not isinstance(key, str):
        return None
    if key == 'renderer/CaseWorkspaceView/span/children' and re.fullmatch(r'SOR: (?:\{0\})?', source):
        return 'SOR', 'Standard of review'
    if re.search(r'\bJA\b', source) and (
            key.startswith('renderer/CaseWorkspaceView/') and key.endswith('/children')
            or key.startswith('renderer/Main game/game data/') and
            re.search(r'\b(?:clerk|judge|division|docket|hearing|calendar)\b', source, re.I)):
        return 'JA', 'judicial assistant'
    return None


def describe(entry):
    if not isinstance(entry, dict):
        return None
    key, source = entry.get('key'), entry.get('source')
    if not isinstance(key, str) or not isinstance(source, str):
        return None
    if source == '{0} for {1}':
        return 'This fragment occurs in unrelated contexts. Placeholder roles vary; do not assume a single meaning or legal adversaries.'
    if entry.get('context_kind') == 'shared':
        return None
    if key == 'renderer/PracticeDashboard/game data caseload/label' and source == 'Caseload':
        return 'Navigation tab opening a list of the cases handled by the player. This is not a numerical workload indicator.'
    short = _court_abbreviation(key, source)
    if short:
        return f'Court interface. {short[0]} means {short[1]}. Use the full local term.'
    if key == 'renderer/Main game/visible sentence/text' and source.startswith('Begin the day and the court sits without you'):
        role = ' The deputy covering court is another prosecutor.' if 'another deputy' in source else ''
        return 'Warning before advancing the game day. State the consequence of starting the day without attending court.' + role
    if key == 'renderer/Main game/span/children' and entry.get('slot_meanings', {}).get('{0}') == 'priority level':
        return 'Badge showing a priority level such as high or low, never a count of tasks.'
    if key == 'renderer/PracticeDashboard/div/children':
        match = re.fullmatch(r'\{0\} payment(s|\{1\})? left · next \{([12])\}', source)
        if match and ((match.group(1) == '{1}' and match.group(2) == '2') or (match.group(1) != '{1}' and match.group(2) == '1')):
            if match.group(1) == '{1}':
                return '{0} is the number of payments remaining, {1} is a plural suffix, and {2} is the next due date.'
            return '{0} is the number of payments remaining; {1} is the next payment due date.'
    if key == 'renderer/Main game/game data/label' and re.fullmatch(r'First appearance on \{0\}', source):
        return 'First court appearance; {0} is its scheduled date, not the date someone first appeared in a place.'
    if key == 'renderer/PracticeDashboard/game data/label' and source in {'On Probation', 'Disbarred', 'Warning Issued', 'Good Standing'}:
        return 'Professional disciplinary status of the lawyer’s license; probation means supervised professional practice, not a criminal sentence, criminal probation or a suspended sentence.'
    if key in {'renderer/JudgeTemperamentGauge/span/children', 'renderer/JudgeTemperamentGauge/visible status'} and source in {'Courtroom Decorum', 'Orderly', 'Unsettled', 'Tense', 'Chaotic'}:
        return 'Courtroom decorum gauge based on judicial irritability. These are levels of order or agitation, not whether a case or issue is settled.'
    if key == 'renderer/PracticeDashboard/span/children':
        if source == 'At cap {0} / Near {1}':
            return '{0} is the number of cases at their continuance limit; {1} is the number of cases near that limit. Neither value is the limit itself.'
        if source in {'At cap ', ' / Near ', 'At Cap', 'Near Cap'}:
            return 'Continuance-limit status: at the cap means the case reached its permitted postponements; near means it is approaching that limit.'
    if key.startswith('renderer/PracticeDashboard/') and re.fullmatch(r'(?:No|1|\{0\}) continuances? remaining', source):
        return 'Number of continuances remaining for this case, not the number of hearings or days.'
    if key == 'renderer/Main game/game data/message' and re.search(r'\bapproved supervisor ticket\b', source, re.I) and re.search(r'\bnegotiate\b', source, re.I):
        return 'Negotiation requires the supervisor’s approval record; a ticket is an authorization request, not a physical ticket.'
    if (key.startswith('renderer/Main game/game data ') and key.endswith('/question')
            and re.search(r'\bput you up\b', source, re.I) and re.search(r'\b(?:state|prosecution)\b', source, re.I)
            and re.search(r'\bheard about\b', source, re.I) and entry.get('field_role') == 'Question asked of a witness.'):
        return 'Counsel is considering calling a character witness to testify; putting the witness up means having them take the stand.'
    if (key == 'renderer/CaseWorkspaceView/div/children' and re.search(r'\bplea negotiations?\b', source, re.I)
            and re.search(r'\brestoration or dismissal track\b', source, re.I)):
        return 'Negotiations are restricted during a competency-restoration or dismissal process; restoration concerns competency to stand trial, not resuming trial.'
    if key == 'renderer/CaseWorkspaceView/game data/label' and source == 'In person':
        return 'Method of contacting or notifying a person, contrasted with phone, email and letter; not necessarily a court appearance.'
    if key == 'renderer/JudgeTemperamentGauge/option/children' and source == 'In Person':
        return 'In-person court appearance mode, contrasted with virtual and hybrid attendance.'
    if key == 'renderer/CaseWorkspaceView/component/children' and source in {'Panel agreed', 'Panel rejected'}:
        return 'Appellate panel’s view on the individual issue, not necessarily the outcome of the whole appeal.'
    return None


def expand(entry):
    """Return a source-side clarification only for verified short display fields.

    Callers must preserve the original source and placeholders and avoid using
    this expansion when the user supplies a matching glossary term.
    """
    if not isinstance(entry, dict) or entry.get('context_kind') == 'shared':
        return None
    key, source = entry.get('key'), entry.get('source')
    short = _court_abbreviation(key, source)
    if short:
        return re.sub(r'\b' + short[0] + r'\b', short[1], source)
    if key == 'renderer/PracticeDashboard/span/children' and source == 'At cap {0} / Near {1}':
        return 'Cases at the continuance cap: {0} / cases near the cap: {1}'
    if key == 'renderer/JudgeTemperamentGauge/visible status' and source == 'Unsettled':
        return 'Slightly disorderly'
    if key == 'renderer/PracticeDashboard/game data/label' and source == 'On Probation':
        return 'On professional disciplinary probation'
    return None
