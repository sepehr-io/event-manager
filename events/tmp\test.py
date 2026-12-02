import re

# ---------------------------------------------------------------
# 1) Simple English Stemmer (ریشه‌گیری)
# ---------------------------------------------------------------
def stem(word):
    word = word.lower()
    suffixes = ["ingly", "edly", "ing", "ies", "es", "ed", "ly", "s"]
    for suffix in suffixes:
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            return word[: -len(suffix)]
    return word

# ---------------------------------------------------------------
# 2) Tokenizer (جداسازی کلمات)
# ---------------------------------------------------------------
def tokenize(text):
    return re.findall(r"[a-zA-Z0-9]+", text.lower())

# ---------------------------------------------------------------
# 3) Load Documents from Text File (خواندن از فایل)
# ---------------------------------------------------------------
def load_documents(filename="documents.txt"):
    docs = {}
    try:
        with open(filename, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and "|" in line:
                    doc_id, text = line.split("|", 1)
                    docs[doc_id.strip()] = text.strip()
    except FileNotFoundError:
        print(f"Error: File '{filename}' not found.")
    return docs

# ---------------------------------------------------------------
# 4) Build Positional Index (ساخت شاخص موقعیتی)
# ---------------------------------------------------------------
def build_positional_index(docs):
    index = {}
    for doc_id, text in docs.items():
        tokens = tokenize(text)
        for pos, tok in enumerate(tokens):
            term = stem(tok)
            index.setdefault(term, {}).setdefault(doc_id, []).append(pos)
    return index

# ---------------------------------------------------------------
# 5) Phrase Query (جستجوی عبارتی)
# ---------------------------------------------------------------
def phrase_query(index, phrase):
    stems = [stem(t) for t in tokenize(phrase)]
    if not stems:
        return []

    candidate_docs = set(index.get(stems[0], {}).keys())
    for s in stems[1:]:
        candidate_docs &= set(index.get(s, {}).keys())

    results = []
    for doc_id in candidate_docs:
        for start in index[stems[0]][doc_id]:
            if all((start + i) in index[stems[i]].get(doc_id, []) for i in range(1, len(stems))):
                results.append(doc_id)
                break
    return sorted(results)

# ---------------------------------------------------------------
# 6) Proximity Query (جستجوی نزدیکی)
# ---------------------------------------------------------------
def proximity_query(index, w1, w2, k=3):
    s1, s2 = stem(w1), stem(w2)
    results = []
    common_docs = set(index.get(s1, {})) & set(index.get(s2, {}))
    for doc_id in common_docs:
        found = False
        for p1 in index[s1][doc_id]:
            for p2 in index[s2][doc_id]:
                if abs(p1 - p2) <= k:
                    found = True
                    break
            if found:
                break
        if found:
            results.append(doc_id)
    return sorted(results)

# ---------------------------------------------------------------
# Main Execution
# ---------------------------------------------------------------
if __name__ == "__main__":
    print("Loading documents from 'documents.txt'...")
    docs = load_documents("documents.txt")
    
    if not docs:
        print("No documents loaded. Exiting.")
    else:
        print(f"Successfully loaded {len(docs)} documents.\n")
        
        index = build_positional_index(docs)

        print("=" * 65)
        print("                 POSITIONAL INDEX")
        print("=" * 65)
        for term in sorted(index):
            print(f"  {term:<12} -> {index[term]}")

        print("\n" + "=" * 65)
        print("  PHRASE QUERY: 'Julius Caesar'")
        print("=" * 65)
        print("  Results:", phrase_query(index, "Julius Caesar"))

        print("\n" + "=" * 65)
        print("  PHRASE QUERY: 'Brutus Caesar'")
        print("=" * 65)
        print("  Results:", phrase_query(index, "Brutus Caesar"))

        print("\n" + "=" * 65)
        print("  PROXIMITY QUERY: 'Caesar' NEAR 'Brutus' (k=3)")
        print("=" * 65)
        print("  Results:", proximity_query(index, "Caesar", "Brutus", k=3))
        print("=" * 65)