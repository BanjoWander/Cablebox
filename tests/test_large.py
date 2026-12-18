from test_cablebox import cb, tempfile,xt,unittest
import gzip
class Large(unittest.TestCase):
 def test_large(self):
  with tempfile.TemporaryDirectory() as d:
   app=cb.Cablebox(d)
   try:
    app.add_channel({'name':'Nicktoons USA','url':'https://example.test/stream'})
    t=cb.NOW()
    entry=f'<programme channel="other" start="{xt(t)}" stop="{xt(t+1200)}"><title>Sample</title></programme>'
    raw=gzip.compress(('<tv><channel id="Nicktoons.us2"><display-name>Nicktoons</display-name></channel>'+entry*80000+entry.replace('other','Nicktoons.us2')+'</tv>').encode())
    app.import_guide(raw,'Nicktoons.us2')
    self.assertEqual(len(app.data['programmes']),1)
    self.assertEqual(app.setup()['channels'][0]['guideId'],'Nicktoons.us2')
    self.assertEqual(app.setup()['guideFilter'],'Nicktoons.us2')
    with self.assertRaises(ValueError):app.import_guide(raw,'missing')
    self.assertEqual(len(app.data['programmes']),1)
   finally:app.shutdown()
