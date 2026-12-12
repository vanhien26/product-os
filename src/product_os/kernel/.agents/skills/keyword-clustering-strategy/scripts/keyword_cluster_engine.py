#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
KEYWORD CLUSTER ENGINE
Công cụ xử lý, lọc ngữ nghĩa (Semantic Filtering), gom cụm (Clustering),
thiết lập Topic Cluster và xếp hạng từ khóa tiềm năng (Opportunity Score)
từ file CSV dữ liệu thô do người dùng cung cấp.
"""

import sys
import os
import csv
import re
import json
from collections import defaultdict

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)
from keyword_intelligence import (
    MultiSignalIntentClassifier,
    clean_val,
    normalize_text,
    calculate_opportunity_score,
    classify_quadrant,
    load_domain_profile
)

def load_inventory_csv(file_path):
    keywords = []
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"File not found: {file_path}")
        
    with open(file_path, 'r', encoding='utf-8-sig', errors='replace') as f:
        reader = csv.DictReader(f)
        for row in reader:
            kw_raw = row.get('Keyword', '')
            if not kw_raw:
                continue
            kw = normalize_text(clean_val(kw_raw))
            try:
                vol = int(clean_val(row.get('Volume', '0')) or 0)
            except ValueError:
                vol = 0
            try:
                cpc = float(clean_val(row.get('CPC', '0')) or 0.0)
            except ValueError:
                cpc = 0.0
            comp = clean_val(row.get('PPC Competition', 'Low'))
            
            intent = MultiSignalIntentClassifier.classify(kw)['intent']
            opp_score = calculate_opportunity_score(vol, cpc, comp, intent)
            quadrant = classify_quadrant(vol, comp, intent)
            
            keywords.append({
                'keyword': kw,
                'volume': vol,
                'cpc': cpc,
                'competition': comp,
                'intent': intent,
                'opportunity_score': opp_score,
                'quadrant': quadrant
            })
    return keywords

def cluster_keywords(keywords, core_entities=None):
    """
    Gom cụm theo thực thể (Entity-based & Pattern-based Clustering).
    Nếu không truyền core_entities, engine tự động bóc tách các n-gram phổ biến.
    """
    clusters = defaultdict(list)
    unassigned = []
    
    # Mẫu cụm lấy từ domain_profile.json -> 'cluster_patterns'
    profile = load_domain_profile()
    patterns = core_entities or profile.get('cluster_patterns') or {}
    
    
    for item in keywords:
        kw = item['keyword']
        matched = False
        for cluster_name, match_words in patterns.items():
            if any(w in kw for w in match_words):
                clusters[cluster_name].append(item)
                matched = True
                break
        if not matched:
            clusters['Chủ Đề Khác & Long-Tail'].append(item)
            
    return clusters

def generate_cluster_summary(clusters):
    summary = []
    for cluster_name, items in clusters.items():
        if not items:
            continue
        tot_vol = sum(i['volume'] for i in items)
        avg_score = round(sum(i['opportunity_score'] for i in items) / len(items), 2)
        top_kws = sorted(items, key=lambda x: (x['opportunity_score'], x['volume']), reverse=True)[:5]
        summary.append({
            'cluster_name': cluster_name,
            'count': len(items),
            'total_volume': tot_vol,
            'avg_opportunity_score': avg_score,
            'top_keywords': top_kws
        })
    summary.sort(key=lambda x: x['total_volume'], reverse=True)
    return summary

if __name__ == '__main__':
    file_path = sys.argv[1] if len(sys.argv) > 1 else 'inventory.csv'
    print(f"Loading: {file_path}")
    kws = load_inventory_csv(file_path)
    print(f"Loaded {len(kws)} keywords. Total search volume: {sum(k['volume'] for k in kws):,}")
    
    cls = cluster_keywords(kws)
    summary = generate_cluster_summary(cls)
    
    print("\n=== TOPIC CLUSTER SUMMARY ===")
    for c in summary:
        print(f"\n[Cluster] {c['cluster_name']}")
        print(f"  Keywords Count: {c['count']} | Total Volume: {c['total_volume']:,} | Avg Opp Score: {c['avg_opportunity_score']}")
        print("  Top Opportunities:")
        for tk in c['top_keywords']:
            print(f"    - {tk['keyword']}: Vol {tk['volume']:,} | Opp {tk['opportunity_score']} | Intent {tk['intent']} | Quad: {tk['quadrant']}")
