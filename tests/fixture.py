import subprocess,re
from pathlib import Path
def fixture(folder):
    folder=Path(folder)
    data=subprocess.check_output(['ffmpeg','-v','error','-f','lavfi','-i','color=blue:s=320x240:r=25:d=5','-c:v','libx264','-preset','ultrafast','-x264-params','aud=1:bframes=0','-f','h264','-'])
    def parity(x):return x if x.bit_count()%2 else x|128
    pairs=[(20,32),(20,46),(17,64),*zip(*[iter(b'CABLEBOX TEST ')]*2),(20,47)]
    blocks=data.split(b'\x00\x00\x00\x01\x09')
    for n,pair in list(enumerate(pairs,12))+[(90,(20,44))]:
        a,b=pair
        packet=b'\xb5\x00\x31GA94\x03\x41\xff\xfc'+bytes([parity(a),parity(b),255])
        blocks[n]=blocks[n][:1]+b'\x00\x00\x01\x06\x04'+bytes([len(packet)])+packet+b'\x80'+blocks[n][1:]
    subprocess.run(['ffmpeg','-y','-v','error','-r','25','-f','h264','-i','-','-c','copy',str(folder/'input.mkv')],input=b'\x00\x00\x00\x01\x09'.join(blocks),check=True)
if __name__=='__main__':fixture('/tmp')
