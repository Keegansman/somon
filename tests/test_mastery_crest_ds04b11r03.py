import tempfile
import unittest
from unittest.mock import MagicMock, patch
from champion_assets import ChampionAssets, ChampionAssetsError
from tests.test_item_assets import png

class CrestTests(unittest.TestCase):
    def test_valid_cache_and_fixed_source(self):
        with tempfile.TemporaryDirectory() as directory:
            service=ChampionAssets(directory)
            response=MagicMock();response.status=200;response.read.return_value=png()
            connection=MagicMock();connection.getresponse.return_value=response
            with patch('champion_assets.http.client.HTTPSConnection',return_value=connection) as factory:
                self.assertEqual(service.mastery_crest(10)[0],png())
                self.assertEqual(service.mastery_crest(10)[0],png())
                self.assertEqual(factory.call_count,1)
                self.assertEqual(factory.call_args.args[0],'raw.communitydragon.org')
                self.assertIn('/rcp-fe-lol-shared-components/global/default/mastery-10.png',connection.request.call_args.args[1])
            service.close()
    def test_failure_and_invalid_level(self):
        with tempfile.TemporaryDirectory() as directory:
            service=ChampionAssets(directory)
            response=MagicMock();response.status=200;response.read.return_value=b'not-png'
            connection=MagicMock();connection.getresponse.return_value=response
            with patch('champion_assets.http.client.HTTPSConnection',return_value=connection):
                with self.assertRaises(ChampionAssetsError):service.mastery_crest(9)
                with self.assertRaises(ChampionAssetsError):service.mastery_crest(9)
            with self.assertRaises(ChampionAssetsError):service.mastery_crest(100)
            service.close()
    def test_old_cache_is_not_reused_as_current(self):
        with tempfile.TemporaryDirectory() as directory:
            service=ChampionAssets(directory)
            self.assertTrue(service._persist('mastery-crest-10.png',png()))
            response=MagicMock();response.status=403
            connection=MagicMock();connection.getresponse.return_value=response
            with patch('champion_assets.http.client.HTTPSConnection',return_value=connection):
                with self.assertRaises(ChampionAssetsError):service.mastery_crest(10)
            self.assertIsNotNone(service._read('mastery-crest-10.png',1_000_000))
            service.close()

if __name__=='__main__':unittest.main()
