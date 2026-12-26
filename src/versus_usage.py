"""Source-scoped usage hints for the head-to-head courtroom UI."""
import re

_PREFIX = 'renderer/VersusApp/'

def describe(entry):
    key = entry.get('key', '')
    source = entry.get('source', '')
    if not isinstance(key, str) or not key.startswith(_PREFIX) or not isinstance(source, str):
        return None
    field = key[len(_PREFIX):]
    text = source.strip()
    low = text.casefold()
    if field == 'p/children' and text == 'Against opposing counsel — {0}':
        return 'Case selection against the computer. {0} is the selected opponent difficulty label, not a person or the player role.'
    if field == 'visible data/case summary':
        hint = 'Brief case-selection summary for a head-to-head match. Preserve the claims and evidence as described; do not turn an allegation into a finding.'
        if 'withheld' in low or 'brady' in low:
            hint += ' Withheld means evidence was not disclosed; it does not say that Brady permits withholding it.'
        if 'six-pack' in low:
            hint += ' Six-pack ID is identification from a six-photo array, not a drink or group of six suspects.'
        if 'punchier' in low:
            hint += ' Punchier describes a brisker, more forceful match, not a literal punch.'
        return hint
    if field == 'visible sentence/text' and low.startswith('members of the panel:') and 'against {1}' in low:
        hint = 'Judge introduces the case to prospective jurors. Preserve which jurisdiction and party bears the burden, the defendant and presumption of innocence.'
        if 'on {2}' in low: hint += ' {2} is the number of charges, not a case identifier; preserve the complete alternative branch.'
        elif 'on {1} counts' in low: hint += ' {0} is the defendant and {1} is the number of charges.'
        return hint
    if field == 'component/children' and text == 'Next matter':
        return 'Button advances to the next issue in the same case, not the next case.'
    if field == 'component/children' and text == 'Set the matter for trial':
        return 'Button schedules this case for trial after its current issues are handled.'
    if (field == 'p/children' and low in {'did not resist', 'resisted'}) or (field == 'motion ruling' and re.fullmatch(r'counsel (?:does not resist|resisted)\.?', low)):
        return 'Court hearing record: distinguish whether the opposing party resisted or did not oppose the request. Preserve who acted and whether opposition occurred.'
    if field == 'div/title' and 'how much weight the bench gives you' in low:
        return 'Court standing meter: the bench gives weight to counsel based on credibility and conduct; it is not the verdict or which side is winning.'
    if (field in ('span/children', 'component/children') and low == 'standing with the court') or (field == 'li/children' and re.match(r'^(?:state|defense) standing with the court:', low)):
        return 'Courtroom credibility score for a side before the judge. It is not standing up, a legal standing requirement, the party position, or the verdict.'
    if field == 'motion ruling' and re.search(r'\b(?:ground|grounds|reach|reaches)\b', low):
        return ('Ruling on a procedural motion. Ground means the legal basis for the motion, not a physical location. '
                'Distinguish rejecting the ground on its merits from declining to reach another issue, and preserve opposition and the result.')
    legal_ground = (field == 'span/children' and low in {'ground', 'name a ground'}) or (field == 'div/children' and (low in {'2 — the ground', 'on what ground?'} or ('ground' in low and ('object' in low or 'strike' in low)))) or (field == 'game data contest_ground/label' and low == 'contest the ground') or (field == 'component/subtitle' and low.startswith('a motion is a specific request, on a stated ground')) or (field == 'p/children' and (low.startswith('. the court rules on whether that ground') or low.startswith('the ground was well taken') or low.startswith('that ground did not lie')))
    if legal_ground:
        return 'Ground is the legal basis asserted for a motion or objection, not land, a courtroom, or physical grounds. Preserve whether it applies and whether the court granted the request.'
    disclosure = (field == 'span/children' and low in {'produce','withhold','demands'}) or (field == 'component/children' and (low in {'produce','withhold','no demands','demand'} or low.startswith(('serve {0} demand', "file the state's discovery response")))) or (field == 'div/children' and low.startswith('produced to the defense')) or (field == 'visible data/display property' and low in {'produced','not produced','produced on demand','produced voluntarily'}) or (field == 'game data/instruction' and low == 'mark each item produced or withheld.') or (field == 'motion ruling' and (low.startswith('the state will produce') or low.startswith('there will be no order to produce')))
    if disclosure:
        return 'Discovery exchange: the State produces evidence to the defense or withholds it; the defense serves demands for categories of evidence. Distinguish disclosure from requesting material, and preserve voluntary, ordered and not-produced status.'
    if field == 'component/children' and low == 'the defense may be heard':
        return 'Hearing stage: the defense is allowed to address the court. This is not a ruling that the court has granted its request.'
    if field == 'game data/options':
        if re.search(r'\bwithdraw\s+counsel\b', low):
            return 'Hearing choice concerning a lawyer withdrawing from representation, not withdrawing a person or physically removing counsel.'
        if re.search(r'\b(?:argue|request|seek|move for)\s+(?:or|personal recognizance)\b', low) and ('bail' in low or 'fta' in low or 'recognizance' in low or 'community ties' in low):
            return 'Bail hearing choice. OR means release on own recognizance. No FTAs refers to no history of failure to appear, not a promise of zero future risk.'
        return None
    jury_terms = ('juror', 'jury', 'venire', 'voir dire', 'peremptory', 'for cause', 'gr 37')
    if ('challenge' in low or 'objection' in low or 'strike' in low) and (any(x in low for x in jury_terms) or (field in ('game data/explanation','game data/reason') and low.startswith('the challenge is ') and any(x in low for x in ('objection','juror','race','ethnicity','presumes invalid','demeanour','attentiveness')))):
        return ('Jury selection: a challenge requests removal of a prospective juror; an objection may oppose that challenge. '
                'Distinguish for-cause and peremptory challenges, whether the challenge is allowed or denied, '
                'and which side succeeds; do not treat an allowed challenge as an upheld objection.')
    if field == 'p/children' and low.startswith('a motion is three choices:'):
        return 'Pretrial motion builder: the three choices are motion type, legal ground, and the exhibit on which the motion rests. Preserve all three.'
    return None
