"use strict";

(() => {
  const themes = ["setup-pro", "oled", "void", "challenger", "emerald", "elo"];
  const tiers = ["iron", "bronze", "silver", "gold", "platinum", "emerald", "diamond", "master", "grandmaster", "challenger"];
  let theme, eloTier;
  try {
    theme = localStorage.getItem("somon_ui_theme");
    eloTier = localStorage.getItem("somon_ui_elo_tier");
  } catch {}
  const root = document.documentElement;
  root.dataset.eloTier = tiers.includes(eloTier) ? eloTier : "unranked";
  root.dataset.theme = themes.includes(theme) ? theme : "setup-pro";
})();
