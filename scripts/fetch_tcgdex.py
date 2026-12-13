#!/usr/bin/env python3
"""
TCGdex 한국어 포켓몬 카드 수집 및 cards.json 생성 스크립트
- 기존 5개 60장 샘플 덱과 100% 호환되는 코어 카드(포켓몬·트레이너스·에너지) 유지
- TCGdex API (https://api.tcgdex.net/v2/ko/...)에서 스칼렛&바이올렛 등 한국어 카드 수집
- 격투·악·강철·드래곤 등 신규 속성 포함 총 120~150장 규모로 확장
- 기술 텍스트를 표준 효과 모듈 태그(coin_bonus, snipe_bench, heal_self 등)로 자동 매핑
"""

import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

BASE_URL = "https://api.tcgdex.net/v2/ko"
OUT_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "cards.json")

TYPE_MAP = {
    "불꽃": "fire", "Fire": "fire",
    "번개": "lightning", "Lightning": "lightning",
    "물": "water", "Water": "water",
    "풀": "grass", "Grass": "grass",
    "초": "psychic", "Psychic": "psychic",
    "격투": "fighting", "Fighting": "fighting",
    "악": "darkness", "Darkness": "darkness",
    "강철": "metal", "Metal": "metal",
    "드래곤": "dragon", "Dragon": "dragon",
    "무색": "colorless", "Colorless": "colorless",
}

STAGE_MAP = {
    "기본": 0, "Basic": 0,
    "1진화": 1, "Stage1": 1,
    "2진화": 2, "Stage2": 2,
}

# 기존 5종 샘플 덱과 100% 호환되는 코어 카드 풀 + 신규 속성 기본 에너지 3종
CORE_CARDS = {
    # --- FIRE ---
    "charmander": {
        "id": "charmander", "name": "파이리", "category": "pokemon", "stage": 0, "type": "fire", "dexId": 4, "hp": 70,
        "weakness": "water", "resistance": None, "retreat": 1, "isEx": False, "set": "core",
        "attacks": [
            {"name": "불꽃세례", "cost": ["fire"], "dmg": 20, "desc": ""},
            {"name": "할퀴기", "cost": ["fire", "colorless"], "dmg": 30, "desc": ""}
        ]
    },
    "charmeleon": {
        "id": "charmeleon", "name": "리자드", "category": "pokemon", "stage": 1, "evolvesFrom": "파이리", "type": "fire", "dexId": 5, "hp": 100,
        "weakness": "water", "resistance": None, "retreat": 2, "isEx": False, "set": "core",
        "attacks": [{"name": "화염방사", "cost": ["fire", "fire"], "dmg": 60, "desc": ""}]
    },
    "charizard_ex": {
        "id": "charizard_ex", "name": "리자몽 ex", "category": "pokemon", "stage": 2, "evolvesFrom": "리자드", "baseName": "파이리", "type": "fire", "dexId": 6, "hp": 330,
        "weakness": "water", "resistance": None, "retreat": 2, "isEx": True, "set": "core",
        "attacks": [
            {"name": "브레이브윙", "cost": ["fire"], "dmg": 60, "desc": "상대에게 강한 불꽃 공격"},
            {"name": "버닝다크", "cost": ["fire", "fire"], "dmg": 180, "desc": "상대가 가져간 프라이즈 1장당 +30 대미지", "effect": "burning_dark", "effectParams": {"perPrize": 30}}
        ]
    },
    "ponyta": {
        "id": "ponyta", "name": "포니타", "category": "pokemon", "stage": 0, "type": "fire", "dexId": 77, "hp": 70,
        "weakness": "water", "resistance": None, "retreat": 1, "isEx": False, "set": "core",
        "attacks": [{"name": "몸통박치기", "cost": ["fire"], "dmg": 20, "desc": ""}]
    },
    "rapidash": {
        "id": "rapidash", "name": "날쌩마", "category": "pokemon", "stage": 1, "evolvesFrom": "포니타", "type": "fire", "dexId": 78, "hp": 110,
        "weakness": "water", "resistance": None, "retreat": 1, "isEx": False, "set": "core",
        "attacks": [{"name": "불꽃바퀴", "cost": ["fire", "colorless"], "dmg": 60, "desc": "정식모드: 상대를 화상으로 만든다", "effect": "status_apply", "effectParams": {"status": "burn", "coin": False}}]
    },
    "torkoal": {
        "id": "torkoal", "name": "코터스", "category": "pokemon", "stage": 0, "type": "fire", "dexId": 324, "hp": 130,
        "weakness": "water", "resistance": None, "retreat": 3, "isEx": False, "set": "core",
        "attacks": [{"name": "열풍", "cost": ["fire", "fire"], "dmg": 80, "desc": "높은 HP로 버티는 탱커"}]
    },

    # --- LIGHTNING ---
    "pikachu": {
        "id": "pikachu", "name": "피카츄", "category": "pokemon", "stage": 0, "type": "lightning", "dexId": 25, "hp": 70,
        "weakness": "fighting", "resistance": None, "retreat": 1, "isEx": False, "set": "core",
        "attacks": [
            {"name": "전기쇼크", "cost": ["lightning"], "dmg": 20, "desc": ""},
            {"name": "일렉트릭볼", "cost": ["lightning", "colorless"], "dmg": 40, "desc": ""}
        ]
    },
    "raichu": {
        "id": "raichu", "name": "라이츄", "category": "pokemon", "stage": 1, "evolvesFrom": "피카츄", "type": "lightning", "dexId": 26, "hp": 120,
        "weakness": "fighting", "resistance": None, "retreat": 1, "isEx": False, "set": "core",
        "attacks": [{"name": "10만볼트", "cost": ["lightning", "colorless"], "dmg": 70, "desc": "정식모드: 코인 앞면이면 마비", "effect": "status_apply", "effectParams": {"status": "paralyzed", "coin": True}}]
    },
    "pikachu_ex": {
        "id": "pikachu_ex", "name": "피카츄 ex", "category": "pokemon", "stage": 0, "type": "lightning", "dexId": 25, "hp": 200,
        "weakness": "fighting", "resistance": None, "retreat": 1, "isEx": True, "set": "core",
        "attacks": [
            {"name": "피카볼트", "cost": ["lightning", "colorless"], "dmg": 90, "desc": "빠른 기본 ex 공격"},
            {"name": "토파즈볼트", "cost": ["lightning", "lightning", "colorless"], "dmg": 210, "desc": "강력한 번개 일격!"}
        ]
    },
    "magnemite": {
        "id": "magnemite", "name": "코일", "category": "pokemon", "stage": 0, "type": "lightning", "dexId": 81, "hp": 60,
        "weakness": "fighting", "resistance": "metal", "retreat": 1, "isEx": False, "set": "core",
        "attacks": [{"name": "스파크", "cost": ["lightning"], "dmg": 20, "desc": ""}]
    },
    "magneton": {
        "id": "magneton", "name": "레어코일", "category": "pokemon", "stage": 1, "evolvesFrom": "코일", "type": "lightning", "dexId": 82, "hp": 90,
        "weakness": "fighting", "resistance": "metal", "retreat": 1, "isEx": False, "set": "core",
        "attacks": [{"name": "트라이어택", "cost": ["lightning", "colorless"], "dmg": 50, "desc": ""}]
    },
    "magnezone": {
        "id": "magnezone", "name": "자포코일", "category": "pokemon", "stage": 2, "evolvesFrom": "레어코일", "baseName": "코일", "type": "lightning", "dexId": 462, "hp": 160,
        "weakness": "fighting", "resistance": "metal", "retreat": 2, "isEx": False, "set": "core",
        "attacks": [{"name": "기가볼트", "cost": ["lightning", "lightning"], "dmg": 130, "desc": ""}]
    },
    "pachirisu": {
        "id": "pachirisu", "name": "파치리스", "category": "pokemon", "stage": 0, "type": "lightning", "dexId": 417, "hp": 70,
        "weakness": "fighting", "resistance": None, "retreat": 1, "isEx": False, "set": "core",
        "attacks": [{"name": "찌릿드로우", "cost": ["colorless"], "dmg": 10, "desc": "카드를 2장 뽑는다", "effect": "draw_cards", "effectParams": {"count": 2}}]
    },

    # --- WATER ---
    "squirtle": {
        "id": "squirtle", "name": "꼬부기", "category": "pokemon", "stage": 0, "type": "water", "dexId": 7, "hp": 70,
        "weakness": "lightning", "resistance": None, "retreat": 1, "isEx": False, "set": "core",
        "attacks": [{"name": "물대포", "cost": ["water"], "dmg": 20, "desc": ""}]
    },
    "wartortle": {
        "id": "wartortle", "name": "어니부기", "category": "pokemon", "stage": 1, "evolvesFrom": "꼬부기", "type": "water", "dexId": 8, "hp": 100,
        "weakness": "lightning", "resistance": None, "retreat": 2, "isEx": False, "set": "core",
        "attacks": [{"name": "아쿠아테일", "cost": ["water", "water"], "dmg": 60, "desc": ""}]
    },
    "blastoise_ex": {
        "id": "blastoise_ex", "name": "거북왕 ex", "category": "pokemon", "stage": 2, "evolvesFrom": "어니부기", "baseName": "꼬부기", "type": "water", "dexId": 9, "hp": 330,
        "weakness": "lightning", "resistance": None, "retreat": 3, "isEx": True, "set": "core",
        "attacks": [
            {"name": "트윈캐논", "cost": ["water", "water"], "dmg": 140, "desc": "강력한 쌍포 물대포"},
            {"name": "하이드로펌프", "cost": ["water", "water", "water"], "dmg": 220, "desc": "초강력 물 공격!"}
        ]
    },
    "lapras": {
        "id": "lapras", "name": "라프라스", "category": "pokemon", "stage": 0, "type": "water", "dexId": 131, "hp": 130,
        "weakness": "lightning", "resistance": None, "retreat": 2, "isEx": False, "set": "core",
        "attacks": [{"name": "냉동빔", "cost": ["water", "water"], "dmg": 70, "desc": "높은 HP의 기본 포켓몬"}]
    },
    "staryu": {
        "id": "staryu", "name": "별가사리", "category": "pokemon", "stage": 0, "type": "water", "dexId": 120, "hp": 60,
        "weakness": "lightning", "resistance": None, "retreat": 1, "isEx": False, "set": "core",
        "attacks": [{"name": "스피드스타", "cost": ["water"], "dmg": 20, "desc": ""}]
    },
    "starmie": {
        "id": "starmie", "name": "아쿠스타", "category": "pokemon", "stage": 1, "evolvesFrom": "별가사리", "type": "water", "dexId": 121, "hp": 100,
        "weakness": "lightning", "resistance": None, "retreat": 0, "isEx": False, "set": "core",
        "attacks": [{"name": "사이코웨이브", "cost": ["water", "colorless"], "dmg": 60, "desc": "후퇴 비용 0! 정식모드: 혼란", "effect": "status_apply", "effectParams": {"status": "confused", "coin": False}}]
    },

    # --- GRASS ---
    "bulbasaur": {
        "id": "bulbasaur", "name": "이상해씨", "category": "pokemon", "stage": 0, "type": "grass", "dexId": 1, "hp": 70,
        "weakness": "fire", "resistance": None, "retreat": 1, "isEx": False, "set": "core",
        "attacks": [{"name": "덩굴채찍", "cost": ["grass"], "dmg": 20, "desc": ""}]
    },
    "ivysaur": {
        "id": "ivysaur", "name": "이상해풀", "category": "pokemon", "stage": 1, "evolvesFrom": "이상해씨", "type": "grass", "dexId": 2, "hp": 100,
        "weakness": "fire", "resistance": None, "retreat": 2, "isEx": False, "set": "core",
        "attacks": [{"name": "잎날가르기", "cost": ["grass", "colorless"], "dmg": 60, "desc": ""}]
    },
    "venusaur_ex": {
        "id": "venusaur_ex", "name": "이상해꽃 ex", "category": "pokemon", "stage": 2, "evolvesFrom": "이상해풀", "baseName": "이상해씨", "type": "grass", "dexId": 3, "hp": 340,
        "weakness": "fire", "resistance": None, "retreat": 3, "isEx": True, "set": "core",
        "attacks": [
            {"name": "맹독채찍", "cost": ["grass", "colorless"], "dmg": 120, "desc": "정식모드: 상대를 독으로 만든다", "effect": "status_apply", "effectParams": {"status": "poison", "coin": False}},
            {"name": "솔라리커버", "cost": ["grass", "grass", "colorless"], "dmg": 180, "desc": "자신의 HP를 60 회복한다", "effect": "heal_self", "effectParams": {"amount": 60}}
        ]
    },
    "scyther": {
        "id": "scyther", "name": "스라크", "category": "pokemon", "stage": 0, "type": "grass", "dexId": 123, "hp": 90,
        "weakness": "fire", "resistance": None, "retreat": 1, "isEx": False, "set": "core",
        "attacks": [{"name": "연속자르기", "cost": ["grass", "colorless"], "dmg": 50, "desc": ""}]
    },
    "oddish": {
        "id": "oddish", "name": "뚜벅쵸", "category": "pokemon", "stage": 0, "type": "grass", "dexId": 43, "hp": 60,
        "weakness": "fire", "resistance": None, "retreat": 1, "isEx": False, "set": "core",
        "attacks": [{"name": "흡수", "cost": ["grass"], "dmg": 20, "desc": ""}]
    },
    "gloom": {
        "id": "gloom", "name": "냄새꼬", "category": "pokemon", "stage": 1, "evolvesFrom": "뚜벅쵸", "type": "grass", "dexId": 44, "hp": 90,
        "weakness": "fire", "resistance": None, "retreat": 2, "isEx": False, "set": "core",
        "attacks": [{"name": "수면가루", "cost": ["grass", "colorless"], "dmg": 40, "desc": "정식모드: 상대를 잠듦으로 만든다", "effect": "status_apply", "effectParams": {"status": "asleep", "coin": False}}]
    },

    # --- PSYCHIC ---
    "mewtwo_ex": {
        "id": "mewtwo_ex", "name": "뮤츠 ex", "category": "pokemon", "stage": 0, "type": "psychic", "dexId": 150, "hp": 230,
        "weakness": "darkness", "resistance": "fighting", "retreat": 2, "isEx": True, "set": "core",
        "attacks": [
            {"name": "사이코키네시스", "cost": ["psychic", "colorless"], "dmg": 90, "desc": "강력한 초능력 공격"},
            {"name": "포톤키네시스", "cost": ["psychic", "psychic", "colorless"], "dmg": 190, "desc": "압도적인 에스퍼 일격!"}
        ]
    },
    "mew_ex": {
        "id": "mew_ex", "name": "뮤 ex", "category": "pokemon", "stage": 0, "type": "psychic", "dexId": 151, "hp": 180,
        "weakness": "darkness", "resistance": "fighting", "retreat": 0, "isEx": True, "set": "core",
        "attacks": [{"name": "게놈핵", "cost": ["colorless", "colorless"], "dmg": 110, "desc": "후퇴 비용 0! 만능 무색 에너지 공격"}]
    },
    "ralts": {
        "id": "ralts", "name": "랄토스", "category": "pokemon", "stage": 0, "type": "psychic", "dexId": 280, "hp": 70,
        "weakness": "darkness", "resistance": "fighting", "retreat": 1, "isEx": False, "set": "core",
        "attacks": [{"name": "염동력", "cost": ["psychic"], "dmg": 20, "desc": ""}]
    },
    "kirlia": {
        "id": "kirlia", "name": "킬리아", "category": "pokemon", "stage": 1, "evolvesFrom": "랄토스", "type": "psychic", "dexId": 281, "hp": 90,
        "weakness": "darkness", "resistance": "fighting", "retreat": 1, "isEx": False, "set": "core",
        "attacks": [{"name": "매지컬샷", "cost": ["psychic", "colorless"], "dmg": 50, "desc": ""}]
    },
    "gardevoir": {
        "id": "gardevoir", "name": "가디안", "category": "pokemon", "stage": 2, "evolvesFrom": "킬리아", "baseName": "랄토스", "type": "psychic", "dexId": 282, "hp": 150,
        "weakness": "darkness", "resistance": "fighting", "retreat": 2, "isEx": False, "set": "core",
        "attacks": [{"name": "문포스", "cost": ["psychic", "psychic"], "dmg": 120, "desc": ""}]
    },
    "clefairy": {
        "id": "clefairy", "name": "삐삐", "category": "pokemon", "stage": 0, "type": "psychic", "dexId": 35, "hp": 70,
        "weakness": "metal", "resistance": None, "retreat": 1, "isEx": False, "set": "core",
        "attacks": [{"name": "달빛드로우", "cost": ["colorless"], "dmg": 10, "desc": "카드를 2장 뽑는다", "effect": "draw_cards", "effectParams": {"count": 2}}]
    },

    # --- BONUS POOL POKEMON ---
    "eevee": {
        "id": "eevee", "name": "이브이", "category": "pokemon", "stage": 0, "type": "colorless", "dexId": 133, "hp": 70,
        "weakness": "fighting", "resistance": None, "retreat": 1, "isEx": False, "set": "core",
        "attacks": [{"name": "전광석화", "cost": ["colorless"], "dmg": 20, "desc": ""}]
    },
    "snorlax": {
        "id": "snorlax", "name": "잠만보", "category": "pokemon", "stage": 0, "type": "colorless", "dexId": 143, "hp": 150,
        "weakness": "fighting", "resistance": None, "retreat": 3, "isEx": False, "set": "core",
        "attacks": [{"name": "헤비임팩트", "cost": ["colorless", "colorless", "colorless"], "dmg": 110, "desc": "어느 덱에나 넣을 수 있는 무색 탱커"}]
    },

    # --- TRAINERS: ITEMS ---
    "nest_ball": {"id": "nest_ball", "name": "네스트볼", "category": "trainer", "subType": "item", "icon": "🟢", "desc": "덱에서 기본 포켓몬 1장을 골라 벤치에 낸다."},
    "ultra_ball": {"id": "ultra_ball", "name": "하이퍼볼", "category": "trainer", "subType": "item", "icon": "🟡", "desc": "덱에서 원하는 포켓몬(진화 포함) 1장을 패로 가져온다."},
    "rare_candy": {"id": "rare_candy", "name": "이상한사탕", "category": "trainer", "subType": "item", "icon": "🍬", "desc": "기본 포켓몬을 1진화를 건너뛰고 2진화 포켓몬으로 바로 진화시킨다."},
    "electric_gen": {"id": "electric_gen", "name": "일렉트릭 제너레이터", "category": "trainer", "subType": "item", "icon": "⚡", "desc": "덱 위 5장에서 번개 에너지를 최대 2장 찾아 벤치 포켓몬에게 붙인다."},
    "potion": {"id": "potion", "name": "상처약", "category": "trainer", "subType": "item", "icon": "🧪", "desc": "내 배틀 포켓몬의 HP를 40 회복한다."},
    "switch_card": {"id": "switch_card", "name": "포켓몬 교체", "category": "trainer", "subType": "item", "icon": "🔄", "desc": "내 배틀 포켓몬과 벤치 포켓몬을 에너지 소모 없이 교체한다."},
    "energy_retrieval": {"id": "energy_retrieval", "name": "에너지 회수", "category": "trainer", "subType": "item", "icon": "♻️", "desc": "트래쉬에서 기본 에너지를 최대 2장 패로 가져온다."},
    "great_ball": {"id": "great_ball", "name": "슈퍼볼", "category": "trainer", "subType": "item", "icon": "🔵", "desc": "덱 위 7장에서 포켓몬 1장을 골라 패로 가져온다."},
    "big_charm": {"id": "big_charm", "name": "큰 부적", "category": "trainer", "subType": "item", "icon": "🛡️", "desc": "내 배틀 포켓몬의 최대 HP와 현재 HP를 +30 올려준다."},
    "pokemon_catcher": {"id": "pokemon_catcher", "name": "포켓몬 캐처", "category": "trainer", "subType": "item", "icon": "🎯", "desc": "코인을 던져 앞면이면 상대 벤치 포켓몬을 배틀필드로 부른다."},

    # --- TRAINERS: SUPPORTERS ---
    "prof_research": {"id": "prof_research", "name": "박사의 연구", "category": "trainer", "subType": "supporter", "icon": "👨‍🔬", "desc": "내 손패를 모두 버리고 덱에서 7장 뽑는다."},
    "nemona": {"id": "nemona", "name": "네모", "category": "trainer", "subType": "supporter", "icon": "👧", "desc": "덱에서 카드를 3장 뽑는다."},
    "boss_orders": {"id": "boss_orders", "name": "보스의 지령", "category": "trainer", "subType": "supporter", "icon": "🕶️", "desc": "상대 벤치 포켓몬 1마리를 골라 배틀필드로 끌어낸다."},
    "judge": {"id": "judge", "name": "저지맨", "category": "trainer", "subType": "supporter", "icon": "⚖️", "desc": "서로 손패를 덱에 섞고 각각 4장씩 다시 뽑는다."},

    # --- TRAINERS: STADIUMS ---
    "magma_basin": {"id": "magma_basin", "name": "마그마의 폭포", "category": "trainer", "subType": "stadium", "icon": "🌋", "desc": "불꽃 포켓몬이 주는 기술 대미지가 +20 된다."},
    "beach_court": {"id": "beach_court", "name": "비치코트", "category": "trainer", "subType": "stadium", "icon": "🏖️", "desc": "서로의 기본 포켓몬의 후퇴 비용이 1개 줄어든다."},

    # --- ENERGIES (기존 6종 + 신규 3종) ---
    "energy_fire": {"id": "energy_fire", "name": "기본 불꽃 에너지", "category": "energy", "energyType": "fire", "icon": "🔥", "desc": "포켓몬에게 불꽃 에너지 1개를 붙인다."},
    "energy_lightning": {"id": "energy_lightning", "name": "기본 번개 에너지", "category": "energy", "energyType": "lightning", "icon": "⚡", "desc": "포켓몬에게 번개 에너지 1개를 붙인다."},
    "energy_water": {"id": "energy_water", "name": "기본 물 에너지", "category": "energy", "energyType": "water", "icon": "💧", "desc": "포켓몬에게 물 에너지 1개를 붙인다."},
    "energy_grass": {"id": "energy_grass", "name": "기본 풀 에너지", "category": "energy", "energyType": "grass", "icon": "🌿", "desc": "포켓몬에게 풀 에너지 1개를 붙인다."},
    "energy_psychic": {"id": "energy_psychic", "name": "기본 초 에너지", "category": "energy", "energyType": "psychic", "icon": "🔮", "desc": "포켓몬에게 초 에너지 1개를 붙인다."},
    "energy_fighting": {"id": "energy_fighting", "name": "기본 격투 에너지", "category": "energy", "energyType": "fighting", "icon": "🥊", "desc": "포켓몬에게 격투 에너지 1개를 붙인다."},
    "energy_darkness": {"id": "energy_darkness", "name": "기본 악 에너지", "category": "energy", "energyType": "darkness", "icon": "🌙", "desc": "포켓몬에게 악 에너지 1개를 붙인다."},
    "energy_metal": {"id": "energy_metal", "name": "기본 강철 에너지", "category": "energy", "energyType": "metal", "icon": "⚙️", "desc": "포켓몬에게 강철 에너지 1개를 붙인다."},
    "double_turbo": {"id": "double_turbo", "name": "더블 터보 에너지", "category": "energy", "energyType": "colorless", "isDouble": True, "icon": "⭐⭐", "desc": "무색 에너지 2개 분량으로 작용한다! (특수 에너지, 최대 4장)"},
}


def fetch_json(url: str, timeout: int = 15):
    req = urllib.request.Request(url, headers={"User-Agent": "pkm-game-60/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def parse_damage(raw_dmg) -> int:
    if raw_dmg is None:
        return 0
    if isinstance(raw_dmg, int):
        return raw_dmg
    m = re.search(r"(\d+)", str(raw_dmg))
    return int(m.group(1)) if m else 0


def parse_attack_effect(text: str, raw_dmg) -> tuple:
    """한국어 기술 텍스트를 표준 효과 모듈 태그로 매핑한다."""
    if not text:
        return None, None
    t = text.strip()
    raw_str = str(raw_dmg or "")

    # 1) 프라이즈 연동 추가 대미지 (버닝다크 등)
    m_prize = re.search(r"프라이즈.*?(\d+)\s*데미지", t)
    if m_prize and ("장수" in t or "장당" in t):
        return "burning_dark", {"perPrize": int(m_prize.group(1))}

    # 2) 코인 앞면 추가/배수 대미지
    if "동전을" in t and "앞면" in t and ("데미지를 추가" in t or "×" in raw_str or "×" in t or "+" in raw_str):
        m_flips = re.search(r"동전을\s*(\d+)번", t)
        flips = int(m_flips.group(1)) if m_flips else 1
        m_bonus = re.search(r"(\d+)\s*데미지를\s*추가", t)
        if m_bonus:
            return "coin_bonus", {"flips": flips, "bonus": int(m_bonus.group(1)), "mode": "add"}
        m_mul = re.search(r"앞면이\s*나온\s*수\s*[×xX]\s*(\d+)", t)
        if m_mul:
            return "coin_bonus", {"flips": flips, "bonus": int(m_mul.group(1)), "mode": "multiply"}

    # 3) 벤치 저격 (snipe_bench)
    m_bench = re.search(r"상대의\s*벤치\s*포켓몬.*?(\d+)\s*데미지", t)
    if m_bench:
        is_all = "전원" in t or "모두" in t
        return "snipe_bench", {"dmg": int(m_bench.group(1)), "all": is_all}
    m_counter = re.search(r"데미지\s*카운터\s*(\d+)개.*?상대의\s*벤치\s*포켓몬", t)
    if m_counter:
        return "snipe_bench", {"dmg": int(m_counter.group(1)) * 10, "all": False}

    # 4) HP 회복 (heal_self)
    m_heal = re.search(r"HP를\s*「?(\d+)」?\s*회복", t)
    if m_heal:
        return "heal_self", {"amount": int(m_heal.group(1))}

    # 5) 에너지 트래쉬 고화력 (energy_discard)
    if "에너지를" in t and "트래쉬" in t and ("이 포켓몬" in t or "자신" in t):
        m_cnt = re.search(r"(\d+)개", t)
        cnt = int(m_cnt.group(1)) if m_cnt else 1
        return "energy_discard", {"count": cnt}

    # 6) 특수상태 부여 (status_apply)
    status_keywords = [
        ("독", "poison"),
        ("화상", "burn"),
        ("마비", "paralyzed"),
        ("잠듦", "asleep"),
        ("혼란", "confused"),
    ]
    for kw, st_key in status_keywords:
        if kw in t and ("만든다" in t or "된다" in t):
            return "status_apply", {"status": st_key, "coin": ("동전을" in t)}

    # 7) 공격 후 드로우 (draw_cards)
    m_draw = re.search(r"덱을\s*(\d+)장\s*뽑는다", t)
    if m_draw:
        return "draw_cards", {"count": int(m_draw.group(1))}

    return None, None


def convert_tcgdex_card(raw: dict) -> dict | None:
    if raw.get("category") not in ("포켓몬", "Pokemon"):
        return None
    name = (raw.get("name") or "").strip()
    if not name:
        return None

    types = raw.get("types") or []
    poke_type = TYPE_MAP.get(types[0], "colorless") if types else "colorless"
    stage_raw = raw.get("stage") or "기본"
    stage = STAGE_MAP.get(stage_raw)
    if stage is None:
        return None

    hp = raw.get("hp")
    if not isinstance(hp, int) or hp < 30:
        return None

    dex_ids = raw.get("dexId") or []
    dex_id = dex_ids[0] if dex_ids else None
    if not dex_id:
        return None

    raw_attacks = raw.get("attacks") or []
    attacks = []
    for a in raw_attacks[:2]:
        atk_name = (a.get("name") or "").strip()
        if not atk_name:
            continue
        cost = [TYPE_MAP.get(c, "colorless") for c in (a.get("cost") or [])]
        if not cost:
            cost = ["colorless"]
        raw_dmg = a.get("damage")
        dmg = parse_damage(raw_dmg)
        desc = (a.get("effect") or "").strip()
        eff_tag, eff_params = parse_attack_effect(desc, raw_dmg)
        # 대미지가 0이고 매핑된 효과도 없으면 아이들이 헷갈리므로 기본 20~30 폴백 또는 스킵
        if dmg == 0 and not eff_tag:
            continue
        atk_obj = {
            "name": atk_name,
            "cost": cost,
            "dmg": dmg,
            "desc": desc,
        }
        if eff_tag:
            atk_obj["effect"] = eff_tag
            atk_obj["effectParams"] = eff_params
        attacks.append(atk_obj)

    if not attacks:
        return None

    weaknesses = raw.get("weaknesses") or []
    weakness = TYPE_MAP.get(weaknesses[0].get("type")) if weaknesses else None
    resistances = raw.get("resistances") or []
    resistance = TYPE_MAP.get(resistances[0].get("type")) if resistances else None
    retreat = raw.get("retreat")
    if not isinstance(retreat, int):
        retreat = 1

    is_ex = name.endswith(" ex") or name.endswith("ex") or (" ex" in name.lower())
    card_id = "tcg_" + re.sub(r"[^a-zA-Z0-9_]", "_", raw.get("id", ""))

    card = {
        "id": card_id,
        "name": name,
        "category": "pokemon",
        "stage": stage,
        "type": poke_type,
        "dexId": dex_id,
        "hp": hp,
        "weakness": weakness,
        "resistance": resistance,
        "retreat": min(4, max(0, retreat)),
        "isEx": is_ex,
        "set": (raw.get("set") or {}).get("id", "sv"),
        "attacks": attacks,
    }
    if stage > 0 and raw.get("evolveFrom"):
        card["evolvesFrom"] = raw["evolveFrom"].strip()
    if raw.get("image"):
        card["imageUrl"] = f"{raw['image']}/low.webp"
    return card


def main():
    print("🔍 TCGdex 한국어 카드 목록 조회 중...")
    all_brief = fetch_json(f"{BASE_URL}/cards")
    candidate_ids = [c["id"] for c in all_brief if c.get("id")]
    print(f"📦 한국어 전체 카드 후보: {len(candidate_ids)}장")

    print(f"🌐 상세 카드 {len(candidate_ids)}장 병렬 수집 중...")
    fetched = []
    with ThreadPoolExecutor(max_workers=16) as ex:
        futures = {ex.submit(fetch_json, f"{BASE_URL}/cards/{cid}", 12): cid for cid in candidate_ids}
        for fut in as_completed(futures):
            try:
                raw = fut.result()
                conv = convert_tcgdex_card(raw)
                if conv:
                    fetched.append(conv)
            except Exception:
                pass

    print(f"✅ 변환 성공 포켓몬 카드: {len(fetched)}장")

    # 중복 이름 제거 및 진화 체인 정합성 확보 + 속성 균형 배분
    result_cards = dict(CORE_CARDS)
    existing_names = {c["name"] for c in result_cards.values() if c["category"] == "pokemon"}

    # 속성별 우선 할당 목표 (신규 속성 격투·악·강철·드래곤을 넉넉히 확보)
    type_quotas = {
        "fighting": 16,
        "darkness": 16,
        "metal": 14,
        "dragon": 10,
        "fire": 7,
        "water": 7,
        "lightning": 7,
        "grass": 7,
        "psychic": 7,
        "colorless": 7,
    }
    type_counts = {k: 0 for k in type_quotas}

    # 1차: 기본 포켓몬(stage 0) 및 기본 ex 우선 추가
    fetched.sort(key=lambda c: (c["stage"], not c["isEx"], -c["hp"]))
    selected_new = []

    for c in fetched:
        if c["stage"] != 0:
            continue
        if c["name"] in existing_names:
            continue
        t = c["type"]
        if type_counts.get(t, 0) >= type_quotas.get(t, 6):
            continue
        result_cards[c["id"]] = c
        existing_names.add(c["name"])
        type_counts[t] = type_counts.get(t, 0) + 1
        selected_new.append(c)

    # 2차: 이미 카드 풀에 존재하는 포켓몬에서 진화 가능한 1진화 추가
    for c in fetched:
        if c["stage"] != 1:
            continue
        if c["name"] in existing_names:
            continue
        if c.get("evolvesFrom") not in existing_names:
            continue
        t = c["type"]
        if type_counts.get(t, 0) >= type_quotas.get(t, 6) + 4:
            continue
        result_cards[c["id"]] = c
        existing_names.add(c["name"])
        type_counts[t] = type_counts.get(t, 0) + 1
        selected_new.append(c)

    # 3차: 이미 존재하는 1진화에서 진화 가능한 2진화 추가 (baseName 자동 연결)
    stage1_to_base = {
        c["name"]: c["evolvesFrom"]
        for c in result_cards.values()
        if c.get("category") == "pokemon" and c.get("stage") == 1 and c.get("evolvesFrom")
    }
    for c in fetched:
        if c["stage"] != 2:
            continue
        if c["name"] in existing_names:
            continue
        ev = c.get("evolvesFrom")
        if ev not in stage1_to_base:
            continue
        c["baseName"] = stage1_to_base[ev]
        result_cards[c["id"]] = c
        existing_names.add(c["name"])
        selected_new.append(c)

    # 최종 cards.json 저장
    payload = {
        "version": "1.0.0",
        "generatedAt": time.strftime("%Y-%m-%d %H:%M:%S"),
        "totalCards": len(result_cards),
        "cards": result_cards,
    }
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    # 통계 출력
    poke_by_type = {}
    effect_counts = {}
    for c in result_cards.values():
        if c["category"] == "pokemon":
            poke_by_type[c["type"]] = poke_by_type.get(c["type"], 0) + 1
            for a in c.get("attacks", []):
                eff = a.get("effect")
                if eff:
                    effect_counts[eff] = effect_counts.get(eff, 0) + 1

    print(f"\n🎉 cards.json 생성 완료! -> {OUT_PATH}")
    print(f"총 카드 수: {len(result_cards)}장 (신규 TCGdex 수집: {len(selected_new)}장)")
    print(f"속성별 포켓몬 분포: {poke_by_type}")
    print(f"매핑된 표준 효과 태그 분포: {effect_counts}")


if __name__ == "__main__":
    main()
