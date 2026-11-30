import io,zipfile,unittest
from ranked_emblems import RankedEmblems,EmblemError
from tests.test_item_assets import png
class Store:
 def __init__(self):self.files={}
 def _read(self,name,limit):return self.files.get(name)
 def _persist(self,name,data):self.files[name]=data;return True
class EmblemTests(unittest.TestCase):
 def test_range_download_only_requested_asset_and_cache(self):
  stream=io.BytesIO();data=png(4,4)
  with zipfile.ZipFile(stream,'w',compression=zipfile.ZIP_DEFLATED) as archive:
   archive.writestr('Ranked Emblems Latest/Rank=Gold.png',data)
   archive.writestr('Ranked Emblems Latest/Rank=Silver.png',png(5,5))
  archive=stream.getvalue();calls=[]
  def fetch(spec,limit):
   calls.append(spec)
   if spec.startswith('bytes=-'): start=max(0,len(archive)-int(spec[7:]));end=len(archive)-1
   else:start,end=map(int,spec[6:].split('-'))
   part=archive[start:end+1];assert len(part)<=limit;return part,start,len(archive)
  store=Store();emblems=RankedEmblems(store,fetch)
  self.assertEqual(emblems.image('GOLD'),(data,'image/png'));self.assertEqual(len(calls),3)
  self.assertEqual(emblems.image('GOLD')[0],data);self.assertEqual(len(calls),3)
  with self.assertRaises(EmblemError):emblems.image('../GOLD')
 def test_reject_invalid_image(self):
  stream=io.BytesIO()
  with zipfile.ZipFile(stream,'w') as z:z.writestr('Ranked Emblems Latest/Rank=Gold.png',b'bad')
  archive=stream.getvalue()
  def fetch(spec,limit):
   if spec.startswith('bytes=-'):a=max(0,len(archive)-int(spec[7:]));b=len(archive)-1
   else:a,b=map(int,spec[6:].split('-'))
   return archive[a:b+1],a,len(archive)
  with self.assertRaises(EmblemError):RankedEmblems(Store(),fetch).image('GOLD')
if __name__=='__main__':unittest.main()
