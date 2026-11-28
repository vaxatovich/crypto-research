import unittest
from collectors.stablecoin_freezes import decode,stamp,iso,gather
from pathlib import Path
from tempfile import TemporaryDirectory

class TestCollector(unittest.TestCase):
    def test_decode_unindexed(self):
        w='a'*40; self.assertEqual(decode({'topics':['0x1'],'data':'0x'+'0'*24+w},'AddedBlackList(address)'),('0x'+w,None))
    def test_decode_indexed(self):
        w='b'*40; self.assertEqual(decode({'topics':['0x1','0x'+'0'*24+w],'data':'0x'},'Blacklisted(address)'),('0x'+w,None))
    def test_destroyed(self):
        w='c'*40; self.assertEqual(decode({'topics':['0x1'],'data':'0x'+'0'*24+w+f'{123:064x}'},'DestroyedBlackFunds(address,uint256)'),('0x'+w,123))
    def test_invalid(self):
        with self.assertRaises(ValueError): decode({'topics':['0x1'],'data':'0x12'},'Blacklisted(address)')
    def test_utc(self): self.assertEqual(iso(stamp('2026-10-01')),'2026-10-01T00:00:00+00:00')
    def test_chunks_resume(self):
        class Fake:
            last_host='mock'; calls=0
            def call(self,m,p): self.calls+=1; return []
        r=Fake()
        with TemporaryDirectory() as d:
            args=(r,'0x0',{'0x1':'event'},1,5,Path(d),2)
            self.assertEqual(gather(*args),[]);self.assertEqual(r.calls,3)
            self.assertEqual(gather(*args),[]);self.assertEqual(r.calls,3)
if __name__=='__main__': unittest.main()
