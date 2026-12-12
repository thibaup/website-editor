"""Preservation regressions for HTML editors. All writes use temporary files."""

import sys
import tempfile
import unittest
from pathlib import Path

from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import utils


class HTMLPreservationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='html-preservation-')
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / 'page.html'

    def put(self, markup):
        self.path.write_text(markup, encoding='utf-8')
        return self.path

    def soup(self):
        return BeautifulSoup(self.path.read_text(encoding='utf-8'), 'html.parser')

    def assert_saved(self, result):
        success, error = result
        self.assertTrue(success, error)

    def assert_rejected_unchanged(self, callback):
        before = self.path.read_bytes()
        success, error = callback()
        self.assertFalse(success)
        self.assertTrue(error)
        self.assertEqual(self.path.read_bytes(), before)

    def header_page(self):
        self.put('''<!DOCTYPE html><html><body><nav class="main-nav"><ul>
        <li class="menu-item-has-children"><a>Clubrecords</a><ul class="submenu">
        <!-- manual category marker -->
        <li class="menu-item-has-children" data-cat="B"><a>Meisjes</a><ul class="submenu">
          <li data-type="high"><a href="/html/clubrecords/Meisjes/Hoog.html" aria-label="High">Hoog</a></li>
        </ul></li>
        <li class="foreign"><a href="/other.html">Other</a></li>
        <li class="menu-item-has-children" data-cat="A"><a>Jongens</a><ul class="submenu">
          <li data-type="low"><a href="/html/clubrecords/Jongens/Laag.html" target="_self">Laag</a></li>
          <!-- manual type marker -->
          <li class="foreign"><a href="/help.html">Help</a></li>
          <li data-type="high"><a href="/html/clubrecords/Jongens/Hoog.html" rel="external">Hoog</a></li>
        </ul></li>
        </ul></li></ul></nav><aside data-preserve="yes">Aside</aside></body></html>''')

    def test_navigation_reorders_existing_nodes_without_rebuilding_them(self):
        self.header_page()
        self.assertTrue(utils._header_write_from_order(self.path, None, {
            'Jongens': ['Hoog', 'Laag', 'Nieuw'], 'Meisjes': ['Hoog']}))
        soup = self.soup()
        categories = soup.select('nav .submenu > li.menu-item-has-children')
        self.assertEqual([li.a.get_text(strip=True) for li in categories], ['Jongens', 'Meisjes'])
        boys = categories[0]
        self.assertEqual(boys['data-cat'], 'A')
        self.assertEqual([a.get_text(strip=True) for a in boys.select('ul > li > a')
                          if a.get('href', '').startswith('/html/clubrecords/')],
                         ['Hoog', 'Laag', 'Nieuw'])
        self.assertEqual(boys.select_one('li[data-type="high"] a')['rel'], ['external'])
        self.assertEqual(boys.select_one('li[data-type="low"] a')['target'], '_self')
        self.assertEqual(soup.select_one('li.foreign a[href="/help.html"]').text, 'Help')
        self.assertEqual(soup.select_one('li.foreign a[href="/other.html"]').text, 'Other')
        self.assertIn('manual type marker', str(soup))
        self.assertEqual(soup.aside['data-preserve'], 'yes')

    def test_navigation_removal_preserves_unmanaged_links(self):
        self.header_page()
        self.assertTrue(utils._header_write_from_order(self.path, None, {'Jongens': ['Laag']}))
        soup = self.soup()
        self.assertIsNone(soup.select_one('a[href="/html/clubrecords/Jongens/Hoog.html"]'))
        self.assertIsNotNone(soup.select_one('a[href="/html/clubrecords/Meisjes/Hoog.html"]'))
        self.assertIsNotNone(soup.select_one('a[href="/help.html"]'))

    def test_navigation_rejects_removal_of_link_with_custom_children(self):
        self.header_page()
        markup = self.path.read_text(encoding='utf-8').replace(
            'rel="external">Hoog</a></li>',
            'rel="external">Hoog</a><small>Hand-maintained note</small></li>')
        self.path.write_text(markup, encoding='utf-8')
        before = self.path.read_bytes()
        with self.assertRaises(ValueError):
            utils._header_write_from_order(self.path, None, {'Jongens': ['Laag']})
        self.assertEqual(self.path.read_bytes(), before)

    def test_navigation_noop_keeps_original_bytes(self):
        self.header_page()
        original = self.path.read_bytes()
        self.assertTrue(utils._header_write_from_order(self.path, None, {
            'Meisjes': ['Hoog'], 'Jongens': ['Laag', 'Hoog']}))
        self.assertEqual(self.path.read_bytes(), original)

    def record_page(self, row=None, notice=''):
        row = row or ('<tr id="record" data-owner="club"><td>100m</td><td data-mark="yes">Ann</td>'
                      '<td>12.50</td><td>Bornem</td><td>2026-05-17</td></tr>')
        self.put('<!doctype html><html><head><title>Clubrecords Test - Sparta Bornem</title></head>'
                 '<body><main class="container"><h1>Test</h1>' + notice +
                 '<div class="table-responsive"><table class="records-table" data-records-format="2" data-info="kept">'
                 '<thead><tr><th data-label="yes">Discipline</th></tr></thead>'
                 '<tbody><!-- record marker -->' + row +
                 '<tr class="separator"><th colspan="5">Unmanaged heading</th></tr></tbody>'
                 '</table></div><aside>Unrelated</aside></main></body></html>')

    def save_records(self, data):
        return utils.records_save_html(self.path, data['records'], data['prefix'],
                                       data['email'], data['general_messages'], 'Test')

    def test_records_unchanged_rich_notice_and_row_preserve_their_positions(self):
        self.record_page(notice='<p class="record-notice" data-owner="club">Keep <strong>rich</strong></p>')
        data = utils.records_parse_html(self.path)
        self.assert_saved(self.save_records(data))
        soup = self.soup()
        self.assertLess(str(soup.main).index('data-owner="club">Keep'),
                        str(soup.main).index('class="table-responsive"'))
        self.assertEqual(soup.select_one('p.record-notice strong').text, 'rich')
        self.assertEqual(soup.select_one('tr#record')['data-owner'], 'club')
        self.assertEqual(soup.select_one('td[data-mark]')['data-mark'], 'yes')
        self.assertIn('record marker', str(soup))
        self.assertIsNotNone(soup.select_one('tr.separator th[colspan="5"]'))

    def test_record_edit_keeps_cell_and_table_attributes_and_foreign_rows(self):
        self.record_page()
        data = utils.records_parse_html(self.path)
        data['records'][0]['performance'] = '12.40'
        self.assert_saved(self.save_records(data))
        soup = self.soup()
        self.assertEqual(soup.select_one('tr#record')['data-owner'], 'club')
        self.assertEqual(soup.select_one('table.records-table')['data-info'], 'kept')
        self.assertEqual(soup.select_one('td[data-mark]')['data-mark'], 'yes')
        self.assertEqual(soup.select_one('tr#record td:nth-of-type(3)').text, '12.40')
        self.assertEqual(soup.select_one('thead th')['data-label'], 'yes')
        self.assertEqual(soup.select_one('tr.separator th').text, 'Unmanaged heading')

    def test_records_reject_destructive_rich_cell_edit(self):
        row = ('<tr><td>100m</td><td><strong data-person="yes">Ann</strong></td>'
               '<td>12.50</td><td>Bornem</td><td>2026</td></tr>')
        self.record_page(row=row)
        data = utils.records_parse_html(self.path)
        data['records'][0]['names'] = ['Bea']
        self.assert_rejected_unchanged(lambda: self.save_records(data))

    def test_records_reject_removal_of_custom_row(self):
        self.record_page()
        data = utils.records_parse_html(self.path)
        data['records'] = []
        self.assert_rejected_unchanged(lambda: self.save_records(data))

    def test_records_reject_removal_of_row_with_foreign_comment(self):
        row = ('<tr><td>100m</td><td>Ann</td><td>12.50</td><td>Bornem</td>'
               '<td>2026</td><!-- preserved row marker --></tr>')
        self.record_page(row=row)
        data = utils.records_parse_html(self.path)
        data['records'] = []
        self.assert_rejected_unchanged(lambda: self.save_records(data))

    def test_records_reject_edit_of_cell_with_comment(self):
        row = ('<tr><td>100m</td><td>Ann<!-- preserve here --></td><td>12.50</td>'
               '<td>Bornem</td><td>2026</td></tr>')
        self.record_page(row=row)
        data = utils.records_parse_html(self.path)
        data['records'][0]['names'] = ['Bea']
        self.assert_rejected_unchanged(lambda: self.save_records(data))

    def test_records_contact_link_custom_attributes_survive_update(self):
        self.record_page(notice='<p class="record-notice" data-role="contact">Mail '
                         '<a href="mailto:old@example.org" title="contact">old@example.org</a></p>')
        data = utils.records_parse_html(self.path)
        data['email'] = 'new@example.org'
        self.assert_saved(self.save_records(data))
        link = self.soup().select_one('p[data-role="contact"] a')
        self.assertEqual(link['title'], 'contact')
        self.assertEqual(link['href'], 'mailto:new@example.org')

    def test_records_reject_custom_contact_deletion(self):
        self.record_page(notice='<p class="record-notice">Mail '
                         '<a href="mailto:old@example.org" title="contact">old@example.org</a></p>')
        data = utils.records_parse_html(self.path)
        data['prefix'] = data['email'] = ''
        self.assert_rejected_unchanged(lambda: self.save_records(data))

    def test_records_noop_keeps_original_bytes(self):
        self.record_page()
        original = self.path.read_bytes()
        self.assert_saved(self.save_records(utils.records_parse_html(self.path)))
        self.assertEqual(self.path.read_bytes(), original)

    def test_records_legacy_noop_keeps_handwritten_title_and_combined_row(self):
        self.put('<!DOCTYPE html><html><head><title>Clubrecords Indoor Benjamins Dames '
                 '- Sparta Bornem</title></head><body><main class="container">'
                 '<h1>benjamins dames</h1><div class="table-responsive">'
                 '<table class="records-table"><tbody><tr><td>60m</td><td>Ann<br>Bea</td>'
                 '<td>10.1<br>10.2</td><td>Bornem</td><td>2026</td></tr></tbody></table>'
                 '</div></main></body></html>')
        data = utils.records_parse_html(self.path)
        self.assertEqual(len(data['records']), 2)
        original = self.path.read_bytes()
        self.assert_saved(utils.records_save_html(
            self.path, data['records'], data['prefix'], data['email'],
            data['general_messages'], 'benjamins dames'))
        self.assertEqual(self.path.read_bytes(), original)
        data['records'][1]['performance'] = '10.0'
        self.assert_saved(utils.records_save_html(
            self.path, data['records'], data['prefix'], data['email'],
            data['general_messages'], 'benjamins dames'))
        soup = self.soup()
        self.assertEqual(soup.title.text, 'Clubrecords Indoor Benjamins Dames - Sparta Bornem')
        self.assertEqual(soup.select_one('table.records-table')['data-records-format'], '2')
        self.assertEqual(len(soup.select('table.records-table tbody tr')), 2)

    def test_records_legacy_scaffold_edit_converts_ties_and_escaped_relay_breaks(self):
        self.put('<html><body><main class="container"><table class="records-table">'
                 '<tbody><!-- keep marker -->'
                 '<tr><td>100m</td><td>Ann<br>Bea</td><td>12.50</td><td>Bornem</td><td>2026</td></tr>'
                 '<tr><td>4x100m</td><td>A&lt;br&gt;B&lt;br&gt;C&lt;br&gt;D</td>'
                 '<td>51.25</td><td>Bornem</td><td>2026</td></tr>'
                 '<tr class="foreign"><th>Do not edit</th></tr>'
                 '</tbody></table></main></body></html>')
        parsed = utils.records_parse_html(self.path)
        self.assertEqual(len(parsed['records']), 3)
        self.assert_saved(utils.records_save_html(
            self.path, parsed['records'], 'Contact', 'club@example.org', ['Bericht'], 'Test'))
        soup = self.soup()
        self.assertEqual(soup.select_one('table.records-table')['data-records-format'], '2')
        self.assertEqual(len(soup.select('tbody > tr:not(.foreign)')), 3)
        self.assertEqual(len(soup.select('tbody > tr:nth-of-type(3) td:nth-of-type(2) br')), 3)
        self.assertIsNotNone(soup.select_one('tr.foreign th'))
        self.assertIn('keep marker', str(soup))
        self.assertEqual(utils.records_parse_html(self.path)['records'], parsed['records'])

    def reports_page(self):
        self.put('''<html><body><div id="reports-section">
        <!-- report marker -->
        <h2 data-year="2025">Verslagen 2025</h2><ul class="report-list">
          <li><a href="/docs/2025-05-02.pdf">Meeting 2025-05-02</a></li>
        </ul><p class="outside">Other paragraph</p>
        <h2 data-year="2026">Verslagen 2026</h2><ul class="report-list" data-scope="club">
          <li data-id="jan"><a href="/docs/2026-01-10.pdf" title="January" target="_self">Meeting 2026-01-10</a></li>
          <!-- list marker --><li><span>Unmanaged list item</span></li>
          <li data-id="oct"><a href="/docs/2026-10-12.pdf" aria-label="October">Meeting 2026-10-12</a></li>
        </ul><aside>Not a report</aside></div></body></html>''')

    def test_reports_reorder_preserving_groups_and_foreign_content(self):
        self.reports_page()
        data, error = utils.reports_parse_html(self.path)
        self.assertIsNone(error)
        self.assertEqual([entry['filename'] for entry in data['2026']],
                         ['2026-10-12.pdf', '2026-01-10.pdf'])
        self.assert_saved(utils.reports_save_html(self.path, data))
        soup = self.soup()
        self.assertEqual([h.text for h in soup.select('#reports-section > h2')],
                         ['Verslagen 2026', 'Verslagen 2025'])
        self.assertEqual(soup.select_one('li[data-id="jan"] a')['title'], 'January')
        self.assertEqual(soup.select_one('li[data-id="oct"] a')['aria-label'], 'October')
        self.assertEqual(soup.select_one('ul[data-scope]')['data-scope'], 'club')
        self.assertEqual(soup.select_one('li span').text, 'Unmanaged list item')
        self.assertIsNotNone(soup.select_one('p.outside'))
        self.assertIsNotNone(soup.select_one('aside'))
        self.assertIn('list marker', str(soup))

    def test_reports_removed_year_keeps_foreign_content_not_removed_links(self):
        self.reports_page()
        self.assert_saved(utils.reports_save_html(self.path, {'2026': []}))
        soup = self.soup()
        self.assertIsNotNone(soup.select_one('ul[data-scope="club"] span'))
        self.assertIsNone(soup.select_one('a[href="/docs/2026-01-10.pdf"]'))
        self.assertIsNone(soup.select_one('a[href="/docs/2025-05-02.pdf"]'))
        self.assertIsNotNone(soup.select_one('p.outside'))

    def test_reports_removed_year_keeps_custom_heading_markup(self):
        self.put('<html><body><div id="reports-section">'
                 '<h2>Verslagen <!-- custom -->2026</h2><ul class="report-list">'
                 '<li><a href="/docs/2026.pdf">2026 report</a></li></ul>'
                 '</div></body></html>')
        self.assert_saved(utils.reports_save_html(self.path, {}))
        soup = self.soup()
        self.assertIn('custom', str(soup))
        self.assertIsNotNone(soup.select_one('#reports-section > h2'))
        self.assertIsNone(soup.select_one('a[href="/docs/2026.pdf"]'))

    def test_reports_reject_destructive_rich_anchor_edit(self):
        self.put('<html><body><div id="reports-section"><h2>Verslagen 2026</h2>'
                 '<ul class="report-list"><li><a href="/docs/a.pdf">'
                 '<strong>Important</strong> report</a></li></ul></div></body></html>')
        self.assert_rejected_unchanged(lambda: utils.reports_save_html(self.path, {'2026': [
            {'text': 'Revised report', 'path': '/docs/a.pdf', 'filename': 'a.pdf'}]}))

    def test_reports_noop_keeps_original_bytes(self):
        self.put('<html><body><div id="reports-section">\n'
                 '<h2>Verslagen 2026</h2><ul class="report-list">\n'
                 '<li><a href="/docs/2026-03-15.pdf">Report 2026-03-15</a></li>'
                 '</ul></div></body></html>')
        data, error = utils.reports_parse_html(self.path)
        self.assertIsNone(error)
        original = self.path.read_bytes()
        self.assert_saved(utils.reports_save_html(self.path, data))
        self.assertEqual(self.path.read_bytes(), original)

    def test_reports_invalid_year_is_atomic_and_late_century_dates_sort(self):
        self.reports_page()
        for bad in ('0', '10000', '20xx', '02026'):
            with self.subTest(year=bad):
                self.assert_rejected_unchanged(lambda: utils.reports_save_html(self.path, {bad: []}))
        self.assertEqual(utils._report_date('Year 2100-02-29'), None)
        self.assertEqual(str(utils._report_date('Year 2100-03-01')), '2100-03-01')
        self.assert_saved(utils.reports_save_html(self.path, {'2100': [
            {'text': 'late', 'path': '/docs/2099_12_31.pdf', 'filename': '2099_12_31.pdf'},
            {'text': 'new', 'path': '/docs/2100_03_01.pdf', 'filename': '2100_03_01.pdf'}]}))
        self.assertEqual([a.text for a in self.soup().select('ul.report-list a[href^="/docs/2100"]')], ['new'])
        data, error = utils.reports_parse_html(self.path)
        self.assertIsNone(error)
        self.assertEqual([item['text'] for item in data['2100']], ['new', 'late'])

    def test_reports_date_formats_and_invalid_calendar_dates(self):
        for value in ('2026-10-12', '12-10-2026', '12 oktober 2026', '20261012'):
            with self.subTest(value=value):
                self.assertEqual(str(utils._report_date(value)), '2026-10-12')
        for value in ('2100-02-29', '0000-01-01', '2026-13-01'):
            with self.subTest(invalid=value):
                self.assertIsNone(utils._report_date(value))

    def downloads_page(self):
        self.put('''<html><body><main><ul id="downloads-list" data-owner="club">
          <li data-id="b"><a href="/files/b.pdf?x=1&amp;amp;y=2" target="_self" title="Download B">B</a></li>
          <li class="manual"><span>Unrelated entry</span></li><!-- manual comment -->
          <li data-id="a"><a href="/files/a.pdf" aria-label="Download A">A &amp;lt; B</a></li>
        </ul><footer>Preserve footer</footer></main></body></html>''')

    def test_downloads_preserve_custom_attributes_and_single_entity_decode(self):
        self.downloads_page()
        data, error = utils.downloads_parse_html(self.path)
        self.assertIsNone(error)
        self.assertEqual(data[0]['path'], '/files/b.pdf?x=1&amp;y=2')
        self.assertEqual(data[1]['text'], 'A &lt; B')
        self.assert_saved(utils.downloads_save_html(self.path, list(reversed(data))))
        soup = self.soup()
        self.assertEqual([li['data-id'] for li in soup.select('li[data-id]')], ['a', 'b'])
        self.assertEqual(soup.select_one('li[data-id="a"] a')['aria-label'], 'Download A')
        self.assertEqual(soup.select_one('li[data-id="b"] a')['target'], '_self')
        self.assertEqual(soup.select_one('#downloads-list')['data-owner'], 'club')
        self.assertEqual(soup.select_one('li.manual span').text, 'Unrelated entry')
        self.assertIn('manual comment', str(soup))
        again, error = utils.downloads_parse_html(self.path)
        self.assertIsNone(error)
        self.assertEqual(again[0]['text'], 'A &lt; B')
        self.assertEqual(again[1]['path'], '/files/b.pdf?x=1&amp;y=2')

    def test_downloads_reject_deletion_of_link_with_unmanaged_children(self):
        self.downloads_page()
        text = self.path.read_text(encoding='utf-8').replace(
            '>B</a></li>', '>B</a><span data-custom="yes">Related note</span></li>')
        self.path.write_text(text, encoding='utf-8')
        self.assert_rejected_unchanged(lambda: utils.downloads_save_html(self.path, []))

    def test_downloads_noop_keeps_original_bytes(self):
        self.downloads_page()
        entries, error = utils.downloads_parse_html(self.path)
        self.assertIsNone(error)
        original = self.path.read_bytes()
        self.assert_saved(utils.downloads_save_html(self.path, entries))
        self.assertEqual(self.path.read_bytes(), original)

    def ages_page(self):
        self.put('''<html><body><main>
        <p id="intro" data-owner="club">Season <strong data-part="year">2026-2027</strong> <a href="/join" target="_blank">join</a></p>
        <table class="age-table" data-table="age"><thead><tr><th>Age</th></tr></thead><tbody>
          <!-- keep this --> <tr data-row="junior"><td data-cell="cat">Junior &amp;lt; A</td><td>2007</td></tr>
          <tr class="separator"><th colspan="2">Unrelated</th></tr>
        </tbody></table><aside>More</aside></main></body></html>''')

    def test_ages_preserve_rich_intro_attrs_unrelated_rows_and_entities(self):
        self.ages_page()
        rows, top, error = utils.ages_parse_html(self.path)
        self.assertIsNone(error)
        self.assertEqual(rows[0]['category'], 'Junior &lt; A')
        rows[0]['years'] = '2008'
        self.assert_saved(utils.ages_save_html(self.path, rows, top))
        soup = self.soup()
        self.assertEqual(soup.select_one('#intro strong')['data-part'], 'year')
        self.assertEqual(soup.select_one('#intro a')['target'], '_blank')
        self.assertEqual(soup.select_one('tr[data-row]')['data-row'], 'junior')
        self.assertEqual(soup.select_one('td[data-cell]')['data-cell'], 'cat')
        self.assertEqual(soup.select_one('tr[data-row] td:nth-of-type(2)').text, '2008')
        self.assertEqual(soup.select_one('tr.separator th').text, 'Unrelated')
        self.assertIn('keep this', str(soup))
        self.assertEqual(utils.ages_parse_html(self.path)[0][0]['category'], 'Junior &lt; A')

    def test_ages_edit_bold_year_without_removing_other_markup(self):
        self.ages_page()
        rows, top, error = utils.ages_parse_html(self.path)
        self.assertIsNone(error)
        self.assert_saved(utils.ages_save_html(self.path, rows, top.replace('2026-2027', '2027-2028')))
        soup = self.soup()
        self.assertEqual(soup.select_one('strong[data-part="year"]').text, '2027-2028')
        self.assertEqual(soup.select_one('#intro a')['href'], '/join')

    def test_ages_reject_markup_crossing_edit_without_writing(self):
        self.ages_page()
        rows, top, error = utils.ages_parse_html(self.path)
        self.assertIsNone(error)
        self.assert_rejected_unchanged(lambda: utils.ages_save_html(
            self.path, rows, 'Entirely unrelated text that removes all rich markup'))

    def test_ages_reject_deleting_custom_row(self):
        self.ages_page()
        rows, top, error = utils.ages_parse_html(self.path)
        self.assertIsNone(error)
        self.assert_rejected_unchanged(lambda: utils.ages_save_html(self.path, [], top))

    def test_ages_allow_deleting_plain_row_without_touching_foreign_rows(self):
        self.ages_page()
        source = self.path.read_text(encoding='utf-8').replace(
            ' data-row="junior"', '').replace(' data-cell="cat"', '')
        self.path.write_text(source, encoding='utf-8')
        rows, top, error = utils.ages_parse_html(self.path)
        self.assertIsNone(error)
        self.assert_saved(utils.ages_save_html(self.path, [], top))
        soup = self.soup()
        self.assertEqual(len(soup.select('table.age-table tbody tr')), 1)
        self.assertEqual(soup.select_one('tr.separator th').text, 'Unrelated')
        self.assertIn('keep this', str(soup))

    def test_ages_noop_keeps_original_bytes(self):
        self.ages_page()
        rows, top, error = utils.ages_parse_html(self.path)
        self.assertIsNone(error)
        original = self.path.read_bytes()
        self.assert_saved(utils.ages_save_html(self.path, rows, top))
        self.assertEqual(self.path.read_bytes(), original)

    def test_entity_decoding_in_sponsor_text_and_image_scanners(self):
        self.put('''<html><body><p>Literal &amp;lt;word&amp;gt;</p>
        <a href="/a?x=1&amp;amp;y=2">Go</a>
        <img src="/images/a&amp;amp;b.png" alt="A &amp;lt; B">
        <div class="sponsor-grid"><div class="sponsor-item"><a href="/s?x=1&amp;amp;y=2">
        <img src="/images/s&amp;amp;.png" alt="S &amp;lt; T"></a></div></div>
        </body></html>''')
        sponsors, error = utils.sponsors_parse_html(self.path)
        self.assertIsNone(error)
        self.assertEqual(sponsors[0]['img_src'], '/images/s&amp;.png')
        self.assertEqual(sponsors[0]['alt'], 'S &lt; T')
        self.assertEqual(sponsors[0]['link_href'], '/s?x=1&amp;y=2')
        parsed, found = {}, []
        utils.text_editor_parse_file(str(self.path), parsed, found)
        self.assertIn('Literal &lt;word&gt;', [entry['original_text'].strip() for entry in found])
        self.assertIn('/a?x=1&amp;y=2', [entry['original_href'] for entry in found])
        image_cache, images = {}, []
        utils.images_parse_file(str(self.path), image_cache, images)
        self.assertIn('/images/a&amp;b.png', [entry['src'] for entry in images])


if __name__ == '__main__':
    unittest.main()
