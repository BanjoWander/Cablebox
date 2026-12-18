import tempfile,unittest,tmdb,cablebox,json
from unittest.mock import patch
class Metadata(unittest.TestCase):
 def setUp(self):
    self.tmp=tempfile.TemporaryDirectory()
    self.app=cablebox.Cablebox(self.tmp.name)
 def tearDown(self):
    self.app.shutdown();self.tmp.cleanup()
 def call(self,op,**kw):return tmdb.request(self.app,dict(op=op,**kw))
 def test_pair(self):
    match=dict(show=dict(name='Example'),episodes=[dict(name='Story B',id=2),dict(name='Story A',id=1)])
    self.call('save',match=match,pid='test')
    data=json.loads(self.app.file.read_text())
    self.assertEqual([x['name'] for x in data['metadata']['test']['episodes']],['Story B','Story A'])
    self.call('save',pid='test')
    self.assertEqual(self.app.setup()['metadata'],{})
 @patch('tmdb.fetch')
 def test_lookup(self,fetch):
    token='secret-test-token-1234567'
    self.call('connect',token=token)
    self.assertNotIn(token,json.dumps(self.app.setup()))
    fetch.return_value={'results':[{'id':13}]}
    self.assertEqual(self.call('search',q='Test')['results'][0]['id'],13)
    fetch.return_value={'seasons':[{'season_number':2}]}
    self.assertTrue(self.call('show',series=13)['seasons'])
    fetch.return_value={'episodes':[dict(name='Example')]}
    self.assertEqual(self.call('season',series=13,season=2,lang='nl-NL')['episodes'][0]['name'],'Example')
    fetch.assert_called_with(token,'tv/13/season/2','nl-NL')
    with self.assertRaises(ValueError):self.call('show',series='../')
    self.call('disconnect')
    self.assertFalse(self.app.setup()['tmdbReady'])
