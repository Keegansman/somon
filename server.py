#!/usr/bin/env python3
"""Setup Coach Local: a loopback-only LoL companion with no third-party dependencies."""
from __future__ import annotations

import argparse
import base64
import copy
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
from contextlib import closing
from draft_advisor import DraftAdvisor, different_account
from patch_notes import (YOUTUBE_CACHE_SECONDS, YOUTUBE_VIDEO_ID, most_played as patch_most_played,
                         notes as patch_notes, patch_news, patch_schedule, riot_articles, rift_champion_changes,
                         youtube_thumbnail, youtube_videos)
import hashlib
import ctypes
from datetime import datetime, timezone, timedelta
import hmac
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
import os
from pathlib import Path
import re
import secrets
import sqlite3
import ssl
import sys
import platform
import threading
import time
from urllib.parse import parse_qs, unquote, urlencode, urlsplit
from urllib.request import Request, urlopen
import webbrowser
import desktop_launcher
from app_updater import AppUpdater
from ai_knowledge import KnowledgeIndex, compact_text as compact_knowledge_text
from ai_match_review import compact_timeline as compact_ai_timeline, fit_payload as fit_ai_payload, match_context as ai_match_context
from ai_memory import CoachMemory, coach_chat_text
from history_store import HistoryStore
from somon_ai_client import SomonAIClient, SomonAIError

from coach import farm_pace, objective_timers, key as coach_champion_key
from engine import DEFAULT_SETTINGS as COACH_DEFAULT_SETTINGS, Engine, comparison_brief
from build_cache import ROLES as RIFT_META_ROLES
from build_source import BuildSourceError
from build_sanitizer import (BuildRules, bundled_rules, clean_card_variants, clean_comparison,
                             clean_complete, clean_flexible, clean_guidance, clean_loadout)
from otp_builds import (
    OtpBuildCache, PRO_SOURCE, SOURCE as OTP_SOURCE, TEAM_LOGO_FILENAME, normalize_otp_role, team_logo_filename,
)
from demo import DemoSource
from speech import WindowsSpeech
from notifications import WindowsNotifications
from overlay import WindowsOverlay
from overlay_layouts import (DEFAULT_OVERLAY_LAYOUTS, PANEL_DIMENSIONS, PANEL_SCALES,
                             PRESET_PANELS, validate_component, validate_layouts)
import ollama_client
from preparation import Preparation, PreparationError, PREVIEW_SECONDS
from purchase_guide import PurchaseGuide, PurchaseGuideError, purchase_mode
from player_profiles import QUEUE, PlayerProfiles, _identity, own_display_identity
from profile_icons import ProfileIconCache
from match_details import MatchDetails, identity_key, DetailsExtractionError, extract_scoreboard, has_scoreboard
from history_backfill import HistoryBackfill
from dashboard_history import DASHBOARD_ANALYSIS_QUEUES, DashboardHistory, PERSONAL_INSIGHT_QUEUES
from somon_score import radar_and_goals, rank_order_key, score_match
from ranked_cache import RankedCache
from mastery_cache import MasteryCache
from ranked_emblems import RankedEmblems, EmblemError
from item_assets import ItemAssets, _item_png_valid
from items_hub import ItemsHub, ItemsHubError
from personal_configurations import PersonalConfigurations
from league_client import LeagueClientError
from scouting import MULTI_SEARCH_REGIONS, SummonerProfileCache, label as scout_label, multi_search
from purchase_plans import SavedPurchasePlans, CustomBuildsStore, custom_build, champion_key
from offmeta_builds import catalog as offmeta_catalog
from aram_fun_builds import catalog as aram_fun_catalog
from aram_builds_catalog import editorial as aram_main_editorial, loadouts as aram_main_loadouts, ITEM_NAMES as ARAM_ITEM_NAMES, ITEM_DETAILS as ARAM_ITEM_DETAILS, CHAMPIONS as ARAM_CHAMPIONS
from aram_balance import balance as aram_balance
from aram_hub import hub as aram_hub, augment_icon
from queue_status import QueueStatus
from friend_highlights import FriendHighlights
from patch_catalog import PatchCatalog
from champion_assets import ChampionAssets, ChampionAssetsError
from matchup_notes import MatchupNotes
from matchups import Matchups
from matchup_stats import CONTEXT as MATCHUP_STATS_CONTEXT, demo_stats, demo_card_stats, champion_card_stats, load_stats
from draft_plans import load_draft_plan_catalog
from offline_builds import load_current, draft_status, find_builds
from build_packages import load_package as load_complete_package, find_complete
from build_evidence import load_evidence, for_builds as evidence_for_builds
from situational_guidance import (
    load_champion_cards, load_flexible_builds, load_guidance, load_purchase_comparisons,
)
from lcu_history_sync import LcuHistorySync
from local_history import (RANKED_QUEUE_CATEGORIES, RANKED_QUEUE_TYPES, RIFT_QUEUE_CATEGORIES,
                           RIFT_QUEUE_IDS, V5_QUEUE_ID, canonical_game_mode, season_for)
from local_scoreboard import lcu_game_details, scoreboard_roles
from riot_api import PLATFORM_ROUTE, RiotAPI, RiotAPIError, load_saved_key, save_key
from legacy_import import LegacyImport

VERSION = '1.7.0'
OVERLAY_MODULE_FLAGS = {
    'alerts': 'overlay_enabled', 'next_purchase': 'purchase_overlay_enabled',
    'farm': 'farm_overlay_enabled', 'objectives': 'objective_overlay_enabled',
}
OVERLAY_MODULE_MODES = {
    panel: ('RIFT', 'ARAM') if panel in ('alerts', 'next_purchase') else ('RIFT',)
    for panel in OVERLAY_MODULE_FLAGS
}
OVERLAY_SETTINGS_LAYOUTS = {
    mode: {panel: dict(box, display='hidden', visible=False) if panel in OVERLAY_MODULE_FLAGS else dict(box)
           for panel, box in layout.items()}
    for mode, layout in DEFAULT_OVERLAY_LAYOUTS.items()
}
UI_THEMES = frozenset({'setup-pro', 'oled', 'void', 'challenger', 'emerald', 'elo'})
DEFAULT_SETTINGS = {**COACH_DEFAULT_SETTINGS, 'ui_theme': 'setup-pro',
                    'overlay_master_enabled': True, 'overlay_preset': 'complete',
                    'overlay_layouts': OVERLAY_SETTINGS_LAYOUTS, 'overlay_custom_layouts': OVERLAY_SETTINGS_LAYOUTS,
                    'ai_ingame_enabled': False, 'ai_ingame_mode': 'manual',
                    'ai_ingame_interval_seconds': 180, 'ai_ingame_max_per_match': 5,
                    'ai_ingame_overlay': True, 'ai_ingame_notifications': True}
SOMON_CHANGELOG_URL = 'https://raw.githubusercontent.com/Keegansman/somon/main/somon_changelog.json'
SOMON_CHANGELOG_TTL = 3 * 3600
SOMON_CHANGELOG_MAX_BYTES = 512 * 1024
# Recortes legados de confronto permanecem sem fontes configuradas.
COUNTER_AUTHORIZED_SOURCES = frozenset()
BASE = Path(__file__).resolve().parent
MAX_BODY = 16_384
GAME_ICON_CACHE_CONTROL = 'public, max-age=86400'
RANGES = {'volume': (0, 100), 'rate': (-5, 5), 'gold_threshold': (500, 5000),
          'health_threshold': (10, 60), 'reminder_minutes': (1, 10), 'speech_gap': (10, 120),
          'overlay_duration': (2, 8), 'lane_cs_threshold': (5, 100),
          'overlay_transparency': (0, 80), 'purchase_overlay_transparency': (0, 80),
          'lane_level_threshold': (1, 3), 'lane_alert_cooldown': (30, 600),
          'ai_ingame_interval_seconds': (90, 600), 'ai_ingame_max_per_match': (1, 15)}
ROLES = {'AUTO', 'TOP', 'JUNGLE', 'MID', 'ADC', 'SUPPORT'}
AI_INGAME_TIERS = {'vip': 90, 'admin': 15}
AI_INGAME_FIELDS = frozenset(key for key in DEFAULT_SETTINGS if key.startswith('ai_ingame_'))
AI_INGAME_TRIGGERS = {
    'objective_soon': 'Objetivo próximo', 'item_affordable': 'Compra pronta', 'low_health': 'Vida baixa',
    'power_spike': 'Pico de poder', 'recall_window': 'Janela de retorno',
    'lane_pressure': 'Ritmo de rota', 'level_up': 'Evolução de nível',
}


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def overlay_display_areas():
    """Full monitor areas used by the native overlay, without window details."""
    if os.name != 'nt':
        return {}
    from ctypes import wintypes

    class MonitorInfo(ctypes.Structure):
        _fields_ = [('cbSize', wintypes.DWORD), ('rcMonitor', wintypes.RECT),
                    ('rcWork', wintypes.RECT), ('dwFlags', wintypes.DWORD)]

    user32 = ctypes.windll.user32
    try:
        monitor_scale = ctypes.windll.shcore.GetScaleFactorForMonitor
        monitor_scale.argtypes = (wintypes.HANDLE, ctypes.POINTER(ctypes.c_int))
        monitor_scale.restype = ctypes.c_long
    except (OSError, AttributeError):
        monitor_scale = None
    monitors = []
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HANDLE,
                                      wintypes.HDC, ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)
    user32.GetMonitorInfoW.argtypes = (wintypes.HANDLE, ctypes.POINTER(MonitorInfo))
    user32.GetMonitorInfoW.restype = wintypes.BOOL
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.MonitorFromWindow.argtypes = (wintypes.HWND, wintypes.DWORD)
    user32.MonitorFromWindow.restype = wintypes.HANDLE
    active_handle = user32.MonitorFromWindow(user32.GetForegroundWindow(), 1)
    user32.EnumDisplayMonitors.argtypes = (wintypes.HDC, ctypes.POINTER(wintypes.RECT), callback_type, wintypes.LPARAM)
    user32.EnumDisplayMonitors.restype = wintypes.BOOL

    def collect(handle, _dc, _rect, _data):
        info = MonitorInfo()
        info.cbSize = ctypes.sizeof(info)
        if user32.GetMonitorInfoW(handle, ctypes.byref(info)):
            work = info.rcMonitor
            percent = ctypes.c_int(100)
            if monitor_scale is not None and monitor_scale(handle, ctypes.byref(percent)) != 0:
                percent.value = 100
            monitors.append({'width': work.right - work.left, 'height': work.bottom - work.top,
                             'dpi': round(96 * percent.value / 100), 'primary': bool(info.dwFlags & 1),
                             'active': handle == active_handle})
        return True

    user32.EnumDisplayMonitors(None, None, callback_type(collect), 0)
    primary = next((area for area in monitors if area['primary']), None)
    secondary = next((area for area in monitors if not area['primary']), None)
    active = next((area for area in monitors if area['active']), primary)
    return {'primary': primary, 'secondary': secondary, 'active': active} if primary else {}


def data_directory():
    if os.name == 'nt':
        root = Path(os.environ.get('LOCALAPPDATA') or (Path.home() / 'AppData/Local'))
    else:
        root = Path(os.environ.get('XDG_DATA_HOME') or (Path.home() / '.local/share'))
    return root / 'SetupCoach'


class ProcessMetrics:
    """Low-cost, cached Windows process CPU and working-set measurements."""
    class _FileTime(ctypes.Structure):
        _fields_ = [('low', ctypes.c_uint32), ('high', ctypes.c_uint32)]

    class _MemoryCounters(ctypes.Structure):
        _fields_ = [('cb', ctypes.c_uint32), ('page_faults', ctypes.c_uint32),
                    ('peak_working_set', ctypes.c_size_t), ('working_set', ctypes.c_size_t),
                    ('peak_paged_pool', ctypes.c_size_t), ('paged_pool', ctypes.c_size_t),
                    ('peak_nonpaged_pool', ctypes.c_size_t), ('nonpaged_pool', ctypes.c_size_t),
                    ('pagefile', ctypes.c_size_t), ('peak_pagefile', ctypes.c_size_t)]

    def __init__(self, interval=5.0, clock=time.monotonic):
        self.interval, self.clock = interval, clock
        self.lock = threading.Lock()
        self.last_at = None
        self.last_cpu_ticks = None
        self.value = {'cpu_percent': None, 'memory_mb': None}
        self.last_mode = None
        self.samples = {'complete': [], 'normal': [], 'game': []}
        self.kernel32 = self.psapi = self.process = None
        if os.name == 'nt':
            try:
                self.kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
                self.psapi = ctypes.WinDLL('psapi', use_last_error=True)
                self.kernel32.GetCurrentProcess.restype = ctypes.c_void_p
                self.process = self.kernel32.GetCurrentProcess()
                self.kernel32.GetProcessTimes.argtypes = [ctypes.c_void_p,
                    ctypes.POINTER(self._FileTime), ctypes.POINTER(self._FileTime),
                    ctypes.POINTER(self._FileTime), ctypes.POINTER(self._FileTime)]
                self.psapi.GetProcessMemoryInfo.argtypes = [ctypes.c_void_p,
                    ctypes.POINTER(self._MemoryCounters), ctypes.c_uint32]
            except (AttributeError, OSError):
                self.kernel32 = self.psapi = self.process = None

    @staticmethod
    def _ticks(value):
        return (value.high << 32) | value.low

    def _record(self, mode, cpu_percent, memory_mb):
        if mode not in self.samples:
            return
        self.samples[mode].append({'cpu_percent': cpu_percent, 'memory_mb': memory_mb})
        del self.samples[mode][:-24]

    def _comparison(self):
        result = {}
        for mode, samples in self.samples.items():
            cpu = [sample['cpu_percent'] for sample in samples if sample['cpu_percent'] is not None]
            memory = [sample['memory_mb'] for sample in samples if sample['memory_mb'] is not None]
            result[mode] = {'samples': len(samples),
                            'cpu_percent_avg': round(sum(cpu) / len(cpu), 1) if cpu else None,
                            'memory_mb_avg': round(sum(memory) / len(memory), 1) if memory else None}
        return result

    def snapshot(self, mode='normal'):
        now = self.clock()
        with self.lock:
            if self.last_at is not None and now - self.last_at < self.interval:
                return {**self.value, 'comparison': self._comparison()}
            self.last_at = now
            if self.kernel32 is None or self.psapi is None:
                return {**self.value, 'comparison': self._comparison()}
            try:
                created, exited = self._FileTime(), self._FileTime()
                kernel, user = self._FileTime(), self._FileTime()
                counters = self._MemoryCounters()
                counters.cb = ctypes.sizeof(counters)
                if (not self.kernel32.GetProcessTimes(self.process, ctypes.byref(created),
                        ctypes.byref(exited), ctypes.byref(kernel), ctypes.byref(user))
                        or not self.psapi.GetProcessMemoryInfo(self.process, ctypes.byref(counters), counters.cb)):
                    return {**self.value, 'comparison': self._comparison()}
                cpu_ticks = self._ticks(kernel) + self._ticks(user)
                changed_mode = self.last_mode is not None and self.last_mode != mode
                if self.last_cpu_ticks is not None and not changed_mode and now > getattr(self, '_previous_at', now):
                    elapsed = now - self._previous_at
                    cpu_seconds = max(0, cpu_ticks - self.last_cpu_ticks) / 10_000_000
                    self.value['cpu_percent'] = round(min(100.0, cpu_seconds / elapsed /
                        max(1, os.cpu_count() or 1) * 100), 1)
                else:
                    self.value['cpu_percent'] = None
                self.last_cpu_ticks, self._previous_at = cpu_ticks, now
                self.value['memory_mb'] = round(counters.working_set / (1024 * 1024), 1)
                self._record(mode, self.value['cpu_percent'], self.value['memory_mb'])
                self.last_mode = mode
            except (OSError, ValueError, TypeError):
                pass
            return {**self.value, 'comparison': self._comparison()}


def validate_settings(previous, patch, *, load_overlay_preferences=False):
    if not isinstance(patch, dict):
        raise ValueError('As configurações precisam ser um objeto JSON.')
    result = copy.deepcopy(previous)
    for key, value in patch.items():
        if load_overlay_preferences and key in ('ai_provider', 'ai_profile'):
            continue
        if key not in DEFAULT_SETTINGS:
            raise ValueError('Configuração desconhecida: ' + str(key)[:40])
        if key in {'paused', 'voice_enabled', 'notification_enabled', 'overlay_master_enabled',
                   'overlay_enabled', 'purchase_overlay_enabled',
                   'objective_overlay_enabled', 'farm_overlay_enabled',
                   'opponent_comparison_enabled', 'lane_deficit_enabled', 'onboarding_dismissed', 'performance_auto',
                   'ai_ingame_enabled', 'ai_ingame_overlay', 'ai_ingame_notifications'}:
            if type(value) is not bool:
                raise ValueError('Valor inválido para ' + key)
        elif key in RANGES:
            lo, hi = RANGES[key]
            if key in {'lane_cs_threshold', 'lane_level_threshold', 'lane_alert_cooldown',
                       'overlay_transparency', 'purchase_overlay_transparency',
                       'ai_ingame_interval_seconds', 'ai_ingame_max_per_match'} and type(value) is not int:
                raise ValueError(key + ' deve ser um número inteiro.')
            if type(value) not in (int, float) or not lo <= value <= hi or not math.isfinite(value):
                raise ValueError(f'{key} deve estar entre {lo} e {hi}.')
            value = int(value)
        elif key == 'mode' and value not in {'demo', 'live'}:
            raise ValueError('Modo inválido.')
        elif key == 'ai_ingame_mode' and value not in ('manual', 'auto'):
            raise ValueError('Escolha o modo manual ou automático do Coach IA.')
        elif key == 'performance_mode' and value not in {'complete', 'normal', 'game'}:
            raise ValueError('Modo de desempenho inválido.')
        elif key == 'ui_theme':
            if not isinstance(value, str) or value not in UI_THEMES:
                value = DEFAULT_SETTINGS['ui_theme']
        elif key == 'meta_auto_sync' and value not in ('24h', '48h', 'manual'):
            raise ValueError('Escolha uma frequência válida para a atualização de meta.')
        elif key == 'meta_sync_favorites':
            if not isinstance(value, list) or len(value) > 500 or any(type(cid) is not int or not 1 <= cid <= 10000 for cid in value):
                raise ValueError('Favoritos inválidos para a atualização de meta.')
            value = list(dict.fromkeys(value))
        elif key == 'role' and value not in ROLES:
            raise ValueError('Função inválida.')
        elif key == 'overlay_monitor' and (not isinstance(value, str) or value not in {'primary', 'active', 'secondary'}):
            raise ValueError('Monitor da sobreposição inválido.')
        elif key == 'overlay_preset' and (not isinstance(value, str) or value not in PRESET_PANELS):
            raise ValueError('Modo do Estúdio de overlays inválido.')
        elif key in {'overlay_layouts', 'overlay_custom_layouts'}:
            layouts = validate_layouts(value)
            for mode, layout in layouts.items():
                for panel in layout.keys() - value.get(mode, {}).keys():
                    layout[panel] = dict(previous.get(key, {}).get(mode, {}).get(
                        panel, OVERLAY_SETTINGS_LAYOUTS[mode][panel]))
            result[key] = layouts
            continue
        elif key == 'coach_profile' and (not isinstance(value, str) or value not in {'custom', 'focused'}):
            raise ValueError('Perfil de avisos inválido.')
        elif key in {'voice_name', 'ollama_model'}:
            if not isinstance(value, str) or len(value) > 180 or any(ord(c) < 32 for c in value):
                raise ValueError('Nome inválido.')
        elif key == 'modules':
            if not isinstance(value, dict):
                raise ValueError('Módulos inválidos.')
            for module, state in value.items():
                if module not in DEFAULT_SETTINGS['modules'] or type(state) is not bool:
                    raise ValueError('Módulo inválido.')
                result['modules'][module] = state
            continue
        result[key] = value
    if 'overlay_layouts' in patch or any(flag in patch for flag in OVERLAY_MODULE_FLAGS.values()):
        layouts = result['overlay_layouts'] = validate_layouts(result['overlay_layouts'])
        has_layout = 'overlay_layouts' in patch
        for panel, flag in OVERLAY_MODULE_FLAGS.items():
            modes = OVERLAY_MODULE_MODES[panel]
            for mode in modes:
                box = layouts[mode][panel]
                if has_layout and load_overlay_preferences:
                    # Older settings kept switches and their panel visibility independently.
                    saved_panel = patch['overlay_layouts'].get(mode, {}).get(panel, {})
                    if not result[flag] and (flag in patch or 'display' not in saved_panel):
                        box.update(display='hidden', visible=False)
                    elif result[flag] and not saved_panel:
                        box.update(display='always', visible=True)
                elif not has_layout and flag in patch:
                    display = box['display'] if box['visible'] else 'always'
                    box.update(display=display if result[flag] else 'hidden', visible=result[flag])
                    if panel != 'alerts' and result[flag] and result.get('overlay_preset') == 'complete':
                        combined = layouts[mode]['purchase']
                        if not combined['visible']:
                            combined.update(display='always', visible=True)
            result[flag] = any(layouts[mode][panel]['visible'] for mode in modes)
    if patch.get('coach_profile') == 'focused' and previous.get('coach_profile') != 'focused':
        # Selecting this profile prepares a low-noise starting point. Explicit
        # module/duration choices in the same request still belong to the user.
        requested_modules = patch.get('modules', {})
        for module, enabled in {'health': False, 'gold': False, 'vision': False,
                                'objectives': True, 'milestones': True}.items():
            if module not in requested_modules:
                result['modules'][module] = enabled
        if 'overlay_duration' not in patch:
            result['overlay_duration'] = 3
    return result


class LiveDataError(Exception):
    pass


class LiveData:
    """No proxy, no redirects, no configurable hosts, and certificate verification."""
    def __init__(self):
        self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        self.context.minimum_version = ssl.TLSVersion.TLSv1_2
        self.context.load_verify_locations(cafile=str(BASE / 'certs/riotgames.pem'))

    def fetch(self):
        connection = http.client.HTTPSConnection('127.0.0.1', 2999, context=self.context, timeout=1.2)
        try:
            connection.request('GET', '/liveclientdata/allgamedata', headers={'Accept': 'application/json'})
            response = connection.getresponse()
            data = response.read(2_000_001)
            if response.status != 200 or len(data) > 2_000_000:
                raise LiveDataError('O cliente do LoL ainda não disponibilizou dados válidos.')
            value = json.loads(data)
            if (not isinstance(value, dict) or not isinstance(value.get('activePlayer'), dict)
                    or not isinstance(value.get('gameData'), dict) or not isinstance(value.get('allPlayers'), list)):
                raise LiveDataError('Os dados locais do LoL ainda estão incompletos.')
            clock = value['gameData'].get('gameTime')
            if type(clock) not in (int, float) or not math.isfinite(clock) or clock < 0:
                raise LiveDataError('O relógio da partida ainda não está disponível.')
            return value
        except ssl.SSLCertVerificationError as exc:
            raise LiveDataError('Não foi possível validar o certificado local do LoL. Atualize o certificado Riot; veja LEIA-ME.html.') from exc
        except (OSError, ValueError, http.client.HTTPException) as exc:
            raise LiveDataError('Aguardando uma partida aberta no LoL. O lobby não fornece os dados desta versão.') from exc
        finally:
            connection.close()


class LocalStore:
    def __init__(self, directory):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.warning = ''

    def read(self, name, fallback):
        path = self.directory / name
        try:
            if not path.exists():
                return copy.deepcopy(fallback)
            if path.stat().st_size > 15_000_000:
                raise ValueError('too large')
            return json.loads(path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            # Preserve a recoverable copy before subsequent writes use a fallback.
            try:
                if path.exists():
                    backup = path.with_name(path.name + '.invalid-' + str(time.time_ns()))
                    os.replace(path, backup)
                    self.warning = 'Um arquivo local não pôde ser lido. Uma cópia de recuperação foi preservada na pasta de dados.'
            except OSError:
                self.warning = 'Um arquivo local não pôde ser lido. Usando valores padrão; consulte a pasta de dados.'
            return copy.deepcopy(fallback)

    def write(self, name, value):
        path = self.directory / name
        tmp = self.directory / (name + '.tmp')
        try:
            with tmp.open('w', encoding='utf-8', newline='\n') as out:
                json.dump(value, out, ensure_ascii=False, indent=2, allow_nan=False)
                out.flush()
                os.fsync(out.fileno())
            if os.name != 'nt':
                tmp.chmod(0o600)
            os.replace(tmp, path)
            return True
        except (OSError, ValueError):
            self.warning = 'Não foi possível salvar no computador. O painel continua funcionando, mas os dados podem ser perdidos ao fechar.'
            return False


class SomonChangelog:
    def __init__(self, directory, in_match):
        self._cache_path = Path(directory) / 'somon-changelog-cache.json'
        self._in_match = in_match
        self._lock = threading.Lock()
        self._retry_after = 0
        self._cache = None
        try:
            envelope = self._read(self._cache_path)
            if isinstance(envelope, dict) and type(envelope.get('saved_at')) in (int, float):
                data = self._validate(envelope.get('data'))
                if data is not None:
                    self._cache = (envelope['saved_at'], data)
        except (OSError, ValueError, RecursionError):
            pass

    @staticmethod
    def _decode(raw):
        if len(raw) > SOMON_CHANGELOG_MAX_BYTES:
            raise ValueError('Changelog acima do limite.')
        return json.loads(raw)

    @classmethod
    def _read(cls, path):
        with path.open('rb') as stream:
            return cls._decode(stream.read(SOMON_CHANGELOG_MAX_BYTES + 1))

    @staticmethod
    def _validate(data):
        if not isinstance(data, dict):
            return None
        releases, roadmap = data.get('releases'), data.get('roadmap')
        if not isinstance(releases, list) or not isinstance(roadmap, list):
            return None
        for release in releases:
            if (not isinstance(release, dict)
                    or not all(isinstance(release.get(key), str) for key in ('version', 'date', 'highlight'))
                    or not all(isinstance(release.get(key), list)
                               and all(isinstance(item, str) for item in release[key]) for key in ('added', 'changed'))):
                return None
        for group in roadmap:
            if (not isinstance(group, dict) or not all(isinstance(group.get(key), str) for key in ('title', 'status'))
                    or not isinstance(group.get('items'), list)):
                return None
            for item in group['items']:
                if isinstance(item, str):
                    continue
                if (not isinstance(item, dict)
                        or not all(isinstance(item.get(key), str) for key in ('title', 'area', 'description'))
                        or not isinstance(item.get('status', ''), str)):
                    return None
        return {'releases': releases, 'roadmap': roadmap}

    def _fetch(self):
        target = urlsplit(SOMON_CHANGELOG_URL)
        with closing(http.client.HTTPSConnection(target.hostname, timeout=4)) as connection:
            connection.request('GET', target.path, headers={'Accept': 'application/json', 'User-Agent': f'SOMON/{VERSION}'})
            with connection.getresponse() as response:
                if response.status == 200:
                    return self._validate(self._decode(response.read(SOMON_CHANGELOG_MAX_BYTES + 1)))
        return None

    def _fresh(self):
        cached = self._cache
        return cached[1] if cached and 0 <= time.time() - cached[0] < SOMON_CHANGELOG_TTL else None

    def _refresh(self):
        self._retry_after = time.monotonic() + 300
        try:
            data = self._fetch()
            if data is not None:
                saved_at = time.time()
                self._cache = (saved_at, data)
                temporary = self._cache_path.with_suffix('.tmp')
                with temporary.open('w', encoding='utf-8') as out:
                    json.dump({'saved_at': saved_at, 'data': data}, out, ensure_ascii=False)
                temporary.replace(self._cache_path)
        except (OSError, http.client.HTTPException, ValueError, RecursionError):
            pass

    def payload(self):
        if self._fresh() is None and time.monotonic() >= self._retry_after and self._lock.acquire(blocking=False):
            try:
                if self._fresh() is None and time.monotonic() >= self._retry_after and not self._in_match():
                    self._refresh()
            finally:
                self._lock.release()
        data = self._fresh()
        if data is None or not any(release['version'] == VERSION for release in data['releases']):
            # Keep the installed release visible while GitHub or its local cache is behind.
            try:
                data = self._validate(self._read(BASE / 'somon_changelog.json')) or data
            except (OSError, ValueError, RecursionError):
                pass
        return {'current_version': VERSION, **(data or {'releases': [], 'roadmap': []})}


class CoachApp:
    def __init__(self, directory=None, no_voice=False, no_notifications=False, no_overlay=False):
        self.lock = threading.RLock()
        self.stop_event = threading.Event()
        self.analysis_lock = threading.Lock()
        self.store = LocalStore(directory or data_directory())
        self.matchup_notes = MatchupNotes(self.store)
        self.ai_client = SomonAIClient(self.store, VERSION)
        self._ai_ingame_lock = threading.Lock()
        self._ai_ingame_busy = False
        self._ai_ingame_started_at = None
        self._ai_ingame_cooldown_until = 0
        self._ai_ingame_status_cache = {}
        self._ai_ingame_status_at = -float('inf')
        self._ai_ingame_status_pending = False
        self.ai_memory = CoachMemory(self.store)
        self._coach_match_cache = {}
        self.performance_metrics = ProcessMetrics()
        self.riot_api = RiotAPI()
        if not self.riot_api.has_local_key():
            try:
                saved_key = load_saved_key(self.store.directory)
                if saved_key:
                    self.riot_api.validate_key(saved_key)
                    self.riot_api.set_key(saved_key)
            except (OSError, ValueError):
                self.store.warning = 'Não foi possível ler a chave Riot protegida; configure-a novamente.'
        self._official_sync = {'running': False, 'message': 'Sincronização não iniciada.', 'processed': 0, 'total': 0}
        self._official_sync_cancel = threading.Event()
        self.preparation = Preparation(self.store.directory)
        self._search_friends_lock = threading.Lock()
        self._search_friends_cache = (None, ())
        self._search_friends_refresh_at = 0.0
        self.offline_builds = load_current()
        self.draft_advisor = DraftAdvisor((self.offline_builds or {}).get('champions',[]) or
                                         [{'id':i,'name':n} for i,n in ARAM_CHAMPIONS.items()])
        self._draft_history_cache = {}
        self._draft_history_lock = threading.Lock()
        self.complete_builds = load_complete_package(Path(__file__).resolve().parent / 'offline-data' / 'build-patches', include_item_names=True)
        self.draft_plan_catalog = load_draft_plan_catalog(BASE / 'offline-data' / 'draft-plans.json',
            (self.offline_builds or {}).get('champions', []), self.complete_builds)
        self.complete_evidence = load_evidence(Path(__file__).resolve().parent / 'offline-data' / 'build-patches', self.complete_builds)
        self.complete_guidance = load_guidance(Path(__file__).resolve().parent / 'offline-data' / 'build-patches', self.complete_builds)
        self.flexible_builds = load_flexible_builds(BASE / 'offline-data' / 'build-patches', self.complete_builds)
        self.purchase_comparisons = load_purchase_comparisons(BASE / 'offline-data' / 'build-patches',
                                                               self.complete_builds, self.flexible_builds)
        self.champion_cards = load_champion_cards(BASE / 'offline-data' / 'build-patches', self.complete_builds)
        self.editorial_build_revision = (hashlib.sha256(json.dumps(
            [self.complete_builds, self.complete_guidance, self.flexible_builds, self.purchase_comparisons, aram_main_editorial()],
            sort_keys=True).encode('utf-8')).hexdigest()
            )
        self.purchase_guide = PurchaseGuide(client=self.preparation.client)
        self.saved_purchase_plans = SavedPurchasePlans(self.store)
        self.custom_builds = CustomBuildsStore(self.store)
        self.purchase_restore_context = None
        self.purchase_auto_retry_at = None
        self.purchase_selection = {'saved': False, 'restored': False, 'message': ''}
        self.patch_catalog = PatchCatalog(self.store.directory,
            editorial_patch=(self.complete_builds or {}).get('patch'),
            editorial_reference_patch=(self.champion_cards or {}).get('asset_version'))
        self.ai_knowledge = KnowledgeIndex(self.store.directory, catalog=self.patch_catalog.catalog)
        self.preparation.rules_provider = self.patch_catalog.build_rules
        self.preparation.recommendations.rules_provider = self.patch_catalog.build_rules
        for cache in (self.preparation.source, self.preparation.aram_source):
            cache.source.rules_provider = self.patch_catalog.build_rules
        self.item_assets = ItemAssets(self.store.directory, client=self.preparation.client,
                                      public_catalog=self.patch_catalog.catalog)
        self.items_hub = ItemsHub(self.store)
        self.personal_configurations = PersonalConfigurations(self.store, self.preparation)
        self.champion_assets = ChampionAssets(self.store.directory)
        self.patch_catalog.on_updated = self._refresh_patch_assets
        self.champion_assets.configure_card_cache(self.champion_cards, self.complete_builds,
                                                   self.preparation.assets.card_rune_fallback)
        if self.patch_catalog.status()['catalog_ready']:
            self.champion_assets.refresh_catalog()
        self.ranked_emblems = RankedEmblems(self.champion_assets)
        self.matchups = Matchups(self.store, self.champion_assets, statistics=load_stats(
            {row['id'] for row in (self.offline_builds or {}).get('champions', [])}, self.store.directory / 'matchup-stats'))
        self.demo_matchup_stats = demo_stats()
        self.history_store = HistoryStore(self.store.directory, self.store)
        self.player_profiles = PlayerProfiles(client=self.preparation.client, store=self.store,
                                              champions=(self.offline_builds or {}).get('champions')
                                              or [{'id': i, 'name': name} for i, name in ARAM_CHAMPIONS.items()])
        self.player_profiles.reconcile_accounts(self._merge_duplicate_profile_history)
        self.profile_icons = ProfileIconCache(self.store.directory, self.riot_api, self._resolve_icon_puuid)
        self.summoner_profiles = SummonerProfileCache(self.preparation.client, self.riot_api, ARAM_CHAMPIONS,
                                                       self._summoner_avatar, self.stop_event)
        self.ranked_cache = RankedCache(self.store.directory, self.riot_api, self._resolve_icon_puuid)
        self.mastery_cache = MasteryCache(self.store.directory, self.riot_api, self._resolve_icon_puuid)
        self._detected_account = None
        self.friend_highlights = FriendHighlights()
        self.purchase_overlay_plan = None
        self.unified_overlay_last = -float('inf')
        self.overlay_layout_revision = 0
        self.match_panel = None
        saved_settings = self.store.read('settings.json', {})
        migrated = False
        try:
            defaults = copy.deepcopy(DEFAULT_SETTINGS)
            if isinstance(saved_settings, dict) and saved_settings and 'performance_mode' not in saved_settings:
                defaults['performance_mode'] = 'normal'
            if isinstance(saved_settings, dict):
                for key in ('unified_overlay_enabled', 'unified_overlay_layout', 'unified_overlay_transparency'):
                    saved_settings.pop(key, None)
            self.settings = validate_settings(defaults, saved_settings, load_overlay_preferences=True)
            if isinstance(saved_settings, dict) and 'overlay_custom_layouts' not in saved_settings:
                self.settings['overlay_custom_layouts'] = copy.deepcopy(self.settings['overlay_layouts'])
            # v0.1 enabled the Windows voice by default. Switch once to the new
            # notification-first preference, preserving every other valid choice.
            if saved_settings and 'notification_enabled' not in saved_settings:
                self.settings['voice_enabled'] = False
                self.settings['notification_enabled'] = True
                migrated = True
        except (ValueError, TypeError):
            self.settings = copy.deepcopy(DEFAULT_SETTINGS)
            self.store.warning = 'Configurações antigas não puderam ser aplicadas. Usando os valores padrão.'
        self.settings['paused'] = False
        if migrated:
            self.store.write('settings.json', self.settings)
        self.match_details = MatchDetails(self.history_store, self.riot_api, self._details_current, self._details_commit, self.stop_event, local_details=self._details_local)
        self.history_backfill = HistoryBackfill(self.history_store, self.riot_api, self._details_current, self._official_summary,
                                                lambda: self._official_sync['running'], self.stop_event, commit=self._backfill_commit)
        self.dashboard_history = DashboardHistory(self.history_store,
            (self.offline_builds or {}).get('champions') or
            [{'id': identifier, 'name': name} for identifier, name in ARAM_CHAMPIONS.items()])
        self.legacy_import = LegacyImport(self.store.directory, self.history_store)
        self.history = self.history_store.load()
        if self.history_store.warning:
            self.store.warning = self.history_store.warning
        self.engine = Engine(self.settings, coach_context_provider=self._coach_context)
        self._reset_ingame_ai()
        self.demo = DemoSource()
        self.live = LiveData()
        self.speech = WindowsSpeech(enabled=not no_voice)
        self.notifications = WindowsNotifications(enabled=not no_notifications)
        self.no_overlay = no_overlay
        self.overlay = None
        self.snapshot = None
        if self.settings['overlay_master_enabled'] and any(self.settings[key] for key in OVERLAY_MODULE_FLAGS.values()):
            self._ensure_overlay()
        self.alerts = []
        self.demo_summary = None
        self.latest_summary = self.history[0] if self.history else None
        self.connection = 'demo' if self.settings['mode'] == 'demo' else 'waiting'
        self.message = 'Demonstração com dados fictícios. Você pode mudar para uma partida real quando quiser.'
        self.ollama = {'available': False, 'models': [], 'message': 'IA local opcional. Verifique o Ollama na aba de histórico.'}
        self.generation = 0
        self.current_complete = False
        self.last_good_at = None
        self.last_read_at = None
        self.disconnected_saved = False
        self.last_identity = None
        self.worker = None
        self.shutdown_callback = None
        self.queue_status = QueueStatus(client=self.preparation.client, enabled=lambda: self.settings['mode'] == 'live'
                                       and not self.stop_event.is_set())
        self.lcu_history = LcuHistorySync(self.preparation.client, self._lcu_resolve_profile,
                                          self._lcu_commit, lambda: self.champion_assets.status().get('champions', []),
                                          lambda: self.settings['mode'] == 'live' and not self.settings['paused'], self.stop_event,
                                          allow_in_game=lambda: self.settings['performance_mode'] == 'complete', capture_details=self._lcu_capture_details)
        self._rift_advisor_revision = None
        self._rift_advisor_lock = threading.Lock()
        self.rift_meta = self.preparation.source
        self.rift_meta.enable_meta_sync(lambda: self.settings['meta_auto_sync'], self._meta_current_patch,
                                       self._meta_in_real_match, self._meta_priorities)
        self.otp_builds = OtpBuildCache(self.store.directory)
        self.champion_video_cache = ChampionVideoCache(self.store.directory)
        self.app_updater = AppUpdater(VERSION, self.store.directory, in_match=self._meta_in_real_match,
                                      stop_event=self.stop_event)
        self.somon_changelog = SomonChangelog(self.store.directory, self._meta_in_real_match)
    def _merge_duplicate_profile_history(self, aliases):
        """Idempotently expose duplicate histories under the surviving account; retain originals."""
        batches = [(old, target, self.history_store.official_matches(old, strict=True, all_rows=True))
                   for old, target in aliases.items()]
        if not any(rows for _, _, rows in batches): return
        backup = self.store.directory / ('history.sqlite3.pre-riot-id-' + str(time.time_ns()) + '.bak')
        destination = sqlite3.connect(backup)
        try:
            connection = self.history_store._connect(readonly=True)
            try: connection.backup(destination)
            finally: connection.close()
        finally: destination.close()
        for old, target, rows in batches:
            for row in rows:
                copied = {**row, 'profile_id':target}
                if not self.history_store.add_official(target, copied['match_id'], copied):
                    self.history_store.merge_local_details(target, copied['match_id'], copied)

    def _lcu_resolve_profile(self, account, region):
        puuid = account.get('puuid') if isinstance(account, dict) else None
        if not isinstance(puuid, str) or not re.fullmatch(r'[A-Za-z0-9_-]{20,128}', puuid): return None
        name = account.get('gameName') or account.get('riotIdGameName') or ''
        tag = account.get('tagLine') or account.get('riotIdTagLine') or ''
        if not isinstance(name, str) or not isinstance(tag, str): return None
        name, tag = name.strip(), tag.strip()
        identity = _identity({'riotIdGameName': name, 'riotIdTagLine': tag})
        if identity is None: return None
        try: riot_id, region = self.player_profiles._validate_account(f'{name}#{tag}', region)
        except ValueError: return None
        with self.lock:
            accounts = self.player_profiles.accounts()
            profile = next((p for p in accounts['profiles'] if p.get('puuid') == puuid), None)
            if profile is None:
                profile = next((p for p in accounts['profiles'] if self.player_profiles._validate_account(p['riot_id'], p['region'])[0].casefold() == riot_id.casefold() and p['region'] == region), None)
            if profile:
                # LCU may carry a legacy PUUID: never overwrite a previously stored identity.
                if not profile.get('puuid') or profile['riot_id'] != riot_id or profile['region'] != region:
                    self.player_profiles.account_action('edit', {'id':profile['id'], 'riot_id':riot_id, 'region':region}, profile.get('puuid') or puuid)
                    profile = next(p for p in self.player_profiles.accounts()['profiles'] if p['id'] == profile['id'])
            else:
                self.player_profiles.account_action('create', {'riot_id':riot_id, 'region':region}, puuid)
                profile = next(p for p in self.player_profiles.accounts()['profiles'] if p.get('puuid') == puuid)
            if profile:
                self.player_profiles.account_action('activate', {'id':profile['id']})
            return profile

    def _lcu_commit(self, profile, rows):
        with self.lock:
            current = self.player_profiles.accounts()
            selected = next((p for p in current['profiles'] if p['id'] == current['selected_id']), None)
            if (self.stop_event.is_set() or self.settings['mode'] != 'live' or self.settings['paused']
                    or not selected or selected.get('puuid') != profile.get('puuid') or selected['id'] != profile['id']):
                return None
            added = 0
            for row in rows:
                if self.history_store.add_official(profile['id'], row['match_id'], row):
                    added += 1
                else:
                    self.history_store.merge_local_details(profile['id'], row['match_id'], row)
            return added

    def _ensure_overlay(self):
        if self.overlay is None:
            self.overlay = WindowsOverlay(enabled=not self.no_overlay, item_icon_dir=self.item_assets.directory)
        self.overlay.set_monitor(self.settings['overlay_monitor'])
        self.overlay.set_duration(self.settings['overlay_duration'])
        self.overlay.set_transparency(self.settings['overlay_transparency'], self.settings['purchase_overlay_transparency'])
        self.overlay.set_layouts(self.settings['overlay_layouts'], self.overlay_layout_revision)
        self.overlay.set_layout_mode((self.snapshot or {}).get('game_mode'))
        return self.overlay

    def _overlay_status(self):
        if self.no_overlay:
            return {'available': False, 'enabled': False, 'backend': 'none',
                    'silent': True, 'sent': 0, 'last_error': '', 'notice': WindowsOverlay.NOTICE,
                    'monitor': self.settings['overlay_monitor'],
                    'duration_seconds': self.settings['overlay_duration'],
                    'transparency': self.settings['overlay_transparency'],
                    'purchase_transparency': self.settings['purchase_overlay_transparency'],
                    'message': ('Sobreposição desativada nesta execução (--no-overlay). '
                                'Reinicie o Setup Coach sem essa opção para usar os cartões e o painel de itens.')}
        if os.name != 'nt':
            return {'available': False, 'enabled': False, 'backend': 'none',
                    'silent': True, 'sent': 0, 'last_error': '', 'notice': WindowsOverlay.NOTICE,
                    'monitor': self.settings['overlay_monitor'],
                    'duration_seconds': self.settings['overlay_duration'],
                    'transparency': self.settings['overlay_transparency'],
                    'purchase_transparency': self.settings['purchase_overlay_transparency'],
                    'message': WindowsOverlay.MESSAGES['unsupported']}
        if self.overlay is not None:
            return self.overlay.status()
        return {'available': True, 'enabled': True, 'backend': 'none',
                'silent': True, 'sent': 0, 'last_error': '', 'notice': WindowsOverlay.NOTICE,
                'monitor': self.settings['overlay_monitor'],
                'duration_seconds': self.settings['overlay_duration'],
                'transparency': self.settings['overlay_transparency'],
                'purchase_transparency': self.settings['purchase_overlay_transparency'],
                'message': 'Sobreposição opcional pronta para iniciar ao ativar ou testar.'}

    def _has_current_live_match(self, *, include_paused=False):
        return (self.settings['mode'] == 'live' and (include_paused or not self.settings['paused'])
                and not self.stop_event.is_set() and self.connection == 'connected'
                and not self.current_complete and self.snapshot is not None
                and self.last_good_at is not None
                and 0 <= time.monotonic() - self.last_good_at <= 5)

    def _meta_current_patch(self):
        status = self.patch_catalog.status()
        return status['latest_patch'] or status['local_patch']

    def _meta_in_real_match(self):
        active_phases = ('GameStart', 'InProgress', 'Reconnect')
        if self.stop_event.is_set():
            return False
        with self.lock:
            if self.settings['mode'] == 'live':
                if not self.current_complete and self.snapshot is not None and self.last_good_at is not None:
                    if 0 <= time.monotonic() - self.last_good_at <= 5:
                        return True
                flow = self.queue_status.status()
                if flow.get('fresh'):
                    if flow['phase'] in active_phases:
                        return True
                    if flow['phase'] in ('WaitingForStats', 'PreEndOfGame', 'EndOfGame'):
                        return False
        # The fixed local Live Client endpoint also detects real games while Demo is selected.
        try:
            events = self.live.fetch().get('events', {})
        except LiveDataError:
            try:
                return self.preparation.client.player_phase(check_process=False) in active_phases
            except LeagueClientError:
                return False
        events = events.get('Events', []) if isinstance(events, dict) else []
        return not isinstance(events, list) or not any(
            isinstance(event, dict) and event.get('EventName') == 'GameEnd' for event in events)

    def _meta_priorities(self):
        self.ai_knowledge.schedule_sync(self._ai_sync_blocked)
        with self.lock:
            favorites = self.settings['meta_sync_favorites']
            profile = self._details_profile()
        if not profile:
            return favorites, []
        counts, totals = Counter(), Counter()
        for match in self.history_store.official_matches(profile['id']):
            if not isinstance(match, dict):
                continue
            champion, role = match.get('champion_id'), match.get('role')
            if (match.get('completed') is not True or match.get('completeness') == 'partial'
                    or match.get('queue_id') not in RIFT_QUEUE_IDS
                    or type(champion) is not int):
                continue
            if isinstance(role, str):
                role = {'MIDDLE': 'MID', 'BOTTOM': 'ADC', 'UTILITY': 'SUPPORT'}.get(role, role)
            totals[champion] += 1
            for lane in (role,) if role in RIFT_META_ROLES else RIFT_META_ROLES:
                counts[champion, lane] += 1
        return favorites, sorted(counts, key=lambda pair: (-totals[pair[0]], -counts[pair], pair))

    def _rift_draft_advisor(self):
        cache = getattr(self, 'rift_meta', None)
        if cache is None:
            return self.draft_advisor
        with self._rift_advisor_lock:
            tier_list = cache.tier_list(self._rift_advisor_revision)
            if tier_list:
                try:
                    champions = cache.catalog()
                except (ValueError, BuildSourceError):
                    champions = [{'id': cid, 'name': name} for cid, name in self.draft_advisor.champions.items()]
                self.draft_advisor = DraftAdvisor(champions, meta=tier_list, profiles=self.draft_advisor.profiles)
                self._rift_advisor_revision = tier_list['retrieved_at']
            return self.draft_advisor

    def preparation_client(self, mode='RIFT'):
        if mode not in {'RIFT', 'ARAM'}:
            raise PreparationError('Escolha Summoner’s Rift ou ARAM.')
        context = copy.deepcopy(self.preparation.context())
        client_mode = context.get('mode', 'RIFT')
        context.update(mode=mode, client_mode=client_mode)
        context['can_apply'] = (context.get('available') is True and context.get('can_apply') is True
                                and context.get('phase') == 'ChampSelect'
                                and type(context.get('champion_id')) is int
                                and 1 <= context['champion_id'] <= 1_000_000)
        if client_mode != mode:
            context['can_apply'] = False
            context['message'] = ('O modo no cliente não corresponde à consulta. Use a seleção atual do LoL.' if client_mode in {'RIFT', 'ARAM'} else
                                  'O cliente ainda não confirmou o modo da seleção. Atualize antes de enviar.')
        elif mode == 'ARAM':
            context['role'] = 'ARAM'
        with self.lock:
            if self.settings['mode'] != 'live':
                context['can_apply'] = False
                context['message'] = 'Selecione Jogo real para enviar sugestões ao cliente do LoL.'
            elif self.stop_event.is_set() or (self.connection == 'connected' and not self.current_complete):
                context['can_apply'] = False
                context['message'] = 'Durante a partida, as sugestões ficam disponíveis para consulta.'
        if mode == 'ARAM':
            context.update(build_only=False, can_apply_build=False)
        context['can_apply_runes'] = bool(context.get('can_apply'))
        return context

    def _public_champions(self, rows):
        public = self.patch_catalog.catalog() if hasattr(self, 'patch_catalog') else {}
        official = {row['id']: row for row in public.get('champions', [])}
        result = [{**row, **official.pop(row['id'], {})} for row in rows]
        return result + [{**row, 'available_roles': [], 'cached_roles': []} for row in official.values()]

    def preparation_catalog(self, mode='RIFT'):
        if mode == 'ARAM':
            return {'ok': True, 'mode': 'ARAM', 'champions': self._public_champions(self.preparation.catalog()),
                    'client': self.preparation_client('ARAM'), 'cache': self.preparation.cache_status('ARAM')}
        if mode != 'RIFT':
            raise PreparationError('Escolha Summoner’s Rift ou ARAM.')
        return {'ok': True, 'champions': self._public_champions(self.preparation.catalog()), 'client': self.preparation_client(),
                'cache': self.preparation.cache_status()}

    def dashboard_item_names(self):
        catalog = self.item_assets.official_names()
        names = {**(self.complete_builds or {}).get('item_names', {}), **catalog.get('names', {})}
        return {'ok': True, 'locale': 'pt_BR', 'version': catalog.get('version'), 'complete': bool(catalog.get('names')), 'item_names': names}

    def preparation_editorial_catalog(self):
        rules = self._build_rules()
        package = copy.deepcopy(self.complete_builds) if self.complete_builds else {'patch':'16.23.1','builds':[],'item_names':{},'item_details':{}}
        package['builds'] = aram_main_editorial(rules) + [clean for row in package['builds']
                                                           if (clean := clean_complete(row, rules)) is not None]
        advisor = self._rift_draft_advisor() if hasattr(self, 'draft_advisor') else None
        meta = getattr(advisor, 'meta', {})
        rift_roles = {(row['champion_id'], row['role']) for row in package['builds'] if row['mode'] == 'RIFT'}
        default_roles = {}
        for (champion_id, role), row in sorted(meta.items(), key=lambda entry: entry[1].get('pick_rate', 0), reverse=True):
            if (champion_id, role) in rift_roles:
                default_roles.setdefault(champion_id, role)
        package['item_names'] = {**ARAM_ITEM_NAMES, **package.get('item_names', {})}
        package['item_details'] = {**ARAM_ITEM_DETAILS, **package.get('item_details', {})}
        fields = ('id', 'champion_id', 'role', 'mode', 'name', 'style', 'primary', 'secondary',
                  'runes', 'items', 'purchase_order', 'order_basis')
        builds = {row['id']: row for row in package['builds']}
        flexible = {key: clean for key, row in getattr(self, 'flexible_builds', {}).items() if key in builds
                    if (clean := clean_flexible(row, builds[key], rules))}
        comparisons = {key: clean for key, row in getattr(self, 'purchase_comparisons', {}).items() if key in flexible
                       if (clean := clean_comparison(row, builds[key], rules))}
        item_details = {int(key): dict(row) for key, row in package.get('item_details', {}).items()}
        public = self.patch_catalog.catalog() if hasattr(self, 'patch_catalog') else {}
        if public:
            item_details.update({int(key): dict(row) for key, row in public['items']['details'].items()})
        component_names = {}
        # Legacy fallback stays pinned; an activated public snapshot supplies current recipes.
        version = (getattr(self, 'champion_cards', None) or {}).get('asset_version')
        source = getattr(getattr(self, 'item_assets', None), 'official_details', None)
        targets = {id for build in package['builds'] for group, ids in build['items'].items()
                   if group != 'starter' for id in ids}
        local_components = {id for row in item_details.values() for id in row.get('from', [])}
        needs_details = (any('from' not in item_details.get(id, {}) for id in targets)
                         or any(id not in item_details for id in local_components))
        if not public and callable(source) and version and needs_details:
            official = source(version)
            if isinstance(official, dict):
                available = official.get('details', {})
                for id in targets:
                    if id not in available:
                        continue
                    if id not in item_details:
                        item_details[id] = dict(available[id])
                    elif 'from' not in item_details[id] and 'from' in available[id]:
                        item_details[id]['from'] = list(available[id]['from'])
                components = {id for row in item_details.values() for id in row.get('from', [])}
                for id in components:
                    if id in available and id not in item_details:
                        item_details[id] = dict(available[id])
                    name = official.get('names', {}).get(str(id))
                    if name and str(id) not in package['item_names']:
                        component_names[str(id)] = name
        rune_names, rune_descriptions = self.preparation.assets.cached_rune_labels()
        editorial_rune_names = (getattr(self, 'champion_cards', None) or {}).get('rune_names', {})
        rune_names = {**editorial_rune_names, **rune_names,
                      **{str(key): row['name'] for key, row in public.get('runes', {}).items()}}
        rune_descriptions = {**rune_descriptions, **{str(key): row.get('longDesc', row.get('shortDesc', '')) for key, row in public.get('runes', {}).items()}}
        return {'ok': True, 'editorial': {
            'patch': package['patch'],
            'catalog_patch': public.get('version'),
            'champion_tiers': {f'{cid}:{role}':row['tier'] for (cid,role),row in meta.items()},
            'champion_default_roles': default_roles,
            'champion_tier_patch': getattr(advisor, 'meta_info', {}).get('patch'),
            'spell_names': {str(key): row['name'] for key, row in public.get('spells', {}).items()},
            'revision': self._editorial_revision(rules),
            'builds': [{**{key: row[key] for key in fields}, **{key:row[key] for key in ('skill_order','main_aram') if key in row}} for row in package['builds']],
            'champions': self._public_champions((self.offline_builds or {}).get('champions', []) or [{'id':i,'name':n,'key':str(i)} for i,n in ARAM_CHAMPIONS.items()]),
            'item_names': {**package['item_names'], **public.get('items', {}).get('names', {})},
            'item_details': item_details,
            'item_component_names': component_names,
            'flexible_builds': flexible,
            'purchase_comparisons': comparisons,
            'rune_names': rune_names,
            'rune_styles': package.get('rune_styles', []),
            'rune_descriptions': rune_descriptions,
            'guidance': {build_id: {item_id: {key: entry[key] for key in ('when', 'substitutions') if key in entry}
                                    for item_id, entry in items.items()}
                         for build_id, raw in getattr(self, 'complete_guidance', {}).items() if build_id in builds
                         if (items := clean_guidance(raw, builds[build_id], rules))},
        }}

    def preparation_champion_card(self, champion_id):
        data = self.champion_cards
        card = data.get('champions', {}).get(str(champion_id))
        if card is None:
            return {'ok': True, 'card': None}
        card = clean_card_variants(card, champion_id, self._build_rules())
        if not card['variants']:
            return {'ok': True, 'card': None}
        self.champion_assets.prioritize_card(champion_id)
        patch = data['patch']
        demo = getattr(self, 'settings', {}).get('mode') == 'demo'
        stats = {}
        for role in {row['role'] for row in card['variants'].values()}:
            if demo:
                stats[role] = demo_card_stats(champion_id, role, patch)
                continue
            stats[role] = champion_card_stats(self.matchups.statistics, champion_id, role, patch)
        return {'ok': True, 'card': {**card, 'id': champion_id, 'patch': patch, 'stats': stats,
                                    'stats_scope': 'demo' if demo else 'real',
                                    'purchase_item_names': data.get('purchase_item_names', {}),
                                    'rune_names': data['rune_names'], 'asset_version': data.get('asset_version')}}

    def preparation_search(self, data):
        if set(data) not in ({'champion_id', 'role'}, {'champion_id', 'role', 'mode'}):
            raise PreparationError('Envie somente o campeão e a função para a consulta.')
        mode = data.get('mode', 'RIFT')
        if mode == 'ARAM':
            try:
                preview = self.preparation.search(data['champion_id'], data['role'], mode='ARAM')
            except PreparationError:
                preview = self._complete_build_preview(data['champion_id'], data['role'], mode)
            preview['complete_builds'] = find_complete(self.complete_builds, data['champion_id'], 'ARAM', 'ARAM', self._build_rules())
            preview['editorial_status'] = 'available' if preview['complete_builds'] else 'absent' if self.complete_builds is not None else 'unavailable'
            self._attach_complete_item_names(preview)
            self._prepare_preview_item_icons(preview)
            return {'ok': True, 'preview': preview, 'client': self.preparation_client('ARAM'),
                    'cache': self.preparation.cache_status('ARAM')}
        if mode != 'RIFT':
            raise PreparationError('Escolha Summoner’s Rift ou ARAM.')
        try:
            preview = self.preparation.search(data['champion_id'], data['role'])
        except PreparationError:
            preview = self._complete_build_preview(data['champion_id'], data['role'], mode)
        preview['complete_builds'] = find_complete(self.complete_builds, data['champion_id'], data['role'], 'RIFT', self._build_rules())
        preview['editorial_status'] = 'available' if preview['complete_builds'] else 'absent' if self.complete_builds is not None else 'unavailable'
        self._attach_complete_item_names(preview)
        self._prepare_preview_item_icons(preview)
        return {'ok': True, 'preview': preview, 'client': self.preparation_client(),
                'cache': self.preparation.cache_status()}

    def _complete_build_preview(self, champion_id, role, mode):
        if (type(champion_id) is not int or (mode == 'RIFT' and role not in {'TOP','JUNGLE','MID','ADC','SUPPORT'})
                or (mode == 'ARAM' and role != 'ARAM') or mode not in {'RIFT','ARAM'}):
            raise PreparationError('Escolha um campeão, função e modo válidos.')
        rows = find_complete(self.complete_builds, champion_id, role, mode, self._build_rules())
        champions = (self.offline_builds or {}).get('champions', [])
        champion = next((row for row in champions if row['id'] == champion_id), None)
        if not champion:
            raise PreparationError('Campeão não encontrado no catálogo local.')
        return {'id': 'local-' + str(champion_id) + '-' + role, 'champion': champion,
                'role': role, 'mode': mode, 'source': 'Pacote local', 'patch': (self.complete_builds or {}).get('patch'),
                'rune_pages': [], 'item_builds': [], 'requested_filters': {}, 'complete_builds': rows,
                'editorial_message': ('' if rows else 'Base editorial indisponível; isso não impede jogar nesta função.'
                                      if self.complete_builds is None else 'Sem curadoria editorial local para esta função; isso não impede jogar nela.')}

    def _attach_complete_item_names(self, preview):
        preview['complete_evidence'] = evidence_for_builds(getattr(self, 'complete_evidence', {}), preview.get('complete_builds', []))
        guidance = getattr(self, 'complete_guidance', {})
        rules = self._build_rules()
        preview['complete_guidance'] = {row['id']: clean_guidance(guidance[row['id']], row, rules)
                                        for row in preview.get('complete_builds', []) if row['id'] in guidance}
        catalog = (self.complete_builds or {}).get('item_names', {})
        ids = {str(value) for row in preview.get('complete_builds', []) if isinstance(row, dict)
               for group in (row.get('items') or {}).values() if isinstance(group, list)
               for value in group if type(value) is int and value > 0}
        preview['complete_item_names'] = {item_id: catalog[item_id] for item_id in ids if item_id in catalog}

    def _prepare_preview_item_icons(self, preview):
        ids = []
        for build in preview.get('item_builds', [])[:8]:
            if not isinstance(build, dict):
                continue
            for field in ('starter_ids', 'boots_ids', 'core_ids'):
                values = build.get(field)
                if isinstance(values, list):
                    ids.extend(value for value in values if type(value) is int and value > 0)
        for build in preview.get('complete_builds', []):
            groups = build.get('items', {}) if isinstance(build, dict) else {}
            if isinstance(groups, dict):
                for values in groups.values():
                    if isinstance(values, list):
                        ids.extend(value for value in values if type(value) is int and value > 0)
        self.item_assets.request(list(dict.fromkeys(ids))[:32])

    def preparation_observed(self, data):
        if set(data) != {'champion_id', 'role'}:
            raise PreparationError('Escolha campeão e função para consultar partidas.')
        result = self.preparation.observed(data['champion_id'], data['role'])
        ids = [item for row in result['matches'] for item in row['item_ids']]
        self.item_assets.request(list(dict.fromkeys(ids))[:32])
        return {'ok': True, **result}

    def preparation_refresh(self, data):
        if set(data) not in (set(), {'champion_id', 'role'}, {'mode'}, {'champion_id', 'role', 'mode'}):
            raise PreparationError('Atualize o catálogo ou uma combinação de campeão e função.')
        mode = data.get('mode', 'RIFT')
        if mode == 'ARAM':
            return {'ok': True, 'cache': self.preparation.refresh_cache(data.get('champion_id'), data.get('role'), mode='ARAM')}
        if mode != 'RIFT':
            raise PreparationError('Escolha Summoner’s Rift ou ARAM.')
        return {'ok': True, 'cache': self.preparation.refresh_cache(data.get('champion_id'), data.get('role'))}

    def _build_rules(self):
        catalog = getattr(self, 'patch_catalog', None)
        return catalog.build_rules() if isinstance(catalog, PatchCatalog) else bundled_rules()

    def _editorial_revision(self, rules=None):
        revision = getattr(self, 'editorial_build_revision', None)
        return f"{revision}:{(rules or self._build_rules())['version']}" if revision else None

    def offmeta_builds(self):
        rules = self._build_rules()
        rift = offmeta_catalog(rules)
        custom = [clean for row in self.custom_builds.list() if (clean := clean_loadout(row, rules)) is not None]
        return rift + aram_fun_catalog(rift, rules) + custom

    def offmeta_find(self, identifier):
        if not isinstance(identifier, str):
            raise ValueError('Escolha uma build válida.')
        row = next((row for row in self.offmeta_builds() + aram_main_loadouts(self._build_rules()) if row['id'] == identifier), None)
        if row is None:
            raise ValueError('Build off-meta não encontrada.')
        return row

    def offmeta_import(self, data):
        if isinstance(data, dict) and set(data) == {'json'}:
            data = data['json']
        if isinstance(data, str):
            raw = data.strip()
            match = re.fullmatch(r'```(?:json)?\s*([\s\S]*?)\s*```', raw, re.IGNORECASE)
            try:
                data = json.loads(match.group(1) if match else raw, parse_constant=lambda _: (_ for _ in ()).throw(ValueError('Número inválido.')))
            except (ValueError, RecursionError):
                raise ValueError('JSON inválido. Cole um objeto ou uma lista de builds.') from None
        values = data if isinstance(data, list) else [data]
        if not 1 <= len(values) <= 50:
            raise ValueError('Importe entre 1 e 50 builds por vez.')
        champions = self.preparation.catalog()
        cleaned = [clean_loadout(custom_build(value, champions), self._build_rules()) for value in values]
        if any(row is None for row in cleaned):
            raise ValueError('Uma das builds ficou sem itens principais ou tem runas inválidas no patch atual.')
        cached = self.patch_catalog.catalog() if getattr(self, 'patch_catalog', None) else {}
        names = cached.get('items', {}).get('names', {}) if isinstance(cached, dict) else {}
        if isinstance(names, dict) and names:
            known = {str(key) for key in names}
            if any(str(item) not in known for row in cleaned for group in row['build'].values() for item in group):
                raise ValueError('Há IDs de itens ausentes no catálogo local do patch. Confira a resposta da IA.')
        # Um lote é validado integralmente antes de qualquer gravação.
        result = self.custom_builds.upsert(cleaned)
        self.items_hub.invalidate_payload()
        return result

    def offmeta_rune_preview(self, identifier):
        row = self.offmeta_find(identifier)
        page = row.get('runes')
        if not page:
            raise ValueError('Esta build não possui runas para carregar.')
        return self._local_rune_preview(row['champion_id'], row['champion_name'], row['role'], row['mode'],
                                        'Build off-meta escolhida', {
            'primary_style_id': page['primaryStyleId'], 'sub_style_id': page['subStyleId'],
            'selected_perk_ids': page['selectedPerkIds'],
        })

    def _local_rune_preview(self, champion_id, name, role, mode, source, page):
        if not BuildRules(mode, champion_id, rules=self._build_rules()).valid_page(page):
            raise PreparationError('A página de runas está incompatível com o catálogo atual.')
        preview = {'id': secrets.token_urlsafe(24), 'champion': {'id': champion_id, 'name': name},
                   'role': role, 'mode': mode, 'source': source,
                   'expires_at': (datetime.now(timezone.utc) + timedelta(seconds=PREVIEW_SECONDS)).isoformat(timespec='seconds'),
                   'rune_pages': [{**page, 'source': source}],
                   'item_builds': [], 'complete_builds': []}
        with self.preparation.lock:
            now = self.preparation.clock()
            self.preparation.previews = {k:v for k,v in self.preparation.previews.items() if v['deadline'] > now}
            while len(self.preparation.previews) >= 8:
                del self.preparation.previews[next(iter(self.preparation.previews))]
            self.preparation.previews[preview['id']] = {'data': copy.deepcopy(preview), 'deadline': now + PREVIEW_SECONDS, 'applied': set(), 'uncertain': set()}
        return preview

    def _otp_champion(self, champion_id):
        if type(champion_id) is not int or not 1 <= champion_id <= 10000:
            raise PreparationError('Escolha um campeão para consultar Top Players.')
        rows = (self.offline_builds or {}).get('champions', [])
        champion = next((row for row in rows if row['id'] == champion_id), None)
        if champion is None:
            rows = self.champion_assets.status().get('champions', [])
            champion = next((row for row in rows if row['id'] == champion_id), None)
        if not champion or not isinstance(champion.get('key'), str):
            raise PreparationError('Campeão indisponível no catálogo local.')
        return champion

    def champion_otps(self, champion_id, role):
        role = normalize_otp_role(role)
        if role is None:
            raise PreparationError('Rota inválida para consultar Top Players.')
        champion = self._otp_champion(champion_id)
        result = self.otp_builds.get(champion_id, champion['key'], role, self._otp_external_allowed, wait=False)
        policy = BuildRules('RIFT', champion_id, champion['key'], self._build_rules())
        for kind in ('otps', 'pros'):
            result[kind] = [clean for row in result[kind] if (clean := self._clean_otp(row, policy)) is not None]
        result['available'] = bool(result['otps'])
        result['pros_available'] = bool(result['pros'])
        pros = []
        for row in result['pros']:
            filename = team_logo_filename(row.get('team_logo'))
            pros.append({**row, 'team_logo': f'/api/pro-team-logo/{filename}' if filename else None})
        result['pros'] = pros
        return result

    @staticmethod
    def _clean_otp(row, policy):
        if not policy.valid_page(row['runes']):
            return None
        items = policy.clean_items({key.removesuffix('_ids'): ids for key, ids in row['items'].items()})
        return {**row, 'items': {key + '_ids': ids for key, ids in items.items()}} if items['core'] else None

    def _otp_external_allowed(self):
        return not self.stop_event.is_set() and not self._meta_in_real_match()

    def champion_videos(self, name, role):
        key = champion_key(name)
        role = role.strip().upper()
        if not key or role not in CHAMPION_VIDEO_ROLES:
            raise ValueError('Escolha um campeão e uma rota válidos.')
        catalog = (self.offline_builds or {}).get('champions') or [
            {'id': cid, 'name': name} for cid, name in ARAM_CHAMPIONS.items()]
        champion = next((row for row in self._public_champions(catalog)
                         if key in (champion_key(row['name']), champion_key(row.get('key')))), None)
        if champion is None:
            raise ValueError('Campeão indisponível no catálogo local.')
        return {'ok': True, **self.champion_video_cache.get(champion['id'], champion['name'], role,
                                                           self._otp_external_allowed)}

    def _otp_selection(self, data):
        error = 'Escolha uma build de Top Players exibida.'
        if set(data) != {'otp_champion_id', 'otp_role', 'otp_key'}:
            raise PreparationError(error)
        champion_id, role, key = (data[field] for field in ('otp_champion_id', 'otp_role', 'otp_key'))
        if (not isinstance(role, str) or (role != 'AUTO' and role not in RIFT_META_ROLES)
                or not isinstance(key, str) or not re.fullmatch(r'[a-f0-9]{24}', key)):
            raise PreparationError(error)
        champion = self._otp_champion(champion_id)
        entries = f'{champion_id}-{role}'
        row = next((row for kind in ('otp', 'pro') for row in self.otp_builds.cached(entries, kind)
                    if row['key'] == key), None)
        if row:
            row = self._clean_otp(row, BuildRules('RIFT', champion_id, champion['key'], self._build_rules()))
        if not row:
            raise PreparationError('A referência de Top Players expirou. Abra a ficha para consultar novamente.')
        return champion, row['role'], row

    def otp_rune_preview(self, data):
        champion, role, row = self._otp_selection(data)
        source = PRO_SOURCE if row['kind'] == 'pro' else OTP_SOURCE
        return self._local_rune_preview(champion['id'], champion['name'], role, 'RIFT', source, row['runes'])

    def _editorial_build(self, data):
        identifier, role, mode = data['champion_id'], data['role'], data['mode']
        rules = self._build_rules()
        rows = find_complete(self.complete_builds, identifier, role, mode, rules) if type(identifier) is int else []
        if mode == 'ARAM' and role == 'ARAM' and type(identifier) is int:
            rows += aram_main_editorial(rules, identifier)
        row = next((entry for entry in rows if entry['id'] == data['editorial_id']), None)
        champions = (self.offline_builds or {}).get('champions', [])
        champion = next((entry for entry in champions if entry['id'] == identifier), None)
        if champion is None and mode == 'ARAM' and type(identifier) is int and identifier in ARAM_CHAMPIONS:
            champion = {'id': identifier, 'name': ARAM_CHAMPIONS[identifier]}
        if row is None or champion is None:
            raise PreparationError('Configuração editorial indisponível para este campeão, modo e função.')
        return row, champion

    def preparation_rune_preview(self, data):
        fields = set(data)
        if fields == {'otp_champion_id', 'otp_role', 'otp_key'}:
            return self.otp_rune_preview(data)
        if fields == {'offmeta_build_id'}:
            return self.offmeta_rune_preview(data['offmeta_build_id'])
        if fields != {'editorial_id', 'champion_id', 'role', 'mode'}:
            raise PreparationError('Escolha uma configuração de runas exibida na ficha do campeão.')
        row, champion = self._editorial_build(data)
        page = {
            'primary_style_id': row['primary'], 'sub_style_id': row['secondary'], 'selected_perk_ids': row['runes'],
        }
        return self._local_rune_preview(champion['id'], champion['name'], row['role'], row['mode'],
                                        row.get('source', 'Build editorial escolhida'), page)

    def preparation_rune_import(self, data):
        with self.lock:
            generation = self.generation
        guard = lambda: self._preparation_can_write(generation)
        if not guard():
            raise PreparationError('A importação exige Jogo real e fica disponível antes da partida.')
        preview = self.preparation_rune_preview(data)
        client = self.preparation.client
        try:
            target = client.preferred_rune_page()
        except LeagueClientError as exc:
            raise PreparationError(str(exc)) from exc
        result = self.preparation_apply({'preview_id': preview['id'], 'kind': 'runes', 'index': 0,
                                         'target_page_id': target}, generation=generation)
        try:
            activated = client.ensure_rune_page_active(target, preview['rune_pages'][0], preview['champion']['id'],
                                                       preview['role'], preview['mode'], guard)
        except LeagueClientError:
            activated = False
        message = ('Runas aplicadas no Client.' if activated else
                   'Runas salvas. Confira no cliente se a página foi ativada.')
        return {**result, 'activated': activated, 'message': message}

    def preparation_plan(self, data):
        if set(data) == {'offmeta_build_id'}:
            row = self.offmeta_find(data['offmeta_build_id'])
            plan = {key: copy.deepcopy(row[key]) for key in ('mode', 'champion_id', 'champion_name', 'role', 'build')}
        elif set(data) == {'preview_id', 'index'}:
            plan = self.preparation.build_plan(data['preview_id'], data['index'])
        elif set(data) == {'otp_champion_id', 'otp_role', 'otp_key'}:
            champion, role, row = self._otp_selection(data)
            plan = {'mode': 'RIFT', 'champion_id': champion['id'], 'champion_name': champion['name'],
                    'role': role, 'build': copy.deepcopy(row['items'])}
        elif set(data) in ({'editorial_id', 'champion_id', 'role', 'mode'},
                          {'editorial_id', 'champion_id', 'role', 'mode', 'final_item_ids', 'purchase_order'}):
            identifier, role, mode = data['champion_id'], data['role'], data['mode']
            row, champion = self._editorial_build(data)
            plan = {'champion_id': identifier, 'champion_name': champion['name'], 'role': role, 'mode': mode,
                    'build': {'core_ids': row['items']['core'], 'starter_ids': row['items']['starter'],
                              'boots_ids': row['items']['boots']}}
            if 'final_item_ids' in data:
                slots, order = data['final_item_ids'], data['purchase_order']
                if (not isinstance(slots, list) or len(slots) != 6
                        or any(value is not None and (type(value) is not int or value <= 0) for value in slots)
                        or not isinstance(order, list) or not order
                        or any(type(value) is not int or value <= 0 for value in order)
                        or len(set(order)) != len(order)):
                    raise PreparationError('Combinação ou roteiro inválido.')
                cards = getattr(self, 'champion_cards', {})
                raw_card = cards.get('champions', {}).get(str(identifier), {'variants': {}})
                variant = clean_card_variants(raw_card, identifier, self._build_rules())['variants'].get(row['id'], {})
                if cards.get('patch') != self.complete_builds['patch'] or variant.get('role') != role:
                    raise PreparationError('Ficha editorial incompatível com o catálogo ativo.')
                reviewed = [variant.get('initial')] + [entry['slots'] for entry in variant.get('combinations', [])]
                if slots not in reviewed:
                    raise PreparationError('A combinação não pertence à variante selecionada.')
                purchase = variant.get('purchase') or {}
                boots = purchase.get('boots') or {}
                routes = purchase.get('routes', {})
                deviation = next((entry for entry in purchase.get('deviations', []) if entry['slots'] == slots), None)
                sequences = deviation['sequences'] if deviation else list(routes.values())
                candidates = []
                for sequence in sequences:
                    boot = sequence.get('boot', boots.get('ids', [None, None])[1])
                    if boot != slots[0] or boot != boots.get('ids', [None, None])[1]:
                        continue
                    for position in set(boots.get('timing', {}).values()):
                        offset = {'antes_do_primeiro_item_completo': 0,
                                  'entre_primeiro_e_segundo_item_completo': 1}.get(position)
                        if offset is not None:
                            candidate = list(sequence['ids'])
                            candidate.insert(offset, boot)
                            candidates.append(candidate)
                mission = variant.get('mission', {}).get('id') if role == 'SUPPORT' else None
                final = [value for value in slots if value is not None]
                if order not in candidates or set(order) | ({mission} if mission else set()) != set(final):
                    raise PreparationError('Roteiro completo indisponível para esta combinação.')
                plan['build'] = {'core_ids': order + ([mission] if mission and mission not in order else []),
                                 'starter_ids': row['items']['starter'], 'boots_ids': [slots[0]]}
        else:
            raise PreparationError('Escolha uma build exibida para acompanhar na partida.')
        plan = self._sanitize_purchase_plan(plan)
        with self.lock:
            if self.settings['mode'] != 'live' or self.stop_event.is_set():
                raise PreparationError('Ative Jogo real para acompanhar compras na partida.')
            try:
                result = self.purchase_guide.set_build(**plan)
            except PurchaseGuideError as exc:
                raise PreparationError(str(exc)) from exc
            if plan != self.purchase_overlay_plan:
                self.purchase_overlay_plan = copy.deepcopy(plan)
            try:
                saved = self.saved_purchase_plans.save(plan)
            except ValueError:
                saved = False
            self.purchase_selection = {
                'saved': saved, 'restored': False, 'automatic': False,
                'message': ('Última build salva para este campeão e função.' if saved else
                            'Build ativa nesta sessão, mas não foi possível salvá-la para as próximas partidas.')}
            if 'editorial_id' in data:
                self.purchase_selection['editorial_id'] = data['editorial_id']
                if 'final_item_ids' in data:
                    self.purchase_selection['final_item_ids'] = list(data['final_item_ids'])
            # A manual choice wins for the current context, even if the disk is full.
            self.purchase_restore_context = self._purchase_context()
            self.purchase_auto_retry_at = None
            result['message'] = ('Build salva por campeão e função para as próximas partidas.' if saved else
                                 self.purchase_selection['message'])
        self.purchase_guide.start()
        return result

    def _purchase_context(self):
        snapshot = self.snapshot or {}
        player = snapshot.get('player') or {}
        champion = player.get('champion')
        if not isinstance(champion, str):
            champion = ''
        role = 'ARAM' if purchase_mode(snapshot) == 'ARAM' else player.get('role')
        return (self.engine.session_id, champion.casefold(), role,
                snapshot.get('map_number'), snapshot.get('game_mode'))

    def _sanitize_purchase_plan(self, plan):
        policy = BuildRules(plan['mode'], plan['champion_id'], rules=self._build_rules())
        items = policy.clean_items({key.removesuffix('_ids'): ids for key, ids in plan['build'].items()}, separate_boots=False)
        if not items['core']:
            raise PreparationError('A build ficou sem itens principais válidos no catálogo atual.')
        return {**plan, 'build': {key + '_ids': ids for key, ids in items.items()}}

    def _restore_purchase_plan(self):
        """Only RAM lookup after a fresh accepted reading; never imports into LoL."""
        if (self.settings['mode'] != 'live' or self.settings['paused'] or self.stop_event.is_set()
                or self.connection != 'connected' or self.current_complete
                or self.last_good_at is None or not 0 <= time.monotonic() - self.last_good_at <= 5
                or not isinstance(self.snapshot, dict)):
            return False
        context = self._purchase_context()
        if context == self.purchase_restore_context:
            if self.purchase_auto_retry_at is None or time.monotonic() < self.purchase_auto_retry_at:
                return False
        self.purchase_restore_context = context
        self.purchase_auto_retry_at = None
        player = self.snapshot.get('player') or {}
        mode = purchase_mode(self.snapshot)
        role, champion = 'ARAM' if mode == 'ARAM' else player.get('role'), player.get('champion')
        plan = None
        compatible = mode is not None
        known_role = role == 'ARAM' if mode == 'ARAM' else role in ROLES - {'AUTO'}
        automatic = None
        if compatible and known_role and isinstance(champion, str) and champion.strip():
            champion_id = player.get('champion_id')
            known_id = type(champion_id) is int and 0 < champion_id <= 10_000
            if known_id:
                plan = (self.saved_purchase_plans.get(champion_id, role, mode='ARAM') if mode == 'ARAM'
                        else self.saved_purchase_plans.get(champion_id, role))
            else:
                plan = (self.saved_purchase_plans.find(champion, role, mode='ARAM') if mode == 'ARAM'
                        else self.saved_purchase_plans.find(champion, role))
            if plan is None:
                try:
                    if mode == 'ARAM':
                        self.preparation.warm_aram_build(champion, champion_id=champion_id if known_id else None)
                        candidate = self.preparation.automatic_build(
                            champion, role, champion_id=champion_id if known_id else None, mode='ARAM')
                    else:
                        candidate = self.preparation.automatic_build(
                            champion, role, champion_id=champion_id if known_id else None)
                except (PreparationError, ValueError, TypeError, KeyError):
                    candidate = None
                if isinstance(candidate, dict):
                    identifier = candidate.get('champion_id')
                    matching = (type(identifier) is int and 0 < identifier <= 10_000
                                and candidate.get('role') == role
                                and candidate.get('mode', 'RIFT') == mode
                                and (identifier == champion_id if known_id else
                                     bool(champion_key(champion)) and
                                     champion_key(candidate.get('champion_name')) == champion_key(champion)))
                    metadata = candidate.get('automatic')
                    if (matching and {'champion_id', 'champion_name', 'role', 'build'} <= set(candidate)
                            and isinstance(metadata, dict) and metadata.get('source') == 'OP.GG'):
                        rate, sample = metadata.get('pick_rate'), metadata.get('sample_games')
                        rate_ok = type(rate) in (int, float) and math.isfinite(rate) and 0 <= rate <= 1
                        sample_ok = type(sample) is int and 0 < sample <= 100_000_000
                        metric = metadata.get('rank_metric')
                        if (metric == 'pick_rate' and rate_ok) or (metric == 'sample_games' and sample_ok):
                            automatic = {'source': 'OP.GG', 'pick_rate': rate if rate_ok else None,
                                         'sample_games': sample if sample_ok else None, 'rank_metric': metric,
                                         'cached_at': metadata.get('cached_at') if isinstance(metadata.get('cached_at'), str)
                                         and len(metadata['cached_at']) <= 40 else None,
                                         'stale': metadata.get('stale') is True}
                            plan = {key: candidate[key] for key in ('champion_id', 'champion_name', 'role', 'build')
                                    if key in candidate}
                            if mode == 'ARAM':
                                plan['mode'] = 'ARAM'
                if plan is None:
                    self.purchase_auto_retry_at = time.monotonic() + 5
        if plan is None:
            self.purchase_guide.clear_build()
            self.purchase_overlay_plan = None
            message = ('Orientação de compra disponível no Summoner’s Rift ou no ARAM.' if not compatible else
                       'Aguardando uma build com dados de escolha no cache deste campeão e função. Você também pode escolher uma manualmente.'
                       if known_role else
                       'A função ainda não foi identificada. Escolha uma build e função para acompanhar as compras.')
            self.purchase_selection = {'saved': False, 'restored': False, 'automatic': False, 'message': message}
            return False
        try:
            plan = self._sanitize_purchase_plan(plan)
            self.purchase_guide.set_build(**plan)
        except (PurchaseGuideError, PreparationError):
            self.purchase_guide.clear_build()
            self.purchase_overlay_plan = None
            self.purchase_selection = {'saved': False, 'restored': False,
                                       'message': 'A build salva não pôde ser retomada. Escolha outra build para este campeão e função.'}
            return False
        previous_plan = self.purchase_overlay_plan
        previous_editorial_id = self.purchase_selection.get('editorial_id')
        self.purchase_overlay_plan = copy.deepcopy(plan)
        # Also covers an app started in Demo and later switched to Jogo real.
        # start() is idempotent and prices are fetched by its separate worker.
        self.purchase_guide.start()
        if automatic is None:
            self.purchase_selection = {'saved': True, 'restored': True, 'automatic': False,
                                       'message': 'Última build deste campeão e função retomada automaticamente.'}
            if (previous_editorial_id and previous_plan
                    and all(previous_plan.get(key) == plan.get(key) for key in ('champion_id', 'role', 'build'))
                    and previous_plan.get('mode', 'RIFT') == plan.get('mode', 'RIFT')):
                self.purchase_selection['editorial_id'] = previous_editorial_id
        else:
            message = ('Mais escolhida disponível no cache usada automaticamente; sua escolha salva tem prioridade.'
                       if automatic['rank_metric'] == 'pick_rate' else
                       'Build com maior amostra disponível usada automaticamente; sua escolha salva tem prioridade.')
            self.purchase_selection = {'saved': False, 'restored': False, 'automatic': True,
                                       **automatic, 'message': message}
        return True

    def _coach_context(self, snapshot):
        """Read only caches already in RAM; never load assets or query Riot/LCU here."""
        guide = self.purchase_guide.status(snapshot, fresh=True, mode=self.settings['mode'],
                                           paused=False, completed=False)
        plan = self.purchase_overlay_plan
        current_role = 'ARAM' if purchase_mode(snapshot) == 'ARAM' else snapshot['player'].get('role')
        if guide.get('available') and plan and plan.get('role') != current_role:
            guide = {}
        selected = self.purchase_selection.get('editorial_id')
        rules = self._build_rules()
        rows = (find_complete(self.complete_builds, plan['champion_id'], plan['role'], plan.get('mode', 'RIFT'), rules)
                if plan and guide.get('available') else [])
        if plan and plan.get('mode') == 'ARAM':
            rows += aram_main_editorial(rules, plan['champion_id'])
        variant = next((row for row in rows if row['id'] == selected), None)
        extras = (variant['items'].get('complement', []) + variant['items'].get('situational', [])) if variant else []
        identifiers = {item.get('id') for side in ('allies', 'enemies') for player in snapshot.get(side, [])
                       for item in player.get('items', [])}
        identifiers.update(extras)
        with self.purchase_guide._lock:
            catalog = self.purchase_guide._catalog
            if current_role == 'ARAM' and (target := guide.get('target')):
                target_id = target.get('id')
                row = catalog.get(target_id, {})
                aram_items = rules['items']
                guide['target_is_complete'] = bool(
                    row.get('purchasable') and row.get('recipe') and not row.get('consumable')
                    and not any(entry['purchasable'] and target_id in entry['recipe']
                                and 'ARAM' in aram_items.get(str(identifier), {}).get('modes', [])
                                for identifier, entry in catalog.items()))
            items = {identifier: {'name': row.get('name'), 'total': row.get('total'),
                                  'complete': bool(row.get('valid') and row.get('recipe')
                                                   and not row.get('consumable') and not row.get('special'))}
                     for identifier in identifiers if (row := catalog.get(identifier))}
        return {'guide': guide, 'items': items,
                'situational': [{'id': identifier, 'name': items[identifier]['name']}
                                for identifier in extras if identifier in items]}

    def _purchase_status(self):
        guide = self.purchase_guide.status(
            self.snapshot, fresh=(self.connection == 'connected' and self.last_good_at is not None
                                  and time.monotonic() - self.last_good_at <= 5),
            mode=self.settings['mode'], paused=self.settings['paused'], completed=self.current_complete)
        guide['selection'] = copy.deepcopy(self.purchase_selection)
        plan = self.purchase_overlay_plan
        current_role = 'ARAM' if purchase_mode(self.snapshot) == 'ARAM' else (self.snapshot or {}).get('player', {}).get('role')
        if self.settings['mode'] == 'live' and plan and not self.purchase_selection.get('automatic'):
            selected = plan['build']
            rules = self._build_rules()
            rows = find_complete(self.complete_builds, plan['champion_id'], plan['role'], plan.get('mode', 'RIFT'), rules)
            if plan.get('mode') == 'ARAM':
                rows += aram_main_editorial(rules, plan['champion_id'])
            matches = [row for row in rows if all(selected.get(f'{group}_ids', []) == row['items'][group]
                       for group in ('starter', 'boots', 'core'))]
            if matches:
                identifier = self.purchase_selection.get('editorial_id')
                editorial = matches[0] if len(matches) == 1 else next((row for row in matches if row['id'] == identifier), None)
                names = {**ARAM_ITEM_NAMES, **(self.complete_builds or {}).get('item_names', {})}
                guide['editorial_name'] = (editorial.get('name') or editorial['id']) if editorial else None
                guide['editorial_id'] = editorial['id'] if editorial else None
                guide['editorial_core'] = [{'id': item_id, 'name': names.get(str(item_id), f'Item {item_id}')}
                                          for item_id in selected['core_ids']]
                if guide['available'] and plan['role'] != current_role:
                    guide['editorial_context_message'] = ('A build escolhida é de outra função.' if current_role in ROLES - {'AUTO'}
                                                           else 'A função da partida ainda não foi confirmada.')
        if (not self.purchase_overlay_plan and self.purchase_selection['message']
                and self.connection == 'connected' and not self.current_complete
                and self.settings['mode'] == 'live' and not self.settings['paused']):
            guide['message'] = self.purchase_selection['message']
        return guide

    def preparation_apply(self, data, *, generation=None):
        required = {'preview_id', 'kind', 'index'}
        if (not required <= set(data) or set(data) - required - {'rune_page', 'target_page_id'}
                or (data.get('kind') == 'build' and set(data) != required)):
            raise PreparationError('Escolha uma das sugestões exibidas para enviar ao cliente.')
        if data.get('kind') == 'runes' and (type(data.get('target_page_id')) is not int
                                           or not 1 <= data['target_page_id'] <= 2**63 - 1):
            raise PreparationError('Escolha uma página existente para substituir no cliente.')
        with self.lock:
            if self.settings['mode'] != 'live' or self.stop_event.is_set():
                raise PreparationError('Ative Jogo real para enviar uma sugestão ao cliente.')
            if generation is not None and generation != self.generation:
                raise PreparationError('O estado do aplicativo mudou. Confira o cliente antes de tentar novamente.')
            if data.get('kind') == 'runes' and self.preparation.context(force=True).get('aram_variant') == 'CAOS':
                raise PreparationError('ARAM Caos não usa runas.')
            if self.connection == 'connected' and not self.current_complete:
                raise PreparationError('O envio fica disponível na seleção de campeões, antes da partida.')
            generation = self.generation
        return self.preparation.apply(data['preview_id'], data['kind'], data['index'],
                                      guard=lambda: self._preparation_can_write(generation),
                                      **{key: data[key] for key in ('rune_page', 'target_page_id') if key in data})

    def _preparation_can_write(self, generation):
        with self.lock:
            return (self.generation == generation and self.settings['mode'] == 'live'
                    and not self.stop_event.is_set()
                    and not (self.connection == 'connected' and not self.current_complete))

    def prepare_first_access(self):
        # Only the normal first launch changes its initial mode. Never migrate
        # an existing installation or override an explicitly saved Demo choice.
        if not (self.store.directory / 'settings.json').exists() and not self.player_profiles.accounts()['profiles']:
            self.configure({'mode': 'live'})

    def start(self):
        self.app_updater.check_after_start()
        self.patch_catalog.start()
        self.prepare_first_access()
        self.preparation.start()
        self.item_assets.start()
        self.champion_assets.start()
        self.player_profiles.start()
        self.friend_highlights.start()
        self.queue_status.start()
        self.lcu_history.start()
        if self.settings['mode'] == 'live':
            self.purchase_guide.start()
        self.worker = threading.Thread(target=self._loop, daemon=True, name='setup-game-poll')
        self.worker.start()
        threading.Thread(target=self._warm_items_hub, daemon=True, name='somon-items-warmup').start()
        accounts = self.player_profiles.accounts()
        if accounts.get('auto_sync') and accounts['selected_id'] and self.riot_api.status()['configured']:
            try: self.start_official_sync({'profile_id': accounts['selected_id']})
            except ValueError: pass

    def _loop(self):
        while not self.stop_event.is_set():
            start = time.monotonic()
            with self.lock:
                mode = self.settings['mode']
                generation = self.generation
            try:
                raw = self.demo.next() if mode == 'demo' else self.live.fetch()
                with self.lock:
                    if generation != self.generation:
                        continue
                    self._consume(raw, mode, start)
            except LiveDataError as exc:
                with self.lock:
                    if generation == self.generation:
                        self._disconnected(str(exc), start)
            except Exception as exc:
                # Keep a transient decoder/rule failure from silently stopping all polling.
                with self.lock:
                    self.connection = 'error'
                    self.message = 'Uma leitura não pôde ser processada. O aplicativo tentará novamente.'
                    self._cancel_outputs()
                print('Leitura interrompida:', type(exc).__name__, flush=True)
            self.stop_event.wait(max(0.1, 1.0 - (time.monotonic() - start)))

    def _consume(self, raw, mode, now):
        player = raw.get('activePlayer') or {}
        identity = player.get('riotId') or player.get('summonerName')
        # The engine owns the boundary rules, including champion/team changes.
        # A preserved snapshot in a rejected response is stale, not a fresh read.
        result = self.engine.update(raw, now=now)
        if result.get('out_of_order'):
            return
        if not result.get('accepted'):
            self._disconnected('Aguardando dados completos e a identificação do jogador.', now)
            return
        if result.get('reset'):
            previous_summary = result.get('previous_summary')
            if previous_summary:
                self._record(previous_summary)
            self._cancel_outputs()
            self.alerts = []
            self.snapshot = None
            self.current_complete = False
            self._reset_ingame_ai()
        current = result.get('snapshot')
        if current is None:
            self._disconnected('Aguardando a identificação do jogador na partida.', now)
            return
        if self.snapshot is None and not result.get('reset'):
            self._reset_ingame_ai()
        self.snapshot = current
        if self.overlay is not None:
            self.overlay.set_layout_mode(current.get('game_mode'))
        self.last_identity = identity
        self.last_good_at = now
        self.last_read_at = time.time()
        self.disconnected_saved = False
        self.connection = 'demo' if mode == 'demo' else 'connected'
        self.message = ('Demonstração • dados fictícios e relógio acelerado.' if mode == 'demo' else
                        'Partida conectada. Os avisos continuam com o painel minimizado.')
        if mode == 'live' and not self.settings['paused'] and not result.get('ended') and not self.current_complete:
            queue = self.queue_status.status()
            category = RANKED_QUEUE_CATEGORIES.get(queue.get('queue_id')) if queue.get('fresh') else None
            preferred = RANKED_QUEUE_TYPES.get(category, QUEUE)
            self.player_profiles.observe(raw, current, self.engine.session_id, preferred_queue=preferred)
            self.friend_highlights.observe(raw, current, self.engine.session_id)
        else:
            self.player_profiles.clear()
            self.friend_highlights.clear()
        if self.overlay is not None:
            moves = self.overlay.take_layout_moves()
            if (self.settings['overlay_master_enabled'] and mode == 'live' and not result.get('ended')
                    and not self.settings['paused'] and not self.current_complete):
                self._save_overlay_moves(moves, purchase_mode(current) or 'RIFT')
        for alert in result.get('alerts', []):
            self.alerts.insert(0, alert)
            if self.settings['notification_enabled'] and not self.settings['paused']:
                title = alert.get('title', 'Aviso do Coach')
                if mode == 'demo':
                    title = 'Demonstração · ' + title
                self.notifications.notify(title, alert.get('text', ''), kind=alert.get('kind', 'info'))
            if self.settings['voice_enabled'] and not self.settings['paused']:
                spoken = alert.get('text', '')
                if alert.get('kind') == 'objectives':
                    spoken = alert.get('title', 'Objetivo registrado') + '. ' + spoken
                self.speech.say(spoken, self.settings)
            if self.settings['overlay_master_enabled'] and self.settings['overlay_enabled'] and not self.settings['paused']:
                title = alert.get('title', 'Aviso do Coach')
                if mode == 'demo':
                    title = 'Demonstração · ' + title
                self._ensure_overlay().notify(title, alert.get('text', ''), kind=alert.get('kind', 'info'))
        self.alerts = self.alerts[:50]
        if result.get('ended') and result.get('summary'):
            self.current_complete = True
            self._record(result['summary'])
        if self.current_complete:
            self.message = ('Demonstração concluída. O resumo está no histórico; reinicie a demonstração para repetir.'
                            if mode == 'demo' else 'Partida encerrada. Seu resumo foi salvo neste computador.')
        self._restore_purchase_plan()
        self._sync_unified_overlay(now)
        self.match_panel = None if self.current_complete else self._build_match_panel(raw)
        if self.settings['ai_ingame_enabled'] and self._ingame_ai_active():
            self._maybe_refresh_ingame_ai_status(now)
            if mode == 'live' and self.settings['ai_ingame_mode'] == 'auto':
                self._maybe_schedule_ingame_ai_tip(now)

    def _save_overlay_moves(self, moves, mode):
        if not moves:
            return
        settings = copy.deepcopy(self.settings)
        preset = settings['overlay_preset']
        changed = False
        for (moved_mode, panel), (revision, x, y) in moves.items():
            if moved_mode != mode or revision != self.overlay_layout_revision or panel not in PRESET_PANELS[preset]:
                continue
            for key in ('overlay_layouts', 'overlay_custom_layouts'):
                box = settings[key][mode][panel]
                changed |= (box['x'], box['y']) != (x, y) or bool(box.get('centered'))
                box.update(x=x, y=y)
                if panel == 'alerts':
                    box['centered'] = False
        if changed:
            self.settings = settings
            self.overlay.set_layouts(settings['overlay_layouts'], self.overlay_layout_revision)
            self.store.write('settings.json', settings)

    @staticmethod
    def _overlay_panels(payload, preset, layouts):
        modules = (('farm', 'farm'), ('objectives', 'objectives'), ('next_purchase', 'purchase'))
        if preset == 'complete' and layouts['purchase']['visible']:
            combined = {**payload}
            for panel, module in modules:
                if not layouts[panel]['visible']:
                    combined[module] = [] if module == 'objectives' else None
            return {'purchase': combined} if any(combined[module] for _, module in modules) else {}
        if preset == 'distributed':
            base = {**payload, 'farm': None, 'objectives': [], 'purchase': None}
            return {name: {**base, module: payload[module]}
                    for name, module in modules
                    if layouts[name]['visible'] and payload[module]}
        return {}

    def _sync_unified_overlay(self, now):
        active = (self.settings['overlay_master_enabled'] and self.settings['mode'] == 'live' and not self.settings['paused']
                  and not self.stop_event.is_set() and self.connection == 'connected'
                  and not self.current_complete and self.last_good_at is not None
                  and 0 <= now - self.last_good_at <= 5)
        preset = self.settings['overlay_preset']
        active = active and preset != 'minimalist'
        snapshot = self.snapshot or {}
        hud = snapshot.get('overlay_hud', {})
        objectives = hud.get('objectives', []) if active and self.settings['objective_overlay_enabled'] else []
        farm = hud.get('farm') if active and self.settings['farm_overlay_enabled'] else None
        mode = purchase_mode(snapshot)
        layouts = self.settings['overlay_layouts'][mode or 'RIFT']
        purchase = None
        if (active and mode and self.settings['purchase_overlay_enabled'] and layouts['next_purchase']['visible']
                and (preset == 'distributed' or layouts['purchase']['visible'])):
            guide = self.purchase_guide.status(snapshot)
            if guide.get('available') and not guide.get('complete'):
                items = self._purchase_overlay_items(guide)
                if items:
                    self.item_assets.request([item['item_id'] for item in items])
                    purchase = {'gold': guide['gold'], 'items': items, 'name': guide['target']['name'],
                                'missing_gold': guide['target']['missing_gold']}
        payload = {'state': 'partida ativa', 'time': int(snapshot.get('game_time', 0)),
                   'objectives': objectives, 'farm': farm, 'purchase': purchase}
        panels = self._overlay_panels(payload, preset, layouts)
        if not panels:
            if self.unified_overlay_last != -float('inf') and self.overlay is not None:
                self.overlay.clear_unified()
                self.unified_overlay_last = -float('inf')
            return
        if now - self.unified_overlay_last < 1:
            return
        if self._ensure_overlay().show_panels(panels, layouts, mode=mode or 'RIFT'):
            self.unified_overlay_last = now

    def _build_match_panel(self, raw, *, include_tab=True):
        extracted = self.engine._extract(raw)
        if not extracted:
            return None
        game_time, _, active, own, _ = extracted
        view = self.engine._player_view(own, game_time, active=active,
                                        borrowed_form=bool((self.snapshot or {}).get('player', {}).get('borrowed_form')))
        current = (self.snapshot or {}).get('player', {})
        stats = active.get('championStats') if isinstance(active.get('championStats'), dict) else {}
        hp, maximum = stats.get('currentHealth'), stats.get('maxHealth')
        health = round(100 * hp / maximum) if type(hp) in (int, float) and type(maximum) in (int, float) and math.isfinite(hp) and math.isfinite(maximum) and 0 <= hp <= maximum and maximum > 0 else None
        gold = active.get('currentGold')
        gold = round(gold) if type(gold) in (int, float) and math.isfinite(gold) and 0 <= gold <= 1000000 else None
        fields = {'health': health, 'level': view['level'], 'kills': view['kills'], 'deaths': view['deaths'],
                  'assists': view['assists'], 'cs': view['cs'], 'cs_per_min': view['cs_per_min'],
                  'gold': gold, 'time': int(game_time)}
        inventory = [item['name'] for item in view['items']] if current.get('items_available') else None
        plan = self.purchase_overlay_plan if not self.purchase_selection.get('automatic', False) and self.settings['mode'] == 'live' else None
        build = plan.get('build', {}).get('core_ids', []) if isinstance(plan, dict) else []
        with self.purchase_guide._lock:
            build = [self.purchase_guide._catalog.get(item, {}).get('name') or f'Item {item}' for item in build]
        events = (self.snapshot or {}).get('events', [])
        payload = {'state': 'demonstração' if self.settings['mode'] == 'demo' else 'partida ativa',
                   'fields': fields, 'inventory': inventory, 'build': build,
                   'events': [{'time': int(e['time']), 'title': e['title']} for e in reversed(events[-5:]) if isinstance(e, dict) and isinstance(e.get('time'), (int, float)) and isinstance(e.get('title'), str)]}
        if include_tab:
            payload['tab'] = {'equipment_prices': {}}
            if self.settings['mode'] == 'live':
                snapshot = self.snapshot or {}
                observed_ids = {item['id'] for side in ('allies', 'enemies') for player in snapshot.get(side, [])
                                for item in player.get('items', []) if item.get('slot') in range(6)}
                payload['tab']['equipment_prices'] = self.purchase_guide.observed_prices(observed_ids)
                identity = own_display_identity(active, own)
                if identity:
                    payload['tab']['own_riot_id'] = '#'.join(identity)
        return payload

    def _purchase_overlay_items(self, guide):
        gold, path = guide.get('gold'), guide.get('overlay_path')
        if type(gold) is not int or not 0 <= gold <= 1_000_000 or not isinstance(path, list):
            return []
        return [{**step, 'icon_ref': self.item_assets.file_ref(step['item_id'])} for step in path]


    def _disconnected(self, message, now):
        if self.connection not in {'waiting', 'disconnected'}:
            self._cancel_outputs()
        self.connection = 'disconnected' if self.snapshot else 'waiting'
        self.match_panel = None
        self.message = message
        if self.snapshot:
            self.message += ' Os números exibidos são da última leitura.'
        if (self.snapshot and self.last_good_at is not None and now - self.last_good_at >= 30
                and not self.disconnected_saved and not self.current_complete):
            self._archive_partial()
            self.disconnected_saved = True

    def _record(self, summary):
        saved = copy.deepcopy(summary)
        saved['mode'] = self.settings['mode']
        saved.setdefault('created_at', utc_now())
        review = ollama_client.deterministic_review(saved)
        saved['observations'] = review['observations']
        saved['review_questions'] = review['questions']
        if self.settings['mode'] == 'demo':
            self.demo_summary = saved
            return
        old = next((x for x in self.history if x['id'] == saved['id']), None)
        if old and old.get('completed') and not saved.get('completed'):
            return
        self.history = [saved] + [x for x in self.history if x['id'] != saved['id']]
        self.latest_summary = saved
        if not self.history_store.save(self.history):
            self.store.warning = self.history_store.warning or 'O histórico não pôde ser salvo no banco local.'

    def _archive_partial(self):
        if self.snapshot and not self.current_complete:
            summary = self.engine.make_summary(completed=False)
            if summary:
                self._record(summary)

    def _cancel_outputs(self):
        self.engine.reset_lane_deficit_state()
        self.player_profiles.clear()
        self.friend_highlights.clear()
        self.speech.cancel()
        self.notifications.clear()
        if self.overlay is not None:
            self.overlay.clear()
        self.overlay_layout_revision += 1
        self.unified_overlay_last = -float('inf')

    def configure(self, patch):
        with self.lock:
            next_settings = validate_settings(self.settings, patch)
            if patch and patch.keys() <= ({'ui_theme'} | AI_INGAME_FIELDS):
                if not self.store.write('settings.json', next_settings):
                    raise OSError('Não foi possível salvar a preferência no computador.')
                self.settings = next_settings
                return copy.deepcopy(self.settings)
            master_disabled = self.settings['overlay_master_enabled'] and not next_settings['overlay_master_enabled']
            if any(next_settings[key] != self.settings[key] for key in
                   ('lane_deficit_enabled', 'lane_cs_threshold', 'lane_level_threshold', 'lane_alert_cooldown', 'role')):
                self._cancel_outputs()
            mode_changed = next_settings['mode'] != self.settings['mode']
            if mode_changed:
                self.queue_status.clear()
                self.friend_highlights.clear()
                self._archive_partial()
                self._cancel_outputs()
                self.engine.reset()
                self._reset_ingame_ai()
                self.demo.reset()
                self.purchase_guide.clear_build()
                self.purchase_overlay_plan = None
                self.purchase_restore_context = None
                self.purchase_auto_retry_at = None
                self.purchase_selection = {'saved': False, 'restored': False, 'message': ''}
                self.snapshot = None
                self.match_panel = None
                self.alerts = []
                self.current_complete = False
                self.last_good_at = None
                self.last_identity = None
                self.disconnected_saved = False
                self.generation += 1
                self.connection = 'demo' if next_settings['mode'] == 'demo' else 'waiting'
                self.message = 'Aguardando uma partida aberta no LoL.' if next_settings['mode'] == 'live' else 'Preparando a demonstração.'
            if next_settings['paused'] or not next_settings['voice_enabled']:
                self.speech.cancel()
            if next_settings['paused']:
                self.player_profiles.clear()
                self.friend_highlights.clear()
            if next_settings['paused'] or not next_settings['notification_enabled']:
                self.notifications.clear()
            if next_settings['paused'] or master_disabled:
                if self.overlay is not None:
                    self.overlay.clear()
                self.unified_overlay_last = -float('inf')
            elif self.overlay is not None and self.settings['overlay_enabled'] and not next_settings['overlay_enabled']:
                self.overlay.clear_notices()
            if self.unified_overlay_last != -float('inf') and any(
                    next_settings[k] != self.settings[k] for k in (
                        'objective_overlay_enabled', 'farm_overlay_enabled', 'purchase_overlay_enabled',
                        'purchase_overlay_transparency',
                        'overlay_layouts', 'overlay_monitor', 'overlay_preset')):
                # Force a fresh packet on the next poll, or a clear if every module was turned off.
                self.unified_overlay_last = time.monotonic() - 2
            if any(next_settings[k] != self.settings[k] for k in ('overlay_layouts', 'overlay_preset', 'overlay_monitor')):
                self.overlay_layout_revision += 1
            self.settings = next_settings
            if mode_changed and self.settings['mode'] == 'live' and self.worker is not None and not self.stop_event.is_set():
                self.purchase_guide.start()
            if self.overlay is not None or (self.settings['overlay_master_enabled'] and
                    any(self.settings[key] for key in OVERLAY_MODULE_FLAGS.values())):
                self._ensure_overlay()
            self.engine.configure(self.settings)
            self.store.write('settings.json', self.settings)
            return copy.deepcopy(self.settings)

    def _coach_reference(self, current):
        """Referências locais: sem consulta externa, sem escolha automática."""
        result = {'items': [], 'alternatives': [], 'message': 'Referências locais indisponíveis.', 'source': None,
                  'patch': None, 'source_trend_version': None}
        if not current or not isinstance(self.snapshot, dict): return result
        player = self.snapshot.get('player') or {}
        items = player.get('items') if player.get('items_available') is True else []
        if not isinstance(items, list): items = []
        result['items'] = self.purchase_guide.descriptions([item.get('id') for item in items if isinstance(item, dict)])
        mode, role = purchase_mode(self.snapshot), player.get('role')
        name = champion_key(player.get('champion'))
        if not self.offline_builds or not name or mode != 'RIFT' or role not in {'TOP','JUNGLE','MID','ADC','SUPPORT'}:
            return result
        rows = [row for row in self.offline_builds['champions']
                if name in {champion_key(row.get('name')), champion_key(row.get('key'))}]
        if len(rows) != 1: return result
        entry = find_builds(self.offline_builds, rows[0]['id'], role, mode, rules=self._build_rules())
        if not entry: return result
        data = entry['data']
        result.update(source=data.get('source'), patch=data.get('patch'),
                      source_trend_version=data.get('source_trend_version'),
                      message='Opções de itens registradas pela fonte; patch não confirmado.' if not data.get('patch') else
                              'Opções de itens registradas pela fonte; confirme o patch antes de usar.')
        result['alternatives'] = [{'items': list(build['core_names'])[:6],
                                   'sample_games': build.get('sample_games')}
                                  for build in data.get('item_builds', [])[:3] if build.get('core_names')]
        return result

    def state(self):
        with self.lock:
            queue = (self.queue_status.status() if self.settings['mode'] == 'live' and not self.stop_event.is_set() else
                     {'available': False, 'fresh': False, 'phase': '',
                      'message': 'O acompanhamento do cliente está disponível em Jogo real.'})
            draft = queue.get('draft') if queue.get('fresh') and queue.get('phase') == 'ChampSelect' else None
            opponents = [slot.get('champion_id') for slot in (draft or {}).get('enemies', []) if isinstance(slot, dict)]
            match_current = (self.settings['mode'] == 'live' and not self.settings['paused']
                             and not self.stop_event.is_set() and self.connection == 'connected'
                             and not self.current_complete and self.snapshot is not None
                             and self.last_good_at is not None
                             and 0 <= time.monotonic() - self.last_good_at <= 5)
            performance_auto = self.settings['performance_auto'] is True
            effective_performance = ('game' if performance_auto and match_current and self.settings['performance_mode'] != 'complete'
                                     else self.settings['performance_mode'])
            return copy.deepcopy({
                'app': {'name': 'Setup Coach', 'version': VERSION, 'mode': self.settings['mode'],
                        'connection': self.connection, 'message': self.message, 'paused': self.settings['paused'],
                        'voice': self.speech.status(), 'notifications': self.notifications.status(),
                        'overlay': self._overlay_status(),
                        'performance': {'manual_mode': self.settings['performance_mode'],
                                        'automatic': performance_auto,
                                        'game_detected': match_current,
                                        'effective_mode': effective_performance,
                                        **self.performance_metrics.snapshot(effective_performance)},
                        'storage_warning': self.store.warning,
                        'session_complete': self.current_complete, 'last_read_at': self.last_read_at,
                        'match_session': self.engine.session_id if match_current else None},
                'settings': self.settings, 'snapshot': self.snapshot, 'alerts': self.alerts,
                'ai_ingame': self._ingame_ai_state(),
                'match_panel': self.match_panel if (not self.stop_event.is_set() and not self.current_complete
                    and self.connection in {'connected', 'demo'} and self.last_good_at is not None
                    and 0 <= time.monotonic() - self.last_good_at <= 5) else None,
                'champion_icons': self.champion_assets.status(),
                'champion_card_assets': self.champion_assets.card_cache_status(),
                'editorial_build_revision': self._editorial_revision(),
                'offline_draft': draft_status(self.offline_builds, opponents, queue.get('game_version'), COUNTER_AUTHORIZED_SOURCES),
                **({'draft_plan_catalog': self.draft_plan_catalog, 'demo_matchup_stats': self.demo_matchup_stats}
                   if self.settings['mode'] == 'demo' and not self.stop_event.is_set() else {}),
                'client_session': queue,
                'friend_highlights': self.friend_highlights.status(allowed=match_current),
                'purchase_guide': self._purchase_status(),
                'coach_reference': self._coach_reference(match_current),
                'history': self.history, 'demo_summary': self.demo_summary,
                'latest_summary': self.latest_summary, 'ollama': self.ollama, 'server_time': time.time(),
            })

    def players_status(self):
        with self.lock:
            allowed = (self.settings['mode'] == 'live' and not self.settings['paused']
                       and not self.stop_event.is_set() and self.connection == 'connected'
                       and not self.current_complete and self.snapshot is not None
                       and self.last_good_at is not None and time.monotonic() - self.last_good_at <= 5)
            return self.player_profiles.status(snapshot=self.snapshot, allowed=allowed)

    def _resolve_icon_puuid(self, profile, puuid):
        with self.lock:
            if self.stop_event.is_set(): return False
            live = next((p for p in self.player_profiles.accounts()['profiles'] if p['id'] == profile['id']), None)
            if not live or (live['riot_id'], live['region']) != (profile['riot_id'], profile['region']): return False
            if live.get('puuid') == puuid: return True
            if live.get('puuid') != profile.get('puuid'): return False
            self.player_profiles.account_action('edit', {'id':live['id'], 'riot_id':live['riot_id'], 'region':live['region']}, puuid)
            return True

    def ranked_status(self):
        with self.lock:
            accounts = self.player_profiles.accounts()
            profile = next((row for row in accounts['profiles'] if row['id'] == accounts['selected_id']), None)
            return {'ok':True, 'profile_id':profile['id'] if profile else None, **self.ranked_cache.get(profile)}

    def mastery_status(self,full=False):
        with self.lock:
            accounts=self.player_profiles.accounts()
            profile=next((row for row in accounts['profiles'] if row['id']==accounts['selected_id']),None)
            return {'ok':True,'profile_id':profile['id'] if profile else None,**self.mastery_cache.get(profile,full=full)}

    def mastery_history(self,champion_id,*,personal=False):
        with self.lock: profile=self._details_profile()
        if not profile: return {'ok':True,'profile_id':None,'available':False}
        catalog=self.champion_assets.status().get('champions',[])
        matches=[row for row in catalog if row.get('id')==champion_id and isinstance(row.get('name'),str)]
        if len(matches)!=1: return {'ok':True,'profile_id':profile['id'],'available':False}
        if personal:
            key = identity_key(profile)
            if not key:
                return {'ok':True, 'profile_id':profile['id'], 'champion_id':champion_id,
                        'available':False, 'reason':'unconfirmed_account'}
            try:
                history = self.dashboard_history.champion(profile['id'], matches[0]['name'],
                                                          matches[0].get('key'), personal_id=champion_id)
            except (sqlite3.Error, OSError, ValueError, TypeError):
                history = None
            cache = self.mastery_cache.read(key)
            mastery = next((row for row in cache['entries'] if row['champion_id'] == champion_id), None) if cache else None
            if not self._details_current(profile):
                return {'ok':True,'profile_id':None,'available':False}
            return {'ok':True, 'profile_id':profile['id'], 'champion_id':champion_id, 'available':True,
                    'history':history, 'mastery':mastery, 'mastery_complete':bool(cache and cache.get('complete') is True),
                    'mastery_cached':bool(cache),
                    'mastery_updated_at':datetime.fromtimestamp(cache['updated'], timezone.utc).isoformat() if cache else None}
        stats=self.dashboard_history.champion(profile['id'],matches[0]['name'],matches[0].get('key'))
        if not self._details_current(profile):return {'ok':True,'profile_id':None,'available':False}
        return {'ok':True,'profile_id':profile['id'],'available':True,**stats}

    def account_status(self):
        with self.lock:
            accounts = self.player_profiles.accounts()
            for row in accounts['profiles']:
                if row['id'] == accounts['selected_id']:
                    row['profile_icon'] = self.profile_icons.get(row)
                row['has_puuid'] = bool(row.pop('puuid', None))
            return {'ok': True, **accounts}

    def detect_account(self, include_client=False):
        try:
            row = self.preparation.client.current_account()
        except (LeagueClientError, OSError):
            return {'ok': False, 'error': 'Cliente LoL indisponível. Abra o cliente e tente novamente; o cadastro manual continua disponível.'}
        if not isinstance(row, dict):
            return {'ok': False, 'error': 'O cliente não informou uma identidade suficiente.'}
        name = row.get('gameName') or row.get('riotIdGameName')
        tag = row.get('tagLine') or row.get('riotIdTagLine')
        if not isinstance(name, str) or not isinstance(tag, str):
            return {'ok': False, 'error': 'O cliente não informou um Riot ID completo.'}
        identity = _identity({'riotIdGameName': name, 'riotIdTagLine': tag,
                              **({'riotId': row['riotId']} if 'riotId' in row else {})})
        if identity is None:
            return {'ok': False, 'error': 'O cliente não informou um Riot ID completo.'}
        riot_id = identity[0] + '#' + identity[1]
        puuid = row.get('puuid')
        if not isinstance(puuid, str) or not re.fullmatch(r'[A-Za-z0-9_-]{20,128}', puuid): puuid = None
        token = secrets.token_urlsafe(24)
        with self.lock:
            self._detected_account = (token, riot_id, puuid, time.monotonic() + 300)
        result = {'ok': True, 'riot_id': riot_id, 'has_puuid': bool(puuid), 'confirmation_token': token}
        if include_client:
            try:
                region = self.preparation.client.current_region()
                if region is not None: self.player_profiles._validate_account(riot_id, region)
            except (LeagueClientError, OSError, ValueError):
                region = None
            summoner = row.get('summonerId')
            result.update(connected=True, game_name=identity[0], tag_line=identity[1], region=region,
                          puuid=puuid, summoner_id=summoner if type(summoner) is int and 0 < summoner < 2**63 else None)
        return result

    def lcu_current_account(self):
        found = self.detect_account(include_client=True)
        return found if found['ok'] else {'ok': True, 'connected': False}

    def welcome_account(self, data):
        with self.lock:
            accounts = self.player_profiles.accounts()
            if any(row['id'] == accounts['main_id'] for row in accounts['profiles']):
                return {**self.account_status(), 'already_configured': True}
            if self.settings['mode'] == 'demo':
                raise ValueError('Saia da Demonstração para conectar uma conta real.')
            payload = {key: data[key] for key in ('riot_id', 'region', 'confirmation_token') if key in data}
            payload['action'] = 'create'
            result = self.account_action(payload)
            riot_id, region = self.player_profiles._validate_account(payload.get('riot_id'), payload.get('region'))
            profile = next(row for row in result['profiles'] if row['riot_id'].casefold() == riot_id.casefold() and row['region'] == region)
            self.player_profiles.account_action('activate', {'id': profile['id']})
            self.lcu_history.request_refresh()
            if self.riot_api.status()['configured'] and not self._official_sync['running']:
                self.start_official_sync({'profile_id': profile['id']})
            return self.account_status()

    def account_action(self, data):
        with self.lock:
            token = data.get('confirmation_token')
            puuid = None
            if token is not None:
                detected = self._detected_account
                if (not isinstance(token, str) or not detected or token != detected[0]
                        or time.monotonic() > detected[3] or data.get('riot_id') != detected[1]):
                    raise ValueError('Detecção expirada. Consulte o cliente novamente.')
                puuid = detected[2]
            self.player_profiles.account_action(data.get('action'), data, puuid)
            if token is not None: self._detected_account = None
            return self.account_status()

    @staticmethod
    def _official_summary(data, puuid, profile_id):
        info = data['info']
        players = info.get('participants')
        if not isinstance(players, list): raise ValueError('Participantes oficiais incompletos.')
        player = next((p for p in players if isinstance(p, dict) and p.get('puuid') == puuid), None)
        if player is None: raise ValueError('Esta partida não pertence ao perfil selecionado.')
        match_id = data['metadata']['matchId']
        queue = info.get('queueId')
        mode = canonical_game_mode(queue,info.get('gameMode'))
        created = info.get('gameCreation')
        date_source = 'gameCreation' if type(created) is int and created > 0 else 'gameStartTimestamp'
        started = created if date_source == 'gameCreation' else info.get('gameStartTimestamp')
        if type(started) is not int or started <= 0: raise ValueError('Data da partida indisponível.')
        try:
            created_at = datetime.fromtimestamp(started / 1000, timezone.utc).isoformat()
        except (ValueError, OSError, OverflowError):
            raise ValueError('Data da partida inválida.') from None
        duration = info.get('gameDuration')
        if type(duration) is not int or duration < 0: duration = None
        if duration is not None and duration > 86400: duration //= 1000
        def count(key):
            value = player.get(key)
            return value if type(value) is int and value >= 0 else None
        cs_parts = (count('totalMinionsKilled'), count('neutralMinionsKilled'))
        cs = sum(cs_parts) if all(x is not None for x in cs_parts) else None
        positions = {'TOP', 'JUNGLE', 'MIDDLE', 'BOTTOM', 'UTILITY'}
        role = next((player.get(key) for key in ('teamPosition', 'individualPosition')
                     if isinstance(player.get(key), str) and player[key] in positions), None)
        items = [count(f'item{i}') for i in range(7)]
        items = [value if value is not None and value <= 9999999 else None for value in items]
        return {'id': 'riot:' + profile_id + ':' + match_id, 'profile_id': profile_id, 'match_id': match_id,
                'source': 'riot_api', 'completeness': 'complete', 'game_mode': mode, 'queue_id': queue,
                'created_at': created_at, 'date_source': date_source, 'date_timestamp': started,
                'game_creation': created if date_source == 'gameCreation' else None,
                'duration': duration, 'champion': player.get('championName') if isinstance(player.get('championName'), str) else None,
                'role': role, 'champion_id': count('championId'),
                'items': items, 'item_slots': items[:6], 'trinket': items[6], 'official_schema': 2,
                'kills': count('kills'), 'deaths': count('deaths'), 'assists': count('assists'),
                'cs_per_min': round(cs * 60 / duration, 2) if cs is not None and duration else None,
                'result': 'win' if player.get('win') is True else ('loss' if player.get('win') is False else 'unknown'),
                'completed': True, 'patch': info.get('gameVersion') if isinstance(info.get('gameVersion'), str) else None}

    @staticmethod
    def _official_error_message(error):
        messages = {
            'forbidden': 'A Riot recusou o acesso (403). A chave pode ter expirado, ser inválida ou não ter acesso à API; confira ou renove a chave no portal da Riot.',
            'client_blocked': 'A proteção da Riot bloqueou o acesso deste aplicativo (Cloudflare 1010). Consulte o suporte da Riot.',
            'invalid_key': 'A Riot não aceitou a chave (401). Confira ou renove a chave no portal da Riot.',
            'rate_limit': 'A Riot limitou as consultas. Aguarde e tente novamente.',
            'offline': 'Não foi possível conectar à Riot. Confira sua conexão e tente novamente.',
            'not_found': 'A conta ou partida não foi encontrada na Riot. Confira o Riot ID e a região.',
            'conflict': 'A Riot retornou uma conta diferente. Confira o Riot ID e a região antes de tentar novamente.',
            'cancelled': 'A consulta foi interrompida.',
            'storage': 'Não foi possível salvar o resultado localmente.',
            'missing_key': 'Configure e salve uma chave Riot API antes de testar.',
            'invalid_response': 'A resposta da Riot não corresponde ao formato esperado.',
            'http_error': 'A Riot retornou um erro HTTP.',
            'pagination_stalled': 'A Riot repetiu páginas sem novos identificadores; consulta interrompida para evitar um ciclo. Dados locais preservados.',
        }
        return messages.get(error, 'Não foi possível concluir a consulta à Riot. Tente novamente mais tarde.')

    def _record_riot_error(self, exc, operation):
        category = exc.category if isinstance(exc, RiotAPIError) else 'storage' if isinstance(exc, (OSError, sqlite3.Error)) else 'invalid_response'
        detail = exc.diagnostic() if isinstance(exc, RiotAPIError) and exc.url else {
            'category': category, 'http_status': None, 'url': None,
            'message': self._official_error_message(category), 'retry_after_seconds': None}
        if not isinstance(exc, RiotAPIError): detail['local_exception'] = type(exc).__name__
        with self.lock:
            self._riot_diagnostic = {'at': utc_now(), 'operation': operation, **detail}
            self.store.write('riot-api-diagnostic.json', self._riot_diagnostic)
        return detail

    @staticmethod
    def _riot_failure_text(detail):
        status = detail.get('http_status')
        code = str(status) if type(status) is int else 'sem status HTTP'
        route = detail.get('url') or 'consulta não enviada ou etapa local'
        return f"Falha na Riot API: {code} - {detail['message']} (Rota: {route})"

    def test_riot_key(self, data):
        if set(data) - {'profile_id'}: raise ValueError('Envie somente a conta selecionada.')
        with self.lock:
            profile = copy.deepcopy(self._details_profile())
            if not profile or data.get('profile_id', profile['id']) != profile['id']:
                raise ValueError('Selecione uma conta Riot para testar a chave.')
            if self._official_sync['running'] or getattr(self, '_riot_key_testing', False):
                return {'ok': False, 'message': 'Aguarde a consulta Riot atual terminar antes de testar a chave.'}
            self._riot_key_testing = True
        try:
            profile, updated = self._refresh_official_profile(profile)
            return {'ok': True, 'profile_id': profile['id'], 'confirmed': True,
                    'puuid_updated': updated,
                    'message': 'Conexão bem-sucedida! Conta encontrada (PUUID confirmado).'}
        except (RiotAPIError, OSError, ValueError, TypeError, KeyError) as exc:
            detail = self._record_riot_error(exc, 'key-test')
            return {'ok': False, 'profile_id': profile['id'], 'diagnostic': detail, 'message': self._riot_failure_text(detail)}
        finally:
            with self.lock: self._riot_key_testing = False

    def _refresh_official_profile(self, profile, *, retry=False):
        """Resolve Account-V1 with this API key before using any cached LCU identity."""
        fields = ('id', 'riot_id', 'region', 'puuid')
        def current_profile():
            current = self._details_profile()
            if self.stop_event.is_set() or not current or any(current.get(key) != profile.get(key) for key in fields):
                raise RiotAPIError('cancelled', 'Perfil alterado durante a consulta de identidade.')
            return current
        def query():
            with self.lock: current_profile()
            return self.riot_api.account_by_riot_id(profile['riot_id'], profile['region'], self.stop_event)
        result = self._official_call(profile, query) if retry else query()
        puuid = result.get('puuid') if isinstance(result, dict) else None
        if not isinstance(puuid, str) or not re.fullmatch(r'[A-Za-z0-9_-]{20,128}', puuid):
            raise RiotAPIError('invalid_response', 'Account-V1 não retornou um PUUID oficial válido.')
        with self.lock:
            current = current_profile()
            updated = current.get('puuid') != puuid
            if updated:
                try:
                    self.player_profiles.account_action('edit', {'id':current['id'], 'riot_id':current['riot_id'],
                                                                'region':current['region']}, puuid)
                except ValueError:
                    raise RiotAPIError('conflict', 'O identificador oficial já está associado a outro perfil; revise o cadastro.') from None
            return copy.deepcopy(self._details_profile()), updated

    def _details_profile(self):
        accounts = self.player_profiles.accounts()
        return next((p for p in accounts['profiles'] if p['id'] == accounts['selected_id']), None)

    def _details_current(self, profile):
        with self.lock:
            live = self._details_profile()
            return bool(live and live['id'] == profile['id'] and identity_key(live) == identity_key(profile) and not self.stop_event.is_set())

    def _details_local(self, profile, match_id):
        """Read only the selected account's post-game scoreboard, never a remote user's client."""
        def allowed():
            return (self._details_current(profile) and self.settings['mode']=='live' and not self.settings['paused']
                    and self.preparation.client.player_phase() in ('None','Lobby','EndOfGame'))
        client=self.preparation.client
        try:
            if not allowed():raise DetailsExtractionError('local_unavailable','Consulta local indisponível no estado atual.')
            prefix,number=match_id.split('_',1)
            if prefix!=profile['region'] or not re.fullmatch(r'[1-9][0-9]{0,18}',number):
                raise DetailsExtractionError('invalid_match','Plataforma da partida não corresponde ao cliente.')
            account=client.current_account();region=client.current_region()
            local_puuid=account.get('puuid') if isinstance(account,dict) else None
            name=account.get('gameName') or account.get('riotIdGameName') if isinstance(account,dict) else None
            tag=account.get('tagLine') or account.get('riotIdTagLine') if isinstance(account,dict) else None
            identity=_identity({'riotIdGameName':name,'riotIdTagLine':tag})
            account_id='#'.join(identity) if identity else None
            if (region!=profile['region'] or not isinstance(local_puuid,str) or not re.fullmatch(r'[A-Za-z0-9_-]{20,128}',local_puuid)
                    or not (local_puuid==profile.get('puuid') or account_id and account_id.casefold()==profile.get('riot_id','').casefold())):
                raise DetailsExtractionError('local_identity','Conta local diferente do perfil selecionado.')
            game=client.match_history_game(int(number))
            after=client.current_account()
            if not allowed() or not isinstance(after,dict) or after.get('puuid')!=local_puuid or client.current_region()!=region:
                raise DetailsExtractionError('local_identity','Conta local mudou durante a consulta.')
            return lcu_game_details(game,local_puuid,match_id,region,self.champion_assets.status().get('champions',[]))
        except LeagueClientError:
            raise DetailsExtractionError('local_unavailable','Cliente do LoL ou partida local indisponível.') from None

    def _lcu_capture_details(self, profile, games, local_puuid, region):
        """Persist only already supplied complete post-game data; no extra client requests."""
        captured=0
        for game in games:
            try:
                if not self._details_current(profile):break
                gid=game.get('gameId') if isinstance(game,dict) else None
                if type(gid) is not int or not isinstance(game.get('participants'),list) or len(game['participants'])!=10:continue
                mid=region+'_'+str(gid)
                existing=self.history_store.official_details(profile['id'],identity_key(profile),[mid]).get(mid)
                if has_scoreboard(existing) and len(existing['scoreboard']['participants'])==10:continue
                details=lcu_game_details(game,local_puuid,mid,region,self.champion_assets.status().get('champions',[]))
                if self._details_commit(profile,mid,identity_key(profile),details):captured+=1
            except (ValueError,KeyError,TypeError,sqlite3.Error,OSError):
                continue
        return captured

    def _details_commit(self, profile, match_id, key, details):
        with self.lock:
            if not self._details_current(profile): return False
            self.history_store.add_official_details(profile['id'], match_id, key, details)
            return True

    def _backfill_commit(self, profile, match_id, summary):
        with self.lock:
            if not self._details_current(profile): raise RiotAPIError('cancelled','Perfil alterado.')
            return self.history_store.add_official(profile['id'],match_id,summary)

    def detail_status(self, requested_ids=None):
        with self.lock:
            profile = self._details_profile()
            if not profile: return {'ok':True, 'profile_id':None, 'state':'unavailable', 'details':{}}
            try:
                rows = self.history_store.official_matches(profile['id'], strict=True)
            except (sqlite3.Error, OSError, ValueError, TypeError):
                return {'ok':True, 'profile_id':profile['id'], 'state':'unavailable', 'error':'storage', 'details':{}}
            known = {row['match_id'] for row in rows if isinstance(row.get('match_id'),str)}
            if requested_ids is not None:
                if len(requested_ids) > 7 or any(value not in known and not self.history_store.official_contains(profile['id'], value) for value in requested_ids):
                    raise ValueError('Seleção de partidas inválida.')
                ids = requested_ids
            else:
                ids = [row['match_id'] for row in rows[:7] if isinstance(row.get('match_id'),str)]
            result = self.match_details.status(profile, ids)
            if result.get('details'):
                try:
                    result['details'] = self.dashboard_history.scored_details(profile['id'], result['details'], rows)
                except (sqlite3.Error, OSError, ValueError, TypeError):
                    pass  # The saved placar remains available when score enrichment cannot read its context.
            return {'ok':True, 'profile_id':profile['id'], **result}

    def start_details(self, data):
        with self.lock:
            profile = self._details_profile()
            if not profile or data.get('profile_id') != profile['id']: raise ValueError('Selecione o perfil atual.')
            if self._official_sync['running']: return {'ok':True,'profile_id':profile['id'],'state':'busy'}
            return {'ok':True,'profile_id':profile['id'], **self.match_details.start(profile,data.get('match_ids'),data.get('full',False))}

    def match_timeline_status(self, query):
        required, subject = {'match_id', 'region'}, {'team', 'champion_id'}
        if (query.keys() not in (required, required | subject)
                or any(len(values) != 1 for values in query.values())):
            raise ValueError('Informe a partida e a região da linha do tempo.')
        match_id, region = (query[field][0] for field in ('match_id', 'region'))
        if (region not in PLATFORM_ROUTE or not re.fullmatch(r'[A-Z0-9]+_[0-9]{1,20}', match_id)
                or match_id.split('_', 1)[0] != region):
            raise ValueError('Partida ou região inválida.')
        perspective, puuid = None, None
        if subject <= query.keys():
            team, champion = query['team'][0], query['champion_id'][0]
            if team not in ('100', '200') or not re.fullmatch(r'[1-9][0-9]{0,6}', champion):
                raise ValueError('Jogador inválido para esta partida.')
            perspective = (int(team), int(champion))
        else:
            with self.lock:
                profile = self._details_profile()
            puuid = (profile or {}).get('puuid')

        timeline = self.match_details.timeline(match_id, region, self._timeline_item_names(),
                                               perspective=perspective, puuid=puuid)
        return {'ok': True, 'match_id': match_id, 'timeline': timeline}

    def _timeline_item_names(self):
        rules = self._build_rules()
        public = self.patch_catalog.catalog().get('items', {})
        return {**{str(identifier): name for identifier, name in ARAM_ITEM_NAMES.items()},
                **(self.complete_builds or {}).get('item_names', {}),
                **{identifier: item['name'] for identifier, item in rules['items'].items()},
                **{str(identifier): name for identifier, name in public.get('names', {}).items()}}

    def draft_advisor_status(self, lane):
        """Somente leitura local. Recomendações não passam pelo canal de escrita LCU."""
        with self.lock:
            queue = self.queue_status.status()
            accounts = self.player_profiles.accounts()
            profile = next((p for p in accounts['profiles'] if p['id']==accounts['selected_id']),None)
            if (self.settings['mode']!='live' or self.settings['paused'] or self.stop_event.is_set()
                    or not queue.get('fresh') or queue.get('phase')!='ChampSelect'
                    or queue.get('queue_id') not in RIFT_QUEUE_IDS
                    or not isinstance(queue.get('draft'),dict) or queue['draft'].get('mode')=='ARAM'):
                return {'ok':True,'available':False,'message':'Aguardando seleção do Summoner’s Rift.'}
            draft = queue['draft']
        if lane not in {'TOP','JUNGLE','MID','ADC','SUPPORT'}:
            raise ValueError('Escolha uma rota válida.')
        matches,details,history_message = [],{},''
        identifier = profile['id'] if profile else None
        local, local_name = getattr(self.queue_status.client,'_local_draft_identity', (None, None))
        own_riot_id = next((slot.get('riot_id') for slot in draft.get('allies', ()) if slot.get('self')), None)
        if profile and different_account(profile, local, own_riot_id or local_name):
            history_message = 'A conta selecionada no Perfil difere da conta no cliente. Exibindo referências do meta.'
        elif profile and identity_key(profile):
            cache_key = (identifier,identity_key(profile))
            try:
                with self._draft_history_lock:
                    cached = self._draft_history_cache.get(cache_key)
                    now = time.monotonic()
                    if cached is None or now-cached['at']>=30:
                        matches = self.history_store.official_matches(identifier,strict=True,all_rows=True)
                        with closing(self.history_store._connect(readonly=True)) as connection:
                            try:
                                rows = connection.execute('SELECT match_id,payload FROM official_match_details WHERE profile_id=? AND identity_key=?',cache_key)
                                for mid,payload in rows:
                                    document = json.loads(payload)
                                    board = document.get('scoreboard') if isinstance(document,dict) else None
                                    players = board.get('participants') if isinstance(board,dict) else None
                                    if isinstance(players,list) and len(players)<=10:
                                        details[mid] = {'scoreboard':{'participants':[{k:p.get(k) for k in ('champion_id','team','selected','role')} for p in players if isinstance(p,dict)]}}
                            except sqlite3.OperationalError as exc:
                                if 'no such table' not in str(exc).lower():
                                    raise
                        cached = {'at':now,'matches':matches,'details':details}
                        self._draft_history_cache = {cache_key:cached}
                    matches,details = cached['matches'],cached['details']
            except (sqlite3.Error,OSError,ValueError,TypeError):
                matches,details = [],{}
                history_message = 'Histórico local indisponível agora. Exibindo referências do meta.'
        else:
            history_message = 'Selecione sua conta no Perfil para calcular os Power Picks.'
        with self.lock:
            current = self.player_profiles.accounts()
            if current['selected_id'] != identifier or self.settings['mode']!='live' or self.settings['paused']:
                return {'ok':True,'available':False,'message':'Conta ou modo alterado; atualizando sugestões.'}
        result = self._rift_draft_advisor().recommend(matches,details,identifier,lane,draft)
        return {'ok':True,'available':True,**result,'history_message':history_message,
                'profile_name':profile.get('riot_id') if profile else None}

    def _warm_items_hub(self):
        if self.stop_event.wait(1):
            return
        try:
            self.items_hub_status()
        except (ItemsHubError, OSError, ValueError):
            pass

    def items_hub_status(self):
        with self.lock:
            profile_id = self.player_profiles.accounts()['selected_id']
            history = self.history

        def builds():
            rules = self._build_rules()
            rift = [clean for row in (self.complete_builds or {}).get('builds', [])
                    if (clean := clean_complete(row, rules)) is not None]
            return [*rift, *aram_main_editorial(rules), *self.offmeta_builds()]

        payload = self.items_hub.payload(profile_id, history, self.history_store, builds, ARAM_CHAMPIONS)
        with self.lock:
            if self.player_profiles.accounts()['selected_id'] == profile_id:
                return payload
        return {**payload, 'profile_id': None, 'items': [{**row, 'personal': None} for row in payload['items']]}

    def _refresh_search_friends(self):
        client = self.preparation.client
        region, ids = None, ()
        try:
            region = client.current_region()
            if region in MULTI_SEARCH_REGIONS:
                ids = tuple(client.friend_riot_ids())
        except (LeagueClientError, OSError):
            region = None
        finally:
            with self._search_friends_lock:
                self._search_friends_cache = (region, ids)
                self._search_friends_refresh_at = time.monotonic() + (45 if region else 12)

    def search_suggestions(self, query, region):
        if region not in MULTI_SEARCH_REGIONS or len(query) > 80 or not all(c.isprintable() for c in query):
            raise ValueError('Informe uma busca de até 80 caracteres e uma região válida.')
        needle = re.sub(r'\s*#\s*', '#', query.strip()).casefold()
        if len(needle) < 2:
            return {'suggestions': [], 'friends_pending': False}
        with self._search_friends_lock:
            if time.monotonic() >= self._search_friends_refresh_at and not self.stop_event.is_set():
                self._search_friends_refresh_at = float('inf')
                threading.Thread(target=self._refresh_search_friends, name='lcu-search-friends', daemon=True).start()
            friends_region, friends = self._search_friends_cache
            pending = self._search_friends_refresh_at == float('inf')
        accounts = self.player_profiles.accounts()
        profiles = sorted((profile for profile in accounts['profiles'] if profile['region'] == region),
                          key=lambda profile: profile['id'] != accounts['selected_id'])
        candidates = {}

        def add(value, source):
            name, _, tag = (part.strip() for part in value.partition('#'))
            if (not name or scout_label(name, 48) != name
                    or tag and not re.fullmatch(r'[^\W_]{1,16}', tag)):
                return
            if source == 'amigo' and not tag:
                return
            riot_id = f'{name}#{tag}' if tag else None
            key = (riot_id or name).casefold()
            if needle not in key:
                return
            candidates.setdefault(key, {'riot_id': riot_id, 'game_name': name, 'tag_line': tag,
                                        'region': region, 'source': source, 'label': f'{name} #{tag}' if tag else name})

        if friends_region == region:
            for riot_id in friends:
                add(riot_id, 'amigo')
        try:
            for profile in profiles[:5]:
                for name in self.history_store.recent_participant_names(profile['id'], identity_key(profile), region):
                    add(name, 'histórico')
        except (sqlite3.Error, OSError):
            pass
        tagged_names = {row['game_name'].casefold() for row in candidates.values() if row['riot_id']}
        ordered = sorted(candidates.items(), key=lambda item: (item[1]['riot_id'] is None, not item[0].startswith(needle)))
        return {'suggestions': [row for _, row in ordered
                                if row['riot_id'] or row['game_name'].casefold() not in tagged_names][:6],
                'friends_pending': pending}

    def patch_champion_status(self):
        detected = self._meta_current_patch() if getattr(self, 'patch_catalog', None) else None
        cache = getattr(self, 'rift_meta', None)
        return {'ok': True, **rift_champion_changes(detected),
                'build_changes': cache.recent_build_changes() if cache else []}

    def patch_notes_status(self):
        with self.lock:
            profile_id = self.player_profiles.accounts()['selected_id']
            local = [row for row in self.history if row.get('profile_id') == profile_id]
            catalog = (self.offline_builds or {}).get('champions', [])
        history_available = True
        matches = local
        if profile_id:
            try:
                matches = self.history_store.official_matches(profile_id, strict=True, all_rows=True) + local
            except (sqlite3.Error, OSError, ValueError, TypeError):
                history_available = False
            with self.lock:
                if self.player_profiles.accounts()['selected_id'] != profile_id:
                    matches = []
                    history_available = False
        aliases = {champion_key(name): cid for cid, name in ARAM_CHAMPIONS.items()}
        aliases.update({champion_key(row[field]): row['id'] for row in catalog
                        for field in ('name', 'key') if row.get(field)})
        patch_catalog = getattr(self, 'patch_catalog', None)
        catalog_status = patch_catalog.status() if patch_catalog else {}
        schedule = patch_schedule(catalog_status.get('latest_patch') or catalog_status.get('local_patch'))
        return {'ok': True, **patch_notes(), 'history_available': history_available,
                'schedule': schedule, 'news': {**patch_news(schedule), 'videos': youtube_videos(),
                                               'riot_articles': riot_articles()},
                'most_played': patch_most_played(matches, ARAM_CHAMPIONS, aliases, champion_key)}

    def official_status(self):
        with self.lock:
            accounts = self.player_profiles.accounts()
            identifier = accounts['selected_id']
            if not identifier:
                return {'ok': True, 'profile_id': None, 'matches': [], 'sync': dict(self._official_sync), 'stored': None,
                        'lcu_sync': self.lcu_history.status()}
            stored = self.history_store.official_sync_status(identifier)
            sync = dict(self._official_sync)
            if stored and stored.get('last_error') and sync['message'] == 'Sincronização não iniciada.':
                sync['message'] = 'Última sincronização interrompida: ' + self._official_error_message(stored['last_error'])
            try:
                matches = self.history_store.official_matches(identifier, strict=True, all_rows=True)
                profile = next((p for p in accounts['profiles'] if p['id'] == identifier), None)
                region = profile.get('region') if profile else None
                for row in matches:
                    row['season'] = season_for(row.get('created_at'), region)
                    if row.get('queue_id') == V5_QUEUE_ID:
                        row['game_mode'] = 'RIFT'
                history_available = True
            except (sqlite3.Error, OSError, ValueError, TypeError):
                matches, history_available = [], False
            teammates, teammates_available = {}, False
            try:
                profile = next((p for p in accounts['profiles'] if p['id'] == identifier), None)
                key = identity_key(profile)
                if key and hasattr(self.history_store, 'cached_teammates'):
                    teammates = self.history_store.cached_teammates(identifier, key)
                    teammates_available = isinstance(teammates, dict)
                    if not teammates_available: teammates = {}
            except (sqlite3.Error, OSError, ValueError, TypeError):
                pass
            return {'ok': True, 'profile_id': identifier, 'matches': matches,
                    'cached_teammates': teammates, 'cached_teammates_available': teammates_available,
                    'history_available': history_available, 'sync': sync, 'stored': stored, 'lcu_sync': self.lcu_history.status()}

    def backfill_status(self):
        with self.lock:
            profile = self._details_profile()
        if not profile: return {'ok':True,'profile_id':None,'state':'unavailable'}
        status = self.history_backfill.status(profile)
        status.pop('anchor',None); status.pop('offset',None)
        return {'ok':True,'profile_id':profile['id'],**status,**self.history_store.official_coverage(profile['id'])}

    def dashboard_history_status(self):
        with self.lock: profile=self._details_profile()
        if not profile: return {'ok':True,'profile_id':None}
        result=self.dashboard_history.get(profile['id'])
        if not self._details_current(profile): return {'ok':True,'profile_id':None}
        return {'ok':True,'profile_id':profile['id'],**result}

    def dashboard_evolution_status(self,queue,period):
        with self.lock:profile=self._details_profile()
        if not profile:return {'ok':True,'profile_id':None}
        result=self.dashboard_history.evolution(profile['id'],queue,period)
        if not self._details_current(profile):return {'ok':True,'profile_id':None}
        return {'ok':True,'profile_id':profile['id'],**result}

    def personal_insights_status(self, queue='ranked', champion_id=None):
        if queue not in PERSONAL_INSIGHT_QUEUES:
            raise ValueError('Filtro inválido.')
        with self.lock:
            profile = self._details_profile()
        if not profile:
            return {'ok': True, 'profile_id': None}
        result = self.dashboard_history.personal_insights(profile['id'], queue, champion_id, identity_key=identity_key(profile) or '')
        if not self._details_current(profile):
            return {'ok': True, 'profile_id': None}
        return {'ok': True, 'profile_id': profile['id'], **result}

    def dashboard_performance_status(self, queue, year):
        if queue not in DASHBOARD_ANALYSIS_QUEUES or not re.fullmatch(r'all|[0-9]{4}', year):
            raise ValueError('Filtro inválido.')
        with self.lock:
            profile = self._details_profile()
        if not profile:
            return {'ok': True, 'profile_id': None}
        key = identity_key(profile)
        cached = self.ranked_cache.read(key) if queue in ('all', 'ranked') or queue in RANKED_QUEUE_TYPES else None
        entries = cached.get('entries', {}) if cached else {}
        rank_queue = None
        if queue == 'ranked':
            ranks = ((category, entries[rank_type]) for category, rank_type in RANKED_QUEUE_TYPES.items() if rank_type in entries)
            rank_queue, rank = max(ranks, key=lambda entry: rank_order_key(entry[1]), default=(None, None))
        elif queue == 'all':
            rank = next((entries[value] for value in RANKED_QUEUE_TYPES.values() if value in entries), None)
        else:
            rank = entries.get(RANKED_QUEUE_TYPES.get(queue))
        summary = self.dashboard_history.performance(profile['id'], key, queue, year, rank)
        if not self._details_current(profile):
            return {'ok': True, 'profile_id': None}
        if queue == 'ranked':
            summary['rank_reference'] = {'queue': rank_queue, **{field: rank[field] for field in ('tier', 'division', 'lp')}} if rank else None
        return {'ok': True, 'profile_id': profile['id'], **summary}

    def dashboard_explorer_status(self,queue,sample,start,end):
        with self.lock:profile=self._details_profile()
        if not profile:return {'ok':True,'profile_id':None}
        result=self.dashboard_history.explore(profile['id'],queue,sample,start,end)
        if not self._details_current(profile):return {'ok':True,'profile_id':None}
        return {'ok':True,'profile_id':profile['id'],**result}

    def backfill_action(self, data):
        with self.lock:
            profile=self._details_profile()
            if not profile or data.get('profile_id') != profile['id']: raise ValueError('Selecione o perfil atual.')
            action=data.get('action')
            if action == 'start': result=self.history_backfill.start(profile)
            elif action == 'pause': result=self.history_backfill.pause(profile)
            else: raise ValueError('Ação inválida.')
        return {'ok':True,'profile_id':profile['id'],**result}

    def official_sync_progress(self):
        """Lightweight memory snapshot: no LCU, match payloads or Riot requests."""
        with self.lock:
            profile = self._details_profile()
            identifier = profile['id'] if profile else None
            sync = dict(self._official_sync) if identifier and self._official_sync.get('profile_id') == identifier else {'running':False, 'state':'idle'}
            return {'ok':True, 'profile_id':identifier, 'sync':sync}

    def cancel_official_sync(self, data):
        with self.lock:
            profile = self._details_profile()
            if not profile or data.get('profile_id') != profile['id'] or self._official_sync.get('profile_id') != profile['id']:
                raise ValueError('Selecione a conta da sincronização para cancelar.')
            if self._official_sync['running']:
                self._official_sync_cancel.set()
                self._official_sync.update(phase='cancelling', message='Cancelando a sincronização; preservando partidas já salvas.')
            return self.official_sync_progress()

    def start_official_sync(self, data):
        with self.lock:
            accounts = self.player_profiles.accounts()
            identifier = accounts['selected_id']
            profile = next((p for p in accounts['profiles'] if p['id'] == identifier), None)
            if profile is None or data.get('profile_id') != identifier: raise ValueError('Selecione a conta que deseja sincronizar.')
            if self._official_sync['running']: raise ValueError('Uma sincronização já está em andamento.')
            if not self.riot_api.status()['configured']: raise ValueError('Configure a chave Riot API no aplicativo antes de sincronizar.')
            self._official_sync_cancel.clear()
            self._official_sync = {'running': True, 'profile_id': identifier, 'message': 'Consultando partidas disponíveis.', 'diagnostic': None,
                                   'processed': 0, 'total': 0, 'examined': 0, 'pages': 0, 'current_year': None, 'current_date': None,
                                   'stored_count': None, 'state': 'running', 'waiting': False,
                                   'current_page':0, 'page_total':0, 'page_processed':0, 'phase':'identity'}
            threading.Thread(target=self._run_official_sync, args=(copy.deepcopy(profile),), daemon=True,
                             name='riot-history-sync').start()
            return {'ok': True, 'sync': dict(self._official_sync)}

    def legacy_sources(self):
        return {'ok': True, 'sources': self.legacy_import.available_sources()}

    def legacy_preview(self, data):
        with self.lock:
            return {'ok': True, **self.legacy_import.preview(data.get('source_id'), self.history)}

    def legacy_import_confirmed(self, data):
        if data.get('confirm') is not True:
            raise ValueError('Confirme a importação após conferir a prévia.')
        with self.lock:
            if self._official_sync['running']: raise ValueError('Aguarde a sincronização atual terminar.')
            link = data.get('link_profile_id')
            puuid = None
            if link is not None:
                accounts = self.player_profiles.accounts()
                if link != accounts['selected_id']: raise ValueError('Selecione a conta de destino antes de vincular registros.')
                profile = next((p for p in accounts['profiles'] if p['id'] == link), None)
                if profile is None: raise ValueError('Perfil de destino indisponível.')
                puuid = profile.get('puuid')
            report = self.legacy_import.import_rows(data.get('source_id'), data.get('source_sha256'),
                                                    self.history, link, puuid)
            if report['imported']:
                self.history = self.history_store.load()
                self.latest_summary = self.history[0] if self.history else None
            return {'ok': True, 'total': report['total'], 'imported': report['imported'],
                    'duplicates': report['duplicates'], 'conflicts': report['conflicts'],
                    'backup_created': bool(report['backup'])}

    def _official_call(self, profile, operation, *args, **kwargs):
        cancelled = getattr(self, '_official_sync_cancel', self.stop_event)
        for retry in range(4):
            if cancelled.is_set() or not self._details_current(profile):
                raise RiotAPIError('cancelled', 'Perfil alterado ou consulta interrompida.')
            try:
                result = operation(*args, **kwargs)
                if cancelled.is_set() or not self._details_current(profile):
                    raise RiotAPIError('cancelled', 'Consulta interrompida.')
                return result
            except RiotAPIError as exc:
                if exc.category != 'rate_limit' or retry == 3:
                    raise
                delay = max(1, exc.retry_after or 1)
                with self.lock:
                    self._official_sync['message'] = 'Aguardando o limite da Riot para continuar.'
                    self._official_sync['waiting'] = True
                if cancelled.wait(delay):
                    raise RiotAPIError('cancelled', 'Sincronização interrompida.')
                with self.lock: self._official_sync['waiting'] = False

    def _run_official_sync(self, profile):
        identifier = profile['id']
        attempt = utc_now()
        added = 0
        error = None
        error_detail = None
        known = {}
        try:
            profile, _ = self._refresh_official_profile(profile, retry=True)
            puuid = profile['puuid']
            known = {row['match_id']: row for row in self.history_store.official_matches(identifier, strict=True, all_rows=True)}
            with self.lock: self._official_sync['stored_count'] = len(known)
            seen, start, identity_retried, repeated_pages = set(), 0, False, 0
            while True:
                with self.lock:
                    self._official_sync.update(current_page=start // 20 + 1, page_total=0, page_processed=0,
                                               phase='paging', message='Baixando partidas...')
                try:
                    ids = self._official_call(profile, self.riot_api.match_ids, puuid, profile['region'],
                                              start=start, count=20, cancel=self._official_sync_cancel)
                except RiotAPIError as exc:
                    if not identity_retried and exc.http_status == 400 and 'decrypt' in str(exc).casefold():
                        identity_retried = True
                        profile, _ = self._refresh_official_profile(profile, retry=True)
                        puuid = profile['puuid']
                        continue
                    raise
                if not ids: break
                fresh = [mid for mid in dict.fromkeys(ids) if mid not in seen]
                with self.lock:
                    self._official_sync['pages'] = self._official_sync.get('pages', 0) + 1
                    self._official_sync['total'] += len(fresh)
                    self._official_sync.update(page_total=len(fresh), phase='downloading')
                if not fresh:
                    repeated_pages += 1
                    if repeated_pages >= 3: raise RiotAPIError('pagination_stalled', 'A Riot repetiu páginas sem novos identificadores.')
                    start += 20
                    continue
                repeated_pages = 0
                seen.update(fresh)
                for match_id in fresh:
                    if not self._details_current(profile): raise RiotAPIError('cancelled', 'Perfil alterado durante a sincronização.')
                    summary = known.get(match_id, {})
                    complete = summary.get('official_schema') == 2
                    if not complete:
                        detail = self._official_call(profile, self.riot_api.match, match_id, profile['region'], self._official_sync_cancel)
                        summary = self._official_summary(detail, puuid, identifier)
                    with self.lock:
                        if self._official_sync_cancel.is_set() or not self._details_current(profile): raise RiotAPIError('cancelled', 'Perfil alterado antes de salvar.')
                        if not complete:
                            if self.history_store.add_official(identifier, match_id, summary): added += 1
                            else: self.history_store.merge_local_details(identifier, match_id, summary)
                            self._official_sync['processed'] += 1
                        known[match_id] = summary
                        self._official_sync['examined'] = self._official_sync.get('examined', 0) + 1
                        self._official_sync['page_processed'] += 1
                        date = summary.get('created_at')
                        self._official_sync['current_year'] = int(date[:4]) if isinstance(date, str) and date[:4].isdigit() else None
                        self._official_sync['current_date'] = date
                        self._official_sync['stored_count'] = len(known)
                        self._official_sync['message'] = 'Baixando partidas...'
                start += 20
        except (RiotAPIError, ValueError, TypeError, KeyError, OSError, sqlite3.Error) as exc:
            error = exc.category if isinstance(exc, RiotAPIError) else 'invalid_response'
            error_detail = self._record_riot_error(exc, 'history-sync')
        finally:
            try: self.history_store.set_official_sync_status(identifier, attempt, utc_now() if error is None else None, error, added)
            except (OSError, ValueError, sqlite3.Error): error = 'storage'
            with self.lock:
                self._official_sync.update(running=False, waiting=False, phase='finished',
                    state='complete' if error is None else 'cancelled' if error == 'cancelled' else 'interrupted', diagnostic=error_detail,
                    message=(f'Sincronização concluída: {len(known)} partidas armazenadas localmente.' if error is None else
                             self._riot_failure_text(error_detail) if error_detail and error_detail.get('url') else
                             'Sincronização interrompida: ' + self._official_error_message(error)))

    def preview_overlay(self, data):
        if data.get('studio') is True:
            return self._preview_studio_overlay(data)
        if data.get('unified') is True:
            layout = data.get('layout')
            return self._preview_studio_overlay({
                **data, 'preset': 'complete', **({'layouts': {'purchase': layout}} if layout is not None else {}),
            })
        alerts = validate_component(data.get('alerts'))
        purchase = validate_component(data.get('purchase'))
        if not alerts['visible'] and not purchase['visible']:
            raise ValueError('Mostre ao menos um painel na prévia antes de testar no monitor.')
        monitor = data.get('monitor')
        if monitor not in ('primary', 'active', 'secondary'):
            raise ValueError('Escolha um monitor válido para a prévia.')
        appearance = {}
        for key in ('transparency', 'purchase_transparency'):
            if key in data:
                value = data[key]
                if type(value) is not int or not 0 <= value <= 80:
                    raise ValueError('Transparência da prévia deve ser de 0 a 80%.')
                appearance[key] = value
        duration = data.get('duration_seconds', max(6, self.settings['overlay_duration']))
        if type(duration) is not int or not 2 <= duration <= 8:
            raise ValueError('A prévia aceita duração de 2 a 8 segundos.')
        with self.lock:
            if self.no_overlay or os.name != 'nt':
                return {'ok': False, 'message': self._overlay_status()['message']}
            if self._has_current_live_match(include_paused=True):
                return {'ok': False, 'message': 'Teste o layout fora da partida para não cobrir o jogo.'}
            service = self._ensure_overlay()
            ready = service.wait_until_ready(timeout=3)
            receipt = service.begin_preview()
            sent_alerts = ready and alerts['visible'] and service.notify(
                'Aviso de teste · Dragão em ~45s',
                f"Prévia por {duration} segundos, sem áudio nem receber foco.",
                kind='test', layout=alerts, monitor=monitor,
                duration_seconds=duration, preview=True,
                **({'transparency': appearance['transparency']} if 'transparency' in appearance else {}))
            sent_purchase = ready and purchase['visible'] and service.preview_purchase(purchase, monitor,
                after_seconds=duration if alerts['visible'] else 0,
                **({'transparency': appearance['purchase_transparency']} if 'purchase_transparency' in appearance else {}))
            accepted = (not alerts['visible'] or sent_alerts) and (not purchase['visible'] or sent_purchase)
            success = bool(ready and accepted and service.wait_for_preview(receipt, timeout=3))
            status = service.status()
            error = '' if success else status.get('last_error') or (
                'Não foi possível enviar todos os painéis da prévia.' if ready and not accepted
                else status.get('message') or 'Não foi possível exibir a prévia.')
            return {'ok': success, 'last_error': error,
                    'message': 'Prévia enviada ao monitor escolhido.' if success else error}

    def _preview_studio_overlay(self, data):
        monitor = data.get('monitor', self.settings['overlay_monitor'])
        mode = data.get('mode', 'RIFT')
        if monitor not in ('primary', 'active', 'secondary') or mode not in ('RIFT', 'ARAM'):
            raise ValueError('Escolha um monitor e um modo válidos para a prévia.')
        preset = data.get('preset', self.settings['overlay_preset'])
        if not isinstance(preset, str) or preset not in PRESET_PANELS:
            raise ValueError('Modo do Estúdio de overlays inválido.')
        layouts = validate_layouts({mode: data.get('layouts', self.settings['overlay_layouts'][mode])})[mode]
        transparency = data.get('transparency', self.settings['purchase_overlay_transparency'])
        notice_alpha = data.get('alerts_transparency', self.settings['overlay_transparency'])
        duration = data.get('duration_seconds', self.settings['overlay_duration'])
        if (any(type(value) is not int or not 0 <= value <= 80 for value in (transparency, notice_alpha))
                or type(duration) is not int or not 2 <= duration <= 8):
            raise ValueError('A prévia aceita duração de 2 a 8 segundos e transparência de 0 a 80%.')
        names = {'purchase', 'objectives', 'farm'}
        modules = data.get('modules', dict.fromkeys(names, True))
        if not isinstance(modules, dict) or set(modules) - names or any(type(on) is not bool for on in modules.values()):
            raise ValueError('Seleção inválida de módulos para a prévia.')
        show_alerts = data.get('show_alerts', False)
        if type(show_alerts) is not bool:
            raise ValueError('Seleção inválida de avisos para a prévia.')
        show_alerts = show_alerts and layouts['alerts']['visible']
        show_purchase = modules.get('purchase', False)
        show_objectives = mode == 'RIFT' and modules.get('objectives', False)
        show_farm = mode == 'RIFT' and modules.get('farm', False)
        with self.lock:
            if self.no_overlay or os.name != 'nt':
                return {'ok': False, 'message': self._overlay_status()['message']}
            if self._has_current_live_match(include_paused=True):
                return {'ok': False, 'message': 'Teste o layout fora da partida para não cobrir o jogo.'}
            clock = 580
            sample = {'state': 'prévia', 'time': clock, 'objectives': [], 'farm': None, 'purchase': None}
            if show_purchase:
                sample['purchase'] = {
                    'gold': 1250, 'name': 'Cutelo Negro', 'missing_gold': 1750,
                    'items': [{'item_id': i, 'cost': cost, 'owned': False, 'affordable': cost <= 1250,
                               'icon_ref': self.item_assets.file_ref(i)}
                              for i, cost in ((1036, 350), (1028, 400), (3071, 3000))]}
            if show_objectives:
                sample['objectives'] = objective_timers(clock, [{'kind': 'DragonKill', 'time': 330, 'team': 'ORDER'}])
            if show_farm:
                sample['farm'] = farm_pace({'role': 'TOP', 'cs_per_min': 6.4, 'level': 9,
                                            'kills': 3, 'deaths': 2, 'assists': 5}, clock)
            panels = self._overlay_panels(sample, preset, layouts)
            if not (show_alerts or panels):
                raise ValueError('Ative um painel para usar a prévia neste modo.')
            service = self._ensure_overlay()
            if not service.wait_until_ready(timeout=3):
                return {'ok': False, 'message': service.status()['message']}
            receipt = service.begin_preview()
            sent_alerts = not show_alerts or service.notify(
                'Aviso de teste · Objetivo em breve', 'Amostra do Coach para conferir a posição.',
                kind='test', layout=layouts['alerts'], monitor=monitor, duration_seconds=duration,
                preview=True, transparency=notice_alpha, preview_mode=mode)
            sent_panels = not panels or service.show_panels(
                panels, layouts, mode=mode, monitor=monitor, transparency=transparency, preview_seconds=duration)
            ok = sent_alerts and sent_panels and service.wait_for_preview(receipt, timeout=3)
            return {'ok': ok, 'message': (f'Prévia enviada ao monitor por {duration} segundos.'
                                         if ok else service.status().get('last_error') or 'Não foi possível exibir a prévia.')}

    def action(self, name):
        with self.lock:
            if name == 'show_comparison':
                if not self.settings['overlay_master_enabled']:
                    return {'ok': False, 'message': 'Ative “Overlay no jogo” nas configurações para exibir a comparação.'}
                if (not self.snapshot or self.connection not in {'connected', 'demo'}
                        or self.current_complete or self.last_good_at is None
                        or time.monotonic() - self.last_good_at > 5):
                    return {'ok': False, 'message': 'Aguarde dados atuais de uma partida em andamento.'}
                matchup = self.snapshot.get('lane_opponent') or {}
                body = comparison_brief(matchup)
                if not body:
                    return {'ok': False, 'message': matchup.get('reason') or 'Comparação indisponível com os dados atuais.'}
                service = self._ensure_overlay()
                title = 'Comparação de função'
                if self.settings['mode'] == 'demo':
                    title = 'Demonstração · ' + title
                success = service.wait_until_ready(timeout=3) and service.notify(title, body, kind='milestones')
                return {'ok': bool(success), 'message': (
                    'Comparação enviada à sobreposição. Confirme a exibição no seu monitor.'
                    if success else service.status()['message'])}
            if name == 'test_overlay':
                if self.no_overlay or os.name != 'nt':
                    return {'ok': False, 'message': self._overlay_status()['message']}
                if self._has_current_live_match():
                    return {'ok': False, 'message': (
                        'O cartão de teste fica disponível fora da partida para não cobrir o jogo. '
                        'O painel de itens pode continuar sendo usado durante uma partida compatível.')}
                mode = 'ARAM' if (self.snapshot or {}).get('game_mode') in ('ARAM', 'KIWI') else 'RIFT'
                return self.preview_overlay({
                    **{key: dict(self.settings['overlay_layouts'][mode][key]) for key in ('alerts', 'purchase')},
                    'monitor': self.settings['overlay_monitor']})
            if name == 'test_notification':
                success = self.notifications.notify(
                    'Setup Coach · Teste',
                    'Os avisos podem aparecer aqui, sem voz. Este é apenas um teste.',
                    kind='info')
                return {'ok': success, 'message': (
                    'Teste de notificação solicitado. Se não aparecer, confira as notificações do Windows e o modo Não perturbe.'
                    if success else self.notifications.status()['message'])}
            if name == 'test_voice':
                success = self.speech.say('Oi, Rafael! O Setup Coach está pronto. Este teste usa a voz instalada no teu Windows.', self.settings)
                return {'ok': success, 'message': 'Teste de voz enviado.' if success else self.speech.status()['message']}
            if name == 'reset_demo':
                if self.settings['mode'] != 'demo':
                    raise ValueError('Mude para demonstração antes de reiniciar os dados fictícios.')
                self.demo.reset()
                self.engine.reset()
                self._reset_ingame_ai()
                self.snapshot = None
                self.alerts = []
                self.demo_summary = None
                self.current_complete = False
                self.last_good_at = None
                self.last_identity = None
                self.generation += 1
                self._cancel_outputs()
                return {'ok': True, 'message': 'Demonstração reiniciada.'}
            if name == 'finish_session':
                if not self.snapshot:
                    raise ValueError('Ainda não há uma sessão para resumir.')
                self._archive_partial()
                return {'ok': True, 'message': 'Resumo salvo. Um registro sem evento de fim é identificado como parcial.'}
            if name == 'shutdown':
                self._archive_partial()
                self.stop_event.set()
                self._cancel_outputs()
                if self.shutdown_callback:
                    threading.Timer(0.2, self.shutdown_callback).start()
                return {'ok': True, 'message': 'Setup Coach encerrado. Você pode fechar esta aba.'}
        raise ValueError('Ação desconhecida.')

    def export(self):
        with self.lock:
            return copy.deepcopy({'app': 'Setup Coach', 'version': VERSION, 'exported_at': utc_now(),
                                  'history': self.history, 'latest_summary': self.latest_summary,
                                  'demo_summary': self.demo_summary})

    def _ai_sync_blocked(self):
        return self.stop_event.is_set() or self._meta_in_real_match()

    def _refresh_patch_assets(self):
        self.champion_assets.refresh_catalog()
        self.ai_knowledge.schedule_sync(self._ai_sync_blocked)

    def _reset_ingame_ai(self):
        self._ai_ingame_session_id = self.engine.session_id
        self._ai_ingame_auto_count = 0
        self._ai_ingame_last_auto_at = time.monotonic()
        self._ai_ingame_auto_seen = set()
        self._ai_ingame_last_error = ''
        self._ai_ingame_last_elapsed = None

    def _ingame_ai_active(self):
        return (not self.stop_event.is_set() and not self.settings['paused'] and not self.current_complete
                and self.snapshot is not None and self.connection in ('connected', 'demo')
                and self.last_good_at is not None and 0 <= time.monotonic() - self.last_good_at <= 5)

    def _remember_ingame_ai_status(self, snapshot):
        # Only cache data already fetched outside the game-state lock.
        with self.lock:
            self._ai_ingame_status_cache = {key: copy.deepcopy(snapshot.get(key)) for key in
                                           ('online', 'enabled', 'available', 'quota', 'model', 'provider')}
            self._ai_ingame_status_at = time.monotonic()

    def _remember_ingame_ai_quota(self, quota, unavailable=False):
        if not isinstance(quota, dict) or quota.get('tier') not in ('normal', 'vip', 'admin'):
            return
        with self.lock:
            self._ai_ingame_status_cache['quota'] = copy.deepcopy(quota)
            if unavailable or quota.get('remaining_today') == 0:
                self._ai_ingame_status_cache['available'] = False

    def _ingame_ai_state(self):
        quota = self._ai_ingame_status_cache.get('quota') or {}
        tier = quota.get('tier')
        remaining = max(0, self._ai_ingame_cooldown_until - time.monotonic())
        return {key.removeprefix('ai_ingame_'): self.settings[key] for key in AI_INGAME_FIELDS} | {
            'tier': tier, 'eligible': tier in AI_INGAME_TIERS,
            'available': self._ai_ingame_status_cache.get('available') is True,
            'cloud_online': self._ai_ingame_status_cache.get('online'), 'cloud_enabled': self._ai_ingame_status_cache.get('enabled'),
            'model': self._ai_ingame_status_cache.get('model'), 'provider': self._ai_ingame_status_cache.get('provider'),
            'active': self._ingame_ai_active(), 'busy': self._ai_ingame_busy,
            'session_id': self._ai_ingame_session_id,
            'started_at': self._ai_ingame_started_at, 'cooldown_until': time.time() + remaining if remaining else 0,
            'auto_count': self._ai_ingame_auto_count, 'last_error': self._ai_ingame_last_error,
            'last_elapsed_seconds': self._ai_ingame_last_elapsed, 'quota': quota or None,
        }

    def _maybe_refresh_ingame_ai_status(self, now):
        if (not self.settings['ai_ingame_enabled'] or self._ai_ingame_busy or self._ai_ingame_status_pending
                or self.analysis_lock.locked() or now - self._ai_ingame_status_at < 45):
            return
        self._ai_ingame_status_pending = True

        def refresh():
            try:
                try:
                    snapshot = self.ai_client.status()
                except SomonAIError as exc:
                    snapshot = {'online': False, 'enabled': None, 'available': False, 'quota': exc.quota}
                except Exception:
                    snapshot = {'online': False, 'enabled': None, 'available': False, 'quota': None}
                self._remember_ingame_ai_status(snapshot)
            finally:
                with self.lock:
                    self._ai_ingame_status_pending = False

        try:
            threading.Thread(target=refresh, daemon=True, name='somon-ingame-ai-status').start()
        except RuntimeError:
            self._ai_ingame_status_pending = False
            self._ai_ingame_status_at = time.monotonic()

    def _ingame_ai_payload(self, snapshot, *, automatic=False):
        mode = purchase_mode(snapshot)
        if mode is None:
            raise ValueError('As dicas da IA estão disponíveis no Rift e no ARAM.')
        player = snapshot['player']

        def count(value, low, high):
            if type(value) not in (int, float) or not math.isfinite(value) or not low <= value <= high:
                raise ValueError('Aguardando números completos da partida para pedir a dica.')
            return int(value)

        game_time = count(snapshot.get('game_time'), 0, 14_400)
        gold = count(player.get('gold_exact', player.get('gold')), 0, 1_000_000)
        level = count(player.get('level'), 1, 30)
        kda = {key: count(player.get(key), 0, 1000) for key in ('kills', 'deaths', 'assists')}
        cs = count(player.get('cs'), 0, 1_000_000)
        guide = self.purchase_guide.status(snapshot, mode=self.settings['mode'])
        target = guide.get('target') or {}
        timers = (snapshot.get('overlay_hud') or {}).get('objectives') or []
        objectives = [{'type': row['id'], 'state': 'spawning' if row['remaining'] > 0 else 'unknown',
                       'seconds_until': int(row['remaining'])} for row in timers
                      if row.get('id') in {'dragon', 'baron', 'herald', 'grubs', 'tower'}
                      and type(row.get('remaining')) is int and 0 <= row['remaining'] <= 14_400][:8]
        # Spawn times are the existing estimated timers, never claims about visible enemies.
        near = sorted((row for row in timers if type(row.get('remaining')) is int
                       and 0 < row['remaining'] <= (45 if automatic else 60)), key=lambda row: row['remaining'])
        candidates = [('objective_soon', ('objective', row['id'], row.get('spawn_at'))) for row in near]
        if target.get('affordable') or (not automatic and guide.get('affordable')):
            candidates.append(('item_affordable', ('item', target.get('id'))))
        health = player.get('health_pct')
        if (not automatic and player.get('is_dead') is False and type(health) in (int, float)
                and 0 < health < 35):
            candidates.append(('low_health', ('health',)))
        if level in (6, 11, 16):
            candidates.append(('power_spike', ('level', level)))
        if gold >= (1600 if automatic else 1300):
            candidates.append(('recall_window', ('recall',)))
        if automatic:
            choice = next(((trigger, marker) for trigger, marker in candidates
                           if marker not in self._ai_ingame_auto_seen), None)
            if choice is None:
                return None
        else:
            choice = candidates[0] if candidates else (
                'lane_pressure' if mode == 'RIFT' and game_time >= 60 and player.get('role') != 'SUPPORT' else 'level_up', None)
        trigger, marker = choice

        catalog = self.patch_catalog.catalog()
        champions = [*({'name': name} for name in ARAM_CHAMPIONS.values()),
                     *(self.offline_builds or {}).get('champions', []), *catalog.get('champions', [])]
        champion_names = {coach_champion_key(alias): row['name'] for row in champions
                          for alias in (row.get('name'), row.get('key')) if alias and row.get('name')}
        champion = champion_names.get(coach_champion_key(player.get('champion')))
        if not champion:
            raise ValueError('Campeão da leitura ainda indisponível no catálogo local.')
        enemies = [name for row in snapshot.get('enemies', [])[:5]
                   if (name := champion_names.get(coach_champion_key(row.get('champion'))))]
        role = {'TOP': 'top', 'JUNGLE': 'jungle', 'MID': 'mid', 'MIDDLE': 'mid', 'ADC': 'adc',
                'BOTTOM': 'adc', 'SUPPORT': 'support', 'UTILITY': 'support'}.get(player.get('role'), 'unknown')
        slots = [row for row in player.get('items', []) if type(row.get('id')) is int and 1 <= row['id'] <= 1_000_000]
        items = [row['id'] for row in slots[:7]]
        names = self._timeline_item_names()
        item_names = [name for item in items if (name := compact_knowledge_text(names.get(str(item)), 64))]
        next_item = compact_knowledge_text(names.get(str(target.get('id'))) or target.get('name'), 64) or None
        return {'champion': champion, 'role': 'aram' if mode == 'ARAM' else role, 'mode': mode.lower(),
                'game_time_seconds': game_time, 'gold': gold, 'level': level, 'kda': kda, 'cs': cs,
                'items': items, 'item_names': item_names, 'next_item': next_item,
                'enemies': enemies, 'objectives': objectives, 'event_trigger': trigger}, marker

    def _reserve_ingame_ai(self):
        if self._ai_ingame_busy or not self._ai_ingame_lock.acquire(blocking=False):
            raise SomonAIError(429, 'Já existe uma dica da IA em andamento.', retry_after_seconds=2)
        if not self.analysis_lock.acquire(blocking=False):
            self._ai_ingame_lock.release()
            raise SomonAIError(429, 'Já existe outra consulta do Coach IA em andamento.', retry_after_seconds=5)
        self._ai_ingame_busy = True
        self._ai_ingame_started_at = time.time()
        self._ai_ingame_last_error = ''

    def _finish_ingame_ai(self):
        self._ai_ingame_busy = False
        self._ai_ingame_started_at = None
        self.analysis_lock.release()
        self._ai_ingame_lock.release()

    def _maybe_schedule_ingame_ai_tip(self, now):
        settings = self.settings
        if (settings['mode'] != 'live' or not settings['ai_ingame_enabled']
                or settings['ai_ingame_mode'] != 'auto' or not self._ingame_ai_active()):
            return
        gold = self.snapshot.get('player', {}).get('gold')
        if type(gold) in (int, float) and gold < 1600:
            self._ai_ingame_auto_seen.discard(('recall',))
        quota = self._ai_ingame_status_cache.get('quota') or {}
        if (quota.get('tier') not in AI_INGAME_TIERS or not self._ai_ingame_status_cache.get('available')
                or (quota.get('remaining_today') or 0) <= 0 or self._ai_ingame_busy or self.analysis_lock.locked()
                or now < self._ai_ingame_cooldown_until or now - self._ai_ingame_status_at >= 45
                or self._ai_ingame_auto_count >= settings['ai_ingame_max_per_match']
                or now - self._ai_ingame_last_auto_at < settings['ai_ingame_interval_seconds']):
            return
        try:
            prepared = self._ingame_ai_payload(self.snapshot, automatic=True)
            if prepared is None:
                return
            payload, marker = prepared
            self._reserve_ingame_ai()
        except (ValueError, SomonAIError):
            return
        session_id = self.engine.session_id

        def generate():
            try:
                self._run_ingame_ai_tip(session_id, payload, marker=marker)
            except SomonAIError:
                pass  # The same error is already exposed in /api/state.

        try:
            threading.Thread(target=generate, daemon=True, name='somon-ingame-ai-tip').start()
        except RuntimeError:
            self._ai_ingame_last_auto_at = time.monotonic()
            self._ai_ingame_last_error = 'Não foi possível iniciar a dica automática.'
            self._finish_ingame_ai()

    def coach_ingame_tip(self, data):
        if data:
            raise ValueError('Envie um objeto vazio. A dica usa somente a leitura atual da partida.')
        with self.lock:
            if not self.settings['ai_ingame_enabled']:
                raise SomonAIError(403, 'Ative o Coach IA durante a partida nas Configurações.')
            if not self._ingame_ai_active():
                raise SomonAIError(400, 'Aguardando uma partida ativa e uma leitura atual.')
            remaining = math.ceil(self._ai_ingame_cooldown_until - time.monotonic())
            if remaining > 0:
                raise SomonAIError(429, 'Aguarde antes de pedir outra dica.', retry_after_seconds=remaining)
            payload, _ = self._ingame_ai_payload(self.snapshot)
            session_id = self.engine.session_id
            self._reserve_ingame_ai()
        return self._run_ingame_ai_tip(session_id, payload)

    def _run_ingame_ai_tip(self, session_id, payload, *, marker=None):
        started = time.perf_counter()
        automatic = marker is not None
        submitted = False
        tier = None
        try:
            status = self.ai_client.status()
            self._remember_ingame_ai_status(status)
            quota = status.get('quota') or {}
            tier = quota.get('tier')
            if tier not in AI_INGAME_TIERS:
                raise SomonAIError(403, 'Dicas durante a partida são exclusivas VIP / Admin.', quota=quota)
            if quota.get('remaining_today') == 0:
                raise SomonAIError(429, 'Cota diária do Coach IA atingida.', quota=quota)
            if not status.get('available'):
                raise SomonAIError(503, 'O Coach IA está pausado ou indisponível.', quota=quota)
            with self.lock:
                if (session_id != self.engine.session_id or not self._ingame_ai_active()
                        or not self.settings['ai_ingame_enabled']
                        or automatic and (self.settings['mode'] != 'live' or self.settings['ai_ingame_mode'] != 'auto'
                                          or self._ai_ingame_auto_count >= self.settings['ai_ingame_max_per_match'])):
                    raise SomonAIError(400, 'A partida ou as preferências mudaram antes da consulta.')
                if automatic:
                    self._ai_ingame_auto_count += 1
                    self._ai_ingame_last_auto_at = time.monotonic()
                    self._ai_ingame_auto_seen.add(marker)
            submitted = True
            result = self.ai_client.call('ingame-tip', payload)
            tip = (result.get('data') or {}).get('tip')
            if not isinstance(tip, str) or not tip.strip():
                raise SomonAIError(502, 'O Coach IA não devolveu uma dica utilizável.', quota=result.get('quota'))
            elapsed = result.get('elapsed_seconds', round(time.perf_counter() - started, 3))
            with self.lock:
                self._remember_ingame_ai_quota(result.get('quota'))
                cooldown = (result.get('quota') or {}).get('cooldown_seconds')
                self._ai_ingame_cooldown_until = time.monotonic() + (cooldown if type(cooldown) is int else AI_INGAME_TIERS[tier])
                published = (session_id == self.engine.session_id and self._ingame_ai_active()
                             and self.settings['ai_ingame_enabled'])
                if published:
                    label = AI_INGAME_TRIGGERS[payload['event_trigger']]
                    title = 'Coach IA · ' + label
                    alert = {'id': session_id + ':ai:' + secrets.token_hex(8), 'kind': 'ai', 'source': 'ai',
                             'trigger': payload['event_trigger'], 'trigger_label': label, 'title': title,
                             'text': tip.strip(), 'game_time': payload['game_time_seconds'], 'elapsed_seconds': elapsed}
                    self.alerts.insert(0, alert)
                    self.alerts = self.alerts[:50]
                    self._ai_ingame_last_elapsed = elapsed
                    notice_title = ('Demonstração · ' if self.settings['mode'] == 'demo' else '') + title
                    if (self.settings['ai_ingame_overlay'] and self.settings['overlay_master_enabled']
                            and self.settings['overlay_enabled']):
                        self._ensure_overlay().notify(notice_title, alert['text'], kind='info')
                    if self.settings['ai_ingame_notifications'] and self.settings['notification_enabled']:
                        self.notifications.notify(notice_title, alert['text'], kind='info')
            return {**result, 'published': published, 'elapsed_seconds': elapsed}
        except SomonAIError as exc:
            with self.lock:
                self._remember_ingame_ai_quota(exc.quota, unavailable=exc.status in (401, 503))
                if exc.status in (401, 503):
                    self._ai_ingame_status_cache['available'] = False
                    if exc.status == 401:
                        self._ai_ingame_status_cache['quota'] = None
                if submitted:
                    cooldown = exc.retry_after_seconds or AI_INGAME_TIERS.get(tier, 0)
                    self._ai_ingame_cooldown_until = max(self._ai_ingame_cooldown_until, time.monotonic() + cooldown)
                if session_id == self.engine.session_id:
                    self._ai_ingame_last_error = str(exc)
            raise
        except Exception as exc:
            with self.lock:
                if submitted:
                    self._ai_ingame_cooldown_until = time.monotonic() + AI_INGAME_TIERS.get(tier, 0)
                if session_id == self.engine.session_id:
                    self._ai_ingame_last_error = 'Não foi possível concluir a dica do Coach IA.'
            raise SomonAIError(502, 'Não foi possível concluir a dica do Coach IA.') from exc
        finally:
            with self.lock:
                self._finish_ingame_ai()

    def _ai_status_payload(self, snapshot):
        self._remember_ingame_ai_status(snapshot)
        profile_id = self.player_profiles.accounts()['selected_id']
        return {'ok': True, **snapshot, **self.ai_client.access_status(),
                'knowledge': self.ai_knowledge.status(), 'memory_counts': self.ai_memory.counts(profile_id)}

    def ai_status(self, force=False):
        try:
            snapshot = self.ai_client.status(force=force)
        except SomonAIError as exc:
            snapshot = {'online': False, 'enabled': None, 'available': False, 'provider': None, 'model': None,
                        'quota': exc.quota, 'elapsed_seconds': exc.elapsed_seconds, 'connection_error': str(exc)}
        return self._ai_status_payload(snapshot)

    def ai_access_code(self, data):
        if set(data) != {'code'}:
            raise ValueError('Informe o código de acesso ou envie um código vazio para remover.')
        try:
            snapshot = self.ai_client.set_access_code(data['code'])
        except SomonAIError as exc:
            if exc.status == 500 or data['code'] != '' or self.ai_client.access_status()['has_access_code']:
                raise
            snapshot = {'online': False, 'enabled': None, 'available': False, 'provider': None, 'model': None,
                        'quota': exc.quota, 'elapsed_seconds': exc.elapsed_seconds, 'connection_error': str(exc)}
        return self._ai_status_payload(snapshot)

    def coach_memory(self, data=None, *, delete=False):
        profile_id = self.player_profiles.accounts()['selected_id']
        if data is None:
            rows = self.ai_memory.list(profile_id)
        elif delete and set(data) in ({'id'}, {'scope'}):
            rows = self.ai_memory.delete(profile_id, entry_id=data.get('id'), scope=data.get('scope'))
        elif not delete and set(data) == {'text'}:
            rows = self.ai_memory.add_preference(profile_id, data['text'])
        else:
            raise ValueError('Informe a preferência ou a entrada da memória desejada.')
        return {'ok': True, 'profile_id': profile_id, **rows}

    @staticmethod
    def _coach_chat_inputs(data):
        history = data.get('history')
        if not isinstance(history, list) or len(history) > 4:
            raise ValueError('Use o chat do Coach com até quatro trocas.')
        if any(not isinstance(row, dict) or set(row) != {'question', 'reply'} for row in history):
            raise ValueError('Histórico do chat inválido.')
        return coach_chat_text(data.get('question'), 240), [
            {'question': coach_chat_text(row['question'], 240), 'reply': coach_chat_text(row['reply'], 1200)}
            for row in history]

    @staticmethod
    def _coach_evolution_missions(rows):
        metrics = {'survival', 'farm', 'vision', 'kda', 'kp', 'score', 'objectives', 'damage', 'assists'}
        roles = {'top', 'jungle', 'mid', 'adc', 'support'}
        variants = {'safe_farm', 'jungle_farm', 'dragons', 'barons', 'consistency'}
        if not isinstance(rows, list) or len(rows) > 6:
            raise ValueError('Missões do Coach inválidas.')
        result = []
        for row in rows:
            required = {'metric', 'target', 'progress'}
            optional = {'role', 'goal_games', 'period', 'variant', 'max_deaths'}
            if not isinstance(row, dict) or not required <= row.keys() or row.keys() - required - optional:
                raise ValueError('Missão do Coach inválida.')
            target = row['target']
            if (row['metric'] not in metrics or type(target) not in (int, float)
                    or not 0 <= target <= 1_000_000
                    or any(type(row[key]) is not int or not 0 <= row[key] <= 1000
                           for key in ('progress', 'goal_games', 'max_deaths') if key in row)
                    or ('role' in row and row['role'] not in roles)
                    or ('period' in row and row['period'] not in ('daily', 'weekly'))
                    or ('variant' in row and row['variant'] not in variants)):
                raise ValueError('Dados da missão do Coach inválidos.')
            result.append(dict(row))
        return result

    @staticmethod
    def _coach_evolution_session(row):
        if row is None:
            return None
        required = {'tone', 'games_today', 'session_size', 'streak'}
        optional = {'streak_result', 'avg_score', 'reference_score'}
        if (not isinstance(row, dict) or not required <= row.keys() or row.keys() - required - optional
                or row['tone'] not in ('calm', 'hot', 'warn', 'alert')
                or any(type(row[key]) is not int or not 0 <= row[key] <= 1000
                       for key in ('games_today', 'session_size', 'streak'))
                or ('streak_result' in row and row['streak_result'] not in ('win', 'loss'))
                or any(type(row[key]) not in (int, float) or not 0 <= row[key] <= 100
                       for key in ('avg_score', 'reference_score') if key in row)
                or not row['streak'] <= row['session_size'] <= row['games_today']):
            raise ValueError('Estado da sessão do Coach inválido.')
        return dict(row)

    def _coach_evolution_context(self, data):
        queue = data.get('queue')
        if queue not in ('ranked', 'solo', 'flex', 'v5'):
            raise ValueError('Escolha Geral R, Solo/Duo, Flex ou V5.')
        profile = self._details_profile()
        if not profile or ('profile_id' in data and data['profile_id'] != profile['id']):
            raise ValueError('Selecione a conta Riot da Central de Evolução.')
        profile_id, key = profile['id'], identity_key(profile)
        missions = self._coach_evolution_missions(data.get('missions', []))
        session = self._coach_evolution_session(data.get('session'))
        perf = self.dashboard_performance_status(queue, 'all')
        insights = self.personal_insights_status(queue)
        evolution = self.dashboard_evolution_status(queue, 20)
        if any(row.get('profile_id') != profile_id for row in (perf, insights, evolution)) or not self._details_current(profile):
            raise ValueError('A conta selecionada mudou. Abra a Central de Evolução novamente.')
        ranks = (self.ranked_cache.read(key) or {}).get('entries', {})
        rank = perf.get('rank_reference') if queue == 'ranked' else ranks.get(RANKED_QUEUE_TYPES[queue])
        elo = {field: rank[field] for field in ('tier', 'division', 'lp') if field in rank} if rank else None
        if elo is not None and perf.get('avg_score') is not None:
            elo['performance_score'] = perf['avg_score']
        names = {'combate': 'combat', 'dano': 'damage', 'farm': 'farm', 'visao': 'vision',
                 'sobrevivencia': 'survival', 'agressividade': 'aggression',
                 'consistencia': 'consistency', 'impacto': 'impact'}
        pillars = [pillar for pillar in perf.get('radar_goals', {}).get('pillars', [])
                   if pillar.get('key') in names and pillar.get('score') is not None and not pillar.get('na')]
        weakest = sorted(pillars, key=lambda pillar: pillar['score'])[:2]
        targets = {names[pillar['key']]: min(100, round(pillar['score'] + 5, 1)) for pillar in weakest}
        tier_groups = insights.get('tiers', {})
        tier_limits = {'S': 8, 'A': 8, 'B': 4, 'C': 4}
        tier_list = [{'tier': tier, **row} for tier, limit in tier_limits.items()
                     for row in tier_groups.get(tier, [])[:limit]]
        for tier, limit in tier_limits.items():
            tier_list.extend({'tier': tier, **row} for row in tier_groups.get(tier, [])[limit:limit + 24 - len(tier_list)])
        counter_groups = insights['counters']
        scope = 'lane' if counter_groups['lane']['worst'] or (
            not counter_groups['team']['worst'] and counter_groups['lane']['best']) else 'team'
        counters = counter_groups[scope]

        def champion_stats(row):
            identifier = row['champion_id']
            entry = {'champion': ARAM_CHAMPIONS.get(identifier, identifier),
                     **{field: row[field] for field in ('games', 'win_rate')}}
            for field in ('wins', 'losses'):
                if field in row:
                    entry[field] = row[field]
            if row.get('avg_somon_score') is not None:
                entry['somon_score'] = row['avg_somon_score']
            kda = row.get('avg_kda', row.get('kda'))
            if kda is not None and 0 <= kda <= 1000:
                entry['kda'] = kda
            return entry

        current = evolution['current']
        recent = {'games': current['count'], 'wins': current['wins'], 'losses': current['losses'],
                  'scored_games': perf['sample_size'], 'top3': perf['top3_count']}
        for field, value in (('win_rate', current['win_rate']), ('somon_score', perf['avg_score']),
                             ('performance_tier', perf.get('performance_tier')), ('estimated_rank', perf.get('estimated_rank'))):
            if value is not None:
                recent[field] = value
        streak = evolution.get('streak', {})
        if streak.get('result') in ('win', 'loss'):
            recent.update(streak=min(1000, streak['count']), streak_result=streak['result'])
        payload = {'queue': queue, 'elo': elo, 'pillars': {names[p['key']]: p['score'] for p in pillars},
                   'pillar_targets': targets, 'recent': recent,
                   'tier_list': [{k: v for k, v in {**champion_stats(row), 'tier': row['tier']}.items()
                                  if k in ('tier', 'champion', 'games', 'win_rate', 'somon_score')} for row in tier_list],
                   'counters': {'scope': scope, 'ban': champion_stats(counters['ban_suggestion']) if counters['ban_suggestion'] else None,
                                **{field: [champion_stats(row) for row in counters[field]] for field in ('worst', 'best')}},
                   'missions': missions, 'memory_slice': self.ai_memory.memory_slice(profile_id)}
        if session is not None:
            payload['session'] = session
        snapshot = {'recent': recent, 'pillars': [{**p, 'target': targets[names[p['key']]]} for p in weakest],
                    'pool': tier_list, 'counters': {'scope': scope, 'worst': counters['worst'][:2]}}
        return payload, snapshot, profile

    def coach_evolution(self, data, *, chat=False):
        allowed = {'queue', 'profile_id', 'missions', 'session'}
        if chat:
            allowed.update(('scope', 'history', 'question'))
        if set(data) - allowed or (chat and data.get('scope') != 'evolution'):
            raise ValueError('Informe a fila e o contexto da evolução.')
        if chat:
            question, history = self._coach_chat_inputs(data)
        if not self.analysis_lock.acquire(blocking=False):
            raise SomonAIError(429, 'Já existe uma análise em andamento. Aguarde alguns segundos.', retry_after_seconds=5)
        try:
            payload, snapshot, profile = self._coach_evolution_context(data)
            if self.stop_event.is_set() or not self._details_current(profile):
                raise ValueError('A conta selecionada mudou ou o SOMON está encerrando.')
            if chat:
                return self.ai_client.call('coach-chat', {'scope': 'evolution', 'context': payload,
                                                         'question': question, 'history': history})
            result = self.ai_client.call('evolution-plan', payload)
            return {**result, 'snapshot': snapshot}
        finally:
            self.analysis_lock.release()

    def _coach_chat(self, data):
        if data.get('scope') == 'evolution':
            return self.coach_evolution(data, chat=True)
        if data.get('scope') == 'build':
            return self.coach_situational_build(data, chat=True)
        return self.coach_match(data, chat=True)

    def _coach_build_variants(self, rows, champion_id, mode, role, policy, editorial):
        if not isinstance(rows, list) or len(rows) > 8:
            raise ValueError('Envie até oito variantes da ficha.')
        if not rows:
            return []
        local = {}
        for row in editorial:
            if (row['champion_id'], row['mode'], row['role']) == (champion_id, mode, role):
                clean = row if mode == 'ARAM' else clean_complete(row, policy.catalog)
                if clean:
                    local[clean['id']] = (clean['name'], clean['items'])
        for row in self.offmeta_builds():
            if (row['champion_id'], row['mode'], row['role']) == (champion_id, mode, role):
                local[row['id']] = (row['name'], {key.removesuffix('_ids'): items for key, items in row['build'].items()})

        variants, seen = [], set()
        for row in rows:
            if not isinstance(row, dict) or set(row) != {'id', 'name', 'style', 'items'}:
                raise ValueError('Variante de build inválida.')
            identifier, items = row['id'], row['items']
            if (not isinstance(identifier, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}', identifier)
                    or identifier == 'current_build' or identifier in seen or identifier not in local
                    or not isinstance(items, list) or not 1 <= len(items) <= 6
                    or any(type(item) is not int or not 1 <= item <= 1_000_000 for item in items)
                    or not policy.valid_final(items, inventory=True)):
                raise ValueError('Uma variante não corresponde à ficha ou ao patch atual. Atualize a ficha.')
            name, groups = local[identifier]
            expected = list(dict.fromkeys([*groups.get('boots', [])[:1], *groups.get('core', []),
                                           *groups.get('complement', [])]))[:6]
            if set(items) != set(expected):
                raise ValueError('Os itens de uma variante mudaram. Atualize a ficha.')
            if not isinstance(row['name'], str) or not isinstance(row['style'], str):
                raise ValueError('Nome ou estilo da variante inválido.')
            try:
                public_name = coach_chat_text(compact_knowledge_text(name, 100), 100)
            except ValueError:
                public_name = 'Build autoral'
            style = coach_chat_text(row['style'], 180)
            variants.append({'id': identifier, 'name': public_name, 'style': style, 'items': items})
            seen.add(identifier)
        return variants

    def coach_situational_build(self, data, chat=False):
        required = {'champion_id', 'role', 'mode', 'current_build', 'scenarios'}
        optional = {'note', 'profile_id', 'variants'}
        if chat:
            required.update(('scope', 'question', 'history'))
        if not required <= data.keys() or data.keys() - required - optional or (chat and data['scope'] != 'build'):
            raise ValueError('Informe campeão, função, modo, build e cenários.')
        champion_id, mode, role = data['champion_id'], data['mode'], data['role']
        if isinstance(role, str):
            role = {'MIDDLE': 'MID', 'BOTTOM': 'ADC', 'UTILITY': 'SUPPORT'}.get(role.upper(), role.upper())
        if (type(champion_id) is not int or not 1 <= champion_id <= 10_000 or mode not in ('RIFT', 'ARAM')
                or (mode == 'ARAM' and role != 'ARAM') or (mode == 'RIFT' and role not in ('TOP', 'JUNGLE', 'MID', 'ADC', 'SUPPORT'))):
            raise ValueError('Campeão, função ou modo inválido.')
        inventory, scenarios, note = data['current_build'], data['scenarios'], data.get('note', '')
        allowed_scenarios = {'heavy_ad', 'heavy_ap', 'heavy_tanks', 'heavy_healing', 'behind', 'snowball'}
        if (not isinstance(inventory, list) or len(inventory) > 6
                or any(type(item) is not int or not 1 <= item <= 1_000_000 for item in inventory)
                or not isinstance(scenarios, list) or len(scenarios) > 6
                or any(not isinstance(value, str) or value not in allowed_scenarios for value in scenarios)
                or not isinstance(note, str) or len(note.encode('utf-16-le', errors='surrogatepass')) > 480):
            raise ValueError('Revise a build, os cenários e o texto de até 240 caracteres.')
        note = coach_chat_text(note, 240) if note.strip() else ''
        question, history = self._coach_chat_inputs(data) if chat else ('', [])
        if not chat and not scenarios and not note:
            raise ValueError('Escolha pelo menos um cenário ou informe os oponentes.')
        profile_id = self.player_profiles.accounts()['selected_id']
        if 'profile_id' in data and data['profile_id'] != profile_id:
            raise ValueError('A conta selecionada mudou. Abra a ficha novamente.')
        if not self.analysis_lock.acquire(blocking=False):
            raise SomonAIError(429, 'Já existe uma análise em andamento. Aguarde alguns segundos.', retry_after_seconds=5)
        try:
            catalog = self.patch_catalog.catalog()
            champion = next((row for row in catalog.get('champions', ()) if row.get('id') == champion_id), {})
            profile = self.ai_knowledge.enemy_profile([champion_id])[0]
            if not profile.get('champion'):
                raise ValueError('Campeão indisponível no Códice.')
            policy = BuildRules(mode, champion_id, champion.get('key'), self._build_rules())
            if not policy.valid_final(inventory, inventory=True):
                raise ValueError('A variante contém itens incompatíveis com o patch ou o modo.')
            matchup_text = f'{note} {question}'.strip()
            detected = self.ai_knowledge.lookup_champions_in_text(matchup_text)
            enemies = [row['id'] for row in detected if row['id'] != champion_id]
            editorial = aram_main_editorial(policy.catalog, champion_id) if mode == 'ARAM' else (self.complete_builds or {}).get('builds', ())
            variants = self._coach_build_variants(data.get('variants', []), champion_id, mode, role, policy, editorial)
            preferred = [item for build in editorial
                         if build['champion_id'] == champion_id and build['mode'] == mode and build['role'] == role
                         for field in ('core', 'complement', 'situational', 'boots') for item in build['items'].get(field, ())]
            preferred.extend(item for variant in variants for item in variant['items'])
            knowledge = self.ai_knowledge.build_knowledge_slice(champion_id, enemies, inventory, text=matchup_text,
                scenarios=scenarios, mode=mode.lower(), preferred_ids=preferred, candidate_limit=16,
                variant_inventories=[variant['items'] for variant in variants])
            payload = {'champion': champion_id, 'role': role.lower(), 'mode': mode.lower(), 'current_build': inventory,
                       'scenarios': list(dict.fromkeys(scenarios)), 'note': note, 'knowledge_slice': knowledge,
                       'memory_slice': self.ai_memory.memory_slice(profile_id, self.matchup_notes, champion_id, enemies)}
            if variants:
                payload['variants'] = variants
            document = {'scope': 'build', 'context': payload, 'history': history, 'question': question} if chat else payload
            while len(json.dumps(document, ensure_ascii=False, separators=(',', ':')).encode('utf-8')) >= 22 * 1024:
                memory = next((payload['memory_slice'].get(key) for key in ('learned', 'preferences', 'matchup_notes')
                               if payload['memory_slice'].get(key)), None)
                if memory is not None:
                    memory.pop()
                elif history:
                    history.pop(0)
                else:
                    raise ValueError('O plano de build excede o limite da consulta do Coach.')
            if self.stop_event.is_set() or self.player_profiles.accounts()['selected_id'] != profile_id:
                raise ValueError('A conta selecionada mudou ou o SOMON está encerrando.')
            if chat:
                return self.ai_client.call('coach-chat', document)
            result = self.ai_client.call('situational-build', payload)
            advice = result.get('data')
            if isinstance(advice, dict) and isinstance(advice.get('swaps'), list):
                items = self._timeline_item_names()
                allowed = set(knowledge.get('candidate_item_ids', []))
                recommended = next((variant for variant in variants if variant['id'] == advice.get('recommended_variant_id')), None)
                selected = list(recommended['items'] if recommended else inventory)
                swaps = []
                for swap in advice['swaps']:
                    old, new = swap.get('replace_item_id'), swap.get('add_item_id')
                    if new not in allowed or new in selected or old is not None and old not in selected:
                        continue
                    if old is not None and bool(policy.item(old).get('boots')) != bool(policy.item(new).get('boots')):
                        continue
                    updated = [item for item in selected if item != old] + [new]
                    if len(updated) > 6 or not policy.valid_final(updated, inventory=True):
                        continue
                    selected = updated
                    swaps.append({**swap, 'replace_item_name': items.get(str(old)) if old else None,
                                  'add_item_name': items.get(str(new), f'Item {new}')})
                result['discarded_swaps'] = len(advice['swaps']) - len(swaps)
                advice['swaps'] = swaps
                known = {entry['id'] for entry in knowledge.get('items', [])}
                known.update(item for variant in variants for item in variant['items'])
                variant_ids = {variant['id'] for variant in variants}
                seen_variants = set()
                guide = []
                for entry in advice.get('variant_guide') or []:
                    identifier = entry.get('variant_id') if isinstance(entry, dict) else None
                    if isinstance(identifier, str) and identifier in variant_ids and identifier not in seen_variants:
                        guide.append(entry)
                        seen_variants.add(identifier)
                advice['variant_guide'] = guide
                for path in advice.get('game_plan', {}).values():
                    identifier = path.get('item_id')
                    ids = list(dict.fromkeys(item for item in (path.get('item_ids') or [])
                                             if type(item) is int and item in known))[:3]
                    if type(identifier) is int and identifier in known:
                        if identifier not in ids:
                            ids = [identifier, *ids][:3]
                    else:
                        identifier = ids[0] if ids else None
                    path['item_id'] = identifier
                    path['item_ids'] = ids
                    path['items'] = [{'id': item, 'name': items.get(str(item), f'Item {item}')} for item in ids]
                    if identifier is not None:
                        path['item_name'] = items.get(str(identifier), f'Item {identifier}')
                    else:
                        path.pop('item_name', None)
            return {**result, 'detected_champions': self.ai_knowledge.enemy_profile([row['id'] for row in detected])}
        finally:
            self.analysis_lock.release()

    def _coach_match_source(self, match_id, region, perspective):
        profile = None if perspective else self._details_profile()
        if not perspective and not profile:
            raise ValueError('Selecione a conta Riot da partida no SOMON.')
        puuid = (profile or {}).get('puuid')
        profile_id = profile['id'] if profile else None
        cache_key = (match_id, perspective, identity_key(profile), profile_id)
        if cache_key in self._coach_match_cache:
            row, board = self._coach_match_cache[cache_key]
            return row, board, profile_id
        row = self.history_store.official_match(profile_id, match_id) if profile_id else None
        details = self.history_store.official_details(profile_id, identity_key(profile), [match_id]) if row else {}
        detail = details.get(match_id)
        board = detail['scoreboard'] if has_scoreboard(detail) else None
        if not board or len(board['participants']) != 10:
            try:
                raw = self.riot_api.match(match_id, region, self.stop_event)
            except RiotAPIError as exc:
                raise SomonAIError(429 if exc.category == 'rate_limit' else 503, self._official_error_message(exc),
                                   retry_after_seconds=exc.retry_after) from None
            if perspective:
                participants = raw['info'].get('participants')
                owners = [member for member in participants if isinstance(member, dict) and
                          (member.get('teamId'), member.get('championId')) == perspective] if isinstance(participants, list) else []
                puuid = owners[0].get('puuid') if len(owners) == 1 else None
            if not puuid:
                raise ValueError('O jogador selecionado não foi encontrado no placar oficial.')
            row = self._official_summary(raw, puuid, profile_id or 'coach-view')
            board = extract_scoreboard(raw, puuid, match_id)
            self.match_details.remember_timeline_roster(match_id, raw)
        self._coach_match_cache[cache_key] = (row, board)
        if len(self._coach_match_cache) > 12:
            self._coach_match_cache.pop(next(iter(self._coach_match_cache)))
        return row, board, profile_id

    def _coach_match_context(self, match_id, region, perspective, *, match_review=False):
        row, board, profile_id = self._coach_match_source(match_id, region, perspective)
        payload, matchup = ai_match_context(row, board)
        own = next(member for member in board['participants'] if member.get('selected') is True)
        names = self._timeline_item_names()
        timeline = self.match_details.timeline(match_id, region, names, perspective=(own['team'], payload['champion']))
        rival_id = payload['rival']['champion'] if payload['rival'] else None
        mode = 'aram' if payload['queue'].startswith('aram') else 'rift'
        role = payload['role'].upper()
        variants = (self.complete_builds or {}).get('builds', ())
        candidates = [item for build in variants if build['champion_id'] == payload['champion']
                      and build['mode'] == mode.upper() and build['role'] == role
                      for field in ('core', 'complement', 'situational', 'boots') for item in build['items'].get(field, ())]
        if candidates and mode == 'rift':
            candidates.extend((3047, 3157))
        payload['knowledge_slice'] = self.ai_knowledge.build_knowledge_slice(
            payload['champion'], payload['enemies'], payload['items'], candidate_ids=candidates or None,
            candidate_limit=12, rune_ids=(own.get('rune'),), mode=mode, match_review=match_review, rival_id=rival_id)
        payload['timeline'] = compact_ai_timeline(timeline, rival_id is not None and timeline.get('rival_champion_id') == rival_id)
        if match_review:
            for purchase in timeline['item_timeline']:
                purchase['completed_item'] = self.ai_knowledge.is_completed_item(purchase['item_id'])
        payload['memory_slice'] = self.ai_memory.memory_slice(profile_id, self.matchup_notes,
                                                             payload['champion'], payload['enemies'])
        roster = matchup.pop('roster')
        ally_profile = self.ai_knowledge.enemy_profile([member['champion_id'] for member in roster['allies']])
        enemy_profile = self.ai_knowledge.enemy_profile(payload['enemies'])
        for field, profiles in (('allies', ally_profile), ('enemies', enemy_profile)):
            for member, profile in zip(roster[field], profiles):
                member['champion'] = profile['champion'] or ARAM_CHAMPIONS.get(member['champion_id'], member['champion_id'])
            payload[field] = roster[field]
        if match_review:
            roles = scoreboard_roles(board, row.get('role')) if mode == 'rift' else [None] * len(board['participants'])
            players = {(member['team'], member['champion_id']): (member, lane)
                       for member, lane in zip(board['participants'], roles)}
            for team, profiles in ((own['team'], ally_profile), (300 - own['team'], enemy_profile)):
                for profile in profiles:
                    knowledge = next((entry for entry in self.ai_knowledge.lookup_champions_in_text(profile['champion'])
                                      if entry['id'] == profile['champion_id']), {})
                    profile['how_to_beat'] = compact_knowledge_text(knowledge.get('how_to_beat'), 480)
                    profile['damage_note'] = compact_knowledge_text(knowledge.get('damage_note'), 240)
                    if team == own['team']:
                        profile['playstyle'] = compact_knowledge_text(knowledge.get('playstyle'), 240)
                        windows = knowledge.get('power_windows')
                        if isinstance(windows, dict):
                            profile['power_windows'] = {
                                phase: compact_knowledge_text(windows.get(phase), 240)
                                for phase in ('early', 'mid', 'late')
                            }
                    # Keep the detailed inspection and inventories local to the Raio-X response.
                    player, lane = players[(team, profile['champion_id'])]
                    profile.update({field: player.get(field) for field in ('kills', 'deaths', 'assists', 'gold', 'damage', 'trinket')})
                    profile['role'] = lane
                    profile['item_slots'] = (player.get('item_slots') or [])[:6]
        for member in [matchup['player'], matchup['rival'], *enemy_profile, *ally_profile]:
            if member and not member.get('champion'):
                member['champion'] = ARAM_CHAMPIONS.get(member['champion_id'], 'Campeão')
        return payload, timeline, enemy_profile, ally_profile, matchup, names, profile_id

    def coach_match(self, data, *, chat=False):
        fields = set(data)
        match_fields = {'match_id', 'region'}
        context_fields = {'team', 'champion_id'}
        if chat:
            match_fields.update(('scope', 'history', 'question'))
        if fields not in (match_fields, match_fields | context_fields):
            raise ValueError('Informe o identificador e a região da partida.')
        match_id, region = data['match_id'], data['region']
        if (not isinstance(match_id, str) or not isinstance(region, str) or region not in PLATFORM_ROUTE
                or not re.fullmatch(r'[A-Z0-9]+_[0-9]{1,20}', match_id) or match_id.split('_', 1)[0] != region):
            raise ValueError('Partida ou região inválida.')
        perspective = None
        if context_fields <= fields:
            team, champion = data['team'], data['champion_id']
            if type(team) is not int or team not in (100, 200) or type(champion) is not int or not 1 <= champion <= 10_000:
                raise ValueError('Jogador inválido para esta partida.')
            perspective = (team, champion)
        if chat:
            if data['scope'] != 'match':
                raise ValueError('Escolha o contexto da partida.')
            question, history = self._coach_chat_inputs(data)
        if not self.analysis_lock.acquire(blocking=False):
            raise SomonAIError(429, 'Já existe uma análise em andamento. Aguarde alguns segundos.', retry_after_seconds=5)
        try:
            if self.stop_event.is_set():
                raise SomonAIError(503, 'O SOMON está encerrando.')
            payload, timeline, enemies, allies, matchup, names, profile_id = self._coach_match_context(
                match_id, region, perspective, match_review=not chat)
            if self.stop_event.is_set():
                raise SomonAIError(503, 'O SOMON está encerrando.')
            if profile_id and self.player_profiles.accounts()['selected_id'] != profile_id:
                raise ValueError('A conta selecionada mudou. Abra a partida novamente para analisá-la.')
            if chat:
                document = {'scope': 'match', 'context': payload, 'history': history, 'question': question}
                return self.ai_client.call('coach-chat', fit_ai_payload(document, payload))
            result = self.ai_client.call('match-review', fit_ai_payload(payload, payload))
            review = result.get('data')
            if not isinstance(review, dict):
                raise SomonAIError(502, quota=result.get('quota'))
            note = review.get('memory_note')
            updated = False
            if profile_id and isinstance(note, str) and note.strip():
                try:
                    updated = self.ai_memory.learn(profile_id, 'Histórico · ' + matchup['player']['champion'], note, 'match-review')
                except OSError:
                    pass
            swap = review.get('suggested_swap') or {}
            visible_items = [*payload['items'], matchup['player'].get('trinket'), swap.get('add_item_id')]
            for player in (*enemies, *allies):
                visible_items.extend([*player['item_slots'], player.get('trinket')])
            scoreboard = matchup.pop('scoreboard')
            return {**result, 'timeline': timeline, 'enemy_profile': enemies, 'matchup': matchup,
                    'ally_profile': allies, 'scoreboard': scoreboard,
                    'item_names': {str(item): names.get(str(item), f'Item {item}') for item in visible_items if item},
                    'memory_updated': updated}
        finally:
            self.analysis_lock.release()

    def check_ollama(self):
        state = ollama_client.local_models()
        with self.lock:
            self.ollama = state
        return state

    def analyze(self, summary_id, model, consent=False, match_context=None):
        if consent is not True:
            raise ValueError('Confirme que deseja enviar somente este resumo agregado ao Ollama local.')
        if not self.analysis_lock.acquire(blocking=False):
            raise ValueError('Já há uma análise em andamento. Aguarde a conclusão.')
        try:
            with self.lock:
                if (self.settings['performance_mode'] != 'complete' and self.settings['mode'] == 'live'
                        and self.connection == 'connected' and not self.current_complete):
                    raise ValueError('A análise por IA fica disponível depois da partida, para preservar os recursos do jogo.')
                if match_context is None:
                    candidates = self.history + ([self.demo_summary] if self.demo_summary else [])
                    summary = next((copy.deepcopy(x) for x in candidates if x['id'] == summary_id), None)
            if self._meta_in_real_match():
                raise ValueError('A análise por IA fica disponível depois da partida real.')
            if match_context is not None:
                if summary_id is not None:
                    raise ValueError('Escolha um resumo salvo ou forneça um placar completo.')
                return ollama_client.analyze(None, model, match_context=match_context)
            if summary is None:
                raise ValueError('Escolha um resumo disponível no histórico.')
            return ollama_client.analyze(summary, model)
        finally:
            self.analysis_lock.release()

    def compare_history(self, summary_ids):
        if not isinstance(summary_ids, list) or not 1 <= len(summary_ids) <= 5:
            raise ValueError('Selecione de uma a cinco partidas reais.')
        if any(not isinstance(item, (str, int)) or isinstance(item, bool) for item in summary_ids):
            raise ValueError('A seleção de partidas é inválida.')
        if len({str(item) for item in summary_ids}) != len(summary_ids):
            raise ValueError('Remova partidas duplicadas da seleção.')
        with self.lock:
            by_id = {str(row.get('id')): copy.deepcopy(row) for row in self.history if isinstance(row, dict)}
            selected = [by_id.get(str(item)) for item in summary_ids]
        if any(row is None for row in selected):
            raise ValueError('Uma ou mais partidas não estão disponíveis no histórico real.')
        return ollama_client.compare_matches(selected)

    def clear_history(self):
        with self.lock:
            if not self.history_store.clear():
                raise ValueError(self.history_store.warning or 'O banco do histórico não pôde ser limpo.')
            self.history = []
            self.latest_summary = None
            if not self.store.write('history.json', []):
                self.store.warning = 'Banco limpo; a cópia JSON de compatibilidade não foi atualizada.'

    def diagnostics(self):
        """Return a deliberately small local health report without user data."""
        app = self.state()['app']
        build = self.preparation.cache_status('RIFT')
        aram = self.preparation.cache_status('ARAM')
        champion = self.champion_assets.status()
        with self.lock:
            accounts = self.player_profiles.accounts()
            selected = next((row for row in accounts['profiles'] if row['id'] == accounts['selected_id']), None)
        icon_diagnostic = self.profile_icons.diagnostic_status(selected)
        return {'profile_icon': icon_diagnostic, 'riot_api_diagnostic': getattr(self, '_riot_diagnostic', None),
                'app_version': VERSION, 'python_version': platform.python_version(),
                'platform': platform.system() + ' ' + platform.release(),
                'connection': app['connection'], 'mode': app['mode'],
                'last_read_at': app['last_read_at'],
                'performance': app['performance'],
                'caches': {'rift': {key: build.get(key) for key in ('state', 'ready_count', 'total', 'pending', 'failed')},
                           'aram': {key: aram.get(key) for key in ('state', 'ready_count', 'total', 'pending', 'failed')},
                           'champions': {key: champion.get(key) for key in ('state', 'ready', 'total', 'stale_icons')}},
                'generated_at': time.time()}

    def _summoner_avatar(self, icon_id):
        data_dragon = 'https://ddragon.leagueoflegends.com'
        catalog = self.patch_catalog.status()
        version = catalog['latest_patch'] or catalog['local_patch'] or catalog['editorial_reference_patch']
        try:
            if not version:
                version = json.loads(ProfileIconCache._fetch(data_dragon + '/api/versions.json', 32768))[0]
            url = f'{data_dragon}/cdn/{version}/img/profileicon/{icon_id}.png'
            image = ProfileIconCache._fetch(url, 262144)
            if _item_png_valid(image, max_dimension=512):
                return 'data:image/png;base64,' + base64.b64encode(image).decode('ascii')
        except (OSError, ValueError, TypeError, IndexError, KeyError, http.client.HTTPException):
            return None

    def close(self):
        self.stop_event.set()
        self.summoner_profiles.close()
        self._official_sync_cancel.set()
        self.patch_catalog.close()
        self.profile_icons.close()
        self.ranked_cache.close()
        self.mastery_cache.close()
        self.queue_status.close()
        self.item_assets.close()
        self.items_hub.close()
        self.champion_assets.close()
        self.player_profiles.close()
        self.friend_highlights.close()
        self.otp_builds.close()
        self.champion_video_cache.close()
        self.preparation.close()
        self.purchase_guide.close()
        if self.worker and threading.current_thread() != self.worker:
            self.worker.join(timeout=3)
        with self.lock:
            self._archive_partial()
        self.speech.close()
        self.notifications.close()
        if self.overlay is not None:
            self.overlay.close()


CHAMPION_VIDEO_ROLES = {
    'AUTO': ('', ''), 'TOP': ('Topo', 'Top'), 'JUNGLE': ('Selva', 'Jungle'), 'MID': ('Meio', 'Mid'),
    'ADC': ('Atirador', 'ADC'), 'SUPPORT': ('Suporte', 'Support'), 'ARAM': ('ARAM', 'ARAM'),
}
_CHAMPION_VIDEO_TTL = 24 * 60 * 60
_CHAMPION_VIDEO_HTTP_TIMEOUT = 4.5
_CHAMPION_VIDEO_LIMIT = 5 * 1024 * 1024
_YOUTUBE_INITIAL_DATA = re.compile(r'\bytInitialData\s*=\s*')


def _youtube_renderer_text(value):
    if not isinstance(value, dict):
        return ''
    simple = value.get('simpleText')
    if isinstance(simple, str):
        return simple.strip()
    return ''.join(run['text'] for run in value.get('runs', [])
                   if isinstance(run, dict) and isinstance(run.get('text'), str)).strip()


def _champion_video_row(row):
    if not isinstance(row, dict) or row.get('category') not in ('ptbr', 'highelo'):
        return None
    identifier = row.get('id')
    if not isinstance(identifier, str) or not re.fullmatch(YOUTUBE_VIDEO_ID, identifier):
        return None
    result = {'id': identifier, 'category': row['category']}
    for field, limit in (('title', 220), ('channel', 120), ('duration', 12), ('views', 100), ('published', 100)):
        value = row.get(field)
        result[field] = ' '.join(value.split())[:limit] if isinstance(value, str) else ''
    if not result['title'] or not result['channel'] or not re.fullmatch(r'(?:\d{1,2}:)?\d{1,3}:[0-5]\d', result['duration']):
        return None
    return {**result, 'thumbnail': f'https://i.ytimg.com/vi/{identifier}/hqdefault.jpg',
            'url': f'https://www.youtube.com/watch?v={identifier}'}


def _search_champion_youtube(champion, terms, category, allow_external):
    if not allow_external():
        return 'paused', []
    url = 'https://www.youtube.com/results?' + urlencode({'search_query': ' '.join(filter(None, terms)),
                                                         'hl': 'pt-BR', 'gl': 'BR'})
    headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36',
               'Accept-Language': 'pt-BR,pt;q=0.9', 'Accept': 'text/html'}
    try:
        with urlopen(Request(url, headers=headers), timeout=_CHAMPION_VIDEO_HTTP_TIMEOUT) as response:
            raw = response.read(_CHAMPION_VIDEO_LIMIT + 1)
        if len(raw) > _CHAMPION_VIDEO_LIMIT:
            return 'unavailable', []
        page = raw.decode('utf-8', errors='replace')
        match = _YOUTUBE_INITIAL_DATA.search(page)
        if not match:
            return 'unavailable', []
        data, _ = json.JSONDecoder().raw_decode(page, match.end())
        sections = data['contents']['twoColumnSearchResultsRenderer']['primaryContents']['sectionListRenderer']['contents']
        rows, seen = [], set()
        key = champion_key(champion)
        for section in sections:
            for item in section.get('itemSectionRenderer', {}).get('contents', []):
                renderer = item.get('videoRenderer')
                if not isinstance(renderer, dict):
                    continue
                title = _youtube_renderer_text(renderer.get('title'))
                words = re.findall(r'[^\W_]+', title)
                if not any(champion_key(''.join(words[i:i+n])) == key
                           for i in range(len(words)) for n in range(1, 4)):
                    continue
                row = _champion_video_row({'id': renderer.get('videoId'), 'title': title, 'category': category,
                    'channel': _youtube_renderer_text(renderer.get('ownerText') or renderer.get('shortBylineText')),
                    'duration': _youtube_renderer_text(renderer.get('lengthText')),
                    'views': _youtube_renderer_text(renderer.get('viewCountText')),
                    'published': _youtube_renderer_text(renderer.get('publishedTimeText'))})
                if row and row['id'] not in seen:
                    seen.add(row['id'])
                    rows.append(row)
                    if len(rows) == 4:
                        return 'ready', rows
        return ('ready' if rows else 'empty'), rows
    except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError, AttributeError, RecursionError):
        return 'unavailable', []


class ChampionVideoCache:
    def __init__(self, directory):
        self.directory = Path(directory) / 'champion-videos-cache'
        self.lock = threading.Lock()
        self.pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix='champion-videos')
        self.jobs = {}
        self.retry = {}
        self.closed = False

    def _read(self, path):
        try:
            with path.open('rb') as source:
                data = json.loads(source.read(64 * 1024 + 1))
            stamp, rows = data['saved_at'], data['videos']
            if type(stamp) in (int, float) and 0 <= stamp <= time.time() and isinstance(rows, list) and 1 <= len(rows) <= 8:
                return stamp, [row for value in rows if (row := _champion_video_row(value))]
        except (OSError, ValueError, TypeError, KeyError, RecursionError):
            pass
        return 0, []

    def get(self, champion_id, champion, role, allow_external):
        key = champion_id, role
        path = self.directory / f'{champion_id}-{role}.json'
        with self.lock:
            saved_at, cached = self._read(path)
            if cached and time.time() - saved_at < _CHAMPION_VIDEO_TTL:
                return {'videos': cached, 'status': 'ready', 'loading': False}
            retry_at, status = self.retry.get(key, (0, 'unavailable'))
            if self.closed or time.monotonic() < retry_at:
                return {'videos': cached, 'status': status, 'loading': False}
            job = self.jobs.get(key)
            if job is None and len(self.jobs) < 2:
                job = self.jobs[key] = self.pool.submit(self._refresh, key, path, champion, cached, allow_external)
        if cached:
            return {'videos': cached, 'status': 'stale', 'loading': True}
        if job is not None:
            try:
                return job.result(timeout=_CHAMPION_VIDEO_HTTP_TIMEOUT + 1)
            except FutureTimeout:
                pass
        return {'videos': [], 'status': 'loading', 'loading': True}

    def _refresh(self, key, path, champion, cached, allow_external):
        try:
            lane, replay_lane = CHAMPION_VIDEO_ROLES[key[1]]
            with ThreadPoolExecutor(max_workers=2, thread_name_prefix='youtube-search') as workers:
                guides = workers.submit(_search_champion_youtube, champion, ('LoL guia', champion, lane, 'portugues'), 'ptbr', allow_external)
                replays = workers.submit(_search_champion_youtube, champion, ('LoL', champion, replay_lane, 'Challenger gameplay'), 'highelo', allow_external)
                results = {'ptbr': guides.result(), 'highelo': replays.result()}
            candidates = [row for category, (_, rows) in results.items()
                          for row in (rows or [video for video in cached if video['category'] == category])]
            unique = {}
            for row in candidates:
                unique.setdefault(row['id'], row)
            rows = list(unique.values())
            statuses = {status for status, _ in results.values()}
            status = 'ready' if 'ready' in statuses else 'paused' if 'paused' in statuses else 'unavailable' if 'unavailable' in statuses else 'empty'
            with self.lock:
                if 'ready' in statuses:
                    try:
                        self.directory.mkdir(parents=True, exist_ok=True)
                        temporary = path.with_suffix('.tmp')
                        temporary.write_text(json.dumps({'saved_at': time.time(), 'videos': rows}, ensure_ascii=False), encoding='utf-8')
                        temporary.replace(path)
                    except OSError:
                        pass
                    self.retry.pop(key, None)
                else:
                    self.retry[key] = (time.monotonic() + (20 if status == 'paused' else 120), status)
            return {'videos': rows, 'status': status, 'loading': False}
        finally:
            with self.lock:
                self.jobs.pop(key, None)

    def close(self):
        with self.lock:
            self.closed = True
        self.pool.shutdown(wait=False, cancel_futures=True)


class LocalHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False

    def __init__(self, address, app):
        self.app = app
        self.token = secrets.token_urlsafe(32)
        super().__init__(address, Handler)
        self.expected_host = '127.0.0.1:' + str(self.server_port)
        self.origin = 'http://' + self.expected_host
        app.shutdown_callback = self.shutdown


EXTERNAL_HOSTS = {
    'leagueoflegends.com', 'www.leagueoflegends.com', 'support-leagueoflegends.riotgames.com',
    'youtube.com', 'www.youtube.com', 'youtu.be', 'arammayhem.com', 'ggez.gg',
}


def open_external_url(url, token):
    message = 'Escolha um link HTTPS de uma fonte disponível no SOMON.'
    if not isinstance(url, str) or any(character.isspace() or ord(character) < 32 or ord(character) == 127
                                       for character in url) or '\\' in url:
        raise ValueError(message)
    parsed = urlsplit(url)
    decoded = unquote(url)
    if (parsed.scheme != 'https' or parsed.netloc.lower() not in EXTERNAL_HOSTS
            or (token and token in decoded) or 'token=' in decoded.lower()):
        raise ValueError(message)
    try:
        if webbrowser.open(url):
            return
    except (OSError, webbrowser.Error):
        pass
    if hasattr(os, 'startfile'):
        os.startfile(url)
        return
    raise OSError('Não foi possível abrir o navegador.')


class Handler(BaseHTTPRequestHandler):
    server_version = 'SetupCoach/0.3'
    sys_version = ''

    def setup(self):
        super().setup()
        self.connection.settimeout(10)

    def log_message(self, *_):
        pass  # No browsing URLs, identities, tokens, or raw game data in access logs.

    def _write(self, status, data, content_type='application/json; charset=utf-8', filename=None, *, cache_control='no-store'):
        if not isinstance(data, bytes):
            data = json.dumps(data, ensure_ascii=False, allow_nan=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', cache_control)
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('X-Frame-Options', 'DENY')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Cross-Origin-Resource-Policy', 'same-origin')
        self.send_header('Content-Security-Policy', "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; font-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
        if filename:
            self.send_header('Content-Disposition', f'attachment; filename="{filename}"')
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _authorized(self, api):
        if self.headers.get('Host') != self.server.expected_host:
            self._write(403, {'ok': False, 'error': 'Host não permitido.'})
            return False
        origin = self.headers.get('Origin')
        if origin is not None and origin != self.server.origin:
            self._write(403, {'ok': False, 'error': 'Origem não permitida.'})
            return False
        if api and not hmac.compare_digest(self.headers.get('X-Setup-Token', '').encode('utf-8'), self.server.token.encode('ascii')):
            self._write(401, {'ok': False, 'error': 'Abra o painel pelo INICIAR.bat para recuperar a sessão local.'})
            return False
        return True

    def do_GET(self):
        target = urlsplit(self.path)
        path = target.path
        thumbnail = re.fullmatch(rf'/api/youtube-thumb/({YOUTUBE_VIDEO_ID})\.jpg', path)
        team_logo = re.fullmatch(rf'/api/pro-team-logo/({TEAM_LOGO_FILENAME})', path)
        # Native img requests have no session header. Only fixed image routes are exempt.
        if not self._authorized(path.startswith('/api/') and not (thumbnail or team_logo)):
            return
        if thumbnail:
            if target.query or self.headers.get('Sec-Fetch-Site', 'same-origin') != 'same-origin':
                self._write(403, {'ok': False, 'error': 'Origem não permitida.'})
                return
            try:
                data = youtube_thumbnail(thumbnail[1])
            except (OSError, http.client.HTTPException, ValueError):
                self._write(502, {'ok': False, 'error': 'Miniatura indisponível.'})
                return
            self._write(200, data, 'image/jpeg', cache_control=f'private, max-age={YOUTUBE_CACHE_SECONDS}')
        elif team_logo:
            if target.query or self.headers.get('Sec-Fetch-Site', 'same-origin') != 'same-origin':
                self._write(403, {'ok': False, 'error': 'Origem não permitida.'})
                return
            app = self.server.app
            try:
                data = app.otp_builds.team_logo_image(team_logo[1], app._otp_external_allowed)
            except FileNotFoundError:
                self._write(404, {'ok': False, 'error': 'Escudo indisponível.'})
                return
            except (OSError, http.client.HTTPException, ValueError):
                self._write(502, {'ok': False, 'error': 'Escudo indisponível.'})
                return
            self._write(200, data, 'image/png', cache_control='private, max-age=43200')
        elif path == '/api/aram-hub':
            self._write(200, {'ok': True, **aram_hub()})
        elif path == '/api/items-hub':
            try:
                self._write(200, self.server.app.items_hub_status())
            except ItemsHubError as exc:
                self._write(503, {'ok': False, 'error': str(exc)})
        elif path == '/api/search-suggestions':
            query = parse_qs(target.query, keep_blank_values=True)
            try:
                if set(query) != {'q', 'region'} or any(len(values) != 1 for values in query.values()):
                    raise ValueError('Informe o texto e a região da busca.')
                self._write(200, {'ok': True, **self.server.app.search_suggestions(query['q'][0], query['region'][0])})
            except ValueError as exc:
                self._write(400, {'ok': False, 'error': str(exc)})
        elif path == '/api/summoner-profile':
            query = parse_qs(target.query, keep_blank_values=True)
            try:
                required = {'riot_id', 'region'}
                if (not required <= query.keys() or
                        query.keys() - (required | {'refresh', 'count', 'after_count', 'request_id', 'radar'}) or
                        any(len(values) != 1 for values in query.values()) or query.get('refresh', ['1']) != ['1']):
                    raise ValueError('Informe o Riot ID e a região da consulta.')
                size = query.get('count', ['20'])[0]
                if size not in ('20', '40', '60', 'all'):
                    raise ValueError('Escolha uma amostra de 20, 40, 60 ou todas as partidas.')
                radar_queue = query.get('radar', [None])[0]
                if radar_queue is not None and (radar_queue not in ('all', *RIFT_QUEUE_CATEGORIES, 'aram') or size == 'all'):
                    raise ValueError('Escolha uma fila e uma amostra de 20, 40 ou 60 partidas para comparar.')
                after = query.get('after_count', [None])[0]
                if after is not None and (size != 'all' or not re.fullmatch(r'[0-9]{1,9}', after)):
                    raise ValueError('Contagem de progresso inválida.')
                progress = {'after_count': int(after)} if after is not None else {}
                if 'request_id' in query:
                    progress['request_id'] = query['request_id'][0]
                result = self.server.app.summoner_profiles.get(query['riot_id'][0], query['region'][0],
                                                              refresh='refresh' in query,
                                                              count='all' if size == 'all' else int(size),
                                                              **progress)
                if radar_queue is not None and result['state'] == 'ready':
                    # Profile matches are finalized and already screened by the in-memory lookup.
                    matches = ({**row, 'completed': True} for row in result['profile']['matches'])
                    radar = radar_and_goals(matches, radar_queue, limit=int(size))
                    result = {**result, 'radar': {key: radar[key] for key in ('pillars', 'sample_size')}}
                self._write(200, {'ok': True, **result})
            except ValueError as exc:
                self._write(400, {'ok': False, 'error': str(exc)})
        elif path == '/api/patch-notes':
            if parse_qs(target.query).get('view') == ['champions']:
                self._write(200, self.server.app.patch_champion_status())
            else:
                self._write(200, self.server.app.patch_notes_status())
        elif path == '/api/champion-combos':
            try:
                combos = json.loads((BASE / 'champion_combos.json').read_text(encoding='utf-8'))
            except (OSError, ValueError):
                combos = {}
            self._write(200, {'ok': True, 'combos': combos})
        elif path == '/api/champion-otps':
            query = parse_qs(target.query, keep_blank_values=True)
            try:
                if (set(query) not in ({'champion_id'}, {'champion_id', 'role'}) or any(len(values) != 1 for values in query.values())
                        or not re.fullmatch(r'[1-9][0-9]{0,4}', query['champion_id'][0])):
                    raise PreparationError('Escolha um campeão para consultar Top Players.')
                self._write(200, self.server.app.champion_otps(int(query['champion_id'][0]), query.get('role', [''])[0]))
            except PreparationError as exc:
                self._write(400, {'ok': False, 'error': str(exc)})
        elif path == '/api/champion-videos':
            query = parse_qs(target.query, keep_blank_values=True)
            try:
                if set(query) != {'champion', 'role'} or any(len(values) != 1 for values in query.values()):
                    raise ValueError('Informe um campeão e uma rota.')
                self._write(200, self.server.app.champion_videos(query['champion'][0], query['role'][0]))
            except ValueError as exc:
                self._write(400, {'ok': False, 'error': str(exc)})
        elif path == '/api/somon/changelog':
            self._write(200, self.server.app.somon_changelog.payload())
        elif path == '/api/aram-balance':
            query = parse_qs(urlsplit(self.path).query, keep_blank_values=True)
            try:
                if set(query) != {'champion_id', 'variant', 'patch'} or any(len(v) != 1 for v in query.values()): raise ValueError('Filtros inválidos.')
                self._write(200, {'ok': True, **aram_balance(int(query['champion_id'][0]), query['variant'][0], query['patch'][0])})
            except (ValueError, TypeError): self._write(400, {'ok': False, 'error': 'Filtros inválidos.'})
        elif path == '/api/offmeta-builds':
            try:
                query = parse_qs(urlsplit(self.path).query, keep_blank_values=True)
                if set(query) - {'champion_id', 'role', 'mode'} or any(len(v) != 1 for v in query.values()): raise ValueError('Filtro inválido.')
                rows = self.server.app.offmeta_builds()
                if 'champion_id' in query:
                    identifier = int(query['champion_id'][0])
                    if identifier <= 0: raise ValueError('Campeão inválido.')
                    rows = [r for r in rows if r['champion_id'] == identifier]
                if 'role' in query:
                    if query['role'][0] not in (ROLES | {'ARAM'}) - {'AUTO'}: raise ValueError('Função inválida.')
                    rows = [r for r in rows if r['role'] == query['role'][0]]
                if 'mode' in query:
                    if query['mode'][0] not in {'RIFT', 'ARAM'}: raise ValueError('Modo inválido.')
                    rows = [r for r in rows if r['mode'] == query['mode'][0]]
                self._write(200, {'ok': True, 'builds': rows})
            except (ValueError, TypeError) as exc: self._write(400, {'ok': False, 'error': str(exc)[:400]})
        elif path == '/api/state':
            self._write(200, self.server.app.state())
        elif path == '/api/session':
            self._write(200, {'app': {'name': 'Setup Coach', 'version': VERSION}})
        elif path == '/api/diagnostics':
            self._write(200, self.server.app.diagnostics())
        elif path == '/api/overlay/displays':
            self._write(200, {'ok': True, 'areas': overlay_display_areas(),
                              'sizes': PANEL_DIMENSIONS, 'scales': PANEL_SCALES})
        elif path == '/api/export':
            self._write(200, self.server.app.export(), filename='setup-coach-historico.json')
        elif path == '/api/ollama':
            self._write(200, self.server.app.check_ollama())
        elif path == '/api/players':
            if urlsplit(self.path).query:
                self._write(400, {'ok': False, 'error': 'Consulte somente os jogadores da partida atual.'})
            else:
                self._write(200, self.server.app.players_status())
        elif path == '/api/riot-profiles':
            self._write(200, self.server.app.account_status())
        elif path == '/api/patch/status':
            self._write(200, {'ok': True, **self.server.app.patch_catalog.status()})
        elif path == '/api/meta-sync/status':
            self._write(200, {'ok': True, **self.server.app.rift_meta.meta_status()})
        elif path == '/api/app-update/status':
            self._write(200, {'ok': True, **self.server.app.app_updater.status()})
        elif path == '/api/lcu/current-account':
            self._write(200, self.server.app.lcu_current_account())
        elif path == '/api/riot/connection':
            self._write(200, {'ok': True, **self.server.app.riot_api.status()})
        elif path == '/api/riot/history':
            self._write(200, self.server.app.official_status())
        elif path == '/api/riot/sync':
            self._write(200, self.server.app.official_sync_progress())
        elif path == '/api/riot/history-backfill':
            self._write(200, self.server.app.backfill_status())
        elif path == '/api/riot/dashboard-history':
            try: self._write(200, self.server.app.dashboard_history_status())
            except (sqlite3.Error, OSError, ValueError, TypeError): self._write(503, {'ok':False,'error':'Histórico local indisponível.'})
        elif path == '/api/riot/dashboard-performance':
            query = parse_qs(target.query, keep_blank_values=True)
            try:
                if set(query) != {'queue', 'year'} or any(len(values) != 1 for values in query.values()):
                    raise ValueError('Filtro inválido.')
                self._write(200, self.server.app.dashboard_performance_status(query['queue'][0], query['year'][0]))
            except (ValueError, TypeError):
                self._write(400, {'ok': False, 'error': 'Filtro inválido.'})
            except (sqlite3.Error, OSError):
                self._write(503, {'ok': False, 'error': 'Histórico local indisponível.'})
        elif path == '/api/riot/dashboard-evolution':
            query=parse_qs(urlsplit(self.path).query,keep_blank_values=True)
            try:
                if set(query)!={'queue','period'} or any(len(values)!=1 for values in query.values()):raise ValueError('Filtro inválido.')
                self._write(200,self.server.app.dashboard_evolution_status(query['queue'][0],int(query['period'][0])))
            except (ValueError,TypeError):self._write(400,{'ok':False,'error':'Filtro inválido.'})
            except (sqlite3.Error,OSError):self._write(503,{'ok':False,'error':'Histórico local indisponível.'})
        elif path == '/api/riot/personal-insights':
            query = parse_qs(target.query, keep_blank_values=True)
            try:
                if set(query) - {'queue', 'champion_id'} or any(len(values) != 1 for values in query.values()):
                    raise ValueError('Filtro inválido.')
                champion = query.get('champion_id', [None])[0]
                if champion is not None and not re.fullmatch(r'[1-9][0-9]{0,6}', champion):
                    raise ValueError('Campeão inválido.')
                self._write(200, self.server.app.personal_insights_status(query.get('queue', ['ranked'])[0], int(champion) if champion else None))
            except ValueError:
                self._write(400, {'ok': False, 'error': 'Filtro inválido.'})
            except (sqlite3.Error, OSError):
                self._write(503, {'ok': False, 'error': 'Histórico local indisponível.'})
        elif path == '/api/riot/evolution-explorer':
            query=parse_qs(urlsplit(self.path).query,keep_blank_values=True)
            try:
                if set(query)!={'queue','sample','start','end'} or any(len(values)!=1 for values in query.values()):raise ValueError('Filtro inválido.')
                self._write(200,self.server.app.dashboard_explorer_status(query['queue'][0],query['sample'][0],query['start'][0],query['end'][0]))
            except (ValueError,TypeError):self._write(400,{'ok':False,'error':'Filtros inválidos.'})
            except (sqlite3.Error,OSError):self._write(503,{'ok':False,'error':'Histórico local indisponível.'})
        elif path == '/api/riot/rank':
            self._write(200, self.server.app.ranked_status())
        elif path == '/api/riot/mastery':
            query=urlsplit(self.path).query
            if query not in ('','all=1'):self._write(400,{'ok':False,'error':'Consulta inválida.'})
            else:self._write(200, self.server.app.mastery_status(full=query=='all=1'))
        elif path == '/api/riot/mastery-history':
            query=urlsplit(self.path).query
            match=re.fullmatch(r'champion_id=([1-9][0-9]{0,6})(&personal=1)?',query)
            if not match:self._write(400,{'ok':False,'error':'Campeão inválido.'})
            else:
                try:self._write(200,self.server.app.mastery_history(int(match[1]),personal=bool(match[2])))
                except (sqlite3.Error,OSError,ValueError,TypeError):self._write(503,{'ok':False,'error':'Histórico indisponível.'})
        elif path == '/api/riot/match-timeline':
            try:
                query = parse_qs(target.query, keep_blank_values=True, max_num_fields=4)
                self._write(200, self.server.app.match_timeline_status(query))
            except ValueError as exc:
                self._write(400, {'ok': False, 'error': str(exc)})
        elif path == '/api/riot/match-details':
            query = parse_qs(urlsplit(self.path).query, keep_blank_values=True)
            try:
                if set(query) - {'match_id'}: raise ValueError('Consulta inválida.')
                self._write(200, self.server.app.detail_status(query.get('match_id')))
            except ValueError:
                self._write(400, {'ok':False, 'error':'Seleção de partidas inválida.'})
        elif path == '/api/draft-advisor':
            query = parse_qs(urlsplit(self.path).query,keep_blank_values=True)
            try:
                if set(query)!={'role'} or len(query['role'])!=1:
                    raise ValueError('Escolha uma rota válida.')
                self._write(200,self.server.app.draft_advisor_status(query['role'][0]))
            except ValueError as exc:
                self._write(400,{'ok':False,'error':str(exc)})
        elif path == '/api/matchup-notes':
            try:
                self._write(200, {'ok': True, 'notes': self.server.app.matchup_notes.list()})
            except OSError:
                self._write(503, {'ok': False, 'error': 'Não foi possível carregar as notas de matchup locais.'})
        elif path == '/api/ai/status':
            if target.query not in ('', 'refresh=1'):
                self._write(400, {'ok': False, 'error': 'Consulta de status inválida.'})
            else:
                self._write(200, self.server.app.ai_status(force=bool(target.query)))
        elif path == '/api/ai/memory':
            self._write(200, self.server.app.coach_memory())
        elif path == '/api/matchups/catalog':
            self._write(200, self.server.app.matchups.catalog())
        elif path == '/api/matchups':
            query = parse_qs(urlsplit(self.path).query, keep_blank_values=True)
            try:
                if any(len(values) != 1 for values in query.values()):
                    raise ValueError('Escolha dois campeões, modo e rota.')
                statistics_keys = {'view', *MATCHUP_STATS_CONTEXT}
                extras = {'comparison_type', 'scope', 'page', 'favorites'}
                if statistics_keys <= set(query) <= statistics_keys | extras and query['view'] == ['statistics']:
                    context = {key: int(query[key][0]) if key in ('opponent_id', 'queue') else query[key][0]
                               for key in MATCHUP_STATS_CONTEXT}
                    if 'comparison_type' in query:
                        context['comparison_type'] = query['comparison_type'][0]
                    options = {key: query[key][0] for key in ('scope', 'page') if key in query}
                    if 'page' in options:
                        options['page'] = int(options['page'])
                    if 'favorites' in query:
                        favorites = query['favorites'][0]
                        if not re.fullmatch(r'(?:[1-9][0-9]{0,6}(?:,[1-9][0-9]{0,6}){0,499})?', favorites):
                            raise ValueError('Favoritos inválidos.')
                        options['favorites'] = [int(value) for value in favorites.split(',')] if favorites else []
                    result = self.server.app.matchups.statistics_view(context, **options)
                elif (set(query) == {'view', 'comparison_type', *MATCHUP_STATS_CONTEXT[:4]}
                      and query['view'] == ['statistics-contexts']):
                    context = {key: query[key][0] for key in ('comparison_type', *MATCHUP_STATS_CONTEXT[:4])}
                    context['opponent_id'] = int(context['opponent_id'])
                    result = {'ok': True, **self.server.app.matchups.statistics.available_contexts(context)}
                elif set(query) == {'champion_id', 'opponent_id', 'mode', 'role'}:
                    result = self.server.app.matchups.view(int(query['champion_id'][0]), int(query['opponent_id'][0]), query['mode'][0], query['role'][0])
                else:
                    raise ValueError('Escolha dois campeões, modo e rota.')
                self._write(200, result)
            except ValueError as exc:
                self._write(400, {'ok': False, 'error': str(exc)[:200]})
        elif path == '/api/import/sources':
            self._write(200, self.server.app.legacy_sources())
        elif path == '/api/preparation/roles':
            match = re.fullmatch(r'champion_id=([1-9][0-9]{0,6})', urlsplit(self.path).query)
            if match is None:
                self._write(400, {'ok': False, 'error': 'Escolha um campeão válido para consultar as funções.'})
                return
            try:
                champion_id = int(match[1])
                self._write(200, {'ok': True, 'champion_id': champion_id,
                                  'role_availability': self.server.app.preparation.role_availability(champion_id)})
            except PreparationError as exc:
                self._write(400, {'ok': False, 'error': str(exc)[:400]})
        elif path == '/api/preparation/runes':
            try:
                self._write(200, {'ok': True, 'editor': self.server.app.preparation.rune_editor()})
            except PreparationError as exc:
                self._write(400, {'ok': False, 'error': str(exc)[:400]})
            except OSError:
                self._write(503, {'ok': False, 'error': 'Não foi possível consultar as runas do cliente.'})
        elif match := re.fullmatch(r'/assets/game/aram-augment/([1-9][0-9]{0,6})\.png', path):
            try:
                self._write(200, augment_icon(int(match[1])), 'image/png', cache_control='public, max-age=86400')
            except (ValueError, OSError, http.client.HTTPException):
                self._write(404, {'ok':False, 'error':'Ícone indisponível.'})
        elif match := re.fullmatch(r'/assets/game/mastery-crest/(10|[1-9])\.png', path):
            try:
                data,content_type=self.server.app.champion_assets.mastery_crest(int(match[1]))
                self._write(200,data,content_type)
            except (ChampionAssetsError,OSError):self._write(404,{'ok':False,'error':'Brasão indisponível.'})
        elif match := re.fullmatch(r'/assets/game/rank-emblem/(IRON|BRONZE|SILVER|GOLD|PLATINUM|EMERALD|DIAMOND|MASTER|GRANDMASTER|CHALLENGER)\.png', path):
            try:
                data, content_type = self.server.app.ranked_emblems.image(match[1])
                self._write(200, data, content_type)
            except (EmblemError, OSError):
                self._write(404, {'ok':False, 'error':'Emblema indisponível.'})
        elif match := re.fullmatch(r'/assets/game/history-champion/([1-9][0-9]{0,6})\.png', path):
            try:
                data, content_type = self.server.app.champion_assets.cached_icon(int(match[1]))
                self._write(200, data, content_type, cache_control=GAME_ICON_CACHE_CONTROL)
            except (ChampionAssetsError, OSError): self._write(404, {'ok':False,'error':'Ícone local indisponível.'})
        elif match := re.fullmatch(r'/assets/game/history-item/(current|[0-9]{1,3}\.[0-9]{1,3})/([1-9][0-9]{0,6})\.png', path):
            try:
                data, content_type = self.server.app.item_assets.cached_icon(int(match[2]), match[1])
                self._write(200, data, content_type, cache_control=GAME_ICON_CACHE_CONTROL)
            except (LeagueClientError, OSError): self._write(404, {'ok':False,'error':'Ícone local indisponível.'})
        elif match := re.fullmatch(r'/assets/game/match-(item|spell)/(current|[0-9]{1,3}\.[0-9]{1,3}(?:\.[0-9]{1,4})?)/([1-9][0-9]{0,6})\.png', path):
            try:
                data, content_type = self.server.app.item_assets.official_icon(int(match[3]), match[2], match[1])
                self._write(200, data, content_type, cache_control=GAME_ICON_CACHE_CONTROL)
            except (OSError, ValueError):
                self._write(404, {'ok': False, 'error': 'Ícone indisponível.'})
        elif match := re.fullmatch(r'/assets/game/champion-card/((?:portrait|item|perk|style)/[1-9][0-9]{0,6}|'
                                   r'[1-9][0-9]{0,6}/(?:skill/[PQWER]|skin/(?:0|[1-9][0-9]{0,4})/(?:splash|loading)))', path):
            query = urlsplit(self.path).query
            version = re.fullmatch(r'v=([1-9][0-9]{0,3}\.[0-9]{1,3}\.[0-9]{1,3})', query)
            try:
                if query and not version:
                    raise ChampionAssetsError('Arte da ficha indisponível.')
                data, content_type = self.server.app.champion_assets.cached_card_image(match[1], version[1] if version else None)
                cache_control = GAME_ICON_CACHE_CONTROL if match[1].startswith(('portrait/', 'item/', 'perk/', 'style/')) else (
                    'private, max-age=86400, immutable' if version else 'no-store')
                self._write(200, data, content_type, cache_control=cache_control)
            except (ChampionAssetsError, OSError, ValueError):
                self._write(404, {'ok': False, 'error': 'Arte indisponível.'})
        elif match := re.fullmatch(r'/assets/game/champion-portrait/([1-9][0-9]{0,6})\.jpg', path):
            try:
                data, content_type = self.server.app.champion_assets.portrait(int(match[1]))
                self._write(200, data, content_type, cache_control=GAME_ICON_CACHE_CONTROL)
            except (ChampionAssetsError, OSError):
                self._write(404, {'ok': False, 'error': 'Retrato indisponível.'})
        elif match := re.fullmatch(r'/assets/game/(perk|style|item|champion)/([1-9][0-9]{0,6})\.png', path):
            try:
                data, content_type = (self.server.app.champion_assets.icon(int(match[2])) if match[1] == 'champion'
                                      else self.server.app.item_assets.icon(int(match[2])) if match[1] == 'item'
                                      else self.server.app.preparation.rune_icon(match[1], int(match[2])))
                self._write(200, data, content_type, cache_control=GAME_ICON_CACHE_CONTROL)
            except (PreparationError, LeagueClientError, ChampionAssetsError, OSError):
                self._write(404, {'ok': False, 'error': 'Ícone indisponível.'})
        elif path in {'/api/preparation', '/api/preparation/catalog'}:
            try:
                query = urlsplit(self.path).query
                if path.endswith('/catalog') and query == 'view=item-names':
                    self._write(200, self.server.app.dashboard_item_names())
                    return
                if path.endswith('/catalog') and query == 'view=editorial':
                    self._write(200, self.server.app.preparation_editorial_catalog())
                    return
                if path.endswith('/catalog') and (match := re.fullmatch(r'view=champion-card&champion_id=([1-9][0-9]{0,6})', query)):
                    self._write(200, self.server.app.preparation_champion_card(int(match[1])))
                    return
                if query not in {'', 'mode=RIFT', 'mode=ARAM'}:
                    raise PreparationError('Escolha somente o modo Summoner’s Rift ou ARAM.')
                mode = 'ARAM' if query == 'mode=ARAM' else 'RIFT'
                if mode == 'ARAM':
                    result = (self.server.app.preparation_catalog('ARAM') if path.endswith('/catalog')
                              else {'ok': True, 'mode': 'ARAM', 'client': self.server.app.preparation_client('ARAM'),
                                    'cache': self.server.app.preparation.cache_status('ARAM')})
                else:
                    result = (self.server.app.preparation_catalog() if path.endswith('/catalog')
                              else {'ok': True, 'client': self.server.app.preparation_client(),
                                    'cache': self.server.app.preparation.cache_status()})
                self._write(200, result)
            except PreparationError as exc:
                self._write(400, {'ok': False, 'error': str(exc)[:400]})
            except OSError:
                self._write(503, {'ok': False, 'error': 'Não foi possível consultar as sugestões agora.'})
        else:
            files = {'/': ('index.html', 'text/html; charset=utf-8'),
                     '/index.html': ('index.html', 'text/html; charset=utf-8'),
                     '/style.css': ('style.css', 'text/css; charset=utf-8'),
                     '/theme-init.js': ('theme-init.js', 'text/javascript; charset=utf-8'),
                     '/app.js': ('app.js', 'text/javascript; charset=utf-8'),
                     '/champion-profiles.json': ('champion-profiles.json', 'application/json; charset=utf-8'),
                     '/assets/dashboard-sidebar.jpg': ('assets/dashboard-sidebar.jpg', 'image/jpeg'),
                     '/assets/sidebar-oled.jpg': ('assets/sidebar-oled.jpg', 'image/jpeg'),
                     '/assets/sidebar-void.jpg': ('assets/sidebar-void.jpg', 'image/jpeg'),
                     '/assets/sidebar-challenger.jpg': ('assets/sidebar-challenger.jpg', 'image/jpeg'),
                     '/assets/sidebar-emerald.jpg': ('assets/sidebar-emerald.jpg', 'image/jpeg'),
                     '/icon.svg': ('icon.svg', 'image/svg+xml'),
                     '/favicon.ico': ('icon.ico', 'image/x-icon')}
            if path not in files:
                self._write(404, {'ok': False, 'error': 'Endereço não encontrado.'})
                return
            filename, content_type = files[path]
            try:
                data = (BASE / 'web' / filename).read_bytes()
            except OSError:
                self._write(503, {'ok': False, 'error': 'Extraia todos os arquivos do ZIP antes de iniciar.'})
                return
            self._write(200, data, content_type)

    def do_POST(self):
        if not self._authorized(True):
            return
        if self.headers.get('Content-Type', '').split(';')[0].strip().lower() != 'application/json':
            self._write(415, {'ok': False, 'error': 'Envie JSON.'})
            return
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if not 1 <= length <= MAX_BODY or self.headers.get('Transfer-Encoding'):
                raise ValueError('Tamanho de solicitação inválido.')
            raw = self.rfile.read(length)
            data = json.loads(raw, parse_constant=lambda value: (_ for _ in ()).throw(ValueError('Número inválido.')))
            path = urlsplit(self.path).path
            if not isinstance(data, dict) and not (path == '/api/offmeta-builds/import' and isinstance(data, (list, str))):
                raise ValueError('Envie um objeto JSON.')
            if path == '/api/multi-search':
                app = self.server.app
                result = {'ok': True, 'players': multi_search(
                    data.get('query'), data.get('region'), app.preparation.client,
                    app.riot_api, ARAM_CHAMPIONS, app.stop_event)}
            elif path == '/api/summoner-profile/cancel':
                if set(data) != {'request_id'}:
                    raise ValueError('Informe a consulta a cancelar.')
                self.server.app.summoner_profiles.cancel_request(data['request_id'])
                result = {'ok': True}
            elif path == '/api/open-external':
                open_external_url(data.get('url'), self.server.token)
                result = {'ok': True}
            elif path == '/api/offmeta-builds/import':
                result = {'ok': True, 'builds': self.server.app.offmeta_import(data)}
            elif path == '/api/offmeta-builds/runes':
                if set(data) != {'id'}: raise ValueError('Escolha uma build.')
                result = {'ok': True, 'preview': self.server.app.offmeta_rune_preview(data['id'])}
            elif path == '/api/champion-otps/runes':
                result = {'ok': True, 'preview': self.server.app.otp_rune_preview(data)}
            elif path == '/api/settings':
                result = {'ok': True, 'settings': self.server.app.configure(data)}
            elif path == '/api/meta-sync/run':
                if data:
                    raise ValueError('Envie um objeto vazio para atualizar o meta.')
                result = {'ok': True, **self.server.app.rift_meta.request_meta_sync()}
                self.server.app.ai_knowledge.schedule_sync(self.server.app._ai_sync_blocked)
            elif path in ('/api/app-update/check', '/api/app-update/download', '/api/app-update/apply'):
                if data:
                    raise ValueError('Envie um objeto vazio para atualizar o SOMON.')
                app = self.server.app
                if path.endswith('/check'):
                    update = app.app_updater.start_check()
                elif path.endswith('/download'):
                    update = app.app_updater.start_download()
                else:
                    event_name = 'Local\\SetupCoach.Update.' + hashlib.sha256(
                        self.server.token.encode('ascii')).hexdigest().upper()
                    update = app.app_updater.apply_update(lambda: app.action('shutdown'), desktop_event=event_name)
                result = {'ok': True, **update}
            elif path == '/api/riot-profiles':
                result = self.server.app.account_action(data)
            elif path == '/api/welcome/account':
                result = self.server.app.welcome_account(data)
            elif path == '/api/matchup-notes':
                note, notes = self.server.app.matchup_notes.save(data)
                result = {'ok': True, 'note': note, 'notes': notes}
            elif path == '/api/matchup-notes/delete':
                result = {'ok': True, 'notes': self.server.app.matchup_notes.delete(data.get('id'))}
            elif path == '/api/ai/access-code':
                result = self.server.app.ai_access_code(data)
            elif path == '/api/ai/knowledge-sync':
                if data:
                    raise ValueError('Envie um objeto vazio para sincronizar o Códice.')
                app = self.server.app
                outcome = app.ai_knowledge.sync(blocked=app._ai_sync_blocked)
                result = {'ok': True, 'outcome': outcome, 'knowledge': app.ai_knowledge.status()}
            elif path in ('/api/ai/memory', '/api/ai/memory/delete'):
                result = self.server.app.coach_memory(data, delete=path.endswith('/delete'))
            elif path == '/api/ai/match-review':
                result = self.server.app.coach_match(data)
            elif path == '/api/ai/coach-chat':
                result = self.server.app._coach_chat(data)
            elif path == '/api/ai/evolution-plan':
                result = self.server.app.coach_evolution(data)
            elif path == '/api/ai/situational-build':
                result = self.server.app.coach_situational_build(data)
            elif path == '/api/ai/ingame-tip':
                result = self.server.app.coach_ingame_tip(data)
            elif path == '/api/matchups/note':
                result = self.server.app.matchups.change_note(data)
            elif path == '/api/riot-profiles/detect':
                result = self.server.app.detect_account()
                if not result['ok']:
                    self._write(503, result)
                    return
            elif path == '/api/riot/sync':
                result = self.server.app.cancel_official_sync(data) if data.get('action') == 'cancel' else self.server.app.start_official_sync(data)
            elif path == '/api/riot/key-test':
                result = self.server.app.test_riot_key(data)
            elif path == '/api/riot/history-backfill':
                result = self.server.app.backfill_action(data)
            elif path in {'/api/patch/check', '/api/patch/update'}:
                if data:
                    raise ValueError('Envie um objeto vazio para verificar o patch.')
                result = {'ok': True, **self.server.app.patch_catalog.request(path.rsplit('/', 1)[1])}
                self.server.app.ai_knowledge.schedule_sync(self.server.app._ai_sync_blocked)
            elif path == '/api/riot/match-details':
                result = self.server.app.start_details(data)
            elif path == '/api/riot/key':
                with self.server.app.lock:
                    if self.server.app._official_sync['running'] or getattr(self.server.app, '_riot_key_testing', False):
                        raise ValueError('Aguarde a consulta Riot terminar antes de alterar a chave.')
                    key = data.get('key')
                    if not isinstance(key, str) or not key:
                        raise ValueError('Cole uma chave Riot API.')
                    self.server.app.riot_api.validate_key(key)
                    save_key(self.server.app.store.directory, key)
                    self.server.app.riot_api.set_key(key)
                    self.server.app.profile_icons.credentials_updated()
                    self.server.app.ranked_cache.credentials_updated()
                    self.server.app.mastery_cache.credentials_updated()
                    self.server.app.match_details.credentials_updated()
                result = {'ok': True, **self.server.app.riot_api.status()}
            elif path == '/api/import/preview':
                result = self.server.app.legacy_preview(data)
            elif path == '/api/import/confirm':
                result = self.server.app.legacy_import_confirmed(data)
            elif path == '/api/action':
                result = self.server.app.action(data.get('action'))
            elif path == '/api/overlay/preview':
                result = self.server.app.preview_overlay(data)
            elif path in ('/api/analyze', '/api/analyze-summary'):
                result = self.server.app.analyze(data.get('summary_id'), data.get('model'), data.get('consent'),
                                                 match_context=data.get('match_context'))
            elif path == '/api/history/compare':
                result = self.server.app.compare_history(data.get('summary_ids'))
            elif path == '/api/preparation/search':
                result = self.server.app.preparation_search(data)
            elif path == '/api/preparation/observed':
                result = self.server.app.preparation_observed(data)
            elif path == '/api/preparation/personal/list':
                if data:
                    raise ValueError('Solicitação inválida.')
                result = {'ok': True, 'configurations': self.server.app.personal_configurations.list()}
            elif path == '/api/preparation/personal/catalog':
                if data:
                    raise ValueError('Solicitação inválida.')
                result = {'ok': True, **self.server.app.personal_configurations.catalog()}
            elif path == '/api/preparation/personal/save':
                result = {'ok': True, 'configuration': self.server.app.personal_configurations.save(data)}
            elif path == '/api/preparation/personal/delete':
                if set(data) != {'id'}:
                    raise ValueError('Escolha uma configuração pessoal para excluir.')
                self.server.app.personal_configurations.delete(data['id'])
                result = {'ok': True}
            elif path == '/api/preparation/refresh':
                result = self.server.app.preparation_refresh(data)
            elif path == '/api/preparation/apply':
                result = self.server.app.preparation_apply(data)
            elif path == '/api/preparation/runes/preview':
                result = {'ok': True, 'preview': self.server.app.preparation_rune_preview(data)}
            elif path == '/api/preparation/runes/import':
                result = self.server.app.preparation_rune_import(data)
            elif path == '/api/preparation/plan':
                result = self.server.app.preparation_plan(data)
            elif path == '/api/history/clear':
                self.server.app.clear_history()
                result = {'ok': True}
            else:
                self._write(404, {'ok': False, 'error': 'Endereço não encontrado.'})
                return
            if path in ('/api/ai/match-review', '/api/ai/coach-chat', '/api/ai/evolution-plan', '/api/ai/situational-build'):
                self.server.app._remember_ingame_ai_quota(result.get('quota'))
            self._write(200, result)
        except SomonAIError as exc:
            if path in ('/api/ai/match-review', '/api/ai/coach-chat', '/api/ai/evolution-plan', '/api/ai/situational-build'):
                self.server.app._remember_ingame_ai_quota(exc.quota, unavailable=exc.status == 503)
            self._write(exc.status, {'ok': False, 'error': str(exc), 'retry_after_seconds': exc.retry_after_seconds,
                                     'quota': exc.quota})
        except (ValueError, TypeError, ollama_client.OllamaError) as exc:
            self._write(400, {'ok': False, 'error': str(exc)[:400]})
        except OSError:
            self._write(500, {'ok': False, 'error': 'A operação local não pôde ser concluída.'})


    def do_DELETE(self):
        if not self._authorized(True): return
        try:
            if urlsplit(self.path).path != '/api/offmeta-builds':
                self._write(404, {'ok':False, 'error':'Endereço não encontrado.'}); return
            if self.headers.get('Content-Type', '').split(';')[0].strip().lower() != 'application/json':
                self._write(415, {'ok':False, 'error':'Envie JSON.'}); return
            length = int(self.headers.get('Content-Length', '0'))
            if not 1 <= length <= MAX_BODY or self.headers.get('Transfer-Encoding'): raise ValueError('Tamanho inválido.')
            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict) or set(data) != {'id'} or not isinstance(data['id'], str): raise ValueError('Escolha uma build importada.')
            self.server.app.custom_builds.delete(data['id'])
            self.server.app.items_hub.invalidate_payload()
            self._write(200, {'ok':True})
        except (ValueError, TypeError, RecursionError) as exc: self._write(400, {'ok':False, 'error':str(exc)[:400]})
        except OSError: self._write(500, {'ok':False, 'error':'Não foi possível excluir a build.'})


class InstanceLock:
    def __init__(self, directory):
        self.file = None
        directory.mkdir(parents=True, exist_ok=True)
        self.file = (directory / 'running.lock').open('a+b')
        if self.file.tell() == 0:
            self.file.write(b'0')
            self.file.flush()
        self.file.seek(0)
        try:
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(self.file.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self.file.close()
            self.file = None
            raise RuntimeError('O Setup Coach já está aberto. Use a janela anterior ou encerre-a antes de abrir novamente.')

    def close(self):
        if self.file:
            self.file.close()
            self.file = None


def _startup_error(message):
    if sys.stderr is not None:
        print(message, file=sys.stderr, flush=True)
    elif os.name == 'nt':
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, message, 'Setup Coach', 0x10)


def _desktop_startup_log(message):
    try:
        log = data_directory().parent / 'SetupCoach-Logs' / 'desktop-startup.log'
        log.parent.mkdir(parents=True, exist_ok=True)
        with log.open('a', encoding='utf-8') as stream:
            stream.write(f'{datetime.now().astimezone().isoformat(timespec="seconds")} {message}\n')
    except OSError:
        pass


def _open_panel(url, directory, browser=False, *, desktop=False, on_native_failure=None):
    options = {'native_only': True, 'startup_window': on_native_failure is not None} if desktop else {}
    if on_native_failure is not None:
        options['on_native_failure'] = on_native_failure
    opened = desktop_launcher.open_panel(url, directory=directory, browser=browser, **options)
    if not opened:
        message = ('Não foi possível abrir a janela do Setup Coach. '
                   'Confira se a instalação está completa e tente novamente pelo atalho.')
        (_desktop_startup_log if desktop else _startup_error)(message)
    return opened


def main():
    parser = argparse.ArgumentParser(description='Setup Coach Local')
    parser.add_argument('--port', type=int, default=8723)
    parser.add_argument('--data-dir', type=Path)
    parser.add_argument('--no-browser', action='store_true')
    parser.add_argument('--browser', action='store_true', help='Abrir em uma aba do navegador em vez da janela do Coach.')
    parser.add_argument('--desktop', action='store_true', help=argparse.SUPPRESS)
    parser.add_argument('--no-voice', action='store_true')
    parser.add_argument('--no-notifications', action='store_true')
    parser.add_argument('--no-overlay', action='store_true')
    args = parser.parse_args()
    if args.desktop and (args.browser or args.no_browser):
        parser.error('--desktop exige a janela nativa.')
    directory = args.data_dir or data_directory()
    instance = None
    app = None
    httpd = None
    window_failed = threading.Event()
    try:
        try:
            instance = InstanceLock(directory)
        except RuntimeError:
            url = desktop_launcher.existing_session(directory)
            if url:
                print('Abrindo a sessão do Setup Coach que já está em execução.', flush=True)
                if not args.no_browser:
                    if not _open_panel(url, directory=directory, browser=args.browser, desktop=args.desktop) and args.desktop:
                        return 1
                return 0
            raise RuntimeError('O Coach já está aberto, mas esta versão ainda não publicou a sessão atual. '
                               'Encerre pelo painel e abra novamente pelo iniciador uma vez.') from None
        app = CoachApp(directory, no_voice=args.no_voice, no_notifications=args.no_notifications,
                       no_overlay=args.no_overlay)
        try:
            httpd = LocalHTTPServer(('127.0.0.1', args.port), app)
        except OSError:
            if args.port == 0:
                raise
            httpd = LocalHTTPServer(('127.0.0.1', 0), app)
        url = httpd.origin + '/#token=' + httpd.token
        if args.desktop:
            _desktop_startup_log('Servidor local inicializado.')
        else:
            print('\nSETUP COACH LOCAL  |  v' + VERSION, flush=True)
            print('Painel: ' + url, flush=True)
            print('Para sair, use Encerrar no painel ou Ctrl+C.', flush=True)
            print('Dados: ' + str(directory) + '\n', flush=True)
        try:
            desktop_launcher.publish_session(directory, httpd.origin, httpd.token)
        except OSError:
            if args.desktop:
                _desktop_startup_log('Não foi possível publicar a sessão para reabertura.')
            else:
                print('Não foi possível preparar a reabertura automática. O painel continua disponível nesta sessão.', flush=True)
        app.start()
        if not args.no_browser:
            def stop_for_window_failure():
                window_failed.set()
                httpd.shutdown()

            def native_process_failed():
                _desktop_startup_log('O processo da janela nativa terminou com erro.')
                stop_for_window_failure()

            def open_window():
                opened = _open_panel(url, directory=directory, browser=args.browser, desktop=args.desktop,
                                     on_native_failure=native_process_failed if args.desktop else None)
                if args.desktop and not opened:
                    stop_for_window_failure()
            threading.Timer(0.7, open_window).start()
        httpd.serve_forever(poll_interval=0.3)
    except KeyboardInterrupt:
        pass
    except (OSError, RuntimeError, ValueError) as exc:
        if args.desktop:
            _desktop_startup_log('Falha ao iniciar ou manter o servidor local (' + type(exc).__name__ + ').')
        else:
            _startup_error('Não foi possível iniciar: ' + str(exc))
        return 1
    finally:
        if app:
            app.close()
        if httpd:
            desktop_launcher.clear_session(directory, httpd.token)
            httpd.server_close()
        if instance:
            instance.close()
    return 1 if window_failed.is_set() else 0


if __name__ == '__main__':
    raise SystemExit(main())
