#!/usr/bin/env python3
"""
cards.json에 TCGdex 영문 API 실물 카드 이미지(realImageLow / realImageHigh)를 매칭해 보강하는 스크립트.
기존 cards.json의 모든 카드 데이터(113장)는 그대로 유지하면서,
포켓몬(dexId + ex 여부 매칭), 트레이너스(영문명 매칭), 에너지(영문명 매칭)의 실제 카드 스캔 URL을 추가한다.
"""

import json
import os
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CARDS_PATH = os.path.join(ROOT_DIR, "cards.json")
EN_BASE = "https://api.tcgdex.net/v2/en"

TRAINER_ENERGY_EN_NAMES = {
    "nest_ball": "Nest Ball",
    "ultra_ball": "Ultra Ball",
    "rare_candy": "Rare Candy",
    "electric_gen": "Electric Generator",
    "potion": "Potion",
    "switch_card": "Switch",
    "energy_retrieval": "Energy Retrieval",
    "great_ball": "Great Ball",
    "big_charm": "Big Charm",
    "pokemon_catcher": "Pokémon Catcher",
    "prof_research": "Professor's Research",
    "nemona": "Nemona",
    "boss_orders": "Boss's Orders",
    "judge": "Judge",
    "magma_basin": "Magma Basin",
    "beach_court": "Beach Court",
    "energy_fire": "Basic Fire Energy",
    "energy_lightning": "Basic Lightning Energy",
    "energy_water": "Basic Water Energy",
    "energy_grass": "Basic Grass Energy",
    "energy_psychic": "Basic Psychic Energy",
    "energy_fighting": "Basic Fighting Energy",
    "energy_darkness": "Basic Darkness Energy",
    "energy_metal": "Basic Metal Energy",
    "double_turbo": "Double Turbo Energy",
}


def fetch_json(url: str, timeout: int = 12):
    req = urllib.request.Request(url, headers={"User-Agent": "pkm-game-60/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def pick_best_image(candidates: list, want_ex: bool = False) -> str | None:
    """후보 카드 중 이미지가 있는 최신 SV 시리즈(또는 ex 매칭) 카드 이미지를 우선 선택."""
    with_img = [c for c in candidates if c.get("image")]
    if not with_img:
        return None

    def score(c):
        cid = (c.get("id") or "").lower()
        name = (c.get("name") or "").lower()
        is_ex = name.endswith(" ex") or (" ex" in name)
        s = 0
        if want_ex and is_ex:
            s += 100
        elif not want_ex and not is_ex:
            s += 60
        if cid.startswith("sv"):
            s += 30
        elif cid.startswith("swsh"):
            s += 15
        return s

    with_img.sort(key=score, reverse=True)
    return with_img[0]["image"]


def resolve_card_image(card: dict) -> tuple[str, str | None]:
    cid = card["id"]
    try:
        if card["category"] == "pokemon" and card.get("dexId"):
            dex_id = card["dexId"]
            data = fetch_json(f"{EN_BASE}/cards?dexId={dex_id}")
            if isinstance(data, list) and data:
                img_base = pick_best_image(data, want_ex=bool(card.get("isEx")))
                if img_base:
                    return cid, img_base
        else:
            en_name = TRAINER_ENERGY_EN_NAMES.get(cid)
            if en_name:
                q = urllib.parse.quote(en_name)
                data = fetch_json(f"{EN_BASE}/cards?name={q}")
                if isinstance(data, list) and data:
                    img_base = pick_best_image(data, want_ex=False)
                    if img_base:
                        return cid, img_base
    except Exception:
        pass
    return cid, None


def main():
    with open(CARDS_PATH, "r", encoding="utf-8") as f:
        payload = json.load(f)

    cards = payload["cards"]
    print(f"🔍 총 {len(cards)}장 카드의 실물 이미지 매칭 시작...")

    matched = 0
    with ThreadPoolExecutor(max_workers=16) as ex:
        futures = [ex.submit(resolve_card_image, c) for c in cards.values()]
        for fut in as_completed(futures):
            cid, img_base = fut.result()
            if img_base:
                cards[cid]["realImageLow"] = f"{img_base}/low.webp"
                cards[cid]["realImageHigh"] = f"{img_base}/high.webp"
                matched += 1

    with open(CARDS_PATH, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    missing = [c["name"] for c in cards.values() if not c.get("realImageLow")]
    print(f"🎉 실물 카드 이미지 매칭 완료: {matched} / {len(cards)}장")
    if missing:
        print(f"⚠️ 미매칭({len(missing)}장): {missing[:15]}")


if __name__ == "__main__":
    main()
