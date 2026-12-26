import unittest
from types import SimpleNamespace
from collections import defaultdict
import game, context_recovery

class ContextRecoveryTests(unittest.TestCase):
    def fixture(self, source):
        data=('import {j} from "./react-vendor-12345678.js";'+source).encode()
        path='release/build/assets/Test-Abcdef12.js'; dest={}; groups=defaultdict(dict)
        game._script_candidates(data,path,dest,groups)
        root=game._parse(data,path).root_node;aliases,_=game._jsx_imports(root,data)
        hints=context_recovery.collect(path,root,data,aliases,groups,game._walk,game._name,game._literal,game._jsx_parts)
        return data,dest,groups,hints

    def test_parent_label_only_without_crossing_branch_or_function_call(self):
        _,dest,groups,hints=self.fixture('''const View=()=>j.jsx(Panel,{title:"Case Overview",children:j.jsxs("div",{children:[j.jsx("span",{children:"Offer"}), flag?j.jsx("span",{children:"Conditional"}):null,j.jsx("span",{children:format("Transformed")})]})});''')
        by={x.source:x for x in dest.values()}
        self.assertEqual(hints.get((by['Offer'].group,by['Offer'].position[1])),'Case Overview')
        self.assertNotIn((by['Conditional'].group,by['Conditional'].position[1]),hints)
        self.assertNotIn('Transformed',by)

    def test_identifier_binding_not_misattributed(self):
        _,dest,groups,hints=self.fixture('''const value="Detached value";const View=()=>j.jsx(Panel,{title:"Case Overview",children:j.jsxs("div",{children:[j.jsx("span",{children:value})]})});''')
        entry=next(x for x in dest.values() if x.source=='Detached value')
        self.assertNotIn((entry.group,entry.position[1]),hints)

    def test_shared_same_file_only_when_proven_distinct_labels(self):
        data,dest,groups,hints=self.fixture('''const View=()=>j.jsxs("div",{children:[j.jsx(A,{title:"Custody",children:j.jsxs("p",{children:[j.jsx("span",{children:"Open"})]})}),j.jsx(B,{title:"Payment",children:j.jsxs("p",{children:[j.jsx("span",{children:"Open"})]})})]});''')
        ordered=list(dest.values()); entries=[x.entry() for x in ordered]; selected={e['id']:x for e,x in zip(entries,ordered)}
        normalized={g:[items[k] for k in sorted(items)] for g,items in groups.items()}
        kinds,shared=context_recovery.kinds_and_shared(entries,selected,normalized,hints)
        current=next(e for e in entries if e['source']=='Open')
        self.assertEqual(kinds[current['id']],'shared');self.assertIn(current['id'],shared)

    def test_related_is_separate_and_depth_zero_is_empty(self):
        c=game._Candidate('Offer','ctx','key',(),2,1,group=('a','ui',1),position=(1,2));e=c.entry()
        scan=SimpleNamespace(_context_shared=set(),_context_positions={},_context_related={e['id']:[{'source':'Case Overview','context':'parent'}]},_context_groups={},_candidates={e['id']:c})
        self.assertEqual(game.batch_context(scan,[e],0),[])
        window=game.batch_context(scan,[e],1)[0]
        self.assertEqual(window['related'][0]['source'],'Case Overview');self.assertEqual(window['before'],[]);self.assertEqual(window['after'],[])
        scan._context_shared.add(e['id']);self.assertEqual(game.batch_context(scan,[e],1),[])
