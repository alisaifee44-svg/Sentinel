import unittest
from unittest.mock import patch
import groq_input as entry


class EntryTest(unittest.TestCase):
    def test_format(self):
        for v in ['  gsk_aBc  ', '“gsk_aBc”', 'GROQ_API_KEY="gsk_aBc"', 'Bearer gsk_aBc', '\ufeffgsk_\u200baBc']:
            self.assertEqual(entry.clean(v),'gsk_aBc')

    def test_invalid(self):
        for v in ['\x16','eyJExample','gsk_abc…','gsk_abc***','gsk_a bc','gsk_abc\nmore']:
            with self.assertRaises(ValueError):
                entry.clean(v)

    @patch.object(entry,'prompt',side_effect=['\x16','gsk_fresh'])
    def test_fresh_and_retry(self,prompt):
        self.assertEqual(entry.read_key('gsk_old',True),'gsk_fresh')
        self.assertEqual(prompt.call_count,2)

    @patch.object(entry,'prompt',return_value='')
    def test_skip(self,prompt):
        self.assertEqual(entry.read_key('gsk_old',True),'')
