import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
JS = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
CSS = (ROOT / "web" / "style.css").read_text(encoding="utf-8")
HOST = (ROOT / "desktop" / "CoachWindow.cs").read_text(encoding="utf-8")


class NativeShellDS03BContracts(unittest.TestCase):
    def test_primary_sidebar_navigation_and_icons_are_preserved(self):
        sidebar = re.search(r'<aside class="sidebar"[^>]*>(.*?)</aside>', HTML, re.S)
        self.assertIsNotNone(sidebar)
        buttons = re.findall(r'<button\b[^>]*class="nav-item[^"]*"[^>]*data-view="([^"]+)"[^>]*>(.*?)</button>', sidebar.group(1), re.S)
        self.assertEqual([name for name, _ in buttons], [
            "home", "dashboard", "builds", "items", "aram", "patch-notes", "history", "settings",
        ])
        defined = set(re.findall(r'<symbol id="([^"]+)"', HTML))
        for name, markup in buttons:
            icon = re.search(r'href="#([^"]+)"', markup)
            self.assertIsNotNone(icon, name)
            self.assertIn(icon.group(1), defined)
            if name == 'aram':
                self.assertEqual(icon.group(1), 'i-spark')
            else:
                self.assertTrue(icon.group(1).startswith('i-nav-'), name)
        views = re.search(r'for \(const name of \[(.*?)\]\) \$\("view-" \+ name\)', JS)
        self.assertIsNotNone(views)
        self.assertEqual(set(re.findall(r'"([^"]+)"', views.group(1))),
                         {name for name, _ in buttons} | {'matchups'})
        self.assertIn('["profile","riot-profile"].includes(view)', JS)

    def test_topbar_keeps_only_brand_version_profile_and_riot_status_visible(self):
        topbar = re.search(r'<header class="topbar"[^>]*>(.*?)</header>', HTML, re.S)
        self.assertIsNotNone(topbar)
        visible = topbar.group(1).split('<div class="topbar-sources"', 1)[0]
        for element_id in ("topbar-version", "topbar-player", "topbar-riot-id", "riot-key-connection"):
            self.assertIn(f'id="{element_id}"', visible)
        self.assertRegex(CSS, r'\.topbar-sources\{display:none!important\}')
        self.assertIn('id="test-notification"', topbar.group(1))
        self.assertIn('id="pause-coach"', topbar.group(1))
        self.assertIn('performance-status', topbar.group(1))
        self.assertIn('testNotificationButton.Visible = false;', HOST)
        self.assertIn('pauseCoachButton.Visible = false;', HOST)

    def test_existing_pause_test_and_mode_controls_remain_available(self):
        for element_id in ("pause-coach-settings", "test-notification-settings", "performance-normal", "performance-game"):
            self.assertIn(f'id="{element_id}"', HTML)
        self.assertIn('$("pause-coach-settings").addEventListener("click"', JS)
        pause_click = JS.split('$("pause-coach-settings").addEventListener("click", () => {', 1)[-1].split('});', 1)[0]
        self.assertIn('source.click()', pause_click)
        self.assertIn('$("pause-coach-settings").disabled = true', pause_click)
        self.assertIn('await updateSettings({ paused },', JS)
        self.assertIn('["test-notification", "test-notification-settings"]', JS)
        self.assertIn('["mode-demo", "mode-live"]', JS)

    def test_selected_riot_identity_and_version_use_existing_local_data(self):
        self.assertIn('const selected = riotAccounts?.profiles?.find(profile => profile.id === riotAccounts.selected_id)', JS)
        self.assertIn('api("/api/riot-profiles")', JS)
        self.assertIn('state?.app?.version', JS)
        self.assertIn('window.chrome?.webview?.postMessage("header-identity:"', JS)
        self.assertIn('"Nenhuma conta selecionada"', JS)
        self.assertIn('NativeHeaderIdentity.TryParse', HOST)
        self.assertIn('NativeHeaderPainter.DrawPlayerIdentity', HOST)

    def test_sidebar_has_the_integrated_width_landscape_and_right_weighted_active_state(self):
        self.assertIn('.native-window .app-shell{grid-template-columns:218px', CSS)
        self.assertIn('url("/assets/dashboard-sidebar.jpg")', CSS)
        self.assertNotIn('.native-window .sidebar:before{', CSS)
        self.assertNotIn('.native-window .workspace:before{', CSS)
        self.assertIn('--shell-surface:#011423;--shell-content:#020B12;--shell-line:', CSS)
        self.assertIn('border-top-left-radius:14px', CSS)
        self.assertIn('.native-window .sidebar:after{display:block;top:42%;bottom:0;height:auto', CSS)
        self.assertIn('mask-image:linear-gradient(180deg,transparent 0%,#000 19%', CSS)
        self.assertIn('.native-window .sidebar{', CSS)
        sidebar = re.search(r'\.native-window \.sidebar\{([^}]*)\}', CSS)
        self.assertIsNotNone(sidebar)
        self.assertIn('box-shadow:none', sidebar.group(1))
        self.assertIn('linear-gradient(90deg,rgba(0,8,22,.42),transparent 82%)', sidebar.group(1))
        self.assertIn('#031C3A 56%', sidebar.group(1))
        self.assertIn('.native-window .nav-item .icon{width:22px;height:22px', CSS)
        self.assertIn('.native-window .nav-item{width:calc(100% + 25px);min-height:48px', CSS)
        self.assertIn('.native-window .nav-item:hover{background:linear-gradient(90deg,rgba(6,36,58,.28) 0%,rgba(10,53,83,.48) 100%)', CSS)
        active = re.search(r'\.native-window \.nav-item\.active\{([^}]*)\}', CSS)
        self.assertIsNotNone(active)
        self.assertIn('rgba(6,58,93,.34)', active.group(1))
        self.assertIn('rgba(7,92,142,.52)', active.group(1))
        self.assertIn('rgba(8,123,184,.62)', active.group(1))
        self.assertIn('inset 0 0 0 1px rgba(65,188,235,.38)', active.group(1))
        self.assertEqual(CSS.count('.native-window .nav-item:hover{'), 1)
        self.assertEqual(CSS.count('.native-window .nav-item.active{'), 1)

    def test_topbar_profile_is_compact_and_window_hover_stays_cyan(self):
        self.assertIn('<span class="brand-name">SOMON</span>', HTML)
        self.assertIn('.topbar .brand-name{font-size:16px', CSS)
        self.assertIn('.topbar .brand-name{display:none}', CSS)
        self.assertIn('max-width:300px;margin-left:auto', CSS)
        self.assertIn('int accountWidth = Math.Min((int)Math.Round(228 * scale)', HOST)
        self.assertIn('DrawCard(graphics, bounds, dpi, NativeHeaderPalette.Card, NativeHeaderPalette.CardBorder)', HOST)
        self.assertIn('readonly System.Windows.Forms.Timer hoverTransition;', HOST)
        self.assertIn('internal static readonly Color Accent = Color.FromArgb(41, 211, 255);', HOST)
        self.assertIn('internal static readonly Color HoverGlow = NativeHeaderPalette.Accent;', HOST)
        self.assertNotIn('Color.FromArgb(112, 47, 61)', HOST)
        self.assertNotIn('Color.FromArgb(88, 39, 51)', HOST)
        self.assertNotIn('FillRectangle(background, ClientRectangle)', HOST)


if __name__ == "__main__":
    unittest.main()
