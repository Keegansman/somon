import base64,re,tempfile,unittest
from pathlib import Path
from champion_assets import ChampionAssets,ChampionAssetsError,_PORTRAIT_PATH

class ChampionPortraitTests(unittest.TestCase):
 def test_official_vertical_cached_and_reused(self):
  css=(Path(__file__).resolve().parents[1]/'web/style.css').read_text(encoding='utf-8-sig')
  encoded=re.search(r'\.home-view \.dv-champion-art\.dv-p1\{background-image:url\("data:image/jpeg;base64,([A-Za-z0-9+/=]+)',css).group(1)
  raw=base64.b64decode(encoded,validate=True); calls=[]
  def fetch(path,limit): calls.append(path); return raw
  with tempfile.TemporaryDirectory() as folder:
   cache=ChampionAssets(folder,fetcher=fetch);cache._rows={103:{'id':103,'key':'Ahri','name':'Ahri','image':'Ahri.png'}}
   self.assertEqual(cache.portrait(103),(raw,'image/jpeg'))
   self.assertEqual(calls,['/cdn/img/champion/loading/Ahri_0.jpg'])
   self.assertEqual(cache.portrait(103)[0],raw);self.assertEqual(len(calls),1)
   second=ChampionAssets(folder,fetcher=lambda *_:self.fail('cache should be reused'));second._rows=cache._rows
   self.assertEqual(second.portrait(103)[0],raw)
   with self.assertRaises(ChampionAssetsError): cache.portrait(999)
 def test_validation_and_path_restriction(self):
  self.assertFalse(ChampionAssets._portrait_valid(b'not an image'))
  self.assertFalse(ChampionAssets._portrait_valid(b'\xff\xd8broken\xff\xd9'))
  self.assertTrue(_PORTRAIT_PATH.fullmatch('/cdn/img/champion/loading/Ahri_0.jpg'))
  self.assertFalse(_PORTRAIT_PATH.fullmatch('/cdn/img/champion/loading/../secret_0.jpg'))

if __name__=='__main__':unittest.main()
