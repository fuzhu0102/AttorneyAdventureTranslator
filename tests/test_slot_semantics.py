import unittest
import game, slot_semantics as slots

class SlotSemanticTests(unittest.TestCase):
    def test_linked_plural_slots_and_negative_cases(self):
        evidence, _, _, _ = self.collect('function f(s){const n=s.length;return `Discovered ${n} lead${n===1?"":"s"}.`}')
        row=slots.describe({'source':'Discovered {0} lead{1}.'},evidence)
        self.assertEqual(row['{0}'],'number of leads')
        self.assertIn('suffix',row['{1}'])
        evidence, _, _, _ = self.collect('function f(s){const n=s.length;return `${n} ${n===1?"suspect is":"suspects are"} in custody.`}')
        row=slots.describe({'source':'{0} {1} in custody.'},evidence)
        self.assertEqual(row['{0}'],'number of suspects')
        self.assertIn('noun phrase',row['{1}'])
        for source in ('function f(n,m){return `${n} lead${m===1?"":"s"}.`}',
                       'function f(n){n++;return `${n} lead${n===1?"":"s"}.`}',
                       'function f(n){return `${n} lead${n===1?"inactive":"active"}.`}'):
            evidence, _, _, _ = self.collect(source)
            self.assertEqual(slots.describe({'source':'{0} lead{1}.'},evidence),{})

    def test_unstable_and_noncount_are_not_promoted(self):
        cases = [
            ('function f(n){function mutate(){n=2}return `${n} lead${n===1?"":"s"}.`}', '{0} lead{1}.'),
            ('function f(x){return `${x.status} lead${x.status===1?"":"s"}.`}', '{0} lead{1}.'),
            ('function f(s){s.length=2;const a=s.length===1?"one count":`${s.length} counts`;return `On ${a}`}', 'On {0}'),
            ('function f(s){function mutate(){s=[]}const a=s.length===1?"one count":`${s.length} counts`;return `On ${a}`}', 'On {0}'),
        ]
        for src, target in cases:
            evidence, _, _, _ = self.collect(src)
            self.assertEqual(slots.describe({'source':target},evidence),{})
        evidence, _, _, _ = self.collect('function f(x){return `Juror position ${x.slotNumber}`}')
        self.assertEqual(slots.describe({'source':'Juror position {0}'},evidence),{'{0}':'slot number'})

    def test_named_role_alias_and_date_formatter(self):
        evidence, _, _, _ = self.collect('function f(x){const person=x.suspect;return `${person.name}: ${x.hearingDate.toLocaleDateString()}; ${x.name}`}')
        row=slots.describe({'source':'{0}: {1}; {2}'},evidence)
        self.assertEqual(row,{'{0}':'suspect name','{1}':'hearing date'})
        evidence, _, _, _ = self.collect('function f(x){let person=x.suspect;person=x.other;return `${person.name}`}')
        self.assertEqual(slots.describe({'source':'{0}'},evidence),{})

    def test_trimmed_character_lengths_and_scoped_thresholds(self):
        examples = [
          ('function f(m,y){const valid=m.trim().length>=y;return `${m.trim().length} / ${y} min`}', '{0} / {1} min', {'{0}':'character count after trimming whitespace','{1}':'minimum required character count'}),
          ('function f(m,y){const valid=y>=m.trim().length;return `${y} / ${m.trim().length}`}', '{0} / {1}', {'{0}':'maximum allowed character count','{1}':'character count after trimming whitespace'}),
          ('function f(m,y){return `${m.trim().length} / ${y}`}', '{0} / {1}', {'{0}':'character count after trimming whitespace'}),
          ('function f(m,y){function change(){m="x"}const ok=m.trim().length>=y;return `${m.trim().length} / ${y}`}', '{0} / {1}', {}),
          ('function f(m,y){function change(){y=3}const ok=m.trim().length>=y;return `${m.trim().length} / ${y}`}', '{0} / {1}', {'{0}':'character count after trimming whitespace'}),
          ('function f(m,y){function other(){return m.trim().length>=y}return `${m.trim().length} / ${y}`}', '{0} / {1}', {'{0}':'character count after trimming whitespace'}),
        ]
        for code,source,expected in examples:
            evidence, _, _, _ = self.collect(code)
            self.assertEqual(slots.describe({'source':source},evidence),expected)

    def test_guarded_singular_plural_count_phrase(self):
        src = """function f(s,t){const a=s.length===1?'one count':`${s.length} counts`;const alias=a;return `Case ${t.caseNumber}, on ${alias}.`;}"""
        evidence, _, _, _ = self.collect(src)
        meaning = slots.describe({'source':'Case {0}, on {1}.'},evidence)
        self.assertEqual(meaning['{0}'],'case number')
        self.assertEqual(meaning['{1}'],'complete quantity phrase stating the number of criminal charges')
        for source in (
          "function f(s,t){let a=s.length===1?'one count':`${s.length} counts`;a=t;return `On ${a}`} ",
          "function f(s,t){const a=s.length===1?'one count':`${t.length} counts`;return `On ${a}`} ",
          "function f(s){const a=s.length===1?'one count':`${s.length} items`;return `On ${a}`} "):
            evidence, _, _, _ = self.collect(source)
            self.assertEqual(slots.describe({'source':'On {0}'},evidence),{})

    def test_unknown_and_conflicting_evidence_are_not_overwritten(self):
        src = 'Pay ${0}.'
        self.assertEqual(slots.describe({'source':src},{src:{('case number',),('due date',)}}),{})
        self.assertEqual(slots.describe({'source':src},{src:{('case number',),(None,)}}),{})
        self.assertEqual(slots.describe({'source':src},{src:{('case number','due date')}}),{})

    def test_explicit_collection_and_alias_counts(self):
        evidence, _, _, _ = self.collect('function f(c){const n=c.charges.length;const x=n;return `Selected ${x}`}')
        self.assertEqual(slots.describe({'source':'Selected {0}'},evidence),{'{0}':'number of charges in this collection'})
        evidence, _, _, _ = self.collect('function f(c){return `Value ${c.other.length}`}')
        self.assertEqual(slots.describe({'source':'Value {0}'},evidence),{})

    def test_verified_members_and_unknown_names(self):
        evidence, _, _, _ = self.collect('function f(x){return `Time ${x.hoursElapsed}; incident ${x.incidentNumber}; agency ${x.referringAgency}; handled ${x.casesHandled}; sustained ${x.objectionsSustained}; deadline ${x.firstCustodyDeadline}; slot ${x.slotNumber}; days ${x.daysOutstanding}; remaining ${x.instalmentsRemaining}; title ${x.title}; name ${x.name}`}')
        values=slots.describe({'source':'Time {0}; incident {1}; agency {2}; handled {3}; sustained {4}; deadline {5}; slot {6}; days {7}; remaining {8}; title {9}; name {10}'},evidence)
        self.assertEqual(len(values),9)
        self.assertEqual(values['{1}'],'incident identifier')
        self.assertNotIn('{9}',values)
        self.assertNotIn('{10}',values)
        evidence, _, _, _ = self.collect('function f(x){return `Elapsed ${x.juryHoursElapsed}; ${x.title}`}')
        self.assertEqual(slots.describe({'source':'Elapsed {0}; {1}'},evidence),{'{0}':'number of hours elapsed'})

    def test_identical_precise_conditional_evidence(self):
        evidence, _, _, _ = self.collect('function f(x,a,b){return `Date ${x?a.dueDate:b.dueDate}`}')
        self.assertEqual(slots.describe({'source':'Date {0}'},evidence),{'{0}':'due date'})
        evidence, _, _, _ = self.collect('function f(x,a,b){return `Date ${x?a.dueDate:b.arrestDate}`}')
        self.assertEqual(slots.describe({'source':'Date {0}'},evidence),{})

    def test_discovery_deadline_ternaries_are_scoped_and_complete(self):
        data=b'''function f(x){const p=x?"within 21 days of the defense's demand":"by the omnibus hearing",n=x?"On demand the State has 21 days":"The State's disclosure is due no later than the omnibus hearing";return [`The rest follows ${p}.`,`The court notes it. ${n}.`]}'''
        root=game._parse(data,'test.js').root_node
        for screen in ('ArraignmentOverlay','Other'):
            evidence={}
            slots.collect(screen,root,data,game._walk,game._name,game._literal,game._decode_segment,evidence)
            phrase=slots.describe({'source':'The rest follows {0}.'},evidence)
            sentence=slots.describe({'source':'The court notes it. {0}.'},evidence)
            if screen=='ArraignmentOverlay':
                self.assertIn('own time preposition',phrase['{0}'])
                self.assertIn('complete sentence',sentence['{0}'])
            else:
                self.assertEqual(phrase,{})
                self.assertEqual(sentence,{})
        changed=data.replace(b'by the omnibus hearing',b'by tomorrow')
        evidence={};slots.collect('ArraignmentOverlay',game._parse(changed,'test.js').root_node,changed,game._walk,game._name,game._literal,game._decode_segment,evidence)
        self.assertEqual(slots.describe({'source':'The rest follows {0}.'},evidence),{})

    def test_quantities_and_possessive_parties(self):
        evidence, _, _, _ = self.collect("""function f(a,b){return [
            `Read ${a.length} instructions`, `Width ${a.length}`,
            `Admitted as ${b?"State's":"Defendant's"} exhibit`,
            `Unknown ${b?"State's":"other"} exhibit`];}""")
        self.assertIn('total number', slots.describe({'source':'Read {0} instructions'}, evidence)['{0}'])
        self.assertIn('possessive', slots.describe({'source':'Admitted as {0} exhibit'}, evidence)['{0}'])
        for source in ('Width {0}', 'Unknown {0} exhibit'):
            self.assertEqual(slots.describe({'source':source}, evidence), {})

    def collect(self, source):
        data=source.encode(); root=game._parse(data,'test.js').root_node; evidence={}
        observe=slots.collect('test',root,data,game._walk,game._name,game._literal,game._decode_segment,evidence)
        return evidence, observe, root, data

    def test_party_and_standard_ternaries(self):
        evidence, _, _, _ = self.collect('function f(E){const p=E?"the plaintiff":"the state",h=E?"a preponderance of the evidence":"beyond a reasonable doubt";return [`${p} proves every element ${h}`,`Other ${E?"the state":"unknown"}`]}')
        result = slots.describe({'source':'{0} proves every element {1}'}, evidence)
        self.assertIn('party bearing the burden', result['{0}'])
        self.assertIn('standard of proof', result['{1}'])
        self.assertEqual(slots.describe({'source':'Other {0}'}, evidence), {})
        evidence, _, _, _ = self.collect('function f(E){let p=E?"the plaintiff":"the state";p="other";return `Party ${p}`}')
        self.assertEqual(slots.describe({'source':'Party {0}'}, evidence), {})

    def test_optional_full_trial_sentence_in_children(self):
        data=b'import {j as e} from "./react-vendor-12345678.js";function f(B){return e.jsxs("div",{children:["Continued.",B?` Trial is now set for ${Wt(B,{dateStyle:"medium"})}.`:""]})}'
        root=game._parse(data,'test.js').root_node
        for screen in ('TrialView', 'Other'):
            evidence={}
            observe=slots.collect(screen,root,data,game._walk,game._name,game._literal,game._decode_segment,evidence)
            dest={}
            game._script_candidates(data, 'release/build/assets/'+screen+'-12345678.js',dest,{},root=root,observe=observe)
            result=slots.describe({'source':'Continued.{0}'},evidence)
            if screen == 'TrialView': self.assertIn('not a bare date', result['{0}'])
            else: self.assertEqual(result,{})

    def test_public_interest_scope(self):
        data=b'function f(a){return `${a.name} | ${a.publicInterest??"low"} public interest`}'
        root=game._parse(data,'test.js').root_node
        for screen in ('ExhibitArtView', 'Other'):
            evidence={}
            slots.collect(screen,root,data,game._walk,game._name,game._literal,game._decode_segment,evidence)
            result=slots.describe({'source':'{0} | {1} public interest'},evidence)
            if screen == 'ExhibitArtView': self.assertIn('not a quantity',result['{1}'])
            else: self.assertEqual(result,{})

    def test_verified_case_reference_and_related_values(self):
        src='''function f(e,n,t,o){const u=e.cases[n], other=e.cases[o], l=o&&!t.payload.offeredCharges.length?[...u.charges??[]]:t.payload.offeredCharges;const {incarcerationMonths:i}=t.payload;const v=create();const y={offerId:v,offeredCharges:[...l],incarcerationMonths:i};return [`Case ${u.caseNumber??n}`,`Wrong ${other.caseNumber??n}`,`Offer ${v.slice(0,8)} on ${l.join(", ")} (${i}mo)`,`Wins ${e.career.metrics.consecutiveWins??0}`]}'''
        ev,_,_,_=self.collect(src)
        self.assertEqual(slots.describe({'source':'Case {0}'},ev),{'{0}':'case number or case identifier'})
        self.assertEqual(slots.describe({'source':'Wrong {0}'},ev),{})
        self.assertEqual(slots.describe({'source':'Offer {0} on {1} ({2}mo)'},ev),{'{0}':'shortened plea offer identifier','{1}':'list of criminal charges','{2}':'number of months of incarceration'})
        self.assertEqual(slots.describe({'source':'Wins {0}'},ev),{'{0}':'number of consecutive wins'})

    def test_same_record_case_id_fallback(self):
        src='''function f(r,n,x){return [{type:"defendant_silent",caseId:n,message:`On ${r.caseNumber??n}, the defendant remained silent.`},{caseId:x,message:`Other ${r.caseNumber??n}`},{otherId:n,message:`Not ${r.caseNumber??n}`},{caseId:n,message:`Wrong ${r.amount??n}`}]}'''
        ev,_,_,_=self.collect(src)
        self.assertEqual(slots.describe({'source':'On {0}, the defendant remained silent.'},ev),{'{0}':'case number or case identifier'})
        for value in ('Other {0}','Not {0}','Wrong {0}'):
            self.assertEqual(slots.describe({'source':value},ev),{})
        ev,_,_,_=self.collect('function f(r,n){n="other";return {caseId:n,message:`On ${r.caseNumber??n}`}}')
        self.assertEqual(slots.describe({'source':'On {0}'},ev),{})

    def test_hearing_date_from_confirmed_record_fields_and_caption(self):
        src='''function f(r,e){const day=offset(e.currentDate,3);const event={date:day,hearingDate:day};const cap=`State v. ${r.defendant?.name??"the defendant"}${r.caseNumber?` (${r.caseNumber})`:""}`;return [`Set ${day}`,`Caption ${cap}`,`Wrong ${`State v. ${r.defendant?.name??"the defendant"}${e.caseNumber?` (${e.caseNumber})`:""}`}`]}'''
        ev,_,_,_=self.collect(src)
        self.assertEqual(slots.describe({'source':'Set {0}'},ev),{'{0}':'hearing date'})
        self.assertEqual(slots.describe({'source':'Caption {0}'},ev),{'{0}':'case caption containing defendant name and optional case number, not a person name or date'})
        self.assertEqual(slots.describe({'source':'Wrong {0}'},ev),{})
        ev,_,_,_=self.collect('function f(e){const day=offset(e.currentDate,3);return `Set ${day}`}')
        self.assertEqual(slots.describe({'source':'Set {0}'},ev),{})

    def test_compatible_case_evidence_only(self):
        source='Case {0}'
        evidence={source:{('case number',),('case number or case identifier',)}}
        self.assertEqual(slots.describe({'source':source},evidence),{'{0}':'case number or case identifier'})
        evidence[source].add((None,))
        self.assertEqual(slots.describe({'source':source},evidence),{})
        evidence[source]={("case number",),("date",)}
        self.assertEqual(slots.describe({'source':source},evidence),{})

    def test_unambiguous_single_call_parameter_and_expiry(self):
        src='''const make=(kind,title)=>`Hearing ${kind} on ${title}`;function f(x){return make(x.hearingType,x.caseNumber)}'''
        ev,_,_,_=self.collect(src)
        self.assertEqual(slots.describe({'source':'Hearing {0} on {1}'},ev),{'{0}':'hearing type','{1}':'case number'})
        ev,_,_,_=self.collect(src+'function g(y){return make(y.other,y.other)}')
        self.assertEqual(slots.describe({'source':'Hearing {0} on {1}'},ev),{})
        ev,_,_,_=self.collect(src+'function g(){return make}')
        self.assertEqual(slots.describe({'source':'Hearing {0} on {1}'},ev),{})
        ev,_,_,_=self.collect(src+'const other=1;export {other as make}')
        self.assertEqual(slots.describe({'source':'Hearing {0} on {1}'},ev),{'{0}':'hearing type','{1}':'case number'})
        ev,_,_,_=self.collect(src+'export {make}')
        self.assertEqual(slots.describe({'source':'Hearing {0} on {1}'},ev),{})
        ev,_,_,_=self.collect('function f(e,days){const deadline=e.expiresOn;return `Offer ${days}d (${deadline.slice(0,10)})`}')
        self.assertEqual(slots.describe({'source':'Offer {0}d ({1})'},ev),{'{0}':'number of days remaining until expiration','{1}':'expiration date'})
        ev,_,_,_=self.collect('function f(e,days){const deadline=e.caseNumber;return `Offer ${days}d (${deadline.slice(0,10)})`}')
        self.assertEqual(slots.describe({'source':'Offer {0}d ({1})'},ev),{'{0}':'number of days'})

    def test_specific_fields_and_opaque_name(self):
        evidence,_,_,_=self.collect('function f(a){const x=a.defendant.name;return `Case ${a.caseNumber}: ${x}; ${a.name}; ${a.dueDate}; ${a.overcrowdingPercent.toFixed(1)}%`;}')
        self.assertEqual(slots.describe({'source':'Case {0}: {1}; {2}; {3}; {4}%'},evidence),
            {'{0}':'case number','{1}':'defendant name','{3}':'due date','{4}':'percentage'})

    def test_votes_and_ground_threshold(self):
        evidence, _, _, _ = self.collect('function f(d,x){return [`Votes ${d.guiltyVotes} / ${d.notGuiltyVotes} of ${d.guiltyVotes+d.notGuiltyVotes}`, `Strength ${d.totalStrength} / threshold ${d.thresholdApplied}`, `Cross ${d.guiltyVotes+x.notGuiltyVotes}`, `Mixed ${d.guiltyVotes+d.unknown}`, `String ${"x"+d.guiltyVotes}`, `Duplicate ${d.guiltyVotes+d.guiltyVotes}`];}')
        self.assertEqual(slots.describe({'source':'Votes {0} / {1} of {2}'}, evidence), {'{0}':'number of guilty votes', '{1}':'number of not-guilty votes', '{2}':'total number of guilty and not-guilty votes'})
        self.assertEqual(slots.describe({'source':'Strength {0} / threshold {1}'}, evidence), {'{0}':'total strength','{1}':'applicable threshold'})
        for source in ('Cross {0}', 'Mixed {0}', 'String {0}', 'Duplicate {0}'):
            self.assertEqual(slots.describe({'source':source}, evidence), {})

    def test_same_source_conflict_and_unknown(self):
        evidence,_,_,_=self.collect('function f(a,b){return [`Open ${a.caseNumber}`,`Open ${b.label}`];}')
        self.assertEqual(slots.describe({'source':'Open {0}'},evidence),{})

    def test_currency_formatter_verified_and_shadowed(self):
        evidence,_,_,_=self.collect('function ep(e){return e.toLocaleString("en-US",{style:"currency",currency:"USD",maximumFractionDigits:e>=1e3?0:2})}function f(x){return `Paid ${ep(x)}`}function g(ep,x){return `Other ${ep(x)}`}function h(x){return `Balance ${x.checkingBalanceUSD.toLocaleString("en-US",{style:"currency",currency:"USD"})}`}')
        self.assertEqual(slots.describe({'source':'Paid {0}'},evidence),{'{0}':'amount in dollars'})
        self.assertEqual(slots.describe({'source':'Other {0}'},evidence),{})
        self.assertEqual(slots.describe({'source':'Balance {0}'},evidence),{'{0}':'checking account balance in dollars'})

    def test_different_formatter_and_lexical_block(self):
        evidence,_,_,_=self.collect('function ep(e){return e.toLocaleString("en-US",{style:"currency",currency:"EUR"})}function f(a){if(a){const x=a.caseNumber;}return [`EUR ${ep(a)}`,`Hidden ${x}`]}')
        self.assertEqual(slots.describe({'source':'EUR {0}'},evidence),{})
        self.assertEqual(slots.describe({'source':'Hidden {0}'},evidence),{})

    def test_observer_unknown_and_dedup(self):
        evidence,observe,root,data=self.collect('function f(a){return `Case ${a.caseNumber}`;}')
        template=next(n for n in game._walk(root) if n.type=='template_substitution')
        expr=template.named_children[0]
        observe('Case {0}',[expr]);self.assertEqual(slots.describe({'source':'Case {0}'},evidence),{'{0}':'case number'})
        observe('Case {0}',[None]);self.assertEqual(slots.describe({'source':'Case {0}'},evidence),{})
        observe('Other {1}',[expr]);self.assertNotIn('Other {1}',evidence)

    def test_payment_client_local_binding_and_closure_write(self):
        source = 'function f(store){const b=store.retainedClients.find(x=>x.id);if(b){return `Paid by ${b.name}`;}}'
        evidence,_,_,_=self.collect(source)
        self.assertEqual(slots.describe({'source':'Paid by {0}'},evidence),{'{0}':'client name'})
        source = 'function f(store){let b=store.retainedClients.find(x=>x.id);function alter(){b=null}return `Paid by ${b.name}`;}'
        evidence,_,_,_=self.collect(source)
        self.assertEqual(slots.describe({'source':'Paid by {0}'},evidence),{})

    def test_static_units_do_not_treat_unknown_as_count(self):
        evidence,_,_,_=self.collect('function f(x){return [`${x} days`, `${x}%`, `${x.length}`, `$${x}`]}')
        self.assertEqual(slots.describe({'source':'{0} days'},evidence),{'{0}':'number of days'})
        self.assertEqual(slots.describe({'source':'{0}%'},evidence),{'{0}':'percentage'})
        self.assertEqual(slots.describe({'source':'{0}'},evidence),{})
        self.assertEqual(slots.describe({'source':'${0}'},evidence),{'{0}':'amount in dollars'})

    def test_arrow_formatter(self):
        evidence,_,_,_=self.collect('const cash=x=>x.toLocaleString("en-US",{style:"currency",currency:"USD"});function f(y){return `Cash ${cash(y)}`}')
        self.assertEqual(slots.describe({'source':'Cash {0}'},evidence),{'{0}':'amount in dollars'})

    def test_expert_collection_alias_and_shadow(self):
        evidence,_,_,_=self.collect('function f(a){const g=a.experts||[];return ()=>{const y=g.find(v=>v.id);return `Expert ${y.name}`}}')
        self.assertEqual(slots.describe({'source':'Expert {0}'},evidence),{'{0}':'expert name'})
        evidence,_,_,_=self.collect('function f(a){const g=a.experts||[];return g=>{const y=g.find(v=>v.id);return `Expert ${y.name}`}}')
        self.assertEqual(slots.describe({'source':'Expert {0}'},evidence),{})

    def test_levels_wrappers_shadow_and_counts(self):
        evidence,_,_,_=self.collect('function f(h,C){return [`${String(h.priority).toUpperCase()} PRIORITY`, `${C.length} Relationships`, `Votes ${h.expectedGuiltyVotes}/${h.expectedNotGuiltyVotes}`, `Review ${h.standardOfReview.toLowerCase()}`]} function g(String,h){return `Shadow ${String(h.priority)}`} function j(h){const String=x=>x.label;return `Local ${String(h.priority)}`}')
        self.assertEqual(slots.describe({'source':'{0} PRIORITY'},evidence),{'{0}':'priority level'})
        self.assertEqual(slots.describe({'source':'{0} Relationships'},evidence),{'{0}':'total number of relationships, not an ordinal'})
        self.assertEqual(slots.describe({'source':'Votes {0}/{1}'},evidence),{'{0}':'expected number of guilty votes','{1}':'expected number of not-guilty votes'})
        self.assertEqual(slots.describe({'source':'Review {0}'},evidence),{'{0}':'standard of review'})
        for source in ('Shadow {0}','Local {0}'):self.assertEqual(slots.describe({'source':source},evidence),{})

    def test_case_number_fallback_same_object_only(self):
        evidence,_,_,_=self.collect('function f(a,b){return [`On ${a.caseNumber??a.id}`, `Other ${a.caseNumber??b.id}`, `Unknown ${a.other??a.id}`]}')
        self.assertEqual(slots.describe({'source':'On {0}'},evidence),{'{0}':'case number or case identifier'})
        for source in ('Other {0}','Unknown {0}'):self.assertEqual(slots.describe({'source':source},evidence),{})
    def test_enum_replace_and_partial_convictions(self):
        evidence,_,_,_=self.collect('function f(x,a){return [`Review ${x.standardOfReview.replace(/_/g," ")}`, `Bad ${x.standardOfReview.replace(/x/g," ")}`, `Convictions ${a.length} of your prior convictions.`]}')
        self.assertEqual(slots.describe({'source':'Review {0}'},evidence),{'{0}':'standard of review'})
        self.assertEqual(slots.describe({'source':'Bad {0}'},evidence),{})
        self.assertEqual(slots.describe({'source':'Convictions {0} of your prior convictions.'},evidence),{'{0}':'number of prior convictions in this subset, not the total number of prior convictions'})
    def test_verified_charge_formatter_import_and_case_origin(self):
        source='''import {W as fmt} from "./index-12345678.js";
function good(e){const x=Object.values(e.practice?.cases||{})[0];return `Charge ${fmt(x.charges[0])}`}
function unknown(e,fn){const x=Object.values(e.practice?.cases||{})[0];return `Unknown ${fn(x.charges[0])}`}
function money(x){return `Money ${fmt(x.charges[0])}`}
function shadow(e,fmt){const x=Object.values(e.practice?.cases||{})[0];return `Shadow ${fmt(x.charges[0])}`}
function fake(Object,e){const x=Object.values(e.practice?.cases||{})[0];return `Fake ${fmt(x.charges[0])}`}'''
        data=source.encode(); root=game._parse(data,'test').root_node; evidence={}
        slots.collect('test',root,data,game._walk,game._name,game._literal,game._decode_segment,evidence,('index-12345678.js',{'W'}))
        self.assertEqual(slots.describe({'source':'Charge {0}'},evidence),{'{0}':'criminal charge name, not the number of charges'})
        for value in ('Unknown {0}','Money {0}','Shadow {0}','Fake {0}'):
            self.assertEqual(slots.describe({'source':value},evidence),{})
        other={};slots.collect('test',root,data,game._walk,game._name,game._literal,game._decode_segment,other,('index-other.js',{'W'}))
        self.assertEqual(slots.describe({'source':'Charge {0}'},other),{})
    def test_known_icon_component_single_name(self):
        data=b'''import{j as e}from "./react-vendor-12345678.js";e.jsx(C,{name:"check-circle",size:"sm"});e.jsx(C,{name:"check-circle"});e.jsx(Person,{name:"Mary Jane"});'''
        dest={};game._script_candidates(data,'release/build/assets/LawSchoolDashboard-12345678.js',dest,{})
        values={x.source for x in dest.values()}
        self.assertNotIn('check-circle',values);self.assertIn('Mary Jane',values)
