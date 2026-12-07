"""Match page team statistics from Opta team totals (Opta key -> value per side), in five tactical categories.

The Premier League reads them from the PulseLive ``stats`` file, La Liga from the LaLiga match page; both carry the same
Opta keys and leave a zero count out, so a missing key reads as 0. ``xg_label`` adds the expected goals row first
(None: no xG row, for feeds without xG); ``only_present`` drops the rows a feed does not collect.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple


# Opta keys behind each row, for ``only_present``
ROW_KEYS = {
    "Toplam Şut": ("total_scoring_att",), "İsabetli Şut": ("ontarget_scoring_att",), "İsabetsiz Şut": ("shot_off_target",),
    "Bloklanan Şut": ("blocked_scoring_att",), "Ceza Sahası İçi Şut": ("attempts_ibox",), "Ceza Sahası Dışı Şut": ("attempts_obox",),
    "Yaratılan Net Fırsat": ("big_chance_created",), "Kaçan Net Fırsat": ("big_chance_missed",),
    "Rakip Ceza Sahasında Topla Buluşma": ("touches_in_opp_box",), "Kilit Pas / Şut Pası": ("total_att_assist",),
    "Topa Sahip Olma": ("possession_percentage",), "Toplam Pas": ("total_pass",), "İsabetli Pas": ("accurate_pass",),
    "Pas İsabet Oranı": ("total_pass",), "3. Bölge (Final Third) Pasları": ("total_final_third_passes",),
    "Başarılı 3. Bölge Pasları": ("successful_final_third_passes",), "Toplam Orta / İsabet": ("total_cross",),
    "Uzun Toplar": ("total_long_balls",), "Kazanılan Korner": ("won_corners",), "Ceza Sahasına İsabetli Korner": ("accurate_corners_intobox",),
    "Toplam Taç": ("total_throws",), "İsabetli Taç": ("accurate_throws",), "PPDA (Pres Baskı İndeksi)": ("ppda",),
    "Top Kapma (Kazanılan)": ("total_tackle",), "Pas Arası (Interception)": ("interception",),
    "Tehlike Uzaklaştırma (Clearance)": ("total_clearance",), "Bloklanan Şut & Pas": ("outfielder_block", "blocked_pass"),
    "Sahipsiz Top Kazanma": ("ball_recovery",), "Kazanılan İkili Mücadele": ("duel_won",), "Kazanılan Hava Topu": ("aerial_won",),
    "Toplam Kurtarış": ("saves",), "Ceza Sahası İçi Kurtarış": ("saved_ibox",), "Yapılan Faul": ("fk_foul_lost",),
    "Alınan Faul": ("fk_foul_won",), "Ofsayt": ("total_offside",), "Sarı Kart": ("total_yel_card",), "Kırmızı Kart": ("total_red_card",),
}


def opta_team_stat_categories(hm: Dict[str, float], am: Dict[str, float], h_xg: Optional[float] = None,
                              a_xg: Optional[float] = None, xg_label: Optional[str] = "TheStatsAPI Beklenen Gol (xG)",
                              only_present: bool = False) -> List[Dict[str, Any]]:
    """``only_present``: drop the rows whose keys neither side has (a feed that does not collect them, such as Lega
    Serie A, instead of showing 0-0)."""
    def m_pair(key: str, def_val: float = 0.0) -> Tuple[float, float]:
        return hm.get(key, def_val), am.get(key, def_val)

    h_pass, a_pass = m_pair("total_pass")
    h_acc_p, a_acc_p = m_pair("accurate_pass")
    h_pass_pct = round((h_acc_p / max(1.0, h_pass)) * 100, 1) if h_pass > 0 else 0.0
    a_pass_pct = round((a_acc_p / max(1.0, a_pass)) * 100, 1) if a_pass > 0 else 0.0

    categories = [
        {
            "category": "Şut & Hücum Hacmi",
            "items": [
                {"label": "Toplam Şut", "home": hm.get("total_scoring_att", 0), "away": am.get("total_scoring_att", 0)},
                {"label": "İsabetli Şut", "home": hm.get("ontarget_scoring_att", 0), "away": am.get("ontarget_scoring_att", 0)},
                {"label": "İsabetsiz Şut", "home": hm.get("shot_off_target", 0), "away": am.get("shot_off_target", 0)},
                {"label": "Bloklanan Şut", "home": hm.get("blocked_scoring_att", 0), "away": am.get("blocked_scoring_att", 0)},
                {"label": "Ceza Sahası İçi Şut", "home": hm.get("attempts_ibox", 0), "away": am.get("attempts_ibox", 0)},
                {"label": "Ceza Sahası Dışı Şut", "home": hm.get("attempts_obox", 0), "away": am.get("attempts_obox", 0)},
                {"label": "Yaratılan Net Fırsat", "home": hm.get("big_chance_created", 0), "away": am.get("big_chance_created", 0)},
                {"label": "Kaçan Net Fırsat", "home": hm.get("big_chance_missed", 0), "away": am.get("big_chance_missed", 0)},
                {"label": "Rakip Ceza Sahasında Topla Buluşma", "home": hm.get("touches_in_opp_box", 0), "away": am.get("touches_in_opp_box", 0)},
                {"label": "Kilit Pas / Şut Pası", "home": hm.get("total_att_assist", 0), "away": am.get("total_att_assist", 0)},
            ]
        },
        {
            "category": "Top Hakimiyeti & Pas",
            "items": [
                {"label": "Topa Sahip Olma", "home": hm.get("possession_percentage", 0), "away": am.get("possession_percentage", 0), "suffix": "%"},
                {"label": "Toplam Pas", "home": h_pass, "away": a_pass},
                {"label": "İsabetli Pas", "home": h_acc_p, "away": a_acc_p},
                {"label": "Pas İsabet Oranı", "home": h_pass_pct, "away": a_pass_pct, "suffix": "%"},
                {"label": "3. Bölge (Final Third) Pasları", "home": hm.get("total_final_third_passes", 0), "away": am.get("total_final_third_passes", 0)},
                {"label": "Başarılı 3. Bölge Pasları", "home": hm.get("successful_final_third_passes", 0), "away": am.get("successful_final_third_passes", 0)},
                {"label": "Toplam Orta / İsabet", "home": f"{int(hm.get('total_cross',0))} ({int(hm.get('accurate_cross',0))})", "away": f"{int(am.get('total_cross',0))} ({int(am.get('accurate_cross',0))})", "rawHome": hm.get("total_cross", 0), "rawAway": am.get("total_cross", 0)},
                {"label": "Uzun Toplar", "home": hm.get("total_long_balls", 0), "away": am.get("total_long_balls", 0)},
            ]
        },
        {
            "category": "Duran Top & Baskı",
            "items": [
                {"label": "Kazanılan Korner", "home": hm.get("won_corners", 0), "away": am.get("won_corners", 0)},
                {"label": "Ceza Sahasına İsabetli Korner", "home": hm.get("accurate_corners_intobox", 0), "away": am.get("accurate_corners_intobox", 0)},
                {"label": "Toplam Taç", "home": hm.get("total_throws", 0), "away": am.get("total_throws", 0)},
                {"label": "İsabetli Taç", "home": hm.get("accurate_throws", 0), "away": am.get("accurate_throws", 0)},
                {"label": "PPDA (Pres Baskı İndeksi)", "home": hm.get("ppda", 0), "away": am.get("ppda", 0)},
            ]
        },
        {
            "category": "Savunma & İkili Mücadele",
            "items": [
                {"label": "Top Kapma (Kazanılan)", "home": f"{int(hm.get('total_tackle',0))} ({int(hm.get('won_tackle',0))})", "away": f"{int(am.get('total_tackle',0))} ({int(am.get('won_tackle',0))})", "rawHome": hm.get("total_tackle", 0), "rawAway": am.get("total_tackle", 0)},
                {"label": "Pas Arası (Interception)", "home": hm.get("interception", 0), "away": am.get("interception", 0)},
                {"label": "Tehlike Uzaklaştırma (Clearance)", "home": hm.get("total_clearance", 0), "away": am.get("total_clearance", 0)},
                {"label": "Bloklanan Şut & Pas", "home": hm.get("outfielder_block", 0) + hm.get("blocked_pass", 0), "away": am.get("outfielder_block", 0) + am.get("blocked_pass", 0)},
                {"label": "Sahipsiz Top Kazanma", "home": hm.get("ball_recovery", 0), "away": am.get("ball_recovery", 0)},
                {"label": "Kazanılan İkili Mücadele", "home": hm.get("duel_won", 0), "away": am.get("duel_won", 0)},
                {"label": "Kazanılan Hava Topu", "home": hm.get("aerial_won", 0), "away": am.get("aerial_won", 0)},
            ]
        },
        {
            "category": "Disiplin & Kaleci",
            "items": [
                {"label": "Toplam Kurtarış", "home": hm.get("saves", 0), "away": am.get("saves", 0)},
                {"label": "Ceza Sahası İçi Kurtarış", "home": hm.get("saved_ibox", 0), "away": am.get("saved_ibox", 0)},
                {"label": "Yapılan Faul", "home": hm.get("fk_foul_lost", 0), "away": am.get("fk_foul_lost", 0)},
                {"label": "Alınan Faul", "home": hm.get("fk_foul_won", 0), "away": am.get("fk_foul_won", 0)},
                {"label": "Ofsayt", "home": hm.get("total_offside", 0), "away": am.get("total_offside", 0)},
                {"label": "Sarı Kart", "home": hm.get("total_yel_card", 0), "away": am.get("total_yel_card", 0)},
                {"label": "Kırmızı Kart", "home": hm.get("total_red_card", 0), "away": am.get("total_red_card", 0)},
            ]
        }
    ]
    if only_present:
        for category in categories:
            category["items"] = [item for item in category["items"]
                                 if any(k in hm or k in am for k in ROW_KEYS.get(item["label"], ()))]
        categories = [c for c in categories if c["items"]]
    if xg_label:
        categories[0]["items"].insert(0, {
            "label": xg_label,
            "home": h_xg if h_xg is not None else "Not Found",
            "away": a_xg if a_xg is not None else "Not Found",
            "rawHome": h_xg,
            "rawAway": a_xg,
            "isXg": True,
            "notFound": (h_xg is None and a_xg is None),
        })
    return categories
