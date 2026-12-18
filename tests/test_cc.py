from fixture import fixture
import broadcast,unittest,tempfile,subprocess
from pathlib import Path
class BroadcastTests(unittest.TestCase):
 def test_extract(self):
  with tempfile.TemporaryDirectory() as d:
   fixture(d)
   f=Path(d)/'input.mkv'
   self.assertIn('A53',broadcast.inspect_cc(f,'ffprobe'))
   note=broadcast.process(f,{'cc':'CC1'},{'ffmpeg':'ffmpeg','ffprobe':'ffprobe','ccextractor':'missing-cce'})
   self.assertIn('track and SRT saved',note)
   self.assertIn('CABLEBOX TEST',next(Path(d).glob('*.srt')).read_text())
   text=subprocess.check_output(['ffmpeg','-v','error','-i',str(f),'-map','0:s:0','-f','srt','-']).decode()
   self.assertIn('CABLEBOX TEST',text)
   self.assertIn('00:00:00,840 --> 00:00:03,560',text)
 def test_timing(self):
  self.assertIn('end time',broadcast.timings('00:00:02,000 --> 00:00:15,000',5)[1])
 def test_fields(self):
  self.assertEqual(broadcast.flags('CC4'),['--output-field','2','--cc2'])
  self.assertEqual(broadcast.flags('708-1'),['--service','1'])
