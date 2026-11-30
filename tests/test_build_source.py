"""Synthetic OP.GG protocol fixtures; tests never access a live service."""

import io
import http.client
import json
import ssl
import time
import unittest
import urllib.error
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from unittest.mock import Mock, patch

import build_source
from build_source import BuildSource, BuildSourceError


# Small synthetic sample of the documented tool's observed text transport.
# Counts and labels are test data, not a redistributed real recommendation.
SYNTHETIC_ANALYSIS = '''class LolGetChampionAnalysis: champion,position,data
class Data: summary,core_items,boots,starter_items,runes,trends
class Summary: id
class CoreItems: ids,ids_names,play,win,pick_rate
class Runes: primary_page_id,primary_rune_ids,primary_rune_names,secondary_page_id,secondary_rune_ids,secondary_rune_names,stat_mod_ids,stat_mod_names,play,win,pick_rate
class Trends: win
class Win: version,created_at

LolGetChampionAnalysis("Sylas","MID",Data(Summary(517),CoreItems([1001,1002,1003],["Item A","Item B","Item C"],20,12,0.2),CoreItems([1004],["Bota A"],40,21,0.5),CoreItems([1005,2003,2003],["Inicial A","Poção","Poção"],80,43,0.8),Runes(8000,[8010,8009,9105,8299],["Runa A","Runa B","Runa C","Runa D"],8400,[8242,8444],["Runa E","Runa F"],[5008,5008,5001],[5008,5008,5001],30,17,0.3),Trends(Win("16.21","2026-10-22T12:00:00Z"))))'''

SYNTHETIC_CATALOG = '''class LolListChampions: data
class Data: champions
class Champion: champion_id,key,name

LolListChampions(Data([Champion(517,"Sylas","Sylas"),Champion(62,"MonkeyKing","Wukong")]))'''

SYNTHETIC_AVAILABILITY = '''class LolListLaneMetaChampions: lang,position_filter,data
class Data: positions
class Positions: top,mid,jungle,adc,support
class Top: champion,play

LolListLaneMetaChampions("pt_BR","all",Data(Positions([Top("Sylas",20),Top("Sylas",20),Top("NotInCatalog",10)],[Top("Sylas",30)],[Top("Wukong",50)],[],[Top("Sylas",0)])))'''


def domain():
    return build_source._parse_text(SYNTHETIC_ANALYSIS)


def catalog_domain():
    return build_source._parse_text(SYNTHETIC_CATALOG)


class FakeResponse(io.BytesIO):
    def __init__(self, body=b"", content_type="application/json", session=None, url=build_source.ENDPOINT):
        super().__init__(body)
        self.headers = {"Content-Type": content_type}
        if session is not None:
            self.headers["Mcp-Session-Id"] = session
        self.url = url

    def geturl(self):
        return self.url


def rpc_reply(result, identifier=2):
    return json.dumps({"jsonrpc": "2.0", "id": identifier, "result": result}).encode()


class BuildSourceParserTests(unittest.TestCase):
    def test_observed_constructor_notation_and_json_are_data_only(self):
        result = domain()
        self.assertEqual(result["data"]["summary"], {"id": 517})
        self.assertEqual(result["data"]["runes"]["stat_mod_ids"], [5008, 5008, 5001])
        self.assertEqual(build_source._parse_text(json.dumps(result)), result)
        self.assertEqual(build_source._parse_text(SYNTHETIC_ANALYSIS.replace("\n", "\r\n")), result)

    def test_executable_nodes_and_unknown_declarations_are_rejected(self):
        attempts = [
            'class Data: runes\n\n__import__("os").system("secret")',
            'class Data: runes\n\nData((lambda: 1)())',
            'class Data: runes\n\nData([item for item in []])',
            'class Data: runes\n\nData(1+1)',
            'class Data: runes\n\nData.__class__',
            'class Data: runes\n\nData(runes=[])',
            'class Evil: runes\n\nEvil([])',
            'class Data: secret\n\nData([])',
            'class Data: runes,runes\n\nData([],[])',
            'class Data: runes\nclass Data: runes\n\nData([])',
            'class Data: runes\n\nData([],[])',
            'class Data: runes\n\nData([])\nprint("secret")',
        ]
        for text in attempts:
            with self.subTest(text=text), self.assertRaises(BuildSourceError):
                build_source._parse_text(text)

    def test_parser_has_payload_depth_and_node_limits(self):
        attempts = [
            "x" * (build_source.MAX_PAYLOAD + 1), "\ud800",
            'class Data: runes\n\nData(' + '[' * 40 + '1' + ']' * 40 + ')',
            'class Data: runes\n\nData([' + ','.join('1' for _ in range(20_001)) + '])',
        ]
        for text in attempts:
            with self.subTest(length=len(text)), self.assertRaises(BuildSourceError):
                build_source._parse_text(text)

    def test_tool_errors_and_multiple_content_blocks_are_not_interpreted(self):
        for value in (
            {"isError": True, "content": [{"type": "text", "text": "private error"}]},
            {"content": []}, {"content": [{"type": "image"}]},
            {"content": [{"type": "text", "text": "{}"}] * 2},
        ):
            with self.subTest(value=value), self.assertRaises(BuildSourceError):
                build_source._domain(value)
        self.assertEqual(build_source._domain({"structuredContent": domain()}), domain())


class BuildSourceSiteRuneTests(unittest.TestCase):
    @staticmethod
    def page(champion='jhin', patch_version='16.21'):
        rows = []
        for index, (games, wins, pick) in enumerate(((10000, 5100, .5), (4000, 2200, .2), (3000, 1500, .15))):
            ids = [8021, 8009, 9103, 8014, 8234, 8236, 5008, 5008, 5001 + index]
            build = {'play': games, 'win': wins, 'pick_rate': .5,
                     'importClientData': {'type': 'CHAMPION_DETAIL_RUNE', 'championKey': champion,
                                          'primaryStyleId': 8000, 'subStyleId': 8200, 'selectedPerkIds': ids},
                     'main_runes': [[{'id': 8021, 'name': 'Fleet Footwork'}]],
                     'sub_runes': [], 'shards': []}
            rows.append({'play': games * 2, 'pick_rate': pick, 'builds': [build]})
        payload = 'x:{"rune_pages":' + json.dumps(rows, separators=(',', ':')) + ',"single_rune_builds":[]}'
        frame = json.dumps([1, payload])
        return f'<html><head><title>Jhin Runes Patch {patch_version}</title></head><body><script>self.__next_f.push({frame})</script></body></html>'.encode()

    def test_site_returns_distinct_complete_pages_with_own_statistics(self):
        pages = build_source._site_runes(self.page(), 'Jhin', '16.21')
        self.assertEqual(len(pages), 3)
        self.assertEqual(pages[0]['selected_perk_ids'][0], 8021)
        self.assertEqual(pages[0]['names'][0], 'Fleet Footwork')
        self.assertEqual(pages[0]['sample_games'], 10000)
        self.assertEqual(pages[0]['wins'], 5100)
        self.assertEqual(pages[0]['pick_rate'], .25)
        self.assertEqual(len(pages[0]['selected_perk_ids']), 9)

    def test_wrong_patch_champion_and_oversized_page_are_not_accepted(self):
        self.assertEqual(build_source._site_runes(self.page(), 'Jhin', '16.20'), [])
        self.assertEqual(build_source._site_runes(self.page(champion='ahri'), 'Jhin', '16.21'), [])
        self.assertEqual(build_source._site_runes(b'x' * (build_source.SITE_MAX_PAYLOAD + 1), 'Jhin'), [])

    def test_site_transport_rejects_redirect_and_keeps_mcp_fallback(self):
        source = BuildSource(site_enabled=True)
        source._call_tool = Mock(side_effect=lambda name, args: catalog_domain() if name == 'lol_list_champions' else domain())
        source._opener = Mock()
        url = 'https://op.gg/lol/champions/sylas/runes/mid?patch=16.21&region=global&tier=emerald_plus&type=ranked'
        source._opener.open.return_value = FakeResponse(self.page(), 'text/html', url='https://example.org/runes')
        result = source.fetch(517, 'MID')
        self.assertEqual(len(result['rune_pages']), 1)
        self.assertEqual(source._opener.open.call_args.args[0].full_url, url)


class BuildSourceNormalizationTests(unittest.TestCase):
    def setUp(self):
        self.source = BuildSource()
        self.source._call_tool = Mock(side_effect=lambda name, args: catalog_domain() if name == "lol_list_champions" else domain())

    def test_complete_preview_preserves_ids_duplicates_samples_and_uncertain_patch(self):
        result = self.source.fetch(517, "mid")
        self.assertEqual(result["champion"], {"id": 517, "key": "Sylas", "name": "Sylas"})
        self.assertEqual(result["role"], "MID")
        self.assertEqual(result["requested_filters"], {"game_mode": "ranked", "tier": "emerald_plus", "locale": "pt_BR"})
        self.assertIsNone(result["patch"])
        self.assertEqual(result["source_trend_version"], "16.21")
        self.assertEqual(result["source_url"], "https://op.gg/lol/champions/sylas/build/mid")
        self.assertIn("+00:00", result["retrieved_at"])
        self.assertEqual(len(result["rune_pages"]), 1)
        runes = result["rune_pages"][0]
        self.assertEqual(runes["selected_perk_ids"], [8010, 8009, 9105, 8299, 8242, 8444, 5008, 5008, 5001])
        self.assertEqual(runes["names"][-3:], ["5008", "5008", "5001"])
        self.assertEqual((runes["sample_games"], runes["wins"]), (30, 17))
        self.assertEqual(len(result["item_builds"]), 1)
        items = result["item_builds"][0]
        self.assertEqual(items["starter_ids"], [1005, 2003, 2003])
        self.assertEqual(items["core_ids"], [1001, 1002, 1003])
        self.assertEqual((items["sample_games"], items["wins"]), (20, 12))
        args = self.source._call_tool.call_args.args[1]
        self.assertEqual((args["champion"], args["position"]), ("517", "mid"))
        self.assertNotIn("region", args)

    def test_mismatching_champion_or_role_never_returns_a_preview(self):
        for identifier, role in ((518, "MID"), (True, "MID"), (517, "JUNGLE"), (517, "mid")):
            raw = domain()
            raw["data"]["summary"]["id"], raw["position"] = identifier, role
            self.source._call_tool = Mock(side_effect=[catalog_domain(), raw])
            with self.subTest(identifier=identifier, role=role), self.assertRaises(BuildSourceError):
                self.source.fetch(517, "MID")
            self.source._catalog_cache = None

    def test_invalid_stats_ids_and_names_are_rejected_instead_of_clamped(self):
        changes = [
            ("runes", "play", 0), ("runes", "play", True), ("runes", "win", 31),
            ("runes", "pick_rate", float("nan")), ("runes", "pick_rate", True),
            ("runes", "pick_rate", 10 ** 1000), ("core_items", "win", -1),
            ("starter_items", "win", 81), ("boots", "ids", [True]),
            ("runes", "primary_rune_ids", [8010] * 4),
            ("runes", "stat_mod_ids", [5008, 5001]),
            ("runes", "secondary_page_id", 8000),
            ("core_items", "ids_names", ["mismatch"]),
            ("core_items", "ids_names", ["Item\u202e", "B", "C"]),
        ]
        for branch, field, value in changes:
            raw = domain()
            raw["data"][branch][field] = value
            with self.subTest(branch=branch, field=field), self.assertRaises(BuildSourceError):
                self.source._normalize(raw, {"id": 517, "key": "Sylas", "name": "Sylas"}, "MID")

    def test_missing_optional_parts_do_not_invent_variants_or_patch(self):
        raw = domain()
        for field in ("trends", "starter_items", "boots", "runes"):
            raw["data"].pop(field)
        result = self.source._normalize(raw, {"id": 517, "key": "Sylas", "name": "Sylas"}, "MID")
        self.assertEqual(result["rune_pages"], [])
        self.assertEqual(result["item_builds"][0]["starter_ids"], [])
        self.assertEqual(result["item_builds"][0]["boots_ids"], [])
        self.assertIsNone(result["source_trend_version"])
        raw["data"].pop("core_items")
        with self.assertRaises(BuildSourceError):
            self.source._normalize(raw, {"id": 517, "key": "Sylas", "name": "Sylas"}, "MID")

    def test_unknown_json_fields_cannot_enter_the_contract(self):
        raw = domain()
        raw["data"]["account"] = "secret"
        with self.assertRaises(BuildSourceError):
            self.source._normalize(raw, {"id": 517, "key": "Sylas", "name": "Sylas"}, "MID")

    def test_published_positions_are_explicit_bounded_roles_not_guessed(self):
        raw = domain()
        raw['data']['summary']['positions'] = [{'name': 'MID'}, {'name': 'JUNGLE'}]
        result = self.source._normalize(raw, {'id': 517, 'key': 'Sylas', 'name': 'Sylas'}, 'MID')
        self.assertEqual(result['available_roles'], ['MID', 'JUNGLE'])
        self.assertEqual(len(result['rune_pages']), 1)
        self.assertEqual(len(result['item_builds']), 1)
        self.assertEqual(self.source._normalize(domain(), result['champion'], 'MID')['available_roles'], [])
        self.assertIn('data.summary.positions[].name', build_source._ANALYSIS_FIELDS)
        text = SYNTHETIC_ANALYSIS.replace('class Summary: id', 'class Summary: id,positions\nclass Position: name')
        text = text.replace('Summary(517)', 'Summary(517,[Position("MID"),Position("JUNGLE")])')
        self.assertEqual(build_source._parse_text(text)['data']['summary']['positions'], raw['data']['summary']['positions'])

    def test_malformed_published_positions_cannot_expand_local_cache(self):
        invalid = [True, {}, 'MID', [{'name': 'AUTO'}], [{'name': 'mid'}],
                   [{'name': True}], [{'name': 'MID', 'secret': 'private'}],
                   [{'name': 'MID'}] * 2, [{'name': 'MID'}] * 6, [[]]]
        for positions in invalid:
            raw = domain()
            raw['data']['summary']['positions'] = positions
            with self.subTest(positions=positions), self.assertRaises(BuildSourceError):
                self.source._normalize(raw, {'id': 517, 'key': 'Sylas', 'name': 'Sylas'}, 'MID')

    def test_optional_matchup_metadata_does_not_change_independent_build_or_runes(self):
        champion = {"id": 517, "key": "Sylas", "name": "Sylas"}
        expected = self.source._normalize(domain(), champion, "MID")
        expected.pop("retrieved_at")
        for message in (None, "Insufficient matchup sample. Synthetic test metadata."):
            text = SYNTHETIC_ANALYSIS.replace(
                "class Data: summary,core_items,boots,starter_items,runes,trends",
                "class Data: summary,core_items,boots,starter_items,runes,trends,counters_meta",
            ).replace("class Win: version,created_at\n\n", "class Win: version,created_at\nclass CountersMeta: message\n\n")
            text = text[:-2] + ",CountersMeta(" + json.dumps(message) + ")))"
            with self.subTest(message=message):
                raw = build_source._parse_text(text)
                self.assertEqual(raw["data"]["counters_meta"], {"message": message})
                result = self.source._normalize(raw, champion, "MID")
                result.pop("retrieved_at")
                self.assertEqual(result, expected)
                self.assertNotIn("counters_meta", result)
        raw = domain()
        raw["data"]["counters_meta"] = None
        result = self.source._normalize(raw, champion, "MID")
        result.pop("retrieved_at")
        self.assertEqual(result, expected)

    def test_matchup_metadata_is_closed_bounded_data_not_an_arbitrary_extension(self):
        malformed = [
            {}, {"message": []}, {"message": 1}, {"message": "\u202e"},
            {"message": "x" * 401}, {"message": None, "unknown": True},
        ]
        for metadata in malformed:
            raw = domain()
            raw["data"]["counters_meta"] = metadata
            with self.subTest(metadata=metadata), self.assertRaises(BuildSourceError):
                self.source._normalize(raw, {"id": 517, "key": "Sylas", "name": "Sylas"}, "MID")
        for text in (
            'class CountersMeta: message,unknown\n\nCountersMeta("text",true)',
            'class UnknownCounters: message\n\nUnknownCounters("text")',
        ):
            with self.subTest(text=text), self.assertRaises(BuildSourceError):
                build_source._parse_text(text)

    def test_catalog_rejects_duplicates_bad_keys_identities_and_oversized_lists(self):
        valid = catalog_domain()["data"]["champions"][0]
        invalid_rows = [
            [valid, valid], [dict(valid, champion_id=True)], [dict(valid, key="../../private")],
            [dict(valid, riot_id="private")], [dict(valid, name="x" * 81)], [valid] * 301,
        ]
        for rows in invalid_rows:
            self.source._catalog_cache = None
            self.source._call_tool = Mock(return_value={"data": {"champions": rows}})
            with self.subTest(rows=len(rows)), self.assertRaises(BuildSourceError):
                self.source.catalog()

    def test_catalog_excludes_only_observed_jade_variants_from_standard_champions(self):
        raw = catalog_domain()
        raw["data"]["champions"].append({"champion_id": 60001, "key": "Jade_Annie", "name": "Annie"})
        self.source._call_tool = Mock(return_value=raw)
        self.assertEqual([row["id"] for row in self.source.catalog()], [517, 62])
        for invalid in (
            {"champion_id": 517, "key": "Jade_Sylas", "name": "Sylas"},
            {"champion_id": 60001, "key": "Annie", "name": "Annie"},
        ):
            self.source._catalog_cache = None
            self.source._call_tool = Mock(return_value={"data": {"champions": [invalid]}})
            with self.subTest(invalid=invalid), self.assertRaises(BuildSourceError):
                self.source.catalog()

    def test_invalid_selection_does_not_make_an_analysis_request(self):
        for identifier, role in ((True, "MID"), ("517", "MID"), (517, "AUTO"), (517, []), (9999, "MID")):
            with self.subTest(identifier=identifier, role=role), self.assertRaises(BuildSourceError):
                self.source.fetch(identifier, role)
        self.assertTrue(all(call.args[0] == "lol_list_champions" for call in self.source._call_tool.call_args_list))

    def test_caches_are_bounded_copied_and_expire_without_stale_fallback(self):
        first = self.source.fetch(517, "MID")
        first["rune_pages"][0]["selected_perk_ids"][0] = 1
        self.assertEqual(self.source.fetch(517, "MID")["rune_pages"][0]["selected_perk_ids"][0], 8010)
        self.assertEqual(self.source._call_tool.call_count, 2)
        catalog = self.source.catalog()
        catalog[0]["name"] = "modified"
        self.assertEqual(self.source.catalog()[0]["name"], "Sylas")
        self.source._build_cache[(517, "MID")] = (time.monotonic() - build_source.BUILD_TTL - 1, first)
        self.source._call_tool = Mock(side_effect=BuildSourceError("Fonte indisponível."))
        with self.assertRaises(BuildSourceError):
            self.source.fetch(517, "MID")
        self.source._catalog_cache = (time.monotonic() - build_source.CATALOG_TTL - 1, catalog)
        with self.assertRaises(BuildSourceError):
            self.source.catalog()


class BuildSourceTransportTests(unittest.TestCase):
    def prepare(self, tool_response=None, sse=False):
        source = BuildSource()
        result = {"content": [{"type": "text", "text": SYNTHETIC_CATALOG}]} if tool_response is None else tool_response
        body = rpc_reply(result)
        content_type = "application/json"
        if sse:
            body = b": heartbeat\r\n\r\nevent: message\r\ndata: " + body + b"\r\n\r\n"
            content_type = "text/event-stream"
        source._opener = Mock()
        source._opener.open.side_effect = [
            FakeResponse(rpc_reply({"protocolVersion": "2025-06-18"}, 1), session="ephemeral-session"),
            FakeResponse(), FakeResponse(body, content_type),
        ]
        return source

    def test_only_fixed_https_post_and_session_header_are_used(self):
        for sse in (False, True):
            source = self.prepare(sse=sse)
            self.assertEqual(source.catalog()[0]["id"], 517)
            calls = source._opener.open.call_args_list
            self.assertEqual(len(calls), 3)
            for call in calls:
                request = call.args[0]
                self.assertEqual(request.full_url, build_source.ENDPOINT)
                self.assertEqual(request.method, "POST")
                self.assertLessEqual(call.kwargs["timeout"], 12)
                self.assertNotIn("Authorization", request.headers)
            self.assertEqual(calls[-1].args[0].get_header("Mcp-session-id"), "ephemeral-session")
            tool = json.loads(calls[-1].args[0].data)
            self.assertEqual(tool["params"]["name"], "lol_list_champions")

    def test_tls_hostname_validation_and_no_proxy_or_redirect(self):
        with patch.object(build_source.urllib.request, "build_opener") as create:
            BuildSource()
        handlers = create.call_args.args
        self.assertEqual(handlers[0].proxies, {})
        self.assertIsNone(handlers[1].redirect_request(None, None, 302, "", {}, "https://elsewhere.invalid"))
        self.assertEqual(handlers[2]._context.verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(handlers[2]._context.check_hostname)

    def test_http_network_and_jsonrpc_errors_are_sanitized(self):
        for error in (
            urllib.error.URLError("private token=secret"),
            urllib.error.HTTPError(build_source.ENDPOINT, 403, "secret", {}, io.BytesIO(b"private")),
            TimeoutError("secret"),
            http.client.BadStatusLine("private token=secret"),
            http.client.IncompleteRead(b"private token=secret", 10),
        ):
            source = BuildSource()
            source._opener = Mock()
            source._opener.open.side_effect = error
            with self.subTest(error=type(error).__name__), self.assertRaises(BuildSourceError) as caught:
                source.catalog()
            self.assertNotIn("secret", str(caught.exception))
            self.assertNotIn("private", str(caught.exception))
        source = self.prepare()
        source._opener.open.side_effect = [FakeResponse(b'{"jsonrpc":"2.0","id":1,"error":{"message":"secret"}}')]
        with self.assertRaises(BuildSourceError) as caught:
            source.catalog()
        self.assertNotIn("secret", str(caught.exception))

    def test_http_throttling_and_server_failures_expose_only_safe_retry_metadata(self):
        cases = [
            (429, {"Retry-After": "120"}, True, 120),
            (503, {"Retry-After": "99999999"}, True, 86400),
            (408, {}, True, 60), (500, {"Retry-After": "not a date"}, True, 60),
            (403, {"Retry-After": "120"}, False, None),
        ]
        for status, headers, transient, delay in cases:
            source = BuildSource()
            source._opener = Mock()
            source._opener.open.side_effect = urllib.error.HTTPError(
                build_source.ENDPOINT, status, "private token=secret", headers, io.BytesIO(b"private"))
            with self.subTest(status=status), self.assertRaises(BuildSourceError) as caught:
                source.catalog()
            self.assertEqual(caught.exception.transient, transient)
            self.assertEqual(caught.exception.retry_after, delay)
            self.assertNotIn("secret", str(caught.exception))
        retry_date = format_datetime(datetime.now(timezone.utc) + timedelta(seconds=180), usegmt=True)
        self.assertTrue(170 <= build_source._retry_after({"Retry-After": retry_date}) <= 180)

    def test_jsonrpc_internal_server_failures_are_transient_without_raw_messages(self):
        for code in (-32603, -32000, -32099):
            source = BuildSource()
            source._opener = Mock()
            body = json.dumps({"jsonrpc": "2.0", "id": 1,
                               "error": {"code": code, "message": "private token=secret"}}).encode()
            source._opener.open.return_value = FakeResponse(body)
            with self.subTest(code=code), self.assertRaises(BuildSourceError) as caught:
                source.catalog()
            self.assertTrue(caught.exception.transient)
            self.assertEqual(caught.exception.retry_after, 60)
            self.assertNotIn("secret", str(caught.exception))

    def test_oversize_redirect_malformed_session_and_wrong_response_id_fail_closed(self):
        responses = [
            FakeResponse(b"x" * (build_source.MAX_PAYLOAD + 1)),
            FakeResponse(b"{}", url="https://elsewhere.invalid"),
            FakeResponse(b"{}", session="secret\r\nAuthorization: secret"),
            FakeResponse(rpc_reply({"protocolVersion": "2025-06-18"}, 99)),
            FakeResponse(b"not json"),
            FakeResponse(b"{}", content_type="text/html"),
        ]
        for response in responses:
            source = BuildSource()
            source._opener = Mock()
            source._opener.open.return_value = response
            with self.subTest(content_type=response.headers["Content-Type"]), self.assertRaises(BuildSourceError):
                source.catalog()


class BuildSourceAvailabilityTests(unittest.TestCase):
    def setUp(self):
        self.source = BuildSource()
        self.source._call_tool = Mock(side_effect=lambda name, arguments:
            catalog_domain() if name == "lol_list_champions" else build_source._parse_text(SYNTHETIC_AVAILABILITY))

    def test_only_unique_catalog_matches_with_positive_role_sample_become_jobs(self):
        result = self.source.availability()
        self.assertEqual(result, [
            {"champion_id": 517, "role": "TOP"},
            {"champion_id": 62, "role": "JUNGLE"},
            {"champion_id": 517, "role": "MID"},
        ])
        arguments = self.source._call_tool.call_args.args[1]
        self.assertEqual((arguments["lang"], arguments["position"]), ("pt_BR", "all"))
        self.assertNotIn("tier", arguments)
        self.assertNotIn("patch", arguments)
        self.assertNotIn("region", arguments)
        self.assertTrue(all(set(row) == {"champion_id", "role"} for row in result))

    def test_ambiguous_and_unknown_names_are_never_guessed(self):
        self.source.catalog = Mock(return_value=[
            {"id": 517, "key": "Sylas", "name": "Sylas"},
            {"id": 518, "key": "Other", "name": "Sylas"},
            {"id": 62, "key": "MonkeyKing", "name": "Wukong"},
        ])
        self.assertEqual(self.source.availability(), [{"champion_id": 62, "role": "JUNGLE"}])
        self.source._availability_cache = None
        self.source.catalog.return_value = [{"id": 1, "key": "Annie", "name": "Annie"}]
        with self.assertRaises(BuildSourceError):
            self.source.availability()
        self.assertIsNone(self.source._availability_cache)

    def test_role_locale_schema_and_sample_must_be_confirmed(self):
        original = build_source._parse_text(SYNTHETIC_AVAILABILITY)
        invalid = []
        for field, value in (("lang", "en_US"), ("position_filter", "mid")):
            root = build_source.copy.deepcopy(original)
            root[field] = value
            invalid.append(root)
        root = build_source.copy.deepcopy(original)
        del root["data"]["positions"]["support"]
        invalid.append(root)
        for field, value in (("play", True), ("play", -1), ("secret", "not allowed")):
            root = build_source.copy.deepcopy(original)
            root["data"]["positions"]["top"][0][field] = value
            invalid.append(root)
        root = build_source.copy.deepcopy(original)
        root["data"]["positions"]["top"] *= 301
        invalid.append(root)
        for root in invalid:
            self.source._availability_cache = None
            self.source._call_tool = Mock(side_effect=lambda name, args, root=root:
                catalog_domain() if name == "lol_list_champions" else root)
            with self.subTest(root=root.get("lang")), self.assertRaises(BuildSourceError):
                self.source.availability()

    def test_manifest_cache_is_copied_and_failure_after_expiry_does_not_return_stale_jobs(self):
        result = self.source.availability()
        result[0]["champion_id"] = 9999
        self.assertEqual(self.source.availability()[0]["champion_id"], 517)
        self.assertEqual(self.source._call_tool.call_count, 2)
        self.source._availability_cache = (time.monotonic() - build_source.CATALOG_TTL - 1, result)
        self.source._call_tool = Mock(side_effect=BuildSourceError("Temporariamente indisponível.", transient=True, retry_after=120))
        with self.assertRaises(BuildSourceError) as caught:
            self.source.availability()
        self.assertTrue(caught.exception.transient)
        self.assertEqual(caught.exception.retry_after, 120)


if __name__ == "__main__":
    unittest.main()
