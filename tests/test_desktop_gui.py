"""Exercise the real rounded UI under a desktop display or xvfb-run.

CAPTION_GUI_TESTS=1 enables these; plain parser tests stay headless.
"""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import customtkinter as ctk
from caption_converter.gui import CaptionConverterApp


@unittest.skipUnless(os.environ.get('CAPTION_GUI_TESTS') == '1', 'requires desktop display')
class DesktopGuiTests(unittest.TestCase):
    def setUp(self):
        self.root = ctk.CTk(className='CaptionConverter')
        self.app = CaptionConverterApp(self.root)
        self.root.update()
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.addCleanup(self.root.destroy)

    def source(self, name, content):
        path = Path(self.directory.name) / name
        path.write_text(content)
        return path

    def queue(self, paths):
        with patch('caption_converter.gui.filedialog.askopenfilenames', return_value=[str(p) for p in paths]):
            self.app.add_files()
        self.root.update()

    def test_defaults_and_small_window_keep_controls_visible(self):
        self.assertTrue(all(v.get() for v in (self.app.to_srt, self.app.to_vtt, self.app.to_ttml)))
        self.root.geometry('960x780')
        self.root.update()
        self.assertGreaterEqual(self.app.file_list.winfo_height(), 48)
        # The formats, conversion button and privacy note must fit inside their card.
        source = self.app.file_list.master.master
        for child in source.winfo_children():
            self.assertLessEqual(child.winfo_y() + child.winfo_height(), source.winfo_height())

    def test_multi_file_queue_deduplicates_and_removes_selected(self):
        paths = [Path(self.directory.name) / n for n in ('first.srt', 'second.vtt', 'third.srt')]
        self.queue(paths + [paths[0]])
        self.assertEqual(self.app.files, paths)
        self.assertEqual(self.app.file_list.size(), 3)
        self.app.file_list.selection_set(0, 1)
        self.app.remove_selected()
        self.assertEqual(self.app.files, paths[2:])
        self.app.clear_files()
        self.assertEqual(self.app.files, [])
        self.assertEqual(self.app.file_list.size(), 0)

    def test_no_selection_warns_without_writing(self):
        with patch('caption_converter.gui.messagebox.showwarning') as warning:
            self.app.convert()
            warning.assert_called_once()
        source = self.source('sample.srt', '1\n00:00:01,000 --> 00:00:02,000\nHello.\n')
        self.queue([source])
        for var in (self.app.to_srt, self.app.to_vtt, self.app.to_ttml):
            var.set(False)
        with patch('caption_converter.gui.messagebox.showwarning') as warning:
            self.app.convert()
            warning.assert_called_once()
        self.assertEqual(list(Path(self.directory.name).iterdir()), [source])

    def test_real_conversion_and_review_card_continue_batch(self):
        from caption_converter.core import convert_content
        from test_caption_validation import CASES
        source_text = '1\n00:00:01,000 --> 00:00:02,000\nHello captions.\n'
        good = self.source('good.srt', source_text)
        bad_case = next(c for c in CASES if c['name'] == 'ambiguous_tail')
        bad = self.source('review.srt', bad_case['source'])
        self.queue([bad, good])
        expected = convert_content(source_text, 'srt', True, True, True)
        with patch('caption_converter.gui.messagebox.showwarning') as warning, patch('caption_converter.gui.messagebox.showinfo') as info:
            self.app.convert()
            warning.assert_called_once()
            self.assertIn(str(bad), warning.call_args.args[1])
            info.assert_not_called()
        self.root.update()
        self.assertEqual(self.app._result_row, 2)
        self.assertIn('Success: 1. Failed: 1.', self.app.status.get())
        self.assertIn('Text to review:', self.app.log.get('1.0', 'end'))
        self.assertEqual(good.read_text(), source_text)
        self.assertEqual(bad.read_text(), bad_case['source'])
        self.assertFalse(bad.with_suffix('.vtt').exists())
        for extension, content in expected.items():
            name = good.with_name('good.normalized.srt') if extension == 'srt' else good.with_suffix('.' + extension)
            self.assertEqual(name.read_text(), content)
        # Repeating conversion replaces the displayed cards rather than accumulating duplicates.
        with patch('caption_converter.gui.messagebox.showwarning'):
            self.app.convert()
        self.assertEqual(self.app._result_row, 2)


if __name__ == '__main__':
    unittest.main()
