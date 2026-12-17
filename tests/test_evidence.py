import unittest

from evidence_checker import evidence as e

PAGE = ('<html><head><title>Nova Sofa</title></head><body><nav>Home Shop</nav>'
        '<article><h1>Nova sofa launched</h1><p>Published 3 December 2026</p>'
        '<p>We design and produce the Nova sofa in our own workshop in Graz.</p></article>'
        '<div style="display:none">Hidden 1 January 2020</div>'
        '<footer>Copyright 12.01.2019</footer></body></html>')


class DocumentTest(unittest.TestCase):
    def setUp(self):
        self.doc = e.Document(PAGE)

    def test_hidden_text_is_not_read(self):
        self.assertNotIn('Hidden', self.doc.text)

    def test_navigation_and_footer_are_marked_as_furniture(self):
        furniture = [b['text'] for b in self.doc.blocks if b['furniture']]
        self.assertEqual(furniture, ['Home Shop', 'Copyright 12.01.2019'])

    def test_quote_must_be_in_the_main_content(self):
        self.assertEqual(self.doc.locate('We design and produce the Nova sofa', content_only=True), [4])
        self.assertEqual(self.doc.locate('Copyright', content_only=True), [])

    def test_dates_in_several_formats(self):
        found = e.dates_in('Published 3 December 2026 and 12.01.2019')
        self.assertEqual(sorted(d.isoformat() for d in found), ['2019-01-12', '2026-12-03'])


class ProductionClaimTest(unittest.TestCase):
    def test_first_person_production_counts(self):
        self.assertTrue(e.says_it_produces('We design and produce the Nova sofa in our own workshop',
                                           'Nova Moebel', 'novamoebel.example'))

    def test_production_by_partners_does_not_count(self):
        self.assertFalse(e.says_it_produces('Designed in Italy, made by partners', 'Nova', 'nova.example'))


if __name__ == '__main__':
    unittest.main()
