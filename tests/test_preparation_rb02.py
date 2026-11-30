import copy
import tempfile
import unittest
from unittest.mock import MagicMock

from preparation import Preparation
from tests.test_preparation import suggestion


class BuildChoiceTests(unittest.TestCase):
    def test_selected_original_index_is_used_for_plan_and_client(self):
        data = suggestion()
        alternative = copy.deepcopy(data['item_builds'][0])
        alternative['core_ids'] = [3001, 3002, 3003]
        alternative['core_names'] = ['A', 'B', 'C']
        data['item_builds'].append(alternative)
        client, source = MagicMock(), MagicMock()
        client.context.return_value = {'available': True, 'phase': 'ChampSelect', 'champion_id': 517,
                                       'role': 'MID', 'can_apply': True, 'message': '', 'game_version': '16.21'}
        client.apply_build.return_value = {'ok': True}
        source.catalog.return_value = [data['champion']]
        source.fetch.return_value = data
        with tempfile.TemporaryDirectory() as directory:
            service = Preparation(directory, client=client, source=source, clock=lambda: 0)
            preview = service.search(517, 'MID')
            self.assertEqual(service.build_plan(preview['id'], 1)['build']['core_ids'], [3001, 3002, 3003])
            self.assertTrue(service.apply(preview['id'], 'build', 1)['ok'])
            blocks = client.apply_build.call_args.args[0]
            self.assertEqual([item['id'] for item in blocks[-1]['items']], ['3001', '3002', '3003'])


if __name__ == '__main__':
    unittest.main()
