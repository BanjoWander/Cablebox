import unittest,tempfile
from pathlib import Path
from studio import publish_copy,export_label
class Public(unittest.TestCase):
 def test_names(self):
    self.assertEqual(export_label('Test.MKV.mkv'),'Test')
    self.assertEqual(export_label('CON.mkv'),'_CON')
    self.assertEqual(export_label('A'*150+'.mkv'),'A'*150)
 def test_collisions(self):
    with tempfile.TemporaryDirectory() as d:
        p=Path(d)
        files=[p/'video.mkv',p/'video.eng.srt']
        for f in files:f.write_text('new')
        for f in ['My.eng.srt','My (2).mkv']:(p/f).write_text('old')
        self.assertEqual(publish_copy(p,'My',files),p/'My (3).mkv')
        self.assertFalse((p/'My.mkv').exists())
        self.assertEqual((p/'My.eng.srt').read_text(),'old')
        self.assertEqual((p/'My (2).mkv').read_text(),'old')
        self.assertEqual((p/'My (3).eng.srt').read_text(),'new')
 def test_invalid_state_stays_intact(self):
    from cablebox import Cablebox
    with tempfile.TemporaryDirectory() as d:
        path=Path(d)/'state.json'
        for raw in ['{"jobs":','{}','[]']:
            path.write_text(raw)
            with self.assertRaises(RuntimeError): Cablebox(d)
            self.assertEqual(path.read_text(),raw)
 def test_storage(self):
    from cablebox import Cablebox
    with tempfile.TemporaryDirectory() as d:
        app=Cablebox(d)
        try:
            self.assertTrue(app.readiness()["ok"])
            app.data['settings']['recordDir']=d
            self.assertTrue(app.readiness()['ok'])
            app.data['settings']['recordDir']=str(Path(d)/'missing')
            self.assertFalse(app.readiness()['ok'])
        finally:app.shutdown()
