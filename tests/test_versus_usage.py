import unittest
import versus_usage

class VersusUsageTests(unittest.TestCase):
 def hint(self,key,source):return versus_usage.describe({'key':'renderer/VersusApp/'+key,'source':source})
 def test_opposing_difficulty_and_bail(self):
  self.assertIn('difficulty',self.hint('p/children','Against opposing counsel — {0}'))
  hint=self.hint('game data/options','Argue OR — community ties, no FTAs')
  self.assertIn('own recognizance',hint);self.assertIn('history of failure to appear',hint)
  self.assertIn('withdrawing from representation',self.hint('game data/options','Withdraw counsel'))
 def test_intro_count_and_alternatives(self):
  hint=self.hint('visible sentence/text','Members of the panel: this is {0} against {1}, on {2}. {3} is represented by {4}.')
  self.assertIn('{2} is the number of charges',hint);self.assertIn('complete alternative',hint)
  self.assertIsNone(self.hint('court introduction','Members of the panel: against {0}, on {1} counts.'))
 def test_jury_rulings(self):
  hint=self.hint('game data/explanation','The challenge is denied. The objection carries under GR 37.')
  self.assertIn('an objection may oppose',hint);self.assertIn('allowed or denied',hint)
  self.assertIn('motion type, legal ground, and the exhibit',self.hint('p/children','A motion is three choices: the '))
  self.assertIsNone(self.hint('game data/options','Motion with three grounds'))
 def test_summary_and_separate_uses(self):
  hint=self.hint('visible data/case summary','Robbery: a six-pack ID and withheld evidence.')
  self.assertIn('six-photo',hint);self.assertIn('does not say',hint)
  self.assertIn('brisker',self.hint('visible data/case summary','Punchier match.'))
  self.assertIsNone(versus_usage.describe({'key':'renderer/Other/game data/options','source':'Withdraw counsel'}))
  self.assertIsNone(self.hint('game data/text','I challenge you to a chess match.'))
  self.assertIsNone(self.hint('game data/text','The suspect resisted arrest.'))
  self.assertIsNone(self.hint('game data/text','Next matter'))
  self.assertIsNone(self.hint('game data/reason','The challenge is denied because the warrant was valid.'))
 def test_ground_discovery_and_standing_are_scoped(self):
  self.assertIn('legal basis',self.hint('span/children','ground'))
  self.assertIn('not a physical location',self.hint('motion ruling','Denied. The ground fails. I do not reach that.'))
  self.assertIn('declining to reach',self.hint('motion ruling','Denied. The ground fails. I do not reach that.'))
  self.assertIn('defense serves demands',self.hint('span/children','demands'))
  self.assertIn('State produces evidence',self.hint('component/children','Produce'))
  self.assertIn('State produces evidence',self.hint('div/children','Produced to the defense ({0})'))
  self.assertIn('Courtroom credibility',self.hint('span/children','Standing with the court'))
  self.assertIn('not a ruling',self.hint('component/children','The defense may be heard'))
  self.assertIsNone(self.hint('game data/s1/text','The ball fell to the ground.'))
  self.assertIsNone(self.hint('game data/s1/text','We sell fresh produce.'))
  self.assertIsNone(self.hint('game data/s1/text','I was standing with the court.'))
  self.assertIsNone(versus_usage.describe({'key':'renderer/Other/span/children','source':'ground'}))
 def test_next_matter_resistance_and_standing(self):
  self.assertIn('same case',self.hint('component/children','Next matter'))
  self.assertIn('schedules this case',self.hint('component/children','Set the matter for trial'))
  self.assertIn('did not oppose',self.hint('motion ruling','Counsel does not resist.'))
  self.assertIn('not the verdict',self.hint('div/title','How much weight the bench gives you.'))
if __name__=='__main__':unittest.main()
