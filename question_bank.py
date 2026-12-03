import json
from pathlib import Path


def load_questions():
    path = Path(__file__).with_name('questions.json')
    with path.open(encoding='utf-8-sig') as f:
        questions = json.load(f)
    if not isinstance(questions, list) or not questions:
        raise ValueError('題庫必須是非空白 JSON 陣列')
    for q in questions:
        if not isinstance(q, dict) or not isinstance(q.get('answer'), str) or not q['answer'].strip():
            raise ValueError('題目缺少有效答案')
        if not isinstance(q.get('forbidden'), list) or not all(isinstance(w, str) and w.strip() for w in q['forbidden']):
            raise ValueError('禁止詞語必須是文字陣列')
        if 'category' not in q or 'difficulty' not in q:
            raise ValueError('題目缺少分類或難度')
    return [{k:q[k] for k in ('answer','category','difficulty','forbidden')} for q in questions]