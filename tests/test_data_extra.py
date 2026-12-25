import unittest
import game


class QuestionDisplayTests(unittest.TestCase):
    def test_quiz_text_is_collected_without_changing_original(self):
        source = b'''const quiz=[{id:"q1",stem:"When is the probable cause hearing due?",choices:["Within forty-eight hours", "After thirty days"],answer:0,explanation:"The court must act promptly."}];'''
        found = {}
        game._script_candidates(source, 'release/build/assets/index-12345678.js', found, {})
        texts = {item.source for item in found.values()}
        self.assertIn('When is the probable cause hearing due?', texts)
        self.assertIn('Within forty-eight hours', texts)
        self.assertIn('After thirty days', texts)
        self.assertIn('The court must act promptly.', texts)
        self.assertIn(b'answer:0', source)

    def test_versus_questions_and_choices_keep_answer_identity(self):
        source = b'''const Ye={FOUNDATION:[{q:"You were not present at the scene, correct?",a:"That is correct."}]};const x={proceduralHooks:[{id:"bail",prompt:"What is your response to the bail request?",correctResponse:"Argue community ties",options:["Argue community ties","Concede the request"]}]};'''
        found = {}
        game._script_candidates(source, 'release/build/assets/VersusApp-12345678.js', found, {})
        texts = {item.source for item in found.values()}
        for text in ('You were not present at the scene, correct?', 'That is correct.', 'Argue community ties', 'Concede the request'):
            self.assertIn(text, texts)
        self.assertIn(b'correctResponse:"Argue community ties"', source)


if __name__ == '__main__':
    unittest.main()
