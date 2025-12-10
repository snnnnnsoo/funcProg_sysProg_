# app.py
from flask import Flask, render_template, request, jsonify, send_file
import json
import re
from typing import List, Dict, Any
from dataclasses import dataclass
from functools import partial
import os

app = Flask(__name__)

# === ЗАГРУЗКА ДАННЫХ ===
def load_books() -> List[Dict]:
    with open("books.json", "r", encoding="utf-8") as f:
        return json.load(f)

BOOKS = load_books()

# === FP-ЯДРО ===
@dataclass
class UserPreferences:
    genres: List[str]
    authors: List[str]
    keywords: List[str]

def normalize(s: str) -> str:
    return s.strip().lower()

# В app.py — заменить функцию score_book на эту:
def score_book(book: Dict, prefs: UserPreferences) -> float:
    score = 0.0
    
    # Жанр: +3
    if normalize(book["genre"]) in [normalize(g) for g in prefs.genres]:
        score += 3.0
    
    # Автор: +5
    if normalize(book["author"]) in [normalize(a) for a in prefs.authors]:
        score += 5.0
    
    # Ключевые слова: ищем в описании + в keywords (как словосочетания)
    text = book["description"].lower()
    keywords = [k.lower() for k in book.get("keywords", [])]
    
    for kw in prefs.keywords:
        kw_norm = normalize(kw).lower()
        if kw_norm in text or any(kw_norm in k for k in keywords):
            score += 1.0
        # Поддержка частичного совпадения (например, "ИИ" → "искусственный интеллект")
        elif any(word in kw_norm for word in ["ии", "ai", "искусственный"]):
            score += 0.5
    
    return score

def filter_books(books, genre_filter=None, min_year=None):
    if genre_filter:
        books = [b for b in books if normalize(b["genre"]) in [normalize(g) for g in genre_filter]]
    if min_year:
        books = [b for b in books if b.get("year", 0) >= min_year]
    return books

def recommend(books, prefs, genre_filter=None, min_year=None, sort_by="score"):
    filtered = filter_books(books, genre_filter, min_year)
    scored = [(b, score_book(b, prefs)) for b in filtered]
    scored = [x for x in scored if x[1] > 0]
    
    if sort_by == "score":
        scored.sort(key=lambda x: x[1], reverse=True)
    elif sort_by == "title":
        scored.sort(key=lambda x: normalize(x[0]["title"]))
    elif sort_by == "year":
        scored.sort(key=lambda x: x[0].get("year", 0), reverse=True)
    # В функции recommend():
    elif sort_by == "year":
        scored.sort(key=lambda x: x[0].get("year", 0), reverse=True)  # сначала новые
    
    return [b for b, s in scored]

# === МЕТАДАННЫЕ ДЛЯ ФОРМЫ ===
def get_unique_values(key: str) -> List[str]:
    return sorted({normalize(b[key]) for b in BOOKS if b.get(key)})

ALL_GENRES = sorted(set(b["genre"] for b in BOOKS))
ALL_AUTHORS = sorted(set(b["author"] for b in BOOKS))
ALL_KEYWORDS = sorted({
    word for b in BOOKS
    for word in (b.get("keywords", []) + re.findall(r'\w+', b["description"]))
    if len(word) > 3
}, key=str.lower)

# === МАРШРУТЫ ===
@app.route("/")
def index():
    return render_template("index.html",
                           genres=ALL_GENRES,
                           authors=ALL_AUTHORS,
                           keywords=ALL_KEYWORDS[:50])  # топ-50

@app.route("/recommend", methods=["POST"])
def get_recommendations():
    data = request.json
    prefs = UserPreferences(
        genres=data.get("genres", []),
        authors=data.get("authors", []),
        keywords=data.get("keywords", [])
    )
    
    genre_filter = data.get("genre_filter")
    min_year = data.get("min_year")
    if min_year: min_year = int(min_year)
    sort_by = data.get("sort_by", "score")
    
    results = recommend(BOOKS, prefs, genre_filter, min_year, sort_by)
    
    return jsonify(results)

@app.route("/download")
def download():
    data = request.args.get("data")
    if not data:
        return "Ошибка", 400
    
    import tempfile
    with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False, encoding='utf-8') as f:
        json.dump(json.loads(data), f, ensure_ascii=False, indent=2)
        path = f.name
    
    return send_file(path, as_attachment=True, download_name="recommendations.json")

# === ЗАПУСК ===
if __name__ == "__main__":
    print("Запуск: http://127.0.0.1:5000")
    app.run(debug=True)